# -*- coding: utf-8 -*-
"""Merge duplicate rows before the unique constraints are created.

Before 19.0.1.3 the uniqueness rules were declared with ``_sql_constraints``,
which Odoo 19 ignores, so a database may hold several rows for the same
sender / page / Instagram account. Creating the constraint on such a table
fails (Odoo only logs a warning), leaving duplicates unguarded for good.

For each duplicate group one row is kept, every reference to the others is
repointed to it, and the others are deleted. ``messenger_message.sender_id``
is ON DELETE CASCADE, so repointing first is what keeps the message history.
"""
import logging

_logger = logging.getLogger(__name__)

# table -> (unique column, ORDER BY choosing the row to keep, res_model name)
TARGETS = [
    ('messenger_instagram_account', 'instagram_id', 'id', 'messenger.instagram.account'),
    ('messenger_page', 'name', 'active DESC NULLS LAST, id', 'messenger.page'),
    ('messenger_sender', 'sender',
     '(discuss_channel_id IS NOT NULL) DESC, '
     '(SELECT count(*) FROM messenger_message m WHERE m.sender_id = t.id) DESC, id',
     'messenger.sender'),
]

# (table, model column, id column): generic res_model/res_id references
GENERIC_REFS = [
    ('mail_message', 'model', 'res_id'),
    ('ir_attachment', 'res_model', 'res_id'),
    ('mail_followers', 'res_model', 'res_id'),
    ('mail_activity', 'res_model', 'res_id'),
]


def _table_exists(cr, table):
    cr.execute("SELECT 1 FROM pg_class WHERE relname = %s AND relkind = 'r'", (table,))
    return bool(cr.fetchone())


def _foreign_keys(cr, table):
    """Single-column foreign keys pointing at ``table``: [(table, column)]."""
    cr.execute("""
        SELECT c.conrelid::regclass::text, a.attname
          FROM pg_constraint c
          JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
         WHERE c.contype = 'f'
           AND c.confrelid = %s::regclass
           AND array_length(c.conkey, 1) = 1
    """, (table,))
    return cr.fetchall()


def _duplicate_groups(cr, table, column, keep_order):
    """{keep_id: [duplicate ids]} for every value that appears more than once."""
    cr.execute(f"""
        SELECT array_agg(t.id ORDER BY {keep_order})
          FROM {table} t
         WHERE t.{column} IS NOT NULL
         GROUP BY t.{column}
        HAVING count(*) > 1
    """)
    return {ids[0]: ids[1:] for (ids,) in cr.fetchall()}


def _repoint(cr, ref_table, ref_column, keep_id, dup_ids):
    """Move references from dup_ids to keep_id. Many2many relation tables (no
    ``id`` column) have a unique index over their columns, so rows the kept
    record already has are dropped first instead of colliding."""
    cr.execute("""
        SELECT a.attname FROM pg_attribute a
         WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped
    """, (ref_table,))
    columns = [r[0] for r in cr.fetchall()]
    if 'id' not in columns:
        others = [c for c in columns if c != ref_column]
        match = " AND ".join(f"k.{c} IS NOT DISTINCT FROM d.{c}" for c in others) or "TRUE"
        cr.execute(f"""
            DELETE FROM {ref_table} d
             WHERE d.{ref_column} = ANY(%s)
               AND EXISTS (SELECT 1 FROM {ref_table} k WHERE k.{ref_column} = %s AND {match})
        """, (dup_ids, keep_id))
    cr.execute(f"UPDATE {ref_table} SET {ref_column} = %s WHERE {ref_column} = ANY(%s)",
               (keep_id, dup_ids))


def _merge_sender_counters(cr, keep_id, dup_ids):
    cr.execute("""
        UPDATE messenger_sender k
           SET new_count = COALESCE(k.new_count, 0) + d.new_count,
               total_count = COALESCE(k.total_count, 0) + d.total_count,
               discuss_channel_id = COALESCE(k.discuss_channel_id, d.channel_id),
               full_name = COALESCE(k.full_name, d.full_name),
               email = COALESCE(k.email, d.email),
               mobile = COALESCE(k.mobile, d.mobile)
          FROM (SELECT COALESCE(sum(new_count), 0) AS new_count,
                       COALESCE(sum(total_count), 0) AS total_count,
                       (array_agg(discuss_channel_id ORDER BY id)
                            FILTER (WHERE discuss_channel_id IS NOT NULL))[1] AS channel_id,
                       (array_agg(full_name ORDER BY id) FILTER (WHERE full_name IS NOT NULL))[1] AS full_name,
                       (array_agg(email ORDER BY id) FILTER (WHERE email IS NOT NULL))[1] AS email,
                       (array_agg(mobile ORDER BY id) FILTER (WHERE mobile IS NOT NULL))[1] AS mobile
                  FROM messenger_sender WHERE id = ANY(%s)) d
         WHERE k.id = %s
    """, (dup_ids, keep_id))


def migrate(cr, version):
    if not version:
        return
    for table, column, keep_order, model in TARGETS:
        if not _table_exists(cr, table):
            continue
        groups = _duplicate_groups(cr, table, column, keep_order)
        if not groups:
            continue
        fks = [fk for fk in _foreign_keys(cr, table) if fk[0] != table]
        generic = [g for g in GENERIC_REFS if _table_exists(cr, g[0])]
        removed = 0
        for keep_id, dup_ids in groups.items():
            if table == 'messenger_sender':
                _merge_sender_counters(cr, keep_id, dup_ids)
            for ref_table, ref_column in fks:
                _repoint(cr, ref_table, ref_column, keep_id, dup_ids)
            for ref_table, model_col, id_col in generic:
                if ref_table == 'mail_followers':
                    # one follower per (record, partner): drop the ones the kept record already has
                    cr.execute("""
                        DELETE FROM mail_followers d
                         WHERE d.res_model = %s AND d.res_id = ANY(%s)
                           AND EXISTS (SELECT 1 FROM mail_followers k
                                        WHERE k.res_model = %s AND k.res_id = %s
                                          AND k.partner_id = d.partner_id)
                    """, (model, dup_ids, model, keep_id))
                cr.execute(f"UPDATE {ref_table} SET {id_col} = %s "
                           f"WHERE {model_col} = %s AND {id_col} = ANY(%s)",
                           (keep_id, model, dup_ids))
            cr.execute(f"DELETE FROM {table} WHERE id = ANY(%s)", (dup_ids,))
            removed += len(dup_ids)
        _logger.warning("messenger: merged %d duplicate %s row(s) into %d kept row(s) "
                        "before adding the unique(%s) constraint",
                        removed, table, len(groups), column)
