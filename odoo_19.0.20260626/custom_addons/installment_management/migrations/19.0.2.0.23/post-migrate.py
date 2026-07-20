# -*- coding: utf-8 -*-
"""Post-migration for issues #56–#63.

* copy the old hidden INVEST_TRAIL Year-2 rate into the visible INVEST
  Next Year fields;
* archive cancelled/duplicate royalty schedule history and preserve one active
  row per investment/year/period;
* provision the accounting accounts required for unallocated in-charge pools.

Frozen commission structures on already-confirmed investments are not changed.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def _same_scope_domain(line):
    return [
        ('rule_id', '=', line.rule_id.id),
        ('scope_type', '=', line.scope_type),
        ('line_project_id', '=', line.line_project_id.id or False),
        ('product_categ_id', '=', line.product_categ_id.id or False),
        ('product_id', '=', line.product_id.id or False),
        ('payment_type_id.code', '=', 'INVEST_TRAIL'),
    ]


def migrate(cr, version):
    if not version:
        return

    env = api.Environment(cr, SUPERUSER_ID, {})
    Line = env['designation.commission.line'].sudo()
    invest_lines = Line.search([('payment_type_id.code', '=', 'INVEST')])
    migrated = 0
    for line in invest_lines:
        # Never overwrite a value the administrator already entered in the new
        # fields during a staged/manual upgrade.
        if line.next_rate or line.next_flat_amount:
            continue
        trail = Line.search(_same_scope_domain(line), order='id desc', limit=1)
        if not trail:
            continue
        vals = {}
        if line.rate_type == 'flat':
            vals['next_flat_amount'] = trail.flat_amount or 0.0
            vals['next_rate'] = 0.0
        else:
            vals['next_rate'] = trail.rate or 0.0
            vals['next_flat_amount'] = 0.0
        line.with_context(skip_commission_balance_check=True).write(vals)
        migrated += 1

    # Cancelled history must never appear in default active totals.
    cr.execute("""
        UPDATE investment_royalty_line
           SET active = FALSE
         WHERE state = 'cancelled' AND active IS TRUE
    """)
    archived_cancelled = cr.rowcount

    # Preserve the strongest audit row (Paid > payment-linked > newest), and
    # archive every other active duplicate.
    cr.execute("""
        WITH ranked AS (
            SELECT id,
                   ROW_NUMBER() OVER (
                       PARTITION BY record_id, year_number, period_number
                       ORDER BY
                           CASE WHEN state = 'paid' THEN 3
                                WHEN payment_move_id IS NOT NULL THEN 2
                                ELSE 1 END DESC,
                           id DESC
                   ) AS rn
              FROM investment_royalty_line
             WHERE active IS TRUE
        )
        UPDATE investment_royalty_line AS line
           SET active = FALSE,
               state = CASE WHEN line.state = 'paid' THEN line.state ELSE 'cancelled' END
          FROM ranked
         WHERE line.id = ranked.id AND ranked.rn > 1
    """)
    archived_duplicates = cr.rowcount

    cr.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS investment_royalty_line_active_period_uniq
            ON investment_royalty_line (record_id, year_number, period_number)
         WHERE active IS TRUE
    """)

    from odoo.addons.installment_management.hooks import _run_setup
    _run_setup(env)

    _logger.info(
        '19.0.2.0.23 migration complete: copied %s Next Year commission rate(s), '
        'archived %s cancelled royalty row(s), and archived %s duplicate active row(s).',
        migrated, archived_cancelled, archived_duplicates,
    )
