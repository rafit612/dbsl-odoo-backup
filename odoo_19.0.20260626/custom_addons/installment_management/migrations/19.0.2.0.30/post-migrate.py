# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.30 (year-N royalty ↔ year-N commission pairing).

Earlier builds paired by date, which released renewal year N when the
year-(N-1) royalty paid — one year early from the owner's point of view.
Reset renewal commissions that are Approved while their OWN year's royalty
payments (or an earlier year) are still unpaid, unless already
withdrawn/recovered (books never rewritten), then re-sync Partial states.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    reset_count = 0

    records = env['investment.record'].search([('state', 'in', ('confirmed', 'active'))])
    for record in records:
        try:
            with env.cr.savepoint():
                for renewal in record.renewal_line_ids.filtered(
                    lambda line: line.state != 'cancelled'
                ):
                    backing = renewal._get_backing_royalty_lines()
                    if not backing.filtered(lambda royalty: royalty.state != 'paid'):
                        continue  # fully paid years keep their approval
                    bad = renewal.commission_record_ids.filtered(
                        lambda c: c.state == 'approved'
                        and not c.withdrawal_id and not c.balance_adjustment_id
                    )
                    if bad:
                        bad.write({'state': 'pending', 'royalty_line_id': False})
                        reset_count += len(bad)
                record.renewal_line_ids._sync_commission_backing_state()
                record.renewal_line_ids._approve_if_backed()
        except Exception:  # noqa: BLE001
            _logger.exception('19.0.2.0.30 re-pairing failed for investment %s', record.id)

    _logger.info(
        'installment_management 19.0.2.0.30: reset %d renewal commission(s) '
        'released one royalty year early by the old pairing.', reset_count,
    )
