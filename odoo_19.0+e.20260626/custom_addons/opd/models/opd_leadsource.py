from odoo import fields, models

class OpdLeadsource(models.Model):
    _name = "opd.leadsource"
    _description = "Lead sources"

    name = fields.Char("Lead Source")
    partner_ids = fields.One2many("res.partner","leadsource_id", string="Partners")
