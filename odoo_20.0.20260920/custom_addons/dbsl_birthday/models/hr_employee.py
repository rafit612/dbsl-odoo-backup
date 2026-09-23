# -*- coding: utf-8 -*-
# Powered by Dot BD Solutions Limited.
# © 2020-2026 Dot BD Solutions Limited

import random
import logging
import pytz
from datetime import datetime
from odoo import api, fields, models, SUPERUSER_ID

_logger = logging.getLogger(__name__)


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    is_birthday_admin = fields.Boolean(
        string='Birthday Admin',
        help='Designate this employee as a birthday admin. Admins receive birthday alerts for other employees at 10 AM.'
    )

    @api.model
    def send_birthday_notification(self):
        """Send birthday wishes to employees at midnight (12 AM)"""
        # Group employees by company to handle timezones correctly
        companies = self.env['res.company'].search([])
        for company in companies:
            # Determine 'today' in the company's timezone
            tz_name = company.partner_id.tz or 'UTC'
            try:
                tz = pytz.timezone(tz_name)
            except pytz.UnknownTimeZoneError:
                tz = pytz.UTC
            
            today = datetime.now(tz).date()
            
            # Find employees for this company with birthday today
            # We search for employees in this company OR no company (if that's a use case, assuming mainly company-bound)
            # Standard Odoo usually links employees to companies. 
            employees = self.search([
                ('company_id', '=', company.id),
                ('birthday', '!=', False),
            ]).filtered(lambda e: e.birthday and e.birthday.month == today.month and e.birthday.day == today.day)

            if not employees:
                continue

            _logger.info("Birthday: Found %s employees in company %s with birthday today (%s)", len(employees), company.name, today)

            for employee in employees:
                # --- Email Notification ---
                if company.send_employee_birthday_notification and employee.work_email:
                    try:
                        template = self._get_birthday_email_template(company, 'hr.employee')
                        if template:
                            template.send_mail(employee.id, force_send=True)
                            self._log_birthday_notification(employee_id=employee.id, ntype='email', status='sent')
                            _logger.info("Birthday: Email sent to %s", employee.name)
                        else:
                            self._log_birthday_notification(employee_id=employee.id, ntype='email', status='failed', error='No email template found')
                            _logger.warning("Birthday: No email template found for %s", employee.name)
                    except Exception as e:
                        self._log_birthday_notification(employee_id=employee.id, ntype='email', status='failed', error=str(e))
                        _logger.error("Birthday: Email failed for %s: %s", employee.name, e)

                # --- SMS Notification ---
                if company.send_employee_birthday_sms and employee.mobile_phone:
                    try:
                        template = self._get_birthday_sms_template(company, 'hr.employee')
                        if template:
                            body = template._render_field('body', [employee.id])[employee.id]
                        else:
                            body = "Happy Birthday %s! Wishing you a fantastic day! - %s" % (employee.name, company.name)

                        sms = self.env['sms.sms'].sudo().create({
                            'number': employee.mobile_phone,
                            'body': body,
                            'state': 'outgoing',
                        })
                        sms.send(auto_commit=False)
                        self._log_birthday_notification(employee_id=employee.id, ntype='sms', status='sent')
                        _logger.info("Birthday: SMS sent to %s", employee.name)
                    except Exception as e:
                        self._log_birthday_notification(employee_id=employee.id, ntype='sms', status='failed', error=str(e))
                        _logger.error("Birthday: SMS failed for %s: %s", employee.name, e)

                # --- OdooBot Chat Wish to Birthday Person ---
                if employee.user_id:
                    try:
                        self._send_odoobot_message(
                            employee.user_id.partner_id,
                            "Happy Birthday %s! "
                            "Wishing you a fantastic day and a wonderful year ahead! "
                            "Enjoy your special day! - %s" % (employee.name, company.name)
                        )
                        _logger.info("Birthday: OdooBot wish sent to %s", employee.name)
                    except Exception as e:
                        _logger.error("Birthday: OdooBot wish failed for %s: %s", employee.name, e)

    @api.model
    def send_admin_birthday_alerts(self):
        """Send birthday alerts to admin users at 10 AM"""
        # Group logic by company
        companies = self.env['res.company'].search([])
        for company in companies:
            if not company.send_admin_birthday_alerts:
                continue

            # Determine 'today' in the company's timezone
            tz_name = company.partner_id.tz or 'UTC'
            try:
                tz = pytz.timezone(tz_name)
            except pytz.UnknownTimeZoneError:
                tz = pytz.UTC
            
            today = datetime.now(tz).date()

            # Get all admin employees
            # Admins might be across companies or specific to this company?
            # Typically admins are responsible for their company's employees.
            # Let's filter admins by this company.
            admins = self.search([
                ('is_birthday_admin', '=', True),
                ('company_id', '=', company.id)
            ])
            
            if not admins:
                continue

            # Get employees with birthdays today in this company
            birthday_employees = self.search([
                ('company_id', '=', company.id),
                ('birthday', '!=', False),
            ]).filtered(lambda e: e.birthday and e.birthday.month == today.month and e.birthday.day == today.day)

            if not birthday_employees:
                continue

            _logger.info("Birthday Admin Alert: Found %s employees in company %s with birthday today (%s)", len(birthday_employees), company.name, today)

            for birthday_employee in birthday_employees:
                # Send alerts to all admins except the birthday person
                alert_admins = admins.filtered(lambda a: a.id != birthday_employee.id)

                for admin in alert_admins:
                    # --- Email Alert to Admin ---
                    if admin.work_email:
                        try:
                            admin_template = self.env.ref('dbsl_birthday.admin_birthday_alert_email_template', raise_if_not_found=False)
                            if admin_template:
                                ctx = {
                                    'admin_name': admin.name,
                                    'birthday_employee_name': birthday_employee.name,
                                    'birthday_employee_email': birthday_employee.work_email or 'N/A',
                                    'birthday_employee_department': birthday_employee.department_id.name if birthday_employee.department_id else 'N/A',
                                }
                                admin_template.with_context(**ctx).send_mail(
                                    birthday_employee.id,
                                    force_send=True,
                                    email_values={'email_to': admin.work_email}
                                )
                                _logger.info("Birthday Admin Alert: Email sent to %s for %s", admin.name, birthday_employee.name)
                        except Exception as e:
                            _logger.error("Birthday Admin Alert: Email failed to %s: %s", admin.name, e)

                    # --- SMS Alert to Admin ---
                    if admin.mobile_phone:
                        try:
                            message = "Birthday Alert: Today is %s's birthday! Department: %s. Don't forget to wish them." % (
                                birthday_employee.name,
                                birthday_employee.department_id.name if birthday_employee.department_id else 'N/A'
                            )
                            sms = self.env['sms.sms'].sudo().create({
                                'number': admin.mobile_phone,
                                'body': message,
                                'state': 'outgoing',
                            })
                            sms.send(auto_commit=False)
                            _logger.info("Birthday Admin Alert: SMS sent to %s", admin.name)
                        except Exception as e:
                            _logger.error("Birthday Admin Alert: SMS failed to %s: %s", admin.name, e)

                    # --- OdooBot Chat Alert to Admin ---
                    if admin.user_id:
                        try:
                            dept = birthday_employee.department_id.name if birthday_employee.department_id else 'N/A'
                            alert_body = (
                                "Birthday Alert\n"
                                "Today is %s's birthday!\n"
                                "Department: %s\n"
                                "Email: %s\n\n"
                                "Don't forget to wish them!"
                            ) % (
                                birthday_employee.name,
                                dept,
                                birthday_employee.work_email or 'N/A',
                            )
                            self._send_odoobot_message(admin.user_id.partner_id, alert_body)
                            _logger.info("Birthday Admin Alert: OdooBot chat sent to %s", admin.name)
                        except Exception as e:
                            _logger.error("Birthday Admin Alert: OdooBot chat failed to %s: %s", admin.name, e)

    def _send_odoobot_message(self, partner, body):
        """Send a DM from OdooBot to a partner via Discuss"""
        odoobot_user_id = self.env.ref('base.user_root').id
        odoobot_partner = self.env.ref('base.partner_root')

        # Get or create DM channel between OdooBot and the target partner
        channel = self.env['discuss.channel'].with_user(odoobot_user_id).channel_get(
            [partner.id]
        )
        # Post message as OdooBot
        channel.with_user(odoobot_user_id).message_post(
            body=body,
            author_id=odoobot_partner.id,
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )

    def _get_birthday_email_template(self, company, model_name):
        """Get email template based on company settings"""
        if model_name == 'hr.employee':
            policy = company.employee_birthday_email_policy
            specific = company.employee_birthday_email_template_id
        else:
            policy = company.contact_birthday_email_policy
            specific = company.contact_birthday_email_template_id

        if policy == 'specific' and specific:
            return specific

        templates = self.env['mail.template'].search([
            ('is_birthday_template', '=', True),
            ('model', '=', model_name)
        ])
        return random.choice(templates) if templates else None

    def _get_birthday_sms_template(self, company, model_name):
        """Get SMS template based on company settings"""
        if model_name == 'hr.employee':
            policy = company.employee_birthday_sms_policy
            specific = company.employee_birthday_sms_template_id
        else:
            policy = company.contact_birthday_sms_policy
            specific = company.contact_birthday_sms_template_id

        if policy == 'specific' and specific:
            return specific

        templates = self.env['sms.template'].search([
            ('is_birthday_template', '=', True),
            ('model', '=', model_name)
        ])
        return random.choice(templates) if templates else None

    def _log_birthday_notification(self, employee_id=None, partner_id=None, ntype='email', status='sent', error=None):
        """Log birthday notification"""
        self.env['birthday.notification.log'].sudo().create({
            'employee_id': employee_id,
            'partner_id': partner_id,
            'notification_type': ntype,
            'status': status,
            'error_message': error,
            'company_id': self.env.company.id,
        })
