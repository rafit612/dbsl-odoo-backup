# -*- coding: utf-8 -*-
# Powered by Dot BD Solutions Limited.
# © 2020-2026 Dot BD Solutions Limited

import random
from odoo import api, fields, models
from odoo.exceptions import UserError


class BirthdayNotificationWizard(models.TransientModel):
    _name = 'birthday.notification.wizard'
    _description = 'Birthday Notification Sender'

    notification_type = fields.Selection([
        ('auto', 'Automatic (Today\'s Birthdays)'),
        ('manual', 'Manual (Select Recipients)'),
    ], string='Send Mode', required=True, default='auto')

    recipient_type = fields.Selection([
        ('employee', 'Employees'),
        ('contact', 'Contacts'),
    ], string='Recipient Type', default='employee')

    channel_type = fields.Selection([
        ('email', 'Email Only'),
        ('sms', 'SMS Only'),
        ('both', 'Email + SMS'),
    ], string='Channel', required=True, default='email')

    # For manual selection
    employee_ids = fields.Many2many('hr.employee', string='Select Employees',
        domain="[('work_email', '!=', False)]")
    partner_ids = fields.Many2many('res.partner', string='Select Contacts',
        domain="[('email', '!=', False)]")

    # Template selection
    use_custom_message = fields.Boolean(string='Use Custom Message')
    email_template_id = fields.Many2one('mail.template', string='Email Template',
        domain="[('is_birthday_template', '=', True)]")
    sms_template_id = fields.Many2one('sms.template', string='SMS Template',
        domain="[('is_birthday_template', '=', True)]")

    # Custom message
    custom_subject = fields.Char(string='Email Subject', default='Happy Birthday!')
    custom_email_body = fields.Html(string='Email Message')
    custom_sms_body = fields.Text(string='SMS Message', help='Use {{name}} for recipient name')

    @api.onchange('notification_type')
    def _onchange_notification_type(self):
        if self.notification_type == 'auto':
            self.employee_ids = False
            self.partner_ids = False

    @api.onchange('recipient_type')
    def _onchange_recipient_type(self):
        if self.recipient_type == 'employee':
            self.partner_ids = False
            return {'domain': {
                'email_template_id': [('is_birthday_template', '=', True), ('model', '=', 'hr.employee')],
                'sms_template_id': [('is_birthday_template', '=', True), ('model', '=', 'hr.employee')],
            }}
        else:
            self.employee_ids = False
            return {'domain': {
                'email_template_id': [('is_birthday_template', '=', True), ('model', '=', 'res.partner')],
                'sms_template_id': [('is_birthday_template', '=', True), ('model', '=', 'res.partner')],
            }}

    def action_send_notifications(self):
        """Send birthday notifications"""
        self.ensure_one()
        sent_count = 0
        failed_count = 0

        if self.notification_type == 'auto':
            if self.recipient_type == 'employee':
                result = self._send_employee_notifications_auto()
            else:
                result = self._send_contact_notifications_auto()
        else:
            if self.recipient_type == 'employee':
                if not self.employee_ids:
                    raise UserError('Please select at least one employee.')
                result = self._send_employee_notifications_manual()
            else:
                if not self.partner_ids:
                    raise UserError('Please select at least one contact.')
                result = self._send_contact_notifications_manual()

        sent_count = result.get('sent', 0)
        failed_count = result.get('failed', 0)

        message = f'Notifications sent: {sent_count}'
        if failed_count:
            message += f', Failed: {failed_count}'

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Birthday Notifications',
                'message': message,
                'type': 'success' if failed_count == 0 else 'warning',
                'sticky': False,
            }
        }

    def _send_employee_notifications_auto(self):
        """Send to employees with birthday today"""
        today = fields.Date.context_today(self)
        employees = self.env['hr.employee'].search([
            ('birthday', '!=', False),
            ('work_email', '!=', False),
        ]).filtered(lambda e: e.birthday and e.birthday.month == today.month and e.birthday.day == today.day)
        return self._send_to_employees(employees)

    def _send_employee_notifications_manual(self):
        """Send to manually selected employees"""
        return self._send_to_employees(self.employee_ids)

    def _send_contact_notifications_auto(self):
        """Send to contacts with birthday today"""
        today = fields.Date.context_today(self)
        partners = self.env['res.partner'].search([
            ('birthday', '!=', False),
            ('email', '!=', False),
        ]).filtered(lambda p: p.birthday and p.birthday.month == today.month and p.birthday.day == today.day)
        return self._send_to_contacts(partners)

    def _send_contact_notifications_manual(self):
        """Send to manually selected contacts"""
        return self._send_to_contacts(self.partner_ids)

    def _get_email_template(self, model_name):
        """Get email template based on settings"""
        if self.use_custom_message:
            return None
        if self.email_template_id:
            return self.email_template_id
        # Get random template
        templates = self.env['mail.template'].search([
            ('is_birthday_template', '=', True),
            ('model', '=', model_name)
        ])
        return random.choice(templates) if templates else None

    def _get_sms_template(self, model_name):
        """Get SMS template based on settings"""
        if self.use_custom_message:
            return None
        if self.sms_template_id:
            return self.sms_template_id
        # Get random template
        templates = self.env['sms.template'].search([
            ('is_birthday_template', '=', True),
            ('model', '=', model_name)
        ])
        return random.choice(templates) if templates else None

    def _send_email(self, record, email_to, template=None):
        """Send email to recipient"""
        if self.use_custom_message:
            # Send custom email
            body = self.custom_email_body or f'<p>Happy Birthday {record.name}!</p>'
            mail = self.env['mail.mail'].sudo().create({
                'subject': self.custom_subject or 'Happy Birthday!',
                'body_html': body,
                'email_to': email_to,
                'auto_delete': True,
            })
            mail.send()
            return True
        elif template:
            template.send_mail(record.id, force_send=True)
            return True
        return False

    def _send_sms(self, record, phone_number, template=None):
        """Send SMS to recipient using Odoo's SMS system"""
        if self.use_custom_message and self.custom_sms_body:
            body = self.custom_sms_body.replace('{{name}}', record.name)
        elif template:
            # Render template body
            body = template._render_field('body', [record.id])[record.id]
        else:
            body = f"Happy Birthday {record.name}! Wishing you a fantastic day!"

        # Create and send SMS using Odoo's sms.sms model
        sms = self.env['sms.sms'].sudo().create({
            'number': phone_number,
            'body': body,
            'state': 'outgoing',
        })
        sms.send(auto_commit=False)
        return True

    def _send_to_employees(self, employees):
        """Send notifications to employees"""
        sent = 0
        failed = 0

        for employee in employees:
            # Send Email
            if self.channel_type in ('email', 'both') and employee.work_email:
                try:
                    template = self._get_email_template('hr.employee')
                    if self._send_email(employee, employee.work_email, template):
                        self._log_notification(
                            employee_id=employee.id,
                            ntype='email',
                            status='sent',
                            template_name=template.name if template else 'Custom'
                        )
                        sent += 1
                    else:
                        self._log_notification(
                            employee_id=employee.id,
                            ntype='email',
                            status='failed',
                            error='No template found'
                        )
                        failed += 1
                except Exception as e:
                    self._log_notification(
                        employee_id=employee.id,
                        ntype='email',
                        status='failed',
                        error=str(e)
                    )
                    failed += 1

            # Send SMS
            if self.channel_type in ('sms', 'both') and employee.mobile_phone:
                try:
                    template = self._get_sms_template('hr.employee')
                    if self._send_sms(employee, employee.mobile_phone, template):
                        self._log_notification(
                            employee_id=employee.id,
                            ntype='sms',
                            status='sent',
                            template_name=template.name if template else 'Custom'
                        )
                        sent += 1
                    else:
                        self._log_notification(
                            employee_id=employee.id,
                            ntype='sms',
                            status='failed',
                            error='No template found'
                        )
                        failed += 1
                except Exception as e:
                    self._log_notification(
                        employee_id=employee.id,
                        ntype='sms',
                        status='failed',
                        error=str(e)
                    )
                    failed += 1

        return {'sent': sent, 'failed': failed}

    def _send_to_contacts(self, partners):
        """Send notifications to contacts"""
        sent = 0
        failed = 0

        for partner in partners:
            # Send Email
            if self.channel_type in ('email', 'both') and partner.email:
                try:
                    template = self._get_email_template('res.partner')
                    if self._send_email(partner, partner.email, template):
                        self._log_notification(
                            partner_id=partner.id,
                            ntype='email',
                            status='sent',
                            template_name=template.name if template else 'Custom'
                        )
                        sent += 1
                    else:
                        self._log_notification(
                            partner_id=partner.id,
                            ntype='email',
                            status='failed',
                            error='No template found'
                        )
                        failed += 1
                except Exception as e:
                    self._log_notification(
                        partner_id=partner.id,
                        ntype='email',
                        status='failed',
                        error=str(e)
                    )
                    failed += 1

            # Send SMS
            if self.channel_type in ('sms', 'both') and partner.mobile:
                try:
                    template = self._get_sms_template('res.partner')
                    if self._send_sms(partner, partner.mobile, template):
                        self._log_notification(
                            partner_id=partner.id,
                            ntype='sms',
                            status='sent',
                            template_name=template.name if template else 'Custom'
                        )
                        sent += 1
                    else:
                        self._log_notification(
                            partner_id=partner.id,
                            ntype='sms',
                            status='failed',
                            error='No template found'
                        )
                        failed += 1
                except Exception as e:
                    self._log_notification(
                        partner_id=partner.id,
                        ntype='sms',
                        status='failed',
                        error=str(e)
                    )
                    failed += 1

        return {'sent': sent, 'failed': failed}

    def _log_notification(self, employee_id=None, partner_id=None, ntype='email', status='sent', error=None, template_name=None):
        """Log notification attempt"""
        self.env['birthday.notification.log'].sudo().create({
            'employee_id': employee_id,
            'partner_id': partner_id,
            'notification_type': ntype,
            'status': status,
            'error_message': error,
            'company_id': self.env.company.id,
        })
