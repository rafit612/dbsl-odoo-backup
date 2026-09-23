"""
bKash Disbursement Model

Handles B2C (Business to Customer) payouts.
"""

import logging
from datetime import datetime
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class BkashDisbursement(models.Model):
    """
    Model for managing bKash B2C payouts (disbursements).

    Allows merchants to send money from their disbursement wallet
    to customers' personal bKash accounts.
    """
    _name = 'bkash.disbursement'
    _description = 'bKash B2C Payout'
    _order = 'create_date desc'
    _rec_name = 'merchant_invoice_number'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    active = fields.Boolean(default=True)

    # Provider Information
    provider_id = fields.Many2one(
        'payment.provider',
        string="Payment Provider",
        required=True,
        domain=[('code', '=', 'bkash')],
        help="bKash payment provider"
    )

    # Transaction Details
    merchant_invoice_number = fields.Char(
        string="Invoice Number",
        copy=False,
        readonly=True,
        help="Unique invoice number for this payout"
    )

    trx_id = fields.Char(
        string="bKash Transaction ID",
        readonly=True,
        help="Transaction ID from bKash"
    )

    # Receiver Information
    receiver_msisdn = fields.Char(
        string="Receiver Mobile Number",
        readonly=True,
        help="Receiver's bKash wallet number (e.g., 01712345678)"
    )

    receiver_name = fields.Char(
        string="Receiver Name",
        help="Name of the receiver (optional)"
    )

    partner_id = fields.Many2one(
        'res.partner',
        string="Customer",
        help="Link to customer record (optional)"
    )

    # Amount Details
    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        required=True,
        default=lambda self: self.env['res.currency'].search([('name', '=', 'BDT')], limit=1)
    )

    amount = fields.Monetary(
        string="Amount",
        currency_field='currency_id',
        required=True,
        readonly=True,
        help="Amount to send"
    )

    b2c_fee = fields.Monetary(
        string="Transaction Fee",
        currency_field='currency_id',
        readonly=True,
        help="Fee charged by bKash for this transaction"
    )

    total_amount = fields.Monetary(
        string="Total Amount",
        currency_field='currency_id',
        compute='_compute_total_amount',
        store=True,
        help="Amount + Fee"
    )

    # Status and Timestamps
    state = fields.Selection([
        ('draft', 'Draft'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ],
        string="Status",
        default='draft',
        tracking=True,
        help="Current status of the payout"
    )

    completed_time = fields.Datetime(
        string="Completed Time",
        readonly=True,
        help="When the payout was completed"
    )

    # Purpose and Notes
    purpose = fields.Selection([
        ('refund', 'Refund'),
        ('salary', 'Salary'),
        ('commission', 'Commission'),
        ('incentive', 'Incentive'),
        ('cashback', 'Cashback'),
        ('prize', 'Prize/Reward'),
        ('other', 'Other'),
    ],
        string="Purpose",
        default='other',
        help="Purpose of this payout"
    )

    notes = fields.Text(
        string="Notes",
        help="Additional notes about this payout"
    )

    # Error Handling
    error_code = fields.Char(
        string="Error Code",
        readonly=True,
        help="Error code from bKash if payout failed"
    )

    error_message = fields.Text(
        string="Error Message",
        readonly=True,
        help="Error message from bKash if payout failed"
    )

    @api.depends('amount', 'b2c_fee')
    def _compute_total_amount(self):
        """Compute total amount including fee."""
        for record in self:
            record.total_amount = record.amount + record.b2c_fee

    @api.model
    def _get_next_invoice_number(self):
        """Generate next invoice number."""
        sequence = self.env['ir.sequence'].next_by_code('bkash.disbursement')
        if not sequence:
            # Fallback if sequence doesn't exist
            sequence = f"B2C{datetime.now().strftime('%Y%m%d%H%M%S')}"
        return sequence

    @api.model_create_multi
    def create(self, vals_list):
        """Auto-generate invoice number if not provided."""
        for vals in vals_list:
            if not vals.get('merchant_invoice_number'):
                vals['merchant_invoice_number'] = self._get_next_invoice_number()
        return super().create(vals_list)

    @api.constrains('receiver_msisdn')
    def _check_receiver_msisdn(self):
        """Validate receiver mobile number."""
        from odoo.addons.dbsl_payment_bkash.bkash.payout import BkashPayoutAPI

        api_client = BkashPayoutAPI()  # Just for validation

        for record in self:
            if record.receiver_msisdn:
                is_valid, formatted_msisdn, error = api_client.validate_msisdn(record.receiver_msisdn)
                if not is_valid:
                    raise ValidationError(_(f"Invalid mobile number: {error}"))
                # Update with formatted number
                if formatted_msisdn != record.receiver_msisdn:
                    record.receiver_msisdn = formatted_msisdn

    @api.constrains('amount')
    def _check_amount(self):
        """Validate payout amount."""
        from odoo.addons.dbsl_payment_bkash.bkash.payout import BkashPayoutAPI

        api_client = BkashPayoutAPI()  # Just for validation

        for record in self:
            if record.amount:
                is_valid, error = api_client.validate_amount(record.amount)
                if not is_valid:
                    raise ValidationError(_(f"Invalid amount: {error}"))

    def action_process_payout(self):
        """Process B2C payout via bKash API."""
        self.ensure_one()

        if self.state != 'draft':
            raise ValidationError(_("Only draft payouts can be processed"))

        if not self.provider_id:
            raise ValidationError(_("No payment provider configured"))

        # Set state to processing
        self.write({'state': 'processing'})

        try:
            from odoo.addons.dbsl_payment_bkash.bkash.payout import BkashPayoutAPI

            api_client = BkashPayoutAPI(
                is_sandbox=self.provider_id.state == 'test',
                username=self.provider_id.bkash_username,
                password=self.provider_id.bkash_password,
                app_key=self.provider_id.bkash_app_key,
                app_secret=self.provider_id.bkash_app_secret
            )

            # Process payout
            response = api_client.b2c_payment(
                amount=self.amount,
                merchant_invoice_number=self.merchant_invoice_number,
                currency=self.currency_id.name,
                receiver_msisdn=self.receiver_msisdn

            )

            if response.get('success'):
                # Payout successful
                self.write({
                    'state': 'completed',
                    'trx_id': response.get('trxID'),
                    'b2c_fee': float(response.get('b2cFee', 0)),
                    'completed_time': datetime.now(),
                })

                # Log success in chatter
                self.message_post(
                    body=_(
                        "<b>B2C Payout Completed Successfully</b><br/>"
                        "Transaction ID: %(trx_id)s<br/>"
                        "Amount: %(amount)s %(currency)s<br/>"
                        "Fee: %(fee)s %(currency)s<br/>"
                        "Receiver: %(receiver)s<br/>"
                        "Completed: %(time)s"
                    ) % {
                        'trx_id': response.get('trxID'),
                        'amount': response.get('amount'),
                        'currency': response.get('currency', 'BDT'),
                        'fee': response.get('b2cFee', '0'),
                        'receiver': response.get('receiverMSISDN'),
                        'time': response.get('completedTime'),
                    },
                    message_type='notification',
                )

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Payout Successful'),
                        'message': _(f"Sent {self.amount} BDT to {self.receiver_msisdn}\nTransaction ID: {response.get('trxID')}"),
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                # Payout failed
                error_msg = response.get('errorMessage', 'Unknown error')
                self.write({
                    'state': 'failed',
                    'error_code': response.get('errorCode', ''),
                    'error_message': error_msg,
                })

                # Log error in chatter
                self.message_post(
                    body=_(
                        "<b>B2C Payout Failed</b><br/>"
                        "Error Code: %(error_code)s<br/>"
                        "Error Message: %(error_message)s"
                    ) % {
                        'error_code': response.get('errorCode', 'N/A'),
                        'error_message': error_msg,
                    },
                    message_type='notification',
                )

                raise ValidationError(_(f"Payout failed: {error_msg}"))

        except Exception as e:
            error_msg = str(e)
            self.write({
                'state': 'failed',
                'error_message': error_msg,
            })
            raise ValidationError(_(f"Payout processing failed: {error_msg}"))

    def action_retry_payout(self):
        """Retry failed payout."""
        self.ensure_one()

        if self.state != 'failed':
            raise ValidationError(_("Only failed payouts can be retried"))

        # Reset to draft and process again
        self.write({'state': 'draft', 'error_code': False, 'error_message': False})
        return self.action_process_payout()

    def action_cancel(self):
        """Cancel payout."""
        self.ensure_one()

        if self.state not in ['draft', 'failed']:
            raise ValidationError(_("Only draft or failed payouts can be cancelled"))

        self.write({'state': 'cancelled'})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Payout Cancelled'),
                'message': _('The payout has been cancelled'),
                'type': 'info',
            }
        }

    def action_set_to_draft(self):
        """Set back to draft."""
        self.ensure_one()

        if self.state != 'cancelled':
            raise ValidationError(_("Only cancelled payouts can be set back to draft"))

        self.write({'state': 'draft'})


