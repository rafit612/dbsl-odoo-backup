# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.17 (QA bug-report fixes).

Backfills two things on existing data:
- receipt_journal_id on funded investments (QA BUG_013): show the journal
  the posted funding entry actually used.
- commission_type='incharge' on existing in-charge commission records
  (QA BUG_012): they were classified as Direct Sales.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})

    funded = env['investment.record'].search([
        ('receipt_move_id', '!=', False),
        ('receipt_journal_id', '=', False),
    ])
    for record in funded:
        record.receipt_journal_id = record.receipt_move_id.journal_id
    _logger.info('Backfilled receipt journal on %d funded investment(s).', len(funded))

    cr.execute("""
        UPDATE commission_record
           SET commission_type = 'incharge'
         WHERE stream_type = 'incharge' AND commission_type != 'incharge'
    """)
    _logger.info('Reclassified %d in-charge commission record(s).', cr.rowcount)
