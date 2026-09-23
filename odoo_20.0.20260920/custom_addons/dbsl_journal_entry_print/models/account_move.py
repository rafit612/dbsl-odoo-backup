# -*- coding: utf-8 -*-
from odoo import models

SAFE_LIMIT = 50   # records above this go to the batch wizard


class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_print_journal_entry(self):
        if len(self) > SAFE_LIMIT:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Batch Print Journal Entries',
                'res_model': 'dbsl.journal.entry.batch.wizard',
                'view_mode': 'form',
                'target': 'new',
                'context': {'active_ids': self.ids},
            }
        return self.env.ref(
            'dbsl_journal_entry_print.action_report_journal_entry'
        ).report_action(self)

    def action_preview_journal_entry(self):
        if len(self) > SAFE_LIMIT:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Batch Print Journal Entries',
                'res_model': 'dbsl.journal.entry.batch.wizard',
                'view_mode': 'form',
                'target': 'new',
                'context': {'active_ids': self.ids},
            }
        ids_str = ','.join(str(i) for i in self.ids)
        return {
            'type': 'ir.actions.act_url',
            'url': f'/dbsl_journal_entry_print/preview/{ids_str}',
            'target': 'new',
        }
