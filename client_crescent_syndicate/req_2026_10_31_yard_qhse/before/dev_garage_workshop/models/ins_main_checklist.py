from odoo import models, fields, api

class DevChecklist(models.Model):
    _name = 'dev.checklist'
    _description = 'Checklist Element'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True)

class ins_main_checklist(models.Model):
    _name = 'ins.main.checklist'
    _description = 'Inspection Maintenance Checklist'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name')
    element_id = fields.Many2one('dev.checklist',string='Element')
    value = fields.Char(string='Value')
    remarks = fields.Text(string='Remarks')
    assigned_to = fields.Many2one('res.users',string='Assigned To')
    status = fields.Selection([('draft', 'Draft'), ('in_progress', 'In Progress'), ('done', 'Done')], string='Status', default='draft')
    category_id = fields.Many2one('dev.inspection.category',string='Category')
    inspection_id = fields.Many2one('inspection.maintenance',string='Inspection')

    def draft_state(self):
        self.status = 'draft'
    
    def in_progress_state(self):
        self.status = 'in_progress'
    
    def done_state(self):
        self.status = 'done'
    