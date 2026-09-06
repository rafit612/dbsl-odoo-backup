# -*- coding: utf-8 -*-
"""Pre-migration script for 19.0.2.0.0

Logs record counts before migration for audit trail.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    _logger.info("=== Pre-migration audit for installment_management 19.0.2.0.0 ===")

    tables = [
        ('installment_plan', 'Installment Plans'),
        ('installment_schedule', 'Installment Schedules'),
        ('installment_payment_receipt', 'Payment Receipts'),
        ('commission_record', 'Commission Records'),
        ('commission_withdrawal', 'Commission Withdrawals'),
        ('account_move', 'Account Moves (all)'),
    ]

    for table, label in tables:
        cr.execute("SAVEPOINT pre_migrate_check")
        try:
            cr.execute(f"SELECT COUNT(*) FROM {table}")
            count = cr.fetchone()[0]
            _logger.info(f"  {label}: {count} records")
            cr.execute("RELEASE SAVEPOINT pre_migrate_check")
        except Exception:
            _logger.info(f"  {label}: table not found (new install)")
            cr.execute("ROLLBACK TO SAVEPOINT pre_migrate_check")
            cr.execute("RELEASE SAVEPOINT pre_migrate_check")

    _logger.info("=== Pre-migration audit complete ===")
