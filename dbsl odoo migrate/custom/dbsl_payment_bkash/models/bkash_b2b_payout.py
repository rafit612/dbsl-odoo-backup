"""
bKash B2B Payout Model

Handles business-to-business merchant payments.
"""

import logging
from datetime import datetime
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class BkashB2BPayout(models.Model):
    """
    Model for managing bKash B2B payouts.

    Allows merchants to send money to other merchant's bKash accounts.
    """
    _name = 'bkash.b2b.payout'
    _description = 'bKash B2B Payout'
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
    payout_id = fields.Char(
        string="Payout ID",
        readonly=True,
        help="Payout ID from initiate payout API"
    )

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
        string="Receiver Merchant Number",
        readonly=True,
        help="Receiver merchant's bKash account number"
    )

    receiver_name = fields.Char(
        string="Receiver Name",
        help="Name of the receiver merchant (optional)"
    )

    sender_msisdn = fields.Char(
        string="Sender Merchant Number",
        readonly=True,
        help="Your bKash merchant account number (from API response)"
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
        readonly=True,
        help="Amount to send (minimum 1.00 BDT)"
    )

    b2b_fee = fields.Monetary(
        string="Transaction Fee",
        currency_field='currency_id',
        readonly=True,
        help="Fee charged by bKash for this transaction"
    )

    # Status and Timestamps
    state = fields.Selection([
        ('draft', 'Draft'),
        ('initiated', 'Initiated'),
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
    reference = fields.Char(
        string="Reference",
        help="Optional reference (max 256 chars)"
    )

    notes = fields.Text(
        string="Notes",
        help="Additional notes about this payout"
    )

    # Error Handling
    status_code = fields.Char(
        string="Status Code",
        readonly=True,
        help="Status code from bKash"
    )

    status_message = fields.Text(
        string="Status Message",
        readonly=True,
        help="Status message from bKash"
    )

    @api.model
    def _get_next_invoice_number(self):
        """Generate next invoice number."""
        sequence = self.env['ir.sequence'].next_by_code('bkash.b2b.payout')
        if not sequence:
            sequence = f"B2B{datetime.now().strftime('%Y%m%d%H%M%S')}"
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
        from odoo.addons.dbsl_payment_bkash.bkash.b2b_payout import BkashB2BPayoutAPI

        api_client = BkashB2BPayoutAPI()

        for record in self:
            if record.receiver_msisdn:
                is_valid, formatted_msisdn, error = api_client.validate_msisdn(record.receiver_msisdn)
                if not is_valid:
                    raise ValidationError(_(f"Invalid mobile number: {error}"))
                if formatted_msisdn != record.receiver_msisdn:
                    record.receiver_msisdn = formatted_msisdn

    @api.constrains('amount')
    def _check_amount(self):
        """Validate payout amount."""
        from odoo.addons.dbsl_payment_bkash.bkash.b2b_payout import BkashB2BPayoutAPI

        api_client = BkashB2BPayoutAPI()

        for record in self:
            if record.amount:
                is_valid, error = api_client.validate_amount(record.amount)
                if not is_valid:
                    raise ValidationError(_(f"Invalid amount: {error}"))

    def action_process_payout(self):
        """Process B2B payout via bKash API (2-step process)."""
        self.ensure_one()

        if self.state not in ['draft', 'initiated']:
            raise ValidationError(_("Only draft or initiated payouts can be processed"))

        if not self.provider_id:
            raise ValidationError(_("No payment provider configured"))

        try:
            from odoo.addons.dbsl_payment_bkash.bkash.b2b_payout import BkashB2BPayoutAPI

            api_client = BkashB2BPayoutAPI(
                is_sandbox=self.provider_id.state == 'test',
                username=self.provider_id.bkash_username,
                password=self.provider_id.bkash_password,
                app_key=self.provider_id.bkash_app_key,
                app_secret=self.provider_id.bkash_app_secret
            )

            # Step 1: Initiate payout if not already initiated
            if self.state == 'draft':
                self.write({'state': 'initiated'})

                initiate_response = api_client.initiate_payout(reference=self.reference or '')

                if not initiate_response.get('success'):
                    self.write({
                        'state': 'failed',
                        'status_code': initiate_response.get('statusCode', ''),
                        'status_message': initiate_response.get('errorMessage', 'Initiation failed'),
                    })
                    raise ValidationError(_(f"Payout initiation failed: {initiate_response.get('errorMessage')}"))

                # Save payout ID
                self.write({
                    'payout_id': initiate_response.get('payoutID'),
                    'status_code': initiate_response.get('statusCode'),
                    'status_message': initiate_response.get('statusMessage'),
                })

            # Step 2: Process B2B payment
            self.write({'state': 'processing'})

            response = api_client.b2b_payment(
                payout_id=self.payout_id,
                amount=self.amount,
                receiver_msisdn=self.receiver_msisdn,
                merchant_invoice_number=self.merchant_invoice_number,
                currency=self.currency_id.name
            )

            if response.get('success'):
                # Payout successful
                self.write({
                    'state': 'completed',
                    'trx_id': response.get('trxID'),
                    'b2b_fee': float(response.get('b2bFee', 0)),
                    'sender_msisdn': response.get('senderMSISDN'),
                    'completed_time': datetime.now(),
                    'status_code': response.get('statusCode'),
                    'status_message': response.get('statusMessage'),
                })

                # Log success in chatter
                self.message_post(
                    body=_(
                        "<b>B2B Payout Completed Successfully</b><br/>"
                        "Transaction ID: %(trx_id)s<br/>"
                        "Amount: %(amount)s %(currency)s<br/>"
                        "Fee: %(fee)s %(currency)s<br/>"
                        "From: %(sender)s<br/>"
                        "To: %(receiver)s<br/>"
                        "Completed: %(time)s"
                    ) % {
                        'trx_id': response.get('trxID'),
                        'amount': response.get('amount'),
                        'currency': response.get('currency', 'BDT'),
                        'fee': response.get('b2bFee', '0'),
                        'sender': response.get('senderMSISDN'),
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
                        'message': _(f"Sent {self.amount} BDT to {self.receiver_msisdn}\\nTransaction ID: {response.get('trxID')}"),
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                # Payout failed
                error_msg = response.get('errorMessage', 'Unknown error')
                self.write({
                    'state': 'failed',
                    'status_code': response.get('statusCode', ''),
                    'status_message': error_msg,
                })

                # Log error in chatter
                self.message_post(
                    body=_(
                        "<b>B2B Payout Failed</b><br/>"
                        "Status Code: %(status_code)s<br/>"
                        "Error Message: %(error_message)s"
                    ) % {
                        'status_code': response.get('statusCode', 'N/A'),
                        'error_message': error_msg,
                    },
                    message_type='notification',
                )

                raise ValidationError(_(f"Payout failed: {error_msg}"))

        except Exception as e:
            error_msg = str(e)
            self.write({
                'state': 'failed',
                'status_message': error_msg,
            })
            raise ValidationError(_(f"Payout processing failed: {error_msg}"))

    def action_retry_payout(self):
        """Retry failed payout."""
        self.ensure_one()

        if self.state != 'failed':
            raise ValidationError(_("Only failed payouts can be retried"))

        # If payout was initiated, retry from step 2
        if self.payout_id:
            self.write({'state': 'initiated', 'status_code': False, 'status_message': False})
        else:
            # If payout was never initiated, start from step 1
            self.write({'state': 'draft', 'status_code': False, 'status_message': False})

        return self.action_process_payout()

    def action_cancel(self):
        """Cancel payout."""
        self.ensure_one()

        if self.state not in ['draft', 'failed', 'initiated']:
            raise ValidationError(_("Only draft, initiated, or failed payouts can be cancelled"))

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

        self.write({'state': 'draft', 'payout_id': False})


class BkashB2BPayoutWizard(models.TransientModel):
    """Wizard for creating B2B payouts."""
    _name = 'bkash.b2b.payout.wizard'
    _description = 'bKash B2B Payout Wizard'

    provider_id = fields.Many2one(
        'payment.provider',
        string="Provider",
        required=True,
        domain=[('code', '=', 'bkash')],
        default=lambda self: self.env['payment.provider'].search([('code', '=', 'bkash')], limit=1)
    )

    receiver_msisdn = fields.Char(
        string="Receiver Merchant Number",
        required=True,
        help="Receiver merchant's bKash account number"
    )

    receiver_name = fields.Char(
        string="Receiver Name",
        help="Receiver merchant's name (optional)"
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
        help="Amount to send (minimum 1.00 BDT)"
    )

    reference = fields.Char(
        string="Reference",
        help="Optional reference (max 256 chars)"
    )

    notes = fields.Text(
        string="Notes",
        help="Optional notes about this payout"
    )

    def action_create_and_process_payout(self):
        """Create payout and process immediately."""
        self.ensure_one()

        # Create B2B payout record
        payout = self.env['bkash.b2b.payout'].create({
            'provider_id': self.provider_id.id,
            'receiver_msisdn': self.receiver_msisdn,
            'receiver_name': self.receiver_name,
            'currency_id': self.currency_id.id,
            'amount': self.amount,
            'reference': self.reference,
            'notes': self.notes,
        })

        # Process payout
        return payout.action_process_payout()
