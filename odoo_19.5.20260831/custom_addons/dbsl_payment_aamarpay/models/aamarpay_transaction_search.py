"""
aamarPay Transaction Search Model

Stores transaction search results and provides search functionality.
"""

import logging
import requests
import json
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class AamarpayTransactionSearch(models.Model):
    """Model to store aamarPay transaction search results."""
    _name = 'aamarpay.transaction.search'
    _description = 'aamarPay Transaction Search'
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
        domain=[('code', '=', 'aamarpay')]
    )

    merchant_txn_id = fields.Char(
        string="Merchant Transaction ID",
        required=True,
        help="Merchant transaction ID to search (mer_txnid)"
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

    # aamarPay Response Fields
    pg_txnid = fields.Char(string="aamarPay Transaction ID", readonly=True)
    pay_status = fields.Char(string="Payment Status", readonly=True)
    status_code = fields.Char(string="Status Code", readonly=True)
    status_title = fields.Char(string="Status Title", readonly=True)
    amount = fields.Float(string="Amount", readonly=True)
    currency = fields.Char(string="Currency", readonly=True)
    payment_type = fields.Char(string="Payment Type", readonly=True)
    payment_processor = fields.Char(string="Payment Processor", readonly=True)
    bank_trxid = fields.Char(string="Bank Transaction ID", readonly=True)
    cardnumber = fields.Char(string="Card Number", readonly=True)
    approval_code = fields.Char(string="Approval Code", readonly=True)

    # Customer Details
    cus_name = fields.Char(string="Customer Name", readonly=True)
    cus_email = fields.Char(string="Customer Email", readonly=True)
    cus_phone = fields.Char(string="Customer Phone", readonly=True)

    # Financial Details
    rec_amount = fields.Float(string="Received Amount", readonly=True)
    processing_charge = fields.Float(string="Processing Charge", readonly=True)
    processing_ratio = fields.Float(string="Processing Ratio %", readonly=True)

    # Dates
    transaction_date = fields.Datetime(string="Transaction Date", readonly=True)
    processed_date = fields.Datetime(string="Processed Date", readonly=True)

    # Full Response
    full_response = fields.Text(
        string="Full Response",
        readonly=True,
        help="Complete JSON response from aamarPay"
    )

    error_message = fields.Text(string="Error Message", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to generate sequence."""
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('aamarpay.transaction.search') or _('New')
        return super().create(vals_list)

    def action_search_transaction(self):
        """Search transaction on aamarPay."""
        self.ensure_one()

        try:
            provider = self.provider_id

            # Prepare search parameters
            search_url = provider._get_aamarpay_search_url()

            params = {
                'request_id': self.merchant_txn_id,
                'store_id': provider.aamarpay_store_id,
                'signature_key': provider.aamarpay_signature_key,
                'type': 'json'
            }

            _logger.info(f"aamarPay: Searching transaction {self.merchant_txn_id}")

            # Make GET request
            response = requests.get(search_url, params=params, timeout=30)
            response.raise_for_status()
            result = response.json()

            _logger.info(f"aamarPay: Search response: {result}")

            # Parse response
            self._process_search_response(result)

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Transaction Found'),
                    'message': _('Transaction details retrieved successfully from aamarPay.'),
                    'type': 'success',
                    'sticky': False,
                }
            }

        except requests.exceptions.RequestException as e:
            error_msg = f"Failed to connect to aamarPay: {str(e)}"
            _logger.error(f"aamarPay search error: {error_msg}")
            self.write({
                'state': 'error',
                'error_message': error_msg
            })
            raise ValidationError(_(error_msg))

        except Exception as e:
            error_msg = f"Error searching transaction: {str(e)}"
            _logger.error(f"aamarPay search error: {error_msg}")
            self.write({
                'state': 'error',
                'error_message': error_msg
            })
            raise ValidationError(_(error_msg))

    def _process_search_response(self, response):
        """Process and store search response."""
        from datetime import datetime

        # Parse dates
        transaction_date = None
        if response.get('date'):
            try:
                transaction_date = datetime.strptime(response.get('date'), '%Y-%m-%d %H:%M:%S')
            except:
                pass

        processed_date = None
        if response.get('date_processed'):
            try:
                processed_date = datetime.strptime(response.get('date_processed'), '%Y-%m-%d %H:%M:%S')
            except:
                pass

        # Update record
        self.write({
            'state': 'searched',
            'pg_txnid': response.get('pg_txnid'),
            'pay_status': response.get('pay_status'),
            'status_code': response.get('status_code'),
            'status_title': response.get('status_title'),
            'amount': float(response.get('amount', 0)),
            'currency': response.get('currency'),
            'payment_type': response.get('payment_type'),
            'payment_processor': response.get('payment_processor'),
            'bank_trxid': response.get('bank_trxid'),
            'cardnumber': response.get('cardnumber'),
            'approval_code': response.get('approval_code'),
            'cus_name': response.get('cus_name'),
            'cus_email': response.get('cus_email'),
            'cus_phone': response.get('cus_phone'),
            'rec_amount': float(response.get('rec_amount', 0)),
            'processing_charge': float(response.get('processing_charge', 0)),
            'processing_ratio': float(response.get('processing_ratio', 0)),
            'transaction_date': transaction_date,
            'processed_date': processed_date,
            'full_response': json.dumps(response, indent=2),
            'error_message': False,
        })
