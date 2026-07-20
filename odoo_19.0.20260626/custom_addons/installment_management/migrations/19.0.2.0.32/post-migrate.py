# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.32 (investor royalty mislabeled as Direct Sales).

The investor's own royalty payout (partner-payee, employee_id False,
stream_type='royalty') was created with commission_type='direct' — the same
value used for an employee's own direct sale. That made it show as
"Direct Sales" in commission lists (grouped under "None" when grouped by
Employee) and inflated the dashboard's Direct-Sales analytics bucket with
investor money. Relabel existing rows to the new 'investor_royalty' value;
no amounts or states change.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    cr.execute("""
        UPDATE commission_record
           SET commission_type = 'investor_royalty'
         WHERE stream_type = 'royalty'
           AND commission_type = 'direct'
           AND employee_id IS NULL
    """)
    _logger.info(
        'installment_management 19.0.2.0.32: relabeled %d investor royalty '
        'commission record(s) from Direct Sales to Investor Royalty.',
        cr.rowcount,
    )
