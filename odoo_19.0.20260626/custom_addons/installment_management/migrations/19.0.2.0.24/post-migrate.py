# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.24 (royalty-driven commission approval).

Backfills the new approval rules onto existing data:

* Year-1 commissions (Investment Sale / referral / in-charge) of investments
  whose funding is already posted were stuck Pending because nothing ever
  approved them. The money is in the books, so approve them now.
* Renewal-year commissions whose backing royalty year is already fully paid
  are linked to the paid royalty line and approved.

Each investment runs in its own savepoint so one bad record never blocks the
whole upgrade.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})

    records = env['investment.record'].search([
        ('state', 'in', ('active', 'matured')),
        ('funding_status', '=', 'posted'),
    ])
    approved_year1 = 0
    for record in records:
        try:
            with env.cr.savepoint():
                pending = env['commission.record'].search([
                    ('investment_record_id', '=', record.id),
                    ('renewal_line_id', '=', False),
                    ('royalty_line_id', '=', False),
                    ('employee_id', '!=', False),
                    ('state', 'in', ('forecast', 'new', 'pending')),
                ])
                if pending:
                    pending.action_approve()
                    approved_year1 += len(pending)
        except Exception:  # noqa: BLE001
            _logger.exception('Year-1 commission backfill failed for investment %s', record.id)

    paid_lines = env['investment.royalty.line'].search([
        ('state', '=', 'paid'),
        ('payment_move_id.state', '=', 'posted'),
    ])
    approved_renewal = 0
    for line in paid_lines:
        try:
            with env.cr.savepoint():
                approved_renewal += len(line._process_renewal_commissions())
        except Exception:  # noqa: BLE001
            _logger.exception('Renewal commission backfill failed for royalty line %s', line.id)

    _logger.info(
        'installment_management 19.0.2.0.24: approved %d stuck year-1 commission(s), '
        '%d renewal commission(s) backed by already-paid royalties.',
        approved_year1, approved_renewal,
    )
