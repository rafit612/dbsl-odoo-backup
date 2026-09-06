"""
shurjoPay IPN (Instant Payment Notification) Log Model

Stores IPN notifications from shurjoPay webhook.
"""

import logging
import json
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class ShurjopayIpnLog(models.Model):
    """Model to log shurjoPay IPN notifications."""
    _name = 'shurjopay.ipn.log'
    _description = 'shurjoPay IPN Notification Log'
    _order = 'create_date desc'

    name = fields.Char(
        string="IPN ID",
        required=True,
        default=lambda self: _('New'),
        readonly=True
    )

    transaction_id = fields.Many2one(
        'payment.transaction',
        string="Payment Transaction",
        help="Related Odoo payment transaction"
    )

    # shurjoPay Fields
    order_id = fields.Char(string="Order ID", index=True)
    sp_order_id = fields.Char(string="SP Order ID", index=True)
    transaction_status = fields.Char(string="Transaction Status")
    bank_status = fields.Char(string="Bank Status")
    method = fields.Char(string="Payment Method")

    amount = fields.Float(string="Amount")
    currency = fields.Char(string="Currency")

    # Customer Info
    customer_name = fields.Char(string="Customer Name")
    customer_email = fields.Char(string="Customer Email")
    customer_phone = fields.Char(string="Customer Phone")
    customer_address = fields.Char(string="Customer Address")
    customer_city = fields.Char(string="Customer City")

    # Bank Details
    bank_trx_id = fields.Char(string="Bank Transaction ID")
    transaction_time = fields.Datetime(string="Transaction Time")

    # Full Payload
    ipn_payload = fields.Text(
        string="Full IPN Payload",
        help="Complete JSON payload from shurjoPay webhook"
    )

    # Processing
    is_processed = fields.Boolean(
        string="Processed",
        default=False,
        help="Whether this IPN has been processed"
    )

    error_message = fields.Text(string="Error Message")

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to generate sequence."""
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('shurjopay.ipn.log') or _('New')
        return super().create(vals_list)

    @api.model
    def process_ipn_notification(self, data):
        """Process IPN notification from shurjoPay webhook."""
        from datetime import datetime

        _logger.info(f"shurjoPay IPN: Received notification: {data}")

        # Parse transaction time
        transaction_time = None
        if data.get('transaction_time'):
            try:
                transaction_time = datetime.strptime(data.get('transaction_time'), '%Y-%m-%d %H:%M:%S')
            except:
                pass

        # Create IPN log
        ipn_log = self.create({
            'order_id': data.get('order_id'),
            'sp_order_id': data.get('sp_order_id'),
            'transaction_status': data.get('transaction_status'),
            'bank_status': data.get('bank_status'),
            'method': data.get('method'),
            'amount': float(data.get('amount', 0)),
            'currency': data.get('currency'),
            'customer_name': data.get('customer_name'),
            'customer_email': data.get('customer_email'),
            'customer_phone': data.get('customer_phone'),
            'customer_address': data.get('customer_address'),
            'customer_city': data.get('customer_city'),
            'bank_trx_id': data.get('bank_trx_id'),
            'transaction_time': transaction_time,
            'ipn_payload': json.dumps(data, indent=2),
        })

        # Try to find and update transaction using order_id
        try:
            tx = self.env['payment.transaction'].sudo().search([
                ('reference', '=', data.get('order_id')),
                ('provider_code', '=', 'shurjopay')
            ], limit=1)

            if not tx:
                # Also try with shurjoPay order ID
                tx = self.env['payment.transaction'].sudo().search([
                    ('shurjopay_order_id', '=', data.get('id')),
                    ('provider_code', '=', 'shurjopay')
                ], limit=1)

            if tx:
                ipn_log.transaction_id = tx.id
                # Verify the transaction using shurjoPay API
                if tx._verify_shurjopay_transaction(data.get('order_id')):
                    ipn_log.is_processed = True
                    _logger.info(f"shurjoPay IPN: Processed for transaction {tx.reference}")
                else:
                    _logger.warning(f"shurjoPay IPN: Verification failed for transaction {tx.reference}")
            else:
                _logger.warning(f"shurjoPay IPN: No transaction found for order {data.get('order_id')}")

        except Exception as e:
            error_msg = f"Error processing IPN: {str(e)}"
            _logger.error(f"shurjoPay IPN: {error_msg}")
            ipn_log.error_message = error_msg

        return ipn_log

    def action_reprocess(self):
        """Reprocess IPN notification."""
        self.ensure_one()

        if self.ipn_payload:
            try:
                data = json.loads(self.ipn_payload)

                # Find transaction
                tx = self.env['payment.transaction'].sudo().search([
                    ('reference', '=', data.get('order_id')),
                    ('provider_code', '=', 'shurjopay')
                ], limit=1)

                if not tx:
                    tx = self.env['payment.transaction'].sudo().search([
                        ('shurjopay_order_id', '=', data.get('id')),
                        ('provider_code', '=', 'shurjopay')
                    ], limit=1)

                if tx:
                    # Verify transaction using API
                    if tx._verify_shurjopay_transaction(data.get('order_id')):
                        self.write({
                            'transaction_id': tx.id,
                            'is_processed': True,
                            'error_message': False,
                        })
                        return {
                            'type': 'ir.actions.client',
                            'tag': 'display_notification',
                            'params': {
                                'title': _('IPN Reprocessed'),
                                'message': _('IPN notification has been reprocessed successfully.'),
                                'type': 'success',
                            }
                        }
                    else:
                        raise Exception("Transaction verification failed")
                else:
                    raise Exception(f"No transaction found for order {data.get('order_id')}")

            except Exception as e:
                self.error_message = str(e)
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Reprocess Failed'),
                        'message': str(e),
                        'type': 'danger',
                    }
                }