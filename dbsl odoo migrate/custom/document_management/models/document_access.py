# -*- coding: utf-8 -*-
from odoo import fields, models


class DocumentAccess(models.Model):
    """Explicit access grant on a document/folder, like Enterprise
    documents.access: a partner is given viewer or editor rights."""
    _name = 'document.access'
    _description = 'Document Access'

    document_id = fields.Many2one('document.document', required=True,
                                  ondelete='cascade', index=True)
    partner_id = fields.Many2one('res.partner', string='Member',
                                 required=True, ondelete='cascade', index=True)
    role = fields.Selection([
        ('view', 'Viewer'),
        ('edit', 'Editor'),
    ], default='view', required=True)

    _sql_constraints = [
        ('document_partner_uniq', 'unique (document_id, partner_id)',
         'This partner already has access to the document.'),
    ]
