# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from datetime import timedelta
import logging

_logger = logging.getLogger(__name__)


class InstallmentScheduleReminder(models.Model):
    """
    Track payment reminders sent to customers (Phase 4)

    Purpose: Log all reminder SMS/Emails sent to avoid duplicates
    """
    _name = 'installment.schedule.reminder'
    _description = 'Payment Reminder Log'
    _order = 'sent_date desc'

    schedule_id = fields.Many2one(
        'installment.schedule',
        string='Installment Schedule',
        required=True,
        ondelete='cascade',
        index=True
    )

    plan_id = fields.Many2one(
        'installment.plan',
        related='schedule_id.plan_id',
        string='Plan',
        store=True,
        readonly=True
    )

    # Multi-company (v19.0.2.1.94): a reminder follows the plan it chases.
    company_id = fields.Many2one(
        'res.company', string='Company', related='plan_id.company_id',
        store=True, index=True, readonly=True)

    partner_id = fields.Many2one(
        'res.partner',
        related='schedule_id.partner_id',
        string='Customer',
        store=True,
        readonly=True
    )

    reminder_type = fields.Selection([
        ('3_days_before', '3 Days Before Due'),
        ('1_day_before', '1 Day Before Due'),
        ('due_date', 'Due Date'),
        ('1_day_overdue', '1 Day Overdue'),
        ('3_days_overdue', '3 Days Overdue'),
        ('7_days_overdue', '7 Days Overdue'),
    ], string='Reminder Type', required=True, index=True)

    sent_date = fields.Datetime(
        string='Sent Date',
        default=fields.Datetime.now,
        readonly=True
    )

    sms_log_id = fields.Many2one(
        'installment.sms.log',
        string='SMS Log',
        readonly=True
    )

    email_sent = fields.Boolean(
        string='Email Sent',
        default=False
    )

    state = fields.Selection([
        ('sent', 'Sent'),
        ('failed', 'Failed'),
    ], string='Status', default='sent')

    notes = fields.Text(string='Notes')


