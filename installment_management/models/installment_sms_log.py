# -*- coding: utf-8 -*-

from odoo import models, fields, api, _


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
        required=True,
        help='Phone number where SMS was sent'
    )
    message = fields.Text(
        string='SMS Message',
        required=True,
        help='Content of the SMS message'
    )
    sms_type = fields.Selection([
        ('confirmation', 'Plan Confirmation'),
        ('payment', 'Payment Received'),
        ('reminder', 'Payment Reminder'),
        ('overdue', 'Overdue Reminder'),
        ('reschedule', 'Plan Rescheduled'),
        ('portal_invitation', 'Portal Invitation'),
        ('commission_earned', 'Commission Earned'),
        ('commission_withdrawal', 'Commission Withdrawal'),
        ('other', 'Other'),
    ], string='SMS Type',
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
