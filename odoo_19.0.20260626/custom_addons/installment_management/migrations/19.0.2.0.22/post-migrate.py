# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.22.

Convert the old per-year renewal configuration into the new static
"Year 2 onward" structure without rewriting already-confirmed investments:

* designation INVEST_TRAIL lines take their Year-2 rate as the repeating
  renewal rate (missing Year 2 remains 0, matching the old behaviour);
* product/project in-charge renewal rates take the old Year-2 rate when the
  declining option was enabled, otherwise they repeat the previous Year-1
  rate;
* frozen investment snapshot rows are intentionally left untouched. Their new
  ``repeat_from_year`` flag defaults to False, so existing contracts continue
  using the exact year-specific rates they originally froze.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def _legacy_year2_rate(rows):
    """Return the old Year-2 rate; a missing Year 2 means 0."""
    if not rows:
        return 0.0
    year2 = rows.filtered(lambda row: row.year_number == 2)[:1]
    return year2.rate if year2 else 0.0


def migrate(cr, version):
    if not version:
        return

    env = api.Environment(cr, SUPERUSER_ID, {})

    trail_lines = env['designation.commission.line'].sudo().search([
        ('payment_type_id.code', '=', 'INVEST_TRAIL'),
    ])
    converted_lines = 0
    for line in trail_lines:
        if not line.year_rate_ids:
            continue
        rate = _legacy_year2_rate(line.year_rate_ids)
        line.with_context(skip_commission_balance_check=True).write({
            'rate_type': 'percent',
            'rate': rate,
            'flat_amount': 0.0,
        })
        converted_lines += 1

    converted_incharge = 0
    for model_name in ('project.project', 'product.template'):
        records = env[model_name].sudo().search([('incharge_percent', '>', 0)])
        for record in records:
            if record.incharge_declining:
                renewal_rate = _legacy_year2_rate(record.incharge_year_rate_ids)
            else:
                renewal_rate = record.incharge_percent or 0.0
            # The new invariant is renewal <= Year 1. Clamp only malformed
            # legacy data so the module upgrade cannot be blocked.
            renewal_rate = min(renewal_rate, record.incharge_percent or 0.0)
            record.write({'renewal_incharge_percent': renewal_rate})
            converted_incharge += 1

    _logger.info(
        'Renewal structure migration complete: %s designation line(s), '
        '%s product/project in-charge configuration(s) converted.',
        converted_lines,
        converted_incharge,
    )
