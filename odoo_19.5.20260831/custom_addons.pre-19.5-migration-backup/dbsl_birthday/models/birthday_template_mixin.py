# -*- coding: utf-8 -*-
# Powered by Dot BD Solutions Limited.
# © 2020-2026 Dot BD Solutions Limited

from odoo import fields, models

class MailTemplate(models.Model):
    _inherit = "mail.template"

    is_birthday_template = fields.Boolean(string="Is Birthday Template", default=False, help="Check this box to use this template for birthday notifications.")

class SmsTemplate(models.Model):
    _inherit = "sms.template"

    is_birthday_template = fields.Boolean(string="Is Birthday Template", default=False, help="Check this box to use this template for birthday notifications.")
