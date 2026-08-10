# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.1.17: backfill Investment Sale / Renewal
designation commission for already-confirmed investments whose frozen
"Commission Structure" came out EMPTY at confirmation time.

Root cause (see TASKS.md 2026-08-03): the frozen commission structure only
freezes rows for designations whose ``designation.commission.rule`` actually
has a configured commission LINE for the relevant payment type. A rule can
exist and correctly pass the Special Bonus dedup check while having zero
commission lines — in that case NOTHING was ever frozen for that investment,
and its designation commission (direct + hierarchy) never got created at
all. Real production example: an investment referred directly by a Deputy
Director where the Deputy Director / Joint Director / Director designations
had rules but no INVEST rate configured.

This migration re-attempts `_snapshot_commission_structure()` + the Year-1
Investment Sale cascade + any missing per-year renewal designation
commission for every investment that is PAST draft (referrer set, so it was
genuinely confirmed) and still has an EMPTY frozen structure with ZERO
designation commission records. It uses whatever designation commission
rules are configured AT UPGRADE TIME — if the missing rates have not been
fixed on this server yet, the backfill will (harmlessly) still produce
nothing, exactly like the original confirmation did; re-running this same
migration after fixing the rates is not possible (migrations run once), so
rates should be corrected BEFORE this module is upgraded on a server hitting
this bug. Only ever ADDS missing rows — never touches an investment that
already has any designation commission (however small), and never touches
In-charge or Special Bonus commissions (those are driven by their own
frozen rate on the renewal line and were unaffected by this bug).

Installment plans are NOT covered here — their commission is generated
per-payment/per-invoice over the plan's lifetime rather than as a single
point-in-time snapshot+cascade, so a safe automatic backfill would need to
replay each plan's actual payment history. Left as a manual follow-up if the
same symptom (empty `commission_structure_ids` on a confirmed plan) is ever
found on the installment side — see TODO.md.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def _backfill_renewal_designation(env, record):
    """Create the missing designation-renewal commission for every renewal
    line that already advanced past 'pending' (so the normal per-year cascade
    already ran once, under the broken empty structure) but has zero
    invest_renewal commission linked. In-charge/SB for these lines are
    untouched — they use their own frozen rate on the line itself and were
    unaffected."""
    Commission = env['commission.record'].sudo()
    created = 0
    for line in record.renewal_line_ids.filtered(lambda renewal: renewal.state != 'pending'):
        existing = Commission.search_count([
            ('renewal_line_id', '=', line.id),
            ('stream_type', '=', 'invest_renewal'),
        ])
        if existing:
            continue
        base_amount = line.base_amount or record.amount
        all_frozen_renewal_rows = record.commission_structure_ids.filtered(
            lambda s: s.payment_type_id.code == 'INVEST_TRAIL'
        )
        exact_rows = all_frozen_renewal_rows.filtered(
            lambda s: not s.repeat_from_year and s.year_number == line.year_number
        )
        snapshot_rows = exact_rows.sorted('cascade_level') if exact_rows else (
            all_frozen_renewal_rows.filtered(
                lambda s: s.repeat_from_year and s.year_number <= line.year_number
            ).sorted('cascade_level')
        )
        for row in snapshot_rows:
            amount = row.compute_amount(base_amount)
            if not amount:
                continue
            Commission.create({
                'employee_id': row.employee_id.id,
                'partner_id': record.partner_id.id,
                'investment_record_id': record.id,
                'renewal_line_id': line.id,
                'project_id': record.project_id.id,
                'commission_amount': amount,
                'commission_type': 'direct' if row.cascade_level == 0 else 'hierarchy',
                'commission_rate': row.rate if row.rate_type == 'percent' else 0.0,
                'base_amount': base_amount,
                'is_direct_sale': row.cascade_level == 0,
                'hierarchy_level': row.cascade_level,
                'stream_type': 'invest_renewal',
                'cascade_level': row.cascade_level,
                'designation_level': row.designation_id.id if row.designation_id else False,
                'company_id': record.company_id.id,
                'currency_id': record.currency_id.id,
                'state': 'pending',
            })
            created += 1
    return created


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})

    Investment = env['investment.record'].sudo()
    Commission = env['commission.record'].sudo()

    candidates = Investment.search([
        ('state', 'in', ('confirmed', 'active', 'matured')),
        ('referrer_employee_id', '!=', False),
        ('commission_structure_ids', '=', False),
    ])

    fixed = 0
    still_empty = 0
    for record in candidates:
        existing_year1 = Commission.search_count([
            ('investment_record_id', '=', record.id),
            ('stream_type', 'in', ('invest_sale', 'referral')),
        ])
        if existing_year1:
            continue  # already has SOME designation commission — not this bug

        record._snapshot_commission_structure()
        if not record.commission_structure_ids:
            still_empty += 1
            continue  # rates still not configured for this project/designations

        record._cascade_investment_sale_commission()
        renewal_created = _backfill_renewal_designation(env, record)

        fixed += 1
        record.message_post(body=(
            'Migration 19.0.2.1.17: the frozen commission structure for this '
            'investment was empty (missing designation commission-line rates '
            'at confirmation time), so no Investment Sale / Renewal '
            'designation commission was ever created. Backfilled now that the '
            'rates are configured, including %d renewal-year row(s). Please '
            'review the new Pending commission record(s) before approving.'
        ) % renewal_created)

    if fixed or still_empty:
        _logger.info(
            '19.0.2.1.17: backfilled Investment Sale / Renewal designation commission '
            'for %d investment(s) with a previously-empty commission structure. '
            '%d more still have no configured rates and were left untouched '
            '(fix the designation commission rules and backfill those manually).',
            fixed, still_empty,
        )
