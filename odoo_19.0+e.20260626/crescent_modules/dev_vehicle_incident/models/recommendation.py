# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields, api

class Recommendation(models.Model):
    _name = 'dev.recommendation'
    _description = 'Recommendation'
    _order = 'target_date desc'
    _rec_name = 'action_item'
    _inherit = ['mail.thread', 'mail.activity.mixin']  # Enable chatter and activity tracking

    action_item = fields.Char(string='Action Item', required=True, tracking=True)
    target_date = fields.Date(string='Target Date', tracking=True)
    follow_up = fields.Text(string='Follow Up', tracking=True)
    responsibility = fields.Many2one('res.users', string='Responsibility', tracking=True)
    status = fields.Selection([
        ('new', 'New'),
        ('in_progress', 'In Progress'),
        ('closed', 'Closed')
    ], string='Status', default='new', tracking=True)
    closed_date = fields.Date(string='Closed Date', readonly=True, tracking=True)
    action_analysis_date = fields.Date(string="Action Analysis Date",tracking=True)
    incident_id = fields.Many2one(
        'dev.incident',
        string="Incident",
        ondelete="cascade"
    )
    @api.onchange('status')
    def _on_status_change(self):
        for rec in self:
            if rec.status == 'closed':
                rec.closed_date = fields.Date.today()
            else:
                rec.closed_date = False