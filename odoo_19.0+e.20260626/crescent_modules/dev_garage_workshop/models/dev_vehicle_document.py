# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import fields, models, api
from datetime import timedelta, date, datetime


class DevVehicleDocument(models.Model):
    _name = 'dev.vehicle.document'
    _description = 'Vehicle Document'

    # @api.model
    # def create(self, vals):
    #     vals['document_sequence'] = \
    #         self.env['ir.sequence'].next_by_code('dev.vehicle.document') \
    #         or 'New'
    #     result = super(DevVehicleDocument, self).create(vals)
    #     return result

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('document_sequence', 'New') == 'New':
                vals['document_sequence'] = self.env['ir.sequence'].next_by_code('dev.vehicle.document') or 'New'
        return super().create(vals_list)

    def get_expiry_day(self):
        expiry_before_days = self.env['ir.config_parameter'].sudo().get_param(
            'dev_garage_workshop.expiry_before_days')
        return expiry_before_days

    @api.model
    def send_document_expiry_emails(self):
        documents = self.search([])
        today = fields.Date.today()

        for document in documents:
            before_days = document.get_expiry_day()
            if before_days:
                before_days = int(before_days)
                if before_days <= 0:
                    continue

                if not document.date_expiry:
                    continue

                reminder_date = document.date_expiry - timedelta(days=before_days)
                if reminder_date != today:
                    continue

                supervisor = document.vehicle_id.supervisor_id
                if not supervisor or not supervisor.email:
                    continue

                subject = f"{document.document_sequence}: Document Expiry Notification"
                email_body = f"""
                        <p><strong>Dear {supervisor.name or 'Supervisor'},</strong></p>
                        <p>The document <strong>{document.document_sequence}</strong> for vehicle 
                        <strong>{document.vehicle_id.name}</strong> will expire on <strong>{document.date_expiry.strftime('%d-%b-%Y')}</strong>.</p>
                        <p>Please take necessary action.</p>
                        <br/>
                        <p>Best regards,<br/>
                        {self.env.user.company_id.name}</p>
                    """

                mail_values = {
                    'subject': subject,
                    'email_from': self.env.user.company_id.email or self.env.user.email,
                    'email_to': supervisor.email,
                    'body_html': email_body,
                }

                self.env['mail.mail'].with_context(mail_create_nosubscribe=True).create(mail_values).send()

    name = fields.Char(required=True)
    document_sequence = fields.Char(readonly=True)
    document = fields.Binary(string="Document", required=True)
    vehicle_id = fields.Many2one("fleet.vehicle", string="Vehicle", required=True)
    type_id = fields.Many2one("document.type", string="Type", required=True)

    date_issue = fields.Date(string="Issue Date", required=True)
    date_expiry = fields.Date(string="Expiry Date", required=True)
    company_id = fields.Many2one("res.company", string="Company",
                                 default=
                                 lambda self: self.env.user.company_id or False,
                                 required=True)
    note = fields.Text()
    file_name = fields.Char('File Name', size=64)
    current_date = fields.Date(string='Today Date', default=date.today())

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:


