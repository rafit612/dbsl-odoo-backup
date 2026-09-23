# -*- coding: utf-8 -*-
from odoo import models


class JournalEntryReport(models.AbstractModel):
    """
    AbstractModel that acts as the data layer for the Journal Entry PDF.

    Odoo calls _get_report_values once with ALL docids before rendering
    starts. We use that single call to prefetch every field the template
    touches in bulk — reducing hundreds of lazy SQL queries to ~6.
    """
    _name = 'report.dbsl_journal_entry_print.report_journal_entry'
    _description = 'Journal Entry PDF Report'

    def _get_report_values(self, docids, data=None):
        docs = self.env['account.move'].browse(docids).sudo()

        # ── Prefetch header fields (1 query for all moves) ──────────
        docs.read([
            'name', 'state', 'date', 'ref', 'narration',
            'currency_id', 'journal_id', 'company_id', 'partner_id',
            'line_ids',
        ])

        # ── Prefetch related header records ─────────────────────────
        docs.journal_id.read(['name'])
        docs.company_id.read(['name'])
        docs.partner_id.read(['name'])

        # ── Prefetch all journal lines + their relations (1 query each)
        all_lines = docs.line_ids
        all_lines.read(['account_id', 'partner_id', 'name', 'debit', 'credit', 'move_id'])
        all_lines.account_id.read(['code', 'name'])
        all_lines.partner_id.read(['name'])

        return {'docs': docs}


class JournalEntriesOverviewReport(models.AbstractModel):
    _name = 'report.dbsl_journal_entry_print.report_journal_entries_overview'
    _description = 'Journal Entries Overview Report'

    def _get_report_values(self, docids, data=None):
        docs = self.env['account.move'].browse(docids).sudo()
        docs.read([
            'name', 'state', 'date', 'ref',
            'amount_total', 'currency_id', 'journal_id', 'partner_id',
        ])
        docs.journal_id.read(['name'])
        docs.partner_id.read(['name'])
        return {'docs': docs}
