# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.31 (extra renewal year beyond royalty tenure).

Renewal due dates were anchored on funding_date while end_date runs from
royalty_start_date; any implementation delay (e.g. 15 days) therefore
generated one extra renewal year past the last royalty year — commissions
that no royalty payment could ever approve. Cancel those orphan renewal
lines, cancel their commissions (unless already withdrawn/recovered), and
remove their renewal-adjustment splits.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    Split = env['investment.amount.split'].sudo()
    line_count = commission_count = split_count = 0

    records = env['investment.record'].search([('state', 'in', ('confirmed', 'active'))])
    for record in records:
        try:
            with env.cr.savepoint():
                royalty_years = record.royalty_line_ids.filtered(
                    lambda line: line.state != 'cancelled'
                ).mapped('year_number')
                if not royalty_years:
                    continue
                max_year = max(royalty_years)
                extra_lines = record.renewal_line_ids.filtered(
                    lambda line: line.state != 'cancelled'
                    and line.year_number > max_year
                )
                for line in extra_lines:
                    commissions = line.commission_record_ids.filtered(
                        lambda c: c.state != 'cancelled'
                        and not c.withdrawal_id and not c.balance_adjustment_id
                    )
                    if commissions:
                        commissions.write({'state': 'cancelled', 'royalty_line_id': False})
                        commission_count += len(commissions)
                    splits = Split.search([
                        ('investment_record_id', '=', record.id),
                        ('split_type', '=', 'renewal_adjustment'),
                        ('year_number', '=', line.year_number),
                    ])
                    if splits:
                        split_count += len(splits)
                        splits.unlink()
                    line.write({'state': 'cancelled'})
                    line_count += 1
                    record.message_post(body=(
                        'Renewal year %s cancelled by upgrade 19.0.2.0.31: the royalty '
                        'schedule ends at year %s, so this year had no royalty backing '
                        'and its commissions could never be approved.'
                    ) % (line.year_number, max_year))
        except Exception:  # noqa: BLE001
            _logger.exception('19.0.2.0.31 cleanup failed for investment %s', record.id)

    _logger.info(
        'installment_management 19.0.2.0.31: cancelled %d orphan renewal line(s), '
        '%d commission(s), removed %d renewal-adjustment split(s).',
        line_count, commission_count, split_count,
    )
