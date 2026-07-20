# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.29 (royalty-only approval + full generation).

Owner rules enforced retroactively on confirmed/active investments:

* Year-1 commissions wrongly auto-approved at funding (v24–v28 behaviour) are
  reset to Pending when the year-1 royalty payments are not all posted —
  unless they were already withdrawn/paid/recovered (books never rewritten).
* Every remaining renewal year is distributed NOW so the full tenure of
  commission records is visible (Pending) from day one.
* Years whose backing royalty payments are already complete approve
  immediately; partially paid years show Partial.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    engine = env['mlm.commission.engine']
    Commission = env['commission.record']
    reset_count = distributed = 0

    records = env['investment.record'].search([('state', 'in', ('confirmed', 'active'))])
    for record in records:
        try:
            with env.cr.savepoint():
                year1_lines = record.royalty_line_ids.filtered(
                    lambda line: line.active and line.state not in ('cancelled', 'skipped')
                    and line.year_number == 1
                )
                unpaid_year1 = year1_lines.filtered(lambda line: line.state != 'paid')
                if year1_lines and unpaid_year1:
                    bad = Commission.search([
                        ('investment_record_id', '=', record.id),
                        ('renewal_line_id', '=', False),
                        ('royalty_line_id', '=', False),
                        ('incharge_pool_allocation_id', '=', False),
                        ('employee_id', '!=', False),
                        ('state', '=', 'approved'),
                        ('withdrawal_id', '=', False),
                        ('balance_adjustment_id', '=', False),
                    ])
                    if bad:
                        bad.write({'state': 'pending'})
                        reset_count += len(bad)
                        record.message_post(body=(
                            '%d year-1 commission record(s) moved back to Pending: '
                            'commissions approve only when the year-1 royalty payments '
                            'are posted (policy change v19.0.2.0.29).' % len(bad)
                        ))
                pending_lines = record.renewal_line_ids.filtered(
                    lambda line: line.state == 'pending'
                )
                for line in pending_lines.sorted('year_number'):
                    engine.distribute_renewal(line)
                    distributed += 1
                record.renewal_line_ids._sync_commission_backing_state()
                record.renewal_line_ids._approve_if_backed()
                anchor = (year1_lines - unpaid_year1).sorted('due_date')[-1:] \
                    if unpaid_year1 else year1_lines.sorted('due_date')[-1:]
                if anchor:
                    anchor._process_year_one_commissions()
        except Exception:  # noqa: BLE001
            _logger.exception('19.0.2.0.29 backfill failed for investment %s', record.id)

    _logger.info(
        'installment_management 19.0.2.0.29: reset %d wrongly-approved year-1 '
        'commission(s), distributed %d renewal year(s) up front.',
        reset_count, distributed,
    )
