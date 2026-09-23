# -*- coding: utf-8 -*-
from odoo import fields, models


class DbslNotice(models.Model):
    _name = 'dbsl.notice'
    _description = 'Important Notice'
    _order = 'priority desc, date desc, id desc'

    name = fields.Char(string='Title', required=True)
    content = fields.Html(string='Content')
    date = fields.Date(string='Date', default=fields.Date.context_today, required=True)
    is_active = fields.Boolean(string='Active', default=True)
    priority = fields.Selection([
        ('0', 'Normal'),
        ('1', 'Important'),
        ('2', 'Urgent'),
    ], string='Priority', default='0', required=True)
    company_id = fields.Many2one('res.company', string='Company',
                                 default=lambda self: self.env.company, required=True)
    created_by = fields.Many2one('res.users', string='Created By',
                                 default=lambda self: self.env.user, readonly=True)
