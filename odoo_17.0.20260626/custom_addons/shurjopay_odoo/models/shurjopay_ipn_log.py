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
        """Process IPN notification from shurjoPay webhook.

        Per shurjoPay's own reference implementations (Django/Node/PHP plugins), the IPN
        ping typically carries only the shurjoPay order id (as 'order_id', occasionally
        'sp_order_id') and not the full transaction payload. The authoritative data must
        always be fetched via the Verify Payment Transaction API, never trusted from the
        IPN body directly.
        """
        from datetime import datetime

        _logger.info(f"shurjoPay IPN: Received notification: {data}")

        # The shurjoPay payment id may arrive under either key depending on integration.
        sp_order_id = data.get('order_id') or data.get('sp_order_id')

        # Parse transaction time, if present in the (possibly sparse) IPN payload
        transaction_time = None
        if data.get('transaction_time'):
            try:
                transaction_time = datetime.strptime(data.get('transaction_time'), '%Y-%m-%d %H:%M:%S')
            except:
                pass

        # Create IPN log with whatever was actually received
        ipn_log = self.create({
            'order_id': data.get('order_id'),
            'sp_order_id': data.get('sp_order_id') or sp_order_id,
            'transaction_status': data.get('transaction_status'),
            'bank_status': data.get('bank_status'),
            'method': data.get('method'),
            'amount': float(data.get('amount', 0)) if data.get('amount') else 0.0,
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

        # Find the transaction using the shurjoPay payment id (sp_order_id)
        try:
            tx = self.env['payment.transaction']
            if sp_order_id:
                tx = tx.sudo().search([
                    ('shurjopay_sp_order_id', '=', sp_order_id),
                    ('provider_code', '=', 'shurjopay')
                ], limit=1)

            if not tx and data.get('id'):
                # Fall back to the internal numeric id (only set after a prior verification)
                tx = self.env['payment.transaction'].sudo().search([
                    ('shurjopay_order_id', '=', data.get('id')),
                    ('provider_code', '=', 'shurjopay')
                ], limit=1)

            if tx:
                ipn_log.transaction_id = tx.id
                # Always re-verify against the API; never trust the IPN body as-is.
                if tx._verify_shurjopay_transaction(sp_order_id):
                    ipn_log.is_processed = True
                    # Refresh the log with the now-verified, authoritative data.
                    ipn_log.write({
                        'sp_order_id': tx.shurjopay_sp_order_id,
                        'transaction_status': tx.shurjopay_transaction_status,
                        'bank_status': tx.shurjopay_bank_status,
                        'method': tx.shurjopay_method,
                        'amount': tx.shurjopay_amount,
                        'currency': tx.shurjopay_currency,
                        'customer_name': tx.shurjopay_customer_name,
                        'customer_email': tx.shurjopay_customer_email,
                        'customer_phone': tx.shurjopay_customer_phone,
                        'customer_address': tx.shurjopay_customer_address,
                        'customer_city': tx.shurjopay_customer_city,
                        'bank_trx_id': tx.shurjopay_bank_trx_id,
                        'transaction_time': tx.shurjopay_transaction_time,
                    })
                    _logger.info(f"shurjoPay IPN: Processed for transaction {tx.reference}")
                else:
                    _logger.warning(f"shurjoPay IPN: Verification failed for transaction {tx.reference}")
            else:
                _logger.warning(f"shurjoPay IPN: No transaction found for order {sp_order_id}")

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
                sp_order_id = data.get('order_id') or data.get('sp_order_id')

                # Find transaction by the shurjoPay payment id
                tx = self.env['payment.transaction']
                if sp_order_id:
                    tx = tx.sudo().search([
                        ('shurjopay_sp_order_id', '=', sp_order_id),
                        ('provider_code', '=', 'shurjopay')
                    ], limit=1)

                if not tx and data.get('id'):
                    tx = self.env['payment.transaction'].sudo().search([
                        ('shurjopay_order_id', '=', data.get('id')),
                        ('provider_code', '=', 'shurjopay')
                    ], limit=1)

                if tx:
                    # Verify transaction using API
                    if tx._verify_shurjopay_transaction(sp_order_id):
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