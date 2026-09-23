# -*- coding: utf-8 -*-
from odoo import fields, models


class DbslSpecialDay(models.Model):
    _name = 'dbsl.special.day'
    _description = 'Special Day Wishes'
    _order = 'date asc'

    name = fields.Char(string='Occasion', required=True)
    date = fields.Date(string='Date', required=True)
    message = fields.Text(string='Wish Message')
    recurring_yearly = fields.Boolean(string='Recurring Yearly', default=True)
    is_active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company, required=True)
