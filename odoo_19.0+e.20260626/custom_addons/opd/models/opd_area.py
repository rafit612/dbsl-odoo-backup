from odoo import fields, models

class OpdArea(models.Model):
    _name = "opd.area"
    _description = "Bangladesh District List"

    name = fields.Char("City")
    country = fields.Char("Country", default="Bangladesh")
    partner_ids = fields.One2many("res.partner","city_id", string="Partners")
