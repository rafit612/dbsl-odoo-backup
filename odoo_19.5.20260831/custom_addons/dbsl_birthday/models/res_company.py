# -*- coding: utf-8 -*-
# Powered by Dot BD Solutions Limited.
# © 2020-2026 Dot BD Solutions Limited

from odoo import models, fields


class ResCompany(models.Model):
    _inherit = 'res.company'

    send_contact_birthday_notification = fields.Boolean(string='Send Contact Birthday Email')
    send_employee_birthday_notification = fields.Boolean(string='Send Employee Birthday Email')
    send_contact_birthday_sms = fields.Boolean(string='Send Contact Birthday SMS')
    send_employee_birthday_sms = fields.Boolean(string='Send Employee Birthday SMS')
    send_admin_birthday_alerts = fields.Boolean(string='Send Admin Birthday Alerts')

    # Employee Notification Configuration
    employee_birthday_email_policy = fields.Selection([
        ('random', 'Random Template'),
        ('specific', 'Specific Template')
    ], string='Employee Email Policy', default='random')
    employee_birthday_email_template_id = fields.Many2one('mail.template', string='Default Employee Email Template', domain=[('is_birthday_template', '=', True)])
    
    employee_birthday_sms_policy = fields.Selection([
        ('random', 'Random Template'),
        ('specific', 'Specific Template')
    ], string='Employee SMS Policy', default='random')
    employee_birthday_sms_template_id = fields.Many2one('sms.template', string='Default Employee SMS Template', domain=[('is_birthday_template', '=', True)])

    # Contact Notification Configuration
    contact_birthday_email_policy = fields.Selection([
        ('random', 'Random Template'),
        ('specific', 'Specific Template')
    ], string='Contact Email Policy', default='random')
    contact_birthday_email_template_id = fields.Many2one('mail.template', string='Default Contact Email Template', domain=[('is_birthday_template', '=', True)])
    
    contact_birthday_sms_policy = fields.Selection([
        ('random', 'Random Template'),
        ('specific', 'Specific Template')
    ], string='Contact SMS Policy', default='random')
    contact_birthday_sms_template_id = fields.Many2one('sms.template', string='Default Contact SMS Template', domain=[('is_birthday_template', '=', True)])
