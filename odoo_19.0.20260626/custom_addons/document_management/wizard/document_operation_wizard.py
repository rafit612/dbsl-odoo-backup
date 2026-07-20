# -*- coding: utf-8 -*-
from odoo import api, fields, models


class DocumentOperationWizard(models.TransientModel):
    """Bulk operations on selected documents: move to a folder and/or
    add tags (Enterprise offers these as multi-select toolbar actions)."""
    _name = 'document.operation.wizard'
    _description = 'Document Bulk Operation'

    document_ids = fields.Many2many('document.document', string='Documents',
                                    required=True)
    document_count = fields.Integer(compute='_compute_document_count')
    operation = fields.Selection([
        ('move', 'Move to Folder'),
        ('tag', 'Add Tags'),
    ], default='move', required=True)
    folder_id = fields.Many2one('document.document', string='Target Folder',
                                domain=[('type', '=', 'folder')])
    tag_ids = fields.Many2many('document.tag', string='Tags to Add')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'document_ids' in fields_list and not res.get('document_ids'):
            res['document_ids'] = [(6, 0, self.env.context.get(
                'active_ids', []))]
        return res

    @api.depends('document_ids')
    def _compute_document_count(self):
        for wizard in self:
            wizard.document_count = len(wizard.document_ids)

    def action_apply(self):
        self.ensure_one()
        if self.operation == 'move':
            self.document_ids.write({'folder_id': self.folder_id.id})
        else:
            self.document_ids.write({'tag_ids': [(4, tag.id)
                                                 for tag in self.tag_ids]})
        return {'type': 'ir.actions.act_window_close'}
