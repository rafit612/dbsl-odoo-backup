# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class InstallmentSMSLog(models.Model):
    _name = 'installment.sms.log'
    _description = 'Installment SMS Log'
    _order = 'create_date desc'
    _rec_name = 'phone_number'

    # References
    installment_plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        ondelete='cascade',
        index=True,
        help='Related installment plan'
    )
    installment_schedule_id = fields.Many2one(
        'installment.schedule',
        string='Installment Schedule',
        ondelete='cascade',
        index=True,
        help='Related installment schedule'
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
        index=True,
        help='Customer who received the SMS'
    )

    # SMS Details
    phone_number = fields.Char(
        string='Phone Number',
        # Not required since v60: this log now also holds EMAIL rows, which
        # have no phone number. SMS rows still always carry one — see
        # _check_phone_number_for_sms below.
        help='Phone number where the SMS was sent'
    )

    @api.constrains('channel', 'phone_number', 'email_to')
    def _check_destination(self):
        for log in self:
            if log.channel == 'sms' and not log.phone_number:
                raise ValidationError(_('An SMS log row must carry a phone number.'))
            if log.channel == 'email' and not log.email_to:
                raise ValidationError(_('An email log row must carry an email address.'))
    message = fields.Text(
        string='SMS Message',
        required=True,
        help='Content of the SMS message'
    )
    # ── v60: the log covers EMAIL as well as SMS ──
    # The owner asked for "sms or email template ... sms features, logs". One
    # log for both channels is what they will actually read; two separate logs
    # would just mean checking two places to answer "did the customer get told".
    channel = fields.Selection([
        ('sms', 'SMS'),
        ('email', 'Email'),
    ], string='Channel', required=True, default='sms', index=True)

    investment_record_id = fields.Many2one(
        'investment.record', string='Investment Plan',
        ondelete='cascade', index=True)
    commission_withdrawal_id = fields.Many2one(
        'commission.withdrawal', string='Withdrawal',
        ondelete='cascade', index=True)
    employee_id = fields.Many2one(
        'hr.employee', string='Employee',
        ondelete='cascade', index=True,
        help='Set when the notification went to a commission employee rather '
             'than to the customer.')
    email_to = fields.Char(string='Email To')
    subject = fields.Char(string='Subject')

    sms_type = fields.Selection([
        ('confirmation', 'Plan Confirmation'),
        ('payment', 'Payment Received'),
        ('reminder', 'Payment Reminder'),
        ('overdue', 'Overdue Reminder'),
        ('reschedule', 'Plan Rescheduled'),
        ('portal_invitation', 'Portal Invitation'),
        ('commission_earned', 'Commission Earned'),
        ('commission_withdrawal', 'Commission Withdrawal'),
        # v60 investment lifecycle events
        ('investment_funded_customer', 'Investment Funded (Customer)'),
        ('investment_funded_employee', 'Investment Funded (Employee)'),
        ('investment_matured_customer', 'Investment Matured (Customer)'),
        ('investment_matured_employee', 'Investment Matured (Employee)'),
        ('withdrawal_paid_employee', 'Withdrawal Paid (Employee)'),
        ('royalty_withdrawal_paid_customer', 'Royalty Withdrawal Paid (Investor)'),
        ('other', 'Other'),
    ], string='Notification Type',
       required=True,
       default='other',
       help='Type of SMS notification')

    # Status
    state = fields.Selection([
        ('draft', 'Draft'),
        ('sent', 'Sent'),
        ('delivered', 'Delivered'),
        ('failed', 'Failed'),
    ], string='Status',
       default='draft',
       required=True,
       help='SMS sending status')

    error_message = fields.Text(
        string='Error Message',
        help='Error message if SMS sending failed'
    )

    # Meta Information
    sent_date = fields.Datetime(
        string='Sent Date',
        help='Date and time when SMS was sent'
    )
    character_count = fields.Integer(
        string='Characters',
        compute='_compute_character_count',
        store=True,
        help='Number of characters in the message'
    )
    sms_count = fields.Integer(
        string='SMS Parts',
        compute='_compute_sms_count',
        store=True,
        help='Number of SMS parts (1 SMS = 160 characters)'
    )

    # Company
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True
    )

    @api.depends('message')
    def _compute_character_count(self):
        for record in self:
            record.character_count = len(record.message) if record.message else 0

    @api.depends('character_count')
    def _compute_sms_count(self):
        for record in self:
            if record.character_count == 0:
                record.sms_count = 0
            elif record.character_count <= 160:
                record.sms_count = 1
            else:
                # For concatenated SMS, each part can hold 153 characters
                record.sms_count = ((record.character_count - 160) // 153) + 2

    def action_resend_sms(self):
        """Resend failed SMS"""
        self.ensure_one()

        if not self.phone_number:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Error'),
                    'message': _('No phone number available'),
                    'type': 'danger',
                }
            }

        try:
            # Use Odoo's SMS service
            self.partner_id._message_sms(
                body=self.message,
                partner_ids=self.partner_id.ids,
            )

            self.write({
                'state': 'sent',
                'sent_date': fields.Datetime.now(),
                'error_message': False,
            })

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Success'),
                    'message': _('SMS resent successfully'),
                    'type': 'success',
                }
            }
        except Exception as e:
            self.write({
                'state': 'failed',
                'error_message': str(e),
            })
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Error'),
                    'message': _('Failed to send SMS: %s') % str(e),
                    'type': 'danger',
                }
            }
