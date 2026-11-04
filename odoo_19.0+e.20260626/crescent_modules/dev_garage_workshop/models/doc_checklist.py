from odoo import models, fields, api

class DevDocChecklist(models.Model):
    _name = 'dev.doc.checklist'
    _description = 'Checklist Element'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True)

class doc_checklist(models.Model):
    _name = 'doc.checklist'
    _description = 'Document Checklist'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name')
    element_id = fields.Many2one('dev.doc.checklist', string='Element')
    value = fields.Char(string='Value')
    remarks = fields.Text(string='Remarks')
    assigned_to = fields.Many2one('hr.employee', string='Assigned To')
    status = fields.Selection([('draft', 'Draft'), ('in_progress', 'In Progress'), ('done', 'Done')], string='Status', default='draft')
    category_id = fields.Many2one('dev.soc.category', string='Category')
    doc_id = fields.Many2one('doc.checklist', string='Document')
    soc_card_id = fields.Many2one('soc.card', string='SOC Card', ondelete='cascade')

    def draft_state(self):
        self.status = 'draft'
    
    def in_progress_state(self):
        self.status = 'in_progress'
    
    def done_state(self):
        self.status = 'done'
    