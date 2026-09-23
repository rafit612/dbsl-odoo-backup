# -*- coding: utf-8 -*-
# Powered by Dot BD Solutions Limited.
# © 2020-2026 Dot BD Solutions Limited

from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    send_contact_birthday_notification = fields.Boolean(related="company_id.send_contact_birthday_notification", readonly=False)
    send_employee_birthday_notification = fields.Boolean(related="company_id.send_employee_birthday_notification", readonly=False)
    send_contact_birthday_sms = fields.Boolean(related="company_id.send_contact_birthday_sms", readonly=False)
    send_employee_birthday_sms = fields.Boolean(related="company_id.send_employee_birthday_sms", readonly=False)
    send_admin_birthday_alerts = fields.Boolean(related="company_id.send_admin_birthday_alerts", readonly=False)
    birthday_timezone = fields.Selection(related="company_id.partner_id.tz", readonly=False, string="Timezone", help="Set the company's timezone for accurate birthday notifications.")

    employee_birthday_email_policy = fields.Selection(related="company_id.employee_birthday_email_policy", readonly=False)
    employee_birthday_email_template_id = fields.Many2one(related="company_id.employee_birthday_email_template_id", readonly=False)
    
    employee_birthday_sms_policy = fields.Selection(related="company_id.employee_birthday_sms_policy", readonly=False)
    employee_birthday_sms_template_id = fields.Many2one(related="company_id.employee_birthday_sms_template_id", readonly=False)

    contact_birthday_email_policy = fields.Selection(related="company_id.contact_birthday_email_policy", readonly=False)
    contact_birthday_email_template_id = fields.Many2one(related="company_id.contact_birthday_email_template_id", readonly=False)
    
    contact_birthday_sms_policy = fields.Selection(related="company_id.contact_birthday_sms_policy", readonly=False)
    contact_birthday_sms_template_id = fields.Many2one(related="company_id.contact_birthday_sms_template_id", readonly=False)
