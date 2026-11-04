from odoo import models, fields, api

class dev_report_details(models.Model):
    _name = 'dev.report.details'
    _description = 'Dev Report Details'
    _rec_name = 'name'

    name = fields.Char(string='Label', required=True)
    value = fields.Char(string='Value', required=True)
    move_id = fields.Many2one('account.move', string='Move')
    
    # New fields for selection
    config_id = fields.Many2one('dev.report.details', string='Select Label', domain=[('move_id', '=', False)])

    @api.onchange('config_id')
    def _onchange_config_id(self):
        if self.config_id:
            self.name = self.config_id.name
            self.value = self.config_id.value