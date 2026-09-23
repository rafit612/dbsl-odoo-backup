# -*- coding: utf-8 -*-
import math
from odoo import api, fields, models, _
from odoo.exceptions import UserError


BATCH_SIZE_OPTIONS = [
    ('25',  '25 per batch'),
    ('50',  '50 per batch'),
    ('100', '100 per batch'),
]

MAX_SAFE = 100   # hard cap — above this we always force batching


class JournalEntryBatchWizard(models.TransientModel):
    _name = 'dbsl.journal.entry.batch.wizard'
    _description = 'Batch Print Journal Entries'

    move_ids = fields.Many2many('account.move', string='Journal Entries')
    total_count = fields.Integer(string='Total Selected', readonly=True)
    batch_size = fields.Selection(
        BATCH_SIZE_OPTIONS,
        string='Batch Size',
        default='50',
        required=True,
    )
    batch_number = fields.Integer(string='Batch Number', default=1, required=True)
    total_batches = fields.Integer(string='Total Batches', compute='_compute_total_batches')
    batch_info = fields.Char(string='Info', compute='_compute_total_batches')

    @api.depends('total_count', 'batch_size')
    def _compute_total_batches(self):
        for rec in self:
            size = int(rec.batch_size or 50)
            rec.total_batches = math.ceil(rec.total_count / size) if rec.total_count else 1
            rec.batch_info = (
                f'{rec.total_count} records selected — '
                f'{rec.total_batches} batch(es) of {size}'
            )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_ids = self.env.context.get('active_ids', [])
        res['move_ids'] = [(6, 0, active_ids)]
        res['total_count'] = len(active_ids)
        return res

    def action_print_batch(self):
        self.ensure_one()
        size = int(self.batch_size)
        if self.batch_number < 1 or self.batch_number > self.total_batches:
            raise UserError(_(
                'Batch number must be between 1 and %d.', self.total_batches
            ))
        start = (self.batch_number - 1) * size
        batch = self.move_ids[start: start + size]
        return self.env.ref(
            'dbsl_journal_entry_print.action_report_journal_entry'
        ).report_action(batch)

    def action_preview_batch(self):
        self.ensure_one()
        size = int(self.batch_size)
        start = (self.batch_number - 1) * size
        batch = self.move_ids[start: start + size]
        ids_str = ','.join(str(i) for i in batch.ids)
        return {
            'type': 'ir.actions.act_url',
            'url': f'/dbsl_journal_entry_print/preview/{ids_str}',
            'target': 'new',
        }
