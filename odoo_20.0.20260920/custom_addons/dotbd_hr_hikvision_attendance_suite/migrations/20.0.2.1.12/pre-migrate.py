# -*- coding: utf-8 -*-
"""
Migration: 20.0.2.1.12 (pre-migrate) — Odoo 19 -> 20 security model.

Odoo 19.4 merged ``ir.model.access`` and ``ir.rule`` into a single
``ir.access`` model, so this module's ACLs moved from
``security/ir.model.access.csv`` (+ its ir.rule XML records) to
``security/ir.access.csv``.

Upgrading a database that still has the 19.0 build of this module leaves
behind ``ir_model_data`` rows owned by this module that point at
``ir.model.access`` and ``ir.rule`` records. The new ir.access.csv reuses
those same xml ids, so they are cleared here before the new data loads.
The old rows themselves are dropped too, when the legacy tables are still
present (the platform upgrade may already have removed them).

Everything below is guarded and idempotent: it is safe to re-run, and safe
on a database that was upgraded by Odoo's own upgrade service first.
"""

import logging

logger = logging.getLogger(__name__)

MODULE = 'dotbd_hr_hikvision_attendance_suite'
LEGACY_MODELS = ('ir.model.access', 'ir.rule')


def _table_exists(cr, table):
    cr.execute("SELECT to_regclass(%s)", (f'public.{table}',))
    return bool(cr.fetchone()[0])


def migrate(cr, version):
    if not version:
        return  # fresh install, nothing to migrate

    # 1. the records themselves, while the legacy tables are still around
    for model, table in (('ir.model.access', 'ir_model_access'),
                         ('ir.rule', 'ir_rule')):
        if not _table_exists(cr, table):
            continue
        cr.execute(f"""
            DELETE FROM {table}
             WHERE id IN (SELECT res_id FROM ir_model_data
                           WHERE module = %s AND model = %s
                             AND res_id IS NOT NULL)
        """, (MODULE, model))
        if cr.rowcount:
            logger.info("%s: removed %d stale %s row(s)", MODULE, cr.rowcount, model)

    # 2. the xml ids, which security/ir.access.csv now reuses
    cr.execute("""
        DELETE FROM ir_model_data
         WHERE module = %s AND model IN %s
    """, (MODULE, LEGACY_MODELS))
    if cr.rowcount:
        logger.info("%s: cleared %d legacy ACL xml id(s) for ir.access",
                    MODULE, cr.rowcount)
