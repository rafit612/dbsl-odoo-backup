# -*- coding: utf-8 -*-
# Powered by Dot BD Solutions Limited.
# © 2020-2026 Dot BD Solutions Limited

import random
import logging
import pytz
from datetime import datetime
from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = "res.partner"

    birthday = fields.Date(string='Birthday')

    @api.model
    def send_birthday_notification(self):
        """Send birthday wishes to contacts at midnight (12 AM)"""
        # Group contacts by company
        companies = self.env['res.company'].search([])
        for company in companies:
            if not company.send_contact_birthday_notification and not company.send_contact_birthday_sms:
                continue

            # Determine 'today' in the company's timezone
            tz_name = company.partner_id.tz or 'UTC'
            try:
                tz = pytz.timezone(tz_name)
            except pytz.UnknownTimeZoneError:
                tz = pytz.UTC
            
            today = datetime.now(tz).date()

            # Find contacts for this company with birthday today
            # Contacts might be shared or company-specific. Odoo's 'res.partner' usually has company_id.
            # If company_id is False, it's shared. We might want to handle that? 
            # For simplicity and safety in multi-company, let's look for partners LINKED to this company OR global.
            # BUT iteration logic suggests we want to send ONCE based on company settings.
            # If we iterate companies, global partners effectively get processed multiple times?
            # Let's check the original code: 
            # original: partners = self.search([...]) -> (no company filter initially)
            # original loop: for partner in partners: company = partner.company_id or self.env.company
            # This implies the original logic relied on the *running user's company* or *partner's company*.
            # If run by cron (Superuser), env.company is usually the first company or defined in cron.
            
            # To preserve original logic but fix date:
            # We MUST look at the partner's company to decide the date?
            # Or the Cron's company?
            # Best approach: Filter partners by company_id = current_company OR (company_id = False AND current_company = main_company?)
            # Let's stick to explicitly company-assigned partners for safety, or iterate all and check individual TZ?
            # Checking individual TZ for every partner is expensive.
            # Grouping by company is efficient.
            
            partners = self.search([
                ('company_id', '=', company.id),
                ('birthday', '!=', False),
                ('email', '!=', False)
            ]).filtered(lambda p: p.birthday and p.birthday.month == today.month and p.birthday.day == today.day)

            _logger.info("Birthday: Found %s contacts in company %s with birthday today (%s)", len(partners), company.name, today)

            for partner in partners:
                # --- Email Notification ---
                if company.send_contact_birthday_notification:
                    try:
                        template = self._get_birthday_email_template(company)
                        if template:
                            template.send_mail(partner.id, force_send=True)
                            self._log_birthday_notification(partner_id=partner.id, ntype='email', status='sent')
                            _logger.info("Birthday: Email sent to contact %s", partner.name)
                        else:
                            self._log_birthday_notification(partner_id=partner.id, ntype='email', status='failed', error='No email template found')
                            _logger.warning("Birthday: No email template found for contact %s", partner.name)
                    except Exception as e:
                        self._log_birthday_notification(partner_id=partner.id, ntype='email', status='failed', error=str(e))
                        _logger.error("Birthday: Email failed for contact %s: %s", partner.name, e)

                # --- SMS Notification ---
                if company.send_contact_birthday_sms and partner.mobile:
                    try:
                        template = self._get_birthday_sms_template(company)
                        if template:
                            body = template._render_field('body', [partner.id])[partner.id]
                        else:
                            body = f"Happy Birthday {partner.name}! Wishing you a fantastic day! - {company.name}"

                        sms = self.env['sms.sms'].sudo().create({
                            'number': partner.mobile,
                            'body': body,
                            'state': 'outgoing',
                        })
                        sms.send(auto_commit=False)
                        self._log_birthday_notification(partner_id=partner.id, ntype='sms', status='sent')
                        _logger.info("Birthday: SMS sent to contact %s", partner.name)
                    except Exception as e:
                        self._log_birthday_notification(partner_id=partner.id, ntype='sms', status='failed', error=str(e))
                        _logger.error("Birthday: SMS failed for contact %s: %s", partner.name, e)

    def _get_birthday_email_template(self, company):
        """Get email template based on company settings"""
        if company.contact_birthday_email_policy == 'specific':
            return company.contact_birthday_email_template_id
        else:
            templates = self.env['mail.template'].search([
                ('is_birthday_template', '=', True),
                ('model', '=', 'res.partner')
            ])
            return random.choice(templates) if templates else None

    def _get_birthday_sms_template(self, company):
        """Get SMS template based on company settings"""
        if company.contact_birthday_sms_policy == 'specific':
            return company.contact_birthday_sms_template_id
        else:
            templates = self.env['sms.template'].search([
                ('is_birthday_template', '=', True),
                ('model', '=', 'res.partner')
            ])
            return random.choice(templates) if templates else None

    def _log_birthday_notification(self, partner_id=None, ntype='email', status='sent', error=None):
        """Log birthday notification"""
        self.env['birthday.notification.log'].sudo().create({
            'partner_id': partner_id,
            'notification_type': ntype,
            'status': status,
            'error_message': error,
            'company_id': self.env.company.id,
        })
