# -*- coding: utf-8 -*-
# Powered by Dot BD Solutions Limited.
# © 2020-2026 Dot BD Solutions Limited

from odoo import fields, models, api

class BirthdayNotificationLog(models.Model):
    _name = "birthday.notification.log"
    _description = "Birthday Notification Log"
    _order = "create_date desc"

    name = fields.Char(string="Reference", required=True, copy=False, readonly=True, default="New")
    date = fields.Datetime(string="Date Sent", default=fields.Datetime.now, readonly=True)
    employee_id = fields.Many2one("hr.employee", string="Employee", readonly=True)
    partner_id = fields.Many2one("res.partner", string="Contact", readonly=True)
    notification_type = fields.Selection([
        ('email', 'Email'),
        ('sms', 'SMS'),
    ], string="Type", required=True, readonly=True)
    status = fields.Selection([
        ('sent', 'Sent'),
        ('failed', 'Failed'),
    ], string="Status", required=True, readonly=True)
    template_id = fields.Reference(selection=[
        ('mail.template', 'Email Template'),
        ('sms.template', 'SMS Template')
    ], string="Template Used", readonly=True)
    error_message = fields.Text(string="Error Message", readonly=True)
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company, readonly=True)

    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('birthday.notification.log') or 'New'
        return super(BirthdayNotificationLog, self).create(vals)
