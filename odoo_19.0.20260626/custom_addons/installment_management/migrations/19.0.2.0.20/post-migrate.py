# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.20.

Backfill: any invoice that is paid/in_payment, linked to an installment plan,
but has zero commission records (because the payer wasn't the plan's own
salesperson or an Installment Manager, and the ACL/ir.rule denial was
silently swallowed — see account_move.py `_installment_invoice_change_hooks`)
gets its commission generated now that the whole chain runs under sudo().
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})

    Move = env['account.move']
    invoices = Move.search([
        ('move_type', '=', 'out_invoice'),
        ('payment_state', 'in', ('in_payment', 'paid')),
        ('installment_plan_id', '!=', False),
    ])
    missing = invoices.filtered(
        lambda inv: not env['commission.record'].search_count([('invoice_id', '=', inv.id)])
    )
    fixed, failed = 0, 0
    for invoice in missing:
        try:
            with cr.savepoint():
                invoice._generate_commissions_for_invoice()
                fixed += 1
        except Exception as exc:  # noqa: BLE001
            failed += 1
            _logger.warning('Could not backfill commission for invoice %s: %s', invoice.name, exc)
    if missing:
        _logger.info(
            'installment_management 19.0.2.0.20: backfilled commissions for %d paid '
            'invoice(s) that had none (%d failed) — see AGENTS.md for the root cause.',
            fixed, failed,
        )