class InstallmentSchedule(models.Model):
    """
    Extend Installment Schedule with Payment Reminder features (Phase 4)
    """
    _inherit = 'installment.schedule'

    reminder_ids = fields.One2many(
        'installment.schedule.reminder',
        'schedule_id',
        string='Reminders Sent'
    )

    reminder_count = fields.Integer(
        string='Reminders',
        compute='_compute_reminder_count'
    )

    @api.depends('reminder_ids')
    def _compute_reminder_count(self):
        for schedule in self:
            schedule.reminder_count = len(schedule.reminder_ids)

    @api.model
    def cron_send_payment_reminders(self):
        """
        Daily cron job: Send payment reminders to customers

        Reminder Schedule:
            - 3 days before due date
            - 1 day before due date
            - On due date
            - 1 day overdue
            - 3 days overdue
            - 7 days overdue

        Logic:
            - Only send to pending/overdue schedules
            - Skip if already sent this reminder type
            - Skip if schedule paid
            - Skip if reminders disabled in settings
        """
        _logger.info("=" * 80)
        _logger.info("Starting payment reminder cron job")
        _logger.info("=" * 80)

        # Check if reminders enabled
        ICP = self.env['ir.config_parameter'].sudo()
        reminders_enabled = ICP.get_param(
            'installment_management.enable_payment_reminders',
            'True'
        )

        if reminders_enabled != 'True':
            _logger.info("Payment reminders disabled in settings - skipping")
            return

        today = fields.Date.today()
        total_sent = 0

        # 1. Send "3 days before" reminders
        date_3d_before = today + timedelta(days=3)
        schedules_3d = self.search([
            ('state', '=', 'pending'),
            ('due_date', '=', date_3d_before),
        ])
        sent_3d = schedules_3d._send_reminder_batch('3_days_before')
        total_sent += sent_3d
        _logger.info(f"Sent {sent_3d} '3 days before' reminders")

        # 2. Send "1 day before" reminders
        date_1d_before = today + timedelta(days=1)
        schedules_1d = self.search([
            ('state', '=', 'pending'),
            ('due_date', '=', date_1d_before),
        ])
        sent_1d = schedules_1d._send_reminder_batch('1_day_before')
        total_sent += sent_1d
        _logger.info(f"Sent {sent_1d} '1 day before' reminders")

        # 3. Send "due date" reminders
        schedules_due = self.search([
            ('state', '=', 'pending'),
            ('due_date', '=', today),
        ])
        sent_due = schedules_due._send_reminder_batch('due_date')
        total_sent += sent_due
        _logger.info(f"Sent {sent_due} 'due date' reminders")

        # 4. Send overdue reminders
        schedules_overdue = self.search([
            ('state', '=', 'overdue'),
        ])

        sent_overdue = 0
        for schedule in schedules_overdue:
            days_overdue = (today - schedule.due_date).days if schedule.due_date else 0

            if days_overdue == 1:
                if schedule._send_reminder('1_day_overdue'):
                    sent_overdue += 1
            elif days_overdue == 3:
                if schedule._send_reminder('3_days_overdue'):
                    sent_overdue += 1
            elif days_overdue == 7:
                if schedule._send_reminder('7_days_overdue'):
                    sent_overdue += 1

        total_sent += sent_overdue
        _logger.info(f"Sent {sent_overdue} overdue reminders")

        _logger.info("=" * 80)
        _logger.info(f"Payment reminder cron completed: {total_sent} total reminders sent")
        _logger.info("=" * 80)

        return total_sent

    def _send_reminder_batch(self, reminder_type):
        """
        Send reminders to a batch of schedules

        Args:
            reminder_type: Type of reminder to send

        Returns:
            int: Number of reminders sent
        """
        sent_count = 0

        for schedule in self:
            if schedule._send_reminder(reminder_type):
                sent_count += 1

        return sent_count

    def _send_reminder(self, reminder_type):
        """
        Send payment reminder to customer

        Args:
            reminder_type: '3_days_before', '1_day_before', 'due_date',
                          '1_day_overdue', '3_days_overdue', '7_days_overdue'

        Returns:
            bool: True if sent successfully, False otherwise

        Logic:
            - Check if already sent this reminder type
            - Skip if schedule is paid
            - Send SMS (if enabled)
            - Send Email (if enabled)
            - Log reminder
        """
        self.ensure_one()

        # Check if already sent this reminder type
        existing_reminder = self.reminder_ids.filtered(
            lambda r: r.reminder_type == reminder_type
        )
        if existing_reminder:
            _logger.debug(
                f"Reminder '{reminder_type}' already sent for schedule {self.id} - skipping"
            )
            return False

        # Skip if already paid
        if self.state == 'paid':
            _logger.debug(f"Schedule {self.id} already paid - skipping reminder")
            return False

        try:
            ICP = self.env['ir.config_parameter'].sudo()

            sms_sent = False
            email_sent = False

            # Send SMS reminder
            sms_enabled = ICP.get_param(
                'installment_management.enable_reminder_sms',
                'True'
            )
            if sms_enabled == 'True':
                sms_log = self._send_reminder_sms(reminder_type)
                sms_sent = bool(sms_log)

            # Send Email reminder
            email_enabled = ICP.get_param(
                'installment_management.enable_reminder_email',
                'True'
            )
            if email_enabled == 'True':
                email_sent = self._send_reminder_email(reminder_type)

            # Log reminder
            reminder = self.env['installment.schedule.reminder'].create({
                'schedule_id': self.id,
                'reminder_type': reminder_type,
                'sent_date': fields.Datetime.now(),
                'sms_log_id': sms_log.id if sms_sent and sms_log else False,
                'email_sent': email_sent,
                'state': 'sent' if (sms_sent or email_sent) else 'failed',
            })

            _logger.info(
                f"Reminder '{reminder_type}' sent for schedule {self.id} "
                f"(SMS: {sms_sent}, Email: {email_sent})"
            )

            return True

        except Exception as e:
            _logger.error(
                f"Error sending reminder '{reminder_type}' for schedule {self.id}: {str(e)}"
            )
            return False

    def _send_reminder_sms(self, reminder_type):
        """
        Send SMS reminder

        Args:
            reminder_type: Reminder type

        Returns:
            installment.sms.log record or False
        """
        self.ensure_one()

        # v19.0.2.1.37 FIX: this Odoo build has no `mobile` field on
        # res.partner (merged into `phone` — AGENTS.md gotcha #16), so
        # `getattr(partner, 'mobile', False)` always fell through to False
        # and every reminder silently no-op'd, forever, with the cron
        # reporting success. Matches the pattern already used correctly in
        # installment_payment_hybrid.py.
        recipient_phone = self.partner_id.phone or getattr(self.partner_id, 'mobile', False)
        if not recipient_phone:
            return False

        try:
            # Get SMS template from settings or use default
            ICP = self.env['ir.config_parameter'].sudo()
            template_key = f'installment_management.reminder_sms_template_{reminder_type}'
            sms_template = ICP.get_param(template_key, None)

            if not sms_template:
                # Use default template
                sms_template = self._get_default_reminder_sms_template(reminder_type)

            # Format message
            sms_message = sms_template.format(
                customer_name=self.partner_id.name,
                plan_name=self.plan_id.name,
                amount=f"{self.env.company.currency_id.symbol}{self.amount:,.2f}",
                due_date=self.due_date.strftime('%d-%b-%Y') if self.due_date else '',
                late_fee=f"{self.env.company.currency_id.symbol}{self.late_fee:,.2f}" if hasattr(self, 'late_fee') else '0.00',
                total_due=f"{self.env.company.currency_id.symbol}{(self.amount - self.paid_amount):,.2f}",
                company_name=self.env.company.name,
                payment_url=f"{self.env['ir.config_parameter'].sudo().get_param('web.base.url')}/my/installment/{self.plan_id.id}",
            )

            # Send SMS
            sms_log = self.env['installment.sms.log'].create({
                'partner_id': self.partner_id.id,
                'phone_number': recipient_phone,
                'message': sms_message,
                'sms_type': 'reminder',
                'state': 'draft',
                'installment_schedule_id': self.id,
            })

            sms_log.action_resend_sms()

            return sms_log

        except Exception as e:
            _logger.error(f"Error sending reminder SMS: {str(e)}")
            return False

    def _send_reminder_email(self, reminder_type):
        """
        Send Email reminder

        Args:
            reminder_type: Reminder type

        Returns:
            bool: True if sent, False otherwise
        """
        self.ensure_one()

        if not self.partner_id.email:
            return False

        try:
            # Get email template
            template_ref = f'installment_management.email_payment_reminder_{reminder_type}'
            template = self.env.ref(template_ref, raise_if_not_found=False)

            if not template:
                # Use default template
                template = self.env.ref(
                    'installment_management.email_payment_reminder_default',
                    raise_if_not_found=False
                )

            if template:
                template.send_mail(self.id, force_send=True)
                return True
            else:
                _logger.warning(f"Email template not found: {template_ref}")
                return False

        except Exception as e:
            _logger.error(f"Error sending reminder email: {str(e)}")
            return False

    def _get_default_reminder_sms_template(self, reminder_type):
        """Get default SMS template for reminder type"""

        templates = {
            '3_days_before': '''Reminder: {customer_name}, your payment of {amount} for {plan_name} is due in 3 days ({due_date}).

Pay now: {payment_url}

- {company_name}''',

            '1_day_before': '''Reminder: {customer_name}, your payment of {amount} for {plan_name} is due tomorrow ({due_date}).

Pay now: {payment_url}

- {company_name}''',

            'due_date': '''URGENT: {customer_name}, your payment of {amount} for {plan_name} is DUE TODAY ({due_date}).

Pay now: {payment_url}

- {company_name}''',

            '1_day_overdue': '''OVERDUE: {customer_name}, your payment of {amount} for {plan_name} was due yesterday.

Late fee may apply. Pay immediately: {payment_url}

- {company_name}''',

            '3_days_overdue': '''OVERDUE: {customer_name}, your payment of {amount} for {plan_name} is 3 days overdue.

Late fee: {late_fee}
Total due: {total_due}

Pay immediately: {payment_url}

- {company_name}''',

            '7_days_overdue': '''FINAL NOTICE: {customer_name}, your payment of {amount} for {plan_name} is 7 days overdue.

Late fee: {late_fee}
Total due: {total_due}

Pay immediately to avoid further action: {payment_url}

- {company_name}''',
        }

        return templates.get(reminder_type, templates['due_date'])

    def action_view_reminders(self):
        """View reminders sent for this schedule"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Payment Reminders'),
            'res_model': 'installment.schedule.reminder',
            'domain': [('schedule_id', '=', self.id)],
            'view_mode': 'list,form',
            'target': 'current',
        }