class BkashDisbursementWizard(models.TransientModel):
    """Wizard for creating B2C payouts."""
    _name = 'bkash.disbursement.wizard'
    _description = 'bKash B2C Payout Wizard'

    provider_id = fields.Many2one(
        'payment.provider',
        string="Provider",
        required=True,
        domain=[('code', '=', 'bkash')],
        default=lambda self: self.env['payment.provider'].search([('code', '=', 'bkash')], limit=1)
    )

    receiver_msisdn = fields.Char(
        string="Receiver Mobile Number",
        required=True,
        help="Receiver's bKash wallet number"
    )

    receiver_name = fields.Char(
        string="Receiver Name",
        help="Receiver's name (optional)"
    )

    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        required=True,
        default=lambda self: self.env['res.currency'].search([('name', '=', 'BDT')], limit=1)
    )

    amount = fields.Float(
        string="Amount",
        required=True,
        help="Amount to send"
    )

    purpose = fields.Selection([
        ('refund', 'Refund'),
        ('salary', 'Salary'),
        ('commission', 'Commission'),
        ('incentive', 'Incentive'),
        ('cashback', 'Cashback'),
        ('prize', 'Prize/Reward'),
        ('other', 'Other'),
    ],
        string="Purpose",
        default='other',
        required=True
    )

    notes = fields.Text(
        string="Notes",
        help="Optional notes about this payout"
    )

    def action_create_and_process_payout(self):
        """Create payout and process immediately."""
        self.ensure_one()

        # Create disbursement record
        disbursement = self.env['bkash.disbursement'].create({
            'provider_id': self.provider_id.id,
            'receiver_msisdn': self.receiver_msisdn,
            'receiver_name': self.receiver_name,
            'currency_id': self.currency_id.id,
            'amount': self.amount,
            'purpose': self.purpose,
            'notes': self.notes,
        })

        # Process payout
        return disbursement.action_process_payout()
