"""
bKash Intra-Account Transfer Model

Handles transfers between collection and disbursement wallets.
"""

import logging
from datetime import datetime
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class BkashIntraTransfer(models.Model):
    """
    Model for managing bKash intra-account transfers.

    Allows merchants to transfer money between collection and disbursement wallets.
    """
    _name = 'bkash.intra.transfer'
    _description = 'bKash Intra-Account Transfer'
    _order = 'create_date desc'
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
    trx_id = fields.Char(
        string="bKash Transaction ID",
        readonly=True,
        help="Transaction ID from bKash"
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
        help="Amount to transfer"
    )

    # Transfer Details
    transfer_type = fields.Selection([
        ('Collection2Disbursement', 'Collection → Disbursement'),
        ('Disbursement2Collection', 'Disbursement → Collection'),
    ],
        string="Transfer Type",
        required=True,
        default='Collection2Disbursement',
        help="Direction of the transfer"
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
        help="Current status of the transfer"
    )

    completed_time = fields.Datetime(
        string="Completed Time",
        readonly=True,
        help="When the transfer was completed"
    )

    # Notes
    notes = fields.Text(
        string="Notes",
        help="Additional notes about this transfer"
    )

    # Error Handling
    error_code = fields.Char(
        string="Error Code",
        readonly=True,
        help="Error code from bKash if transfer failed"
    )

    error_message = fields.Text(
        string="Error Message",
        readonly=True,
        help="Error message from bKash if transfer failed"
    )

    @api.constrains('amount')
    def _check_amount(self):
        """Validate transfer amount."""
        from odoo.addons.dbsl_payment_bkash.bkash.intra_transfer import BkashIntraTransferAPI

        api_client = BkashIntraTransferAPI()  # Just for validation

        for record in self:
            if record.amount:
                is_valid, error = api_client.validate_amount(record.amount)
                if not is_valid:
                    raise ValidationError(_(f"Invalid amount: {error}"))

    def action_process_transfer(self):
        """Process intra-account transfer via bKash API."""
        self.ensure_one()

        if self.state != 'draft':
            raise ValidationError(_("Only draft transfers can be processed"))

        if not self.provider_id:
            raise ValidationError(_("No payment provider configured"))

        # Set state to processing
        self.write({'state': 'processing'})

        try:
            from odoo.addons.dbsl_payment_bkash.bkash.intra_transfer import BkashIntraTransferAPI

            api_client = BkashIntraTransferAPI(
                is_sandbox=self.provider_id.state == 'test',
                username=self.provider_id.bkash_username,
                password=self.provider_id.bkash_password,
                app_key=self.provider_id.bkash_app_key,
                app_secret=self.provider_id.bkash_app_secret
            )

            # Process transfer
            response = api_client.transfer(
                amount=self.amount,
                transfer_type=self.transfer_type,
                currency=self.currency_id.name
            )

            if response.get('success'):
                # Transfer successful
                self.write({
                    'state': 'completed',
                    'trx_id': response.get('trxID'),
                    'completed_time': datetime.now(),
                })

                # Log success in chatter
                transfer_direction = "Collection → Disbursement" if self.transfer_type == 'Collection2Disbursement' else "Disbursement → Collection"
                self.message_post(
                    body=_(
                        "<b>Intra-Account Transfer Completed Successfully</b><br/>"
                        "Transaction ID: %(trx_id)s<br/>"
                        "Amount: %(amount)s %(currency)s<br/>"
                        "Transfer Type: %(type)s<br/>"
                        "Completed: %(time)s"
                    ) % {
                        'trx_id': response.get('trxID'),
                        'amount': response.get('amount'),
                        'currency': response.get('currency', 'BDT'),
                        'type': transfer_direction,
                        'time': response.get('completedTime'),
                    },
                    message_type='notification',
                )

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Transfer Successful'),
                        'message': _(f"Transferred {self.amount} BDT\\n{transfer_direction}\\nTransaction ID: {response.get('trxID')}"),
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                # Transfer failed
                error_msg = response.get('errorMessage', 'Unknown error')
                self.write({
                    'state': 'failed',
                    'error_code': response.get('errorCode', ''),
                    'error_message': error_msg,
                })

                # Log error in chatter
                self.message_post(
                    body=_(
                        "<b>Intra-Account Transfer Failed</b><br/>"
                        "Error Code: %(error_code)s<br/>"
                        "Error Message: %(error_message)s"
                    ) % {
                        'error_code': response.get('errorCode', 'N/A'),
                        'error_message': error_msg,
                    },
                    message_type='notification',
                )

                raise ValidationError(_(f"Transfer failed: {error_msg}"))

        except Exception as e:
            error_msg = str(e)
            self.write({
                'state': 'failed',
                'error_message': error_msg,
            })
            raise ValidationError(_(f"Transfer processing failed: {error_msg}"))

    def action_retry_transfer(self):
        """Retry failed transfer."""
        self.ensure_one()

        if self.state != 'failed':
            raise ValidationError(_("Only failed transfers can be retried"))

        # Reset to draft and process again
        self.write({'state': 'draft', 'error_code': False, 'error_message': False})
        return self.action_process_transfer()

    def action_cancel(self):
        """Cancel transfer."""
        self.ensure_one()

        if self.state not in ['draft', 'failed']:
            raise ValidationError(_("Only draft or failed transfers can be cancelled"))

        self.write({'state': 'cancelled'})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Transfer Cancelled'),
                'message': _('The transfer has been cancelled'),
                'type': 'info',
            }
        }

    def action_set_to_draft(self):
        """Set back to draft."""
        self.ensure_one()

        if self.state != 'cancelled':
            raise ValidationError(_("Only cancelled transfers can be set back to draft"))

        self.write({'state': 'draft'})


class BkashIntraTransferWizard(models.TransientModel):
    """Wizard for creating intra-account transfers."""
    _name = 'bkash.intra.transfer.wizard'
    _description = 'bKash Intra-Account Transfer Wizard'

    provider_id = fields.Many2one(
        'payment.provider',
        string="Provider",
        required=True,
        domain=[('code', '=', 'bkash')],
        default=lambda self: self.env['payment.provider'].search([('code', '=', 'bkash')], limit=1)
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
        help="Amount to transfer"
    )

    transfer_type = fields.Selection([
        ('Collection2Disbursement', 'Collection → Disbursement'),
        ('Disbursement2Collection', 'Disbursement → Collection'),
    ],
        string="Transfer Type",
        required=True,
        default='Collection2Disbursement',
        help="Direction of the transfer"
    )

    notes = fields.Text(
        string="Notes",
        help="Optional notes about this transfer"
    )

    def action_create_and_process_transfer(self):
        """Create transfer and process immediately."""
        self.ensure_one()

        # Create transfer record
        transfer = self.env['bkash.intra.transfer'].create({
            'provider_id': self.provider_id.id,
            'currency_id': self.currency_id.id,
            'amount': self.amount,
            'transfer_type': self.transfer_type,
            'notes': self.notes,
        })

        # Process transfer
        return transfer.action_process_transfer()
