# -*- coding: utf-8 -*-
"""Lifecycle notifications for investment plans, maturity and withdrawals.

Owner's ask: "when post funded, it will go sms or email template to customer
and commission employee — different template, by email/sms, I can edit the
template. Also in withdraw, also for mature. SMS features, logs."

Design notes worth keeping:

* **Everything is OFF until switched on.** Each event has its own SMS and Email
  toggle in Settings, all defaulting to False, so deploying this sends nothing
  to a real customer until the wording has been reviewed. That was an explicit
  decision, not an oversight.

* **A notification can never break the business action.** Funding, maturity and
  payment are real financial operations; a bad phone number or a mail-server
  hiccup must not roll them back. Every send runs inside its own savepoint and
  swallows its exception into the log, following the same pattern the module
  already uses for its crons.

* **One log for both channels.** `installment.sms.log` gained a `channel`
  field rather than growing a second, parallel email log — the question being
  answered is "was this person told?", and that should have one place to look.
"""

import logging

from odoo import _, api, models

_logger = logging.getLogger(__name__)


class NotificationEngine(models.AbstractModel):
    _name = 'installment.notification.engine'
    _description = 'Investment Lifecycle Notification Engine'

    # event -> (settings key stem, customer template type, employee template type)
    EVENTS = {
        'funding': ('notify_funding',
                    'investment_funded_customer', 'investment_funded_employee'),
        'maturity': ('notify_maturity',
                     'investment_matured_customer', 'investment_matured_employee'),
        'withdrawal': ('notify_withdrawal',
                       'royalty_withdrawal_paid_customer', 'withdrawal_paid_employee'),
    }

    # ── settings ─────────────────────────────────────────────────────────
    @api.model
    def _enabled(self, event, channel):
        stem = self.EVENTS[event][0]
        key = 'installment_management.%s_%s' % (stem, channel)
        return self.env['ir.config_parameter'].sudo().get_param(key) in (
            'True', 'true', '1')

    # ── rendering ────────────────────────────────────────────────────────
    @api.model
    def _render_sms(self, template_type, values):
        """Fill an installment.sms.template with `values`.

        Uses str.format_map with a forgiving mapping so a variable the client
        typed that this event does not provide renders as an empty string
        instead of raising — a template typo must not stop the message.
        """
        body = self.env['installment.sms.template'].sudo().get_template_message(
            template_type)
        if not body:
            return False

        class _Safe(dict):
            def __missing__(self, key):
                return ''

        try:
            return body.format_map(_Safe(values))
        except Exception:                       # unbalanced brace, etc.
            _logger.warning('SMS template %s could not be rendered; sent raw.',
                            template_type)
            return body

    @api.model
    def _mail_template(self, template_type):
        return self.env.ref(
            'installment_management.mail_template_%s' % template_type,
            raise_if_not_found=False)

    # ── logging ──────────────────────────────────────────────────────────
    @api.model
    def _log(self, vals):
        try:
            return self.env['installment.sms.log'].sudo().create(vals)
        except Exception:
            _logger.exception('Could not write the notification log.')
            return False

    # ── sending ──────────────────────────────────────────────────────────
    @api.model
    def _send_sms(self, record, partner, body, log_vals):
        # This Odoo 19 build has no `mobile` on res.partner — only `phone`.
        # getattr keeps it working on builds (and forks) that do add one.
        number = False
        if partner:
            number = getattr(partner, 'mobile', False) or partner.phone
        if not body:
            return
        if not number:
            self._log(dict(log_vals, channel='sms', phone_number=False,
                           message=body, state='failed',
                           error_message=_('No phone number on record.')))
            return
        try:
            with self.env.cr.savepoint():
                record.sudo()._message_sms(body=body, partner_ids=partner.ids)
        except Exception as exc:
            self._log(dict(log_vals, channel='sms', phone_number=number,
                           message=body, state='failed', error_message=str(exc)[:500]))
            _logger.warning('SMS to %s failed: %s', number, exc)
            return
        self._log(dict(log_vals, channel='sms', phone_number=number,
                       message=body, state='sent',
                       sent_date=self.env.cr.now() if hasattr(self.env.cr, 'now')
                       else None))

    @api.model
    def _send_email(self, record, partner, template_type, log_vals):
        template = self._mail_template(template_type)
        if not template:
            return
        email = partner.email if partner else False
        if not email:
            self._log(dict(log_vals, channel='email', email_to=False,
                           message=template_type, state='failed',
                           error_message=_('No email address on record.')))
            return
        try:
            with self.env.cr.savepoint():
                template.sudo().send_mail(
                    record.id, force_send=False,
                    email_values={'email_to': email})
        except Exception as exc:
            self._log(dict(log_vals, channel='email', email_to=email,
                           message=template_type, state='failed',
                           error_message=str(exc)[:500]))
            _logger.warning('Email to %s failed: %s', email, exc)
            return
        # Render the subject for the log, rather than storing the raw
        # "{{ object.name }}" template text — the log is something the owner
        # reads to answer "what did we actually send them?", and a page of
        # unrendered placeholders does not answer it.
        subject = template.subject or template.name
        try:
            rendered = template.sudo()._render_field(
                'subject', [record.id], compute_lang=True)
            subject = rendered.get(record.id) or subject
        except Exception:
            pass
        self._log(dict(log_vals, channel='email', email_to=email,
                       subject=subject, message=subject, state='sent'))

    # ── the one public entry point ───────────────────────────────────────
    @api.model
    def notify(self, event, record, customer=None, employees=None,
               values=None, log_base=None):
        """Send one lifecycle event to the customer and/or the employees.

        Never raises: a notification failure is logged and swallowed, because
        the caller is always in the middle of a financial operation.
        """
        if event not in self.EVENTS:
            return
        _stem, cust_type, emp_type = self.EVENTS[event]
        do_sms = self._enabled(event, 'sms')
        do_email = self._enabled(event, 'email')
        if not (do_sms or do_email):
            return

        values = values or {}
        log_base = dict(log_base or {})

        try:
            if customer:
                cust_vals = dict(values, customer_name=customer.name or '')
                base = dict(log_base, partner_id=customer.id,
                            sms_type=cust_type)
                if do_sms:
                    self._send_sms(record, customer,
                                   self._render_sms(cust_type, cust_vals), base)
                if do_email:
                    self._send_email(record, customer, cust_type, base)

            for employee in (employees or self.env['hr.employee']):
                partner = employee.sudo().work_contact_id
                if not partner:
                    continue
                emp_vals = dict(values, employee_name=employee.name or '',
                                customer_name=(customer.name if customer else ''))
                base = dict(log_base, partner_id=partner.id,
                            employee_id=employee.id, sms_type=emp_type)
                if do_sms:
                    self._send_sms(record, partner,
                                   self._render_sms(emp_type, emp_vals), base)
                if do_email:
                    self._send_email(record, partner, emp_type, base)
        except Exception:
            # Belt and braces: the per-send helpers already swallow, but the
            # caller is posting funding — nothing here may ever propagate.
            _logger.exception('Lifecycle notification (%s) failed entirely.', event)
