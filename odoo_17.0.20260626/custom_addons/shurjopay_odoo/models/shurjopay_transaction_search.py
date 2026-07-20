"""
shurjoPay Transaction Search Model

Stores transaction search results and provides search functionality.
"""

import logging
import requests
import json
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class ShurjopayTransactionSearch(models.Model):
    """Model to store shurjoPay transaction search results."""
    _name = 'shurjopay.transaction.search'
    _description = 'shurjoPay Transaction Search'
    _order = 'search_date desc'

    name = fields.Char(
        string="Search ID",
        required=True,
        default=lambda self: _('New'),
        readonly=True
    )

    transaction_id = fields.Many2one(
        'payment.transaction',
        string="Odoo Transaction",
        help="Related Odoo payment transaction"
    )

    provider_id = fields.Many2one(
        'payment.provider',
        string="Provider",
        required=True,
        domain=[('code', '=', 'shurjopay')]
    )

    order_id = fields.Char(
        string="Order ID",
        required=True,
        help="Order ID to search (order_id from shurjoPay)"
    )

    search_date = fields.Datetime(
        string="Search Date",
        default=fields.Datetime.now,
        readonly=True
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('searched', 'Searched'),
        ('error', 'Error'),
    ],
        string="Status",
        default='draft',
        readonly=True
    )

    # shurjoPay Response Fields
    sp_order_id = fields.Char(string="SP Order ID", readonly=True)
    transaction_status = fields.Char(string="Transaction Status", readonly=True)
    bank_status = fields.Char(string="Bank Status", readonly=True)
    method = fields.Char(string="Payment Method", readonly=True)
    amount = fields.Float(string="Amount", readonly=True)
    currency = fields.Char(string="Currency", readonly=True)

    # Customer Details
    customer_name = fields.Char(string="Customer Name", readonly=True)
    customer_email = fields.Char(string="Customer Email", readonly=True)
    customer_phone = fields.Char(string="Customer Phone", readonly=True)
    customer_address = fields.Char(string="Customer Address", readonly=True)
    customer_city = fields.Char(string="Customer City", readonly=True)

    # Bank Details
    bank_trx_id = fields.Char(string="Bank Transaction ID", readonly=True)
    transaction_time = fields.Datetime(string="Transaction Time", readonly=True)

    # Full Response
    full_response = fields.Text(
        string="Full Response",
        readonly=True,
        help="Complete JSON response from shurjoPay"
    )

    error_message = fields.Text(string="Error Message", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to generate sequence."""
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('shurjopay.transaction.search') or _('New')
        return super().create(vals_list)

    def action_search_transaction(self):
        """Search transaction on shurjoPay."""
        self.ensure_one()

        try:
            provider = self.provider_id

            _logger.info(f"shurjoPay: Searching transaction {self.order_id}")

            # Use the verification API to search transaction
            if self.transaction_id:
                # If we have a transaction, use its verification method
                result = self.transaction_id._verify_shurjopay_transaction(self.order_id)
                if result:
                    # The verification already processes the transaction
                    # We need to get the updated data
                    self._process_search_from_transaction()
                else:
                    raise ValidationError(_("Transaction verification failed"))
            else:
                # Manual verification without transaction
                self._manual_verification(provider)

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Transaction Found'),
                    'message': _('Transaction details retrieved successfully from shurjoPay.'),
                    'type': 'success',
                    'sticky': False,
                }
            }

        except Exception as e:
            error_msg = f"Error searching transaction: {str(e)}"
            _logger.error(f"shurjoPay search error: {error_msg}")
            self.write({
                'state': 'error',
                'error_message': error_msg
            })
            raise ValidationError(_(error_msg))

    def _manual_verification(self, provider):
        """Manual verification without transaction record."""
        import requests

        try:
            verification_url = provider._get_shurjopay_verification_url()
            token = provider._get_shurjopay_token()

            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {token}'
            }

            payload = {
                'order_id': self.order_id
            }

            response = requests.post(
                verification_url,
                json=payload,
                headers=headers,
                timeout=30
            )

            response.raise_for_status()
            result = response.json()

            _logger.info(f"shurjoPay: Search response: {result}")

            # Process response
            self._process_search_response(result)

        except requests.exceptions.RequestException as e:
            error_msg = f"Failed to connect to shurjoPay: {str(e)}"
            _logger.error(f"shurjoPay search error: {error_msg}")
            raise ValidationError(_(error_msg))

    def _process_search_from_transaction(self):
        """Process search results from existing transaction."""
        self.ensure_one()

        if not self.transaction_id:
            return

        tx = self.transaction_id

        self.write({
            'state': 'searched',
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
            'full_response': f"Data retrieved from transaction {tx.reference}",
            'error_message': False,
        })

    def _process_search_response(self, response):
        """Process and store search response."""
        from datetime import datetime

        # Parse transaction time
        transaction_time = None
        if response and isinstance(response, list) and len(response) > 0:
            data = response[0]

            if data.get('transaction_time'):
                try:
                    transaction_time = datetime.strptime(data.get('transaction_time'), '%Y-%m-%d %H:%M:%S')
                except:
                    pass

            # Update record
            self.write({
                'state': 'searched',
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
                'full_response': json.dumps(response, indent=2),
                'error_message': False,
            })
        else:
            raise ValidationError(_("No transaction data found for the given order ID"))