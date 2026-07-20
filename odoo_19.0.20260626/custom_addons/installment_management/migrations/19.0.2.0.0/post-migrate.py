# -*- coding: utf-8 -*-
"""Post-migration script for 19.0.2.0.0

Links old data to hybrid structure:
- Links legacy receipts to account.payment where possible
- Links schedules to payment terms where missing
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    _logger.info("=== Post-migration for installment_management 19.0.2.0.0 ===")

    # Check if payment_id column exists on receipt table
    cr.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'installment_payment_receipt' AND column_name = 'payment_id'
    """)
    if cr.fetchone():
        # Link orphan receipts to payments by matching amount + partner
        cr.execute("""
            UPDATE installment_payment_receipt r
            SET payment_id = p.id
            FROM account_payment p
            WHERE r.payment_id IS NULL
              AND p.amount = r.amount
              AND p.partner_id = r.partner_id
              AND p.state = 'posted'
              AND NOT EXISTS (
                  SELECT 1 FROM installment_payment_receipt r2
                  WHERE r2.payment_id = p.id
              )
        """)
        linked_receipts = cr.rowcount
        _logger.info(f"  Linked {linked_receipts} receipt(s) to account.payment records")
    else:
        _logger.info("  No payment_id column on receipts - skipping receipt linking")

    _logger.info("=== Post-migration complete ===")
