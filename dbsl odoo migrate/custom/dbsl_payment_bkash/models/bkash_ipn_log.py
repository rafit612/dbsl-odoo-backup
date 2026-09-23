"""
bKash Instant Payment Notification (IPN) Log Model

Stores and manages webhook notification logs from bKash.
"""

import json
import logging
from datetime import datetime, timedelta
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class BkashIpnLog(models.Model):
    """
    Model for logging bKash Instant Payment Notifications (IPN).

    Stores all webhook notifications received from bKash including:
    - Subscription confirmations
    - Payment notifications
    - Coupon-associated transactions
    - Transaction status updates
    """
    _name = 'bkash.ipn.log'
    _description = 'bKash IPN Notification Log'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'
    _rec_name = 'message_id'

    # Core IPN Data
    message_id = fields.Char(
        string="Message ID",
        help="AWS SNS Message ID from the notification"
    )

    message_type = fields.Selection([
        ('SubscriptionConfirmation', 'Subscription Confirmation'),
        ('Notification', 'Payment Notification'),
        ('UnsubscribeConfirmation', 'Unsubscribe Confirmation'),
    ],
        string="Message Type",
        required=True,
        help="Type of AWS SNS message"
    )

    topic_arn = fields.Char(
        string="Topic ARN",
        help="AWS SNS Topic ARN"
    )

    # Payment Transaction Data
    trx_id = fields.Char(
        string="Transaction ID",
        help="bKash transaction ID from the notification"
    )

    transaction_status = fields.Selection([
        ('Completed', 'Completed'),
        ('Failed', 'Failed'),
        ('Cancelled', 'Cancelled'),
        ('Initiated', 'Initiated'),
        ('Pending', 'Pending'),
    ],
        string="Transaction Status",
        help="Status of the transaction from bKash"
    )

    transaction_type = fields.Char(
        string="Transaction Type",
        help="bKash transaction type code (e.g., 10002294 for API payment)"
    )

    transaction_channel = fields.Char(
        string="Transaction Channel",
        compute='_compute_transaction_channel',
        store=True,
        help="Human-readable transaction channel"
    )

    # Financial Data
    amount = fields.Monetary(
        string="Transaction Amount",
        currency_field='currency_id',
        help="Transaction amount from bKash"
    )

    coupon_amount = fields.Monetary(
        string="Coupon Amount",
        currency_field='currency_id',
        help="Coupon discount amount (if applicable)"
    )

    merchant_share_amount = fields.Monetary(
        string="Merchant Share Amount",
        currency_field='currency_id',
        help="Merchant's share of coupon (if applicable)"
    )

    sale_amount = fields.Monetary(
        string="Sale Amount",
        currency_field='currency_id',
        help="Actual payment amount before coupon"
    )

    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env['res.currency'].search([('name', '=', 'BDT')], limit=1),
    )

    # Customer Data
    debit_msisdn = fields.Char(
        string="Customer Phone",
        help="Customer's bKash wallet number"
    )

    credit_organization_name = fields.Char(
        string="Credit Organization",
        help="Merchant organization name"
    )

    credit_short_code = fields.Char(
        string="Credit Short Code",
        help="Merchant short code"
    )

    # Reference Data
    transaction_reference = fields.Char(
        string="Transaction Reference",
        help="User-provided reference from payment"
    )

    merchant_invoice_number = fields.Char(
        string="Merchant Invoice Number",
        help="Merchant invoice/order number"
    )

    # Related Transaction
    payment_transaction_id = fields.Many2one(
        'payment.transaction',
        string="Payment Transaction",
        help="Related Odoo payment transaction"
    )

    # Processing Status
    processing_status = fields.Selection([
        ('pending', 'Pending'),
        ('processed', 'Processed'),
        ('failed', 'Failed'),
        ('ignored', 'Ignored'),
    ],
        string="Processing Status",
        default='pending',
        required=True,
        help="Status of processing this IPN in Odoo"
    )

    processing_notes = fields.Text(
        string="Processing Notes",
        help="Notes about processing this IPN"
    )

    # Raw Data Storage
    raw_message = fields.Text(
        string="Raw Message",
        help="Raw JSON message from bKash"
    )

    raw_headers = fields.Text(
        string="Raw Headers",
        help="Raw HTTP headers from the webhook"
    )

    # AWS SNS Data
    signature = fields.Text(
        string="Signature",
        help="AWS SNS signature for verification"
    )

    signature_version = fields.Char(
        string="Signature Version",
        help="AWS SNS signature version"
    )

    signing_cert_url = fields.Char(
        string="Signing Certificate URL",
        help="AWS SNS signing certificate URL"
    )

    timestamp = fields.Datetime(
        string="SNS Timestamp",
        help="Timestamp from AWS SNS"
    )

    subscribe_url = fields.Char(
        string="Subscribe URL",
        help="URL for subscription confirmation"
    )

    unsubscribe_url = fields.Char(
        string="Unsubscribe URL",
        help="URL for unsubscription"
    )

    # Verification Status
    signature_verified = fields.Boolean(
        string="Signature Verified",
        default=False,
        help="Whether the AWS SNS signature was verified"
    )

    verification_error = fields.Text(
        string="Verification Error",
        help="Error message if signature verification failed"
    )

    @api.depends('transaction_type')
    def _compute_transaction_channel(self):
        """Compute human-readable transaction channel from type code."""
        # Transaction type mapping from the PDF
        TRANSACTION_TYPES = {
            '10002294': 'Payment via API',
            '10003126': 'Payment via QR',
            '10002175': 'Payment via USSD',
            '10002809': 'Redeem Voucher',
            '10002264': 'M2M Transfer via API',
            '10003209': 'M2M Transfer via QR',
            '10002177': 'M2M Transfer via USSD',
            '10003476': 'Payment via Bank',
            '10003237': 'B2B Collection Wallet to Merchant Plus (BC2M)',
            '10003236': 'Distributor to B2B Collection Wallet Transfer via USSD (D2BC)',
            '10004036': 'DSO to Merchant Plus-B2BC via API',
            '1003': 'General Payment',  # From sample in PDF
        }

        for record in self:
            record.transaction_channel = TRANSACTION_TYPES.get(
                record.transaction_type,
                f'Unknown ({record.transaction_type})' if record.transaction_type else 'Not Specified'
            )

    @api.model
    def create_from_webhook(self, headers, raw_data):
        """
        Create IPN log from webhook data.

        Args:
            headers: HTTP headers from the webhook
            raw_data: Raw POST data from bKash

        Returns:
            dict: Result of IPN creation and processing
        """
        try:
            # Parse the raw data
            webhook_data = json.loads(raw_data) if isinstance(raw_data, str) else raw_data

            # Extract message type
            message_type = (
                headers.get('x-amz-sns-message-type') or
                webhook_data.get('Type', 'Notification')
            )

            # Create base IPN record
            ipn_data = {
                'message_id': webhook_data.get('MessageId'),
                'message_type': message_type,
                'topic_arn': webhook_data.get('TopicArn'),
                'raw_message': json.dumps(webhook_data, indent=2),
                'raw_headers': json.dumps(dict(headers), indent=2),
                'signature': webhook_data.get('Signature'),
                'signature_version': webhook_data.get('SignatureVersion'),
                'signing_cert_url': webhook_data.get('SigningCertURL'),
                'subscribe_url': webhook_data.get('SubscribeURL'),
                'unsubscribe_url': webhook_data.get('UnsubscribeURL'),
            }

            # Parse timestamp
            if webhook_data.get('Timestamp'):
                try:
                    ipn_data['timestamp'] = datetime.fromisoformat(
                        webhook_data['Timestamp'].replace('Z', '+00:00')
                    )
                except ValueError:
                    pass

            # Process payment notification data
            if message_type == 'Notification':
                message_data = webhook_data.get('Message')
                if message_data:
                    if isinstance(message_data, str):
                        payment_data = json.loads(message_data)
                    else:
                        payment_data = message_data

                    ipn_data.update({
                        'trx_id': payment_data.get('trxID'),
                        'transaction_status': payment_data.get('transactionStatus'),
                        'transaction_type': payment_data.get('transactionType'),
                        'amount': float(payment_data.get('amount', 0)),
                        'coupon_amount': float(payment_data.get('couponAmount', 0)),
                        'merchant_share_amount': float(payment_data.get('merchantShareAmount', 0)),
                        'sale_amount': float(payment_data.get('saleAmount', 0)),
                        'debit_msisdn': payment_data.get('debitMSISDN'),
                        'credit_organization_name': payment_data.get('creditOrganizationName'),
                        'credit_short_code': payment_data.get('creditShortCode'),
                        'transaction_reference': payment_data.get('transactionReference'),
                        'merchant_invoice_number': payment_data.get('merchantInvoiceNumber'),
                    })

            # Create the IPN record
            ipn_record = self.create(ipn_data)

            # Try to process the IPN
            processing_result = ipn_record._process_ipn()

            _logger.info(f"IPN log created: {ipn_record.id} - {message_type}")

            return {
                'success': True,
                'ipn_id': ipn_record.id,
                'processing_result': processing_result,
            }

        except Exception as e:
            error_msg = f"Failed to create IPN log: {str(e)}"
            _logger.error(error_msg)

            # Try to create a minimal record for debugging
            try:
                ipn_record = self.create({
                    'message_type': 'Notification',
                    'raw_message': raw_data if isinstance(raw_data, str) else str(raw_data),
                    'raw_headers': json.dumps(dict(headers), indent=2),
                    'processing_status': 'failed',
                    'processing_notes': error_msg,
                })
                return {
                    'success': False,
                    'error': error_msg,
                    'ipn_id': ipn_record.id,
                }
            except Exception:
                return {
                    'success': False,
                    'error': error_msg,
                }

    def _process_ipn(self):
        """
        Process the IPN notification.

        Returns:
            dict: Processing result
        """
        self.ensure_one()

        try:
            if self.message_type == 'SubscriptionConfirmation':
                return self._process_subscription_confirmation()
            elif self.message_type == 'Notification':
                return self._process_payment_notification()
            else:
                self.write({
                    'processing_status': 'ignored',
                    'processing_notes': f'Message type {self.message_type} ignored',
                })
                return {'success': True, 'action': 'ignored'}

        except Exception as e:
            error_msg = str(e)
            self.write({
                'processing_status': 'failed',
                'processing_notes': f'Processing failed: {error_msg}',
            })
            _logger.error(f"IPN processing failed for {self.id}: {error_msg}")
            return {'success': False, 'error': error_msg}

    def _process_subscription_confirmation(self):
        """Process subscription confirmation IPN."""
        self.write({
            'processing_status': 'processed',
            'processing_notes': 'Subscription confirmation logged',
        })
        return {'success': True, 'action': 'subscription_confirmed'}

    def _process_payment_notification(self):
        """Process payment notification IPN."""
        # Try to find related transaction
        transaction = None

        if self.merchant_invoice_number:
            transaction = self.env['payment.transaction'].search([
                ('reference', '=', self.merchant_invoice_number),
                ('provider_code', '=', 'bkash'),
            ], limit=1)

        if not transaction and self.trx_id:
            transaction = self.env['payment.transaction'].search([
                ('bkash_trx_id', '=', self.trx_id),
                ('provider_code', '=', 'bkash'),
            ], limit=1)

        if transaction:
            self.payment_transaction_id = transaction.id

            # Update transaction status based on IPN
            if self.transaction_status == 'Completed':
                if transaction.state != 'done':
                    transaction._set_done()

                # Update agreement usage if applicable
                if transaction.bkash_agreement_id:
                    transaction.bkash_agreement_id.record_usage(self.amount or 0)

            elif self.transaction_status in ['Failed', 'Cancelled']:
                if transaction.state not in ['error', 'cancel']:
                    transaction._set_error(f'Payment {self.transaction_status.lower()} (IPN)')

            self.write({
                'processing_status': 'processed',
                'processing_notes': f'Transaction {transaction.reference} updated to {self.transaction_status}',
            })

            return {
                'success': True,
                'action': 'transaction_updated',
                'transaction_id': transaction.id,
            }
        else:
            self.write({
                'processing_status': 'failed',
                'processing_notes': f'No transaction found for invoice {self.merchant_invoice_number} or trxID {self.trx_id}',
            })

            return {
                'success': False,
                'error': 'Transaction not found',
            }

    def action_reprocess_ipn(self):
        """Manually reprocess this IPN."""
        self.ensure_one()

        if self.processing_status == 'processed':
            raise ValidationError(_("This IPN has already been processed successfully."))

        result = self._process_ipn()

        if result['success']:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('IPN Reprocessed'),
                    'message': _('IPN was reprocessed successfully'),
                    'type': 'success',
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('IPN Reprocessing Failed'),
                    'message': _('IPN reprocessing failed: %s') % result.get('error', 'Unknown error'),
                    'type': 'danger',
                }
            }

    def action_mark_as_ignored(self):
        """Mark this IPN as ignored."""
        self.ensure_one()
        self.write({
            'processing_status': 'ignored',
            'processing_notes': 'Manually marked as ignored',
        })

    @api.model
    def cleanup_old_logs(self):
        """Cleanup old IPN logs (to be called by cron)."""
        # Delete processed logs older than 90 days
        ninety_days_ago = datetime.now() - timedelta(days=90)

        old_logs = self.search([
            ('processing_status', '=', 'processed'),
            ('create_date', '<', ninety_days_ago),
        ])

        count = len(old_logs)
        old_logs.unlink()

        _logger.info(f"Cleaned up {count} old IPN log records")

    def action_view_transaction(self):
        """View related payment transaction."""
        self.ensure_one()
        if not self.payment_transaction_id:
            raise ValidationError(_("No related transaction found."))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Payment Transaction'),
            'res_model': 'payment.transaction',
            'view_mode': 'form',
            'res_id': self.payment_transaction_id.id,
            'target': 'current',
        }

    def action_view_raw_data(self):
        """View raw IPN data in a popup."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Raw IPN Data'),
            'res_model': 'bkash.ipn.log',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
            'context': {'form_view_initial_mode': 'readonly'},
        }