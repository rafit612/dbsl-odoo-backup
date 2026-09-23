"""
bKash Transaction Search Model

Stores transaction search results and provides search functionality.
"""

import logging
import json
from datetime import datetime
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class BkashTransactionSearch(models.Model):
    """Model to store bKash transaction search results."""
    _name = 'bkash.transaction.search'
    _description = 'bKash Transaction Search'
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
        domain=[('code', '=', 'bkash')]
    )

    trx_id = fields.Char(
        string="bKash Transaction ID",
        required=True,
        help="bKash transaction ID to search (trxID)"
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

    # bKash Response Fields
    initiation_time = fields.Char(string="Initiation Time", readonly=True)
    completed_time = fields.Char(string="Completed Time", readonly=True)
    transaction_type = fields.Char(string="Transaction Type", readonly=True)
    transaction_status = fields.Char(string="Transaction Status", readonly=True)

    # Customer Details
    customer_msisdn = fields.Char(string="Customer Mobile", readonly=True)
    payer_account = fields.Char(string="Payer Account", readonly=True)
    payer_type = fields.Char(string="Payer Type", readonly=True)

    # Financial Details
    amount = fields.Float(string="Amount", readonly=True)
    currency = fields.Char(string="Currency", readonly=True)
    credited_amount = fields.Float(string="Credited Amount", readonly=True)
    service_fee = fields.Float(string="Service Fee", readonly=True)
    coupon_amount = fields.Float(string="Coupon Amount", readonly=True)
    merchant_share_amount = fields.Float(string="Merchant Share Amount", readonly=True)
    max_refundable_amount = fields.Float(string="Max Refundable Amount", readonly=True)

    # Organization Details
    organization_short_code = fields.Char(string="Organization Code", readonly=True)

    # Status Details
    status_code = fields.Char(string="Status Code", readonly=True)
    status_message = fields.Char(string="Status Message", readonly=True)

    # Full Response
    full_response = fields.Text(
        string="Full Response",
        readonly=True,
        help="Complete JSON response from bKash"
    )

    error_message = fields.Text(string="Error Message", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to generate sequence."""
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('bkash.transaction.search') or _('New')
        return super().create(vals_list)

    def action_search_transaction(self):
        """Search transaction on bKash."""
        self.ensure_one()

        try:
            provider = self.provider_id
            from odoo.addons.dbsl_payment_bkash.bkash.payment import BkashPaymentAPI

            api_client = BkashPaymentAPI(
                is_sandbox=provider.state == 'test',
                username=provider.bkash_username,
                password=provider.bkash_password,
                app_key=provider.bkash_app_key,
                app_secret=provider.bkash_app_secret
            )

            _logger.info(f"bKash: Searching transaction {self.trx_id}")

            # Make search request
            response = api_client.search_transaction(self.trx_id)

            _logger.info(f"bKash: Search response: {response}")

            # Check if successful
            if response.get('statusCode') == '0000':
                # Parse and store response
                self._process_search_response(response)

                # Try to link with existing transaction
                self._link_to_transaction()

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Transaction Found'),
                        'message': _('Transaction details retrieved successfully from bKash.'),
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                error_msg = response.get('statusMessage', 'Unknown error')
                _logger.error(f"bKash search error: {error_msg}")
                self.write({
                    'state': 'error',
                    'error_message': error_msg,
                    'status_code': response.get('statusCode'),
                    'full_response': json.dumps(response, indent=2),
                })
                raise ValidationError(_(error_msg))

        except Exception as e:
            error_msg = f"Error searching transaction: {str(e)}"
            _logger.error(f"bKash search error: {error_msg}")
            self.write({
                'state': 'error',
                'error_message': error_msg
            })
            raise ValidationError(_(error_msg))

    def _process_search_response(self, response):
        """Process and store search response."""
        # Update record with all fields from response
        self.write({
            'state': 'searched',
            'trx_id': response.get('trxID'),
            'initiation_time': response.get('initiationTime'),
            'completed_time': response.get('completedTime'),
            'transaction_type': response.get('transactionType'),
            'transaction_status': response.get('transactionStatus'),
            'customer_msisdn': response.get('customerMsisdn'),
            'payer_account': response.get('payerAccount'),
            'payer_type': response.get('payerType'),
            'amount': float(response.get('amount', 0)),
            'currency': response.get('currency'),
            'credited_amount': float(response.get('creditedAmount', 0)),
            'service_fee': float(response.get('serviceFee', 0)),
            'coupon_amount': float(response.get('couponAmount', 0)),
            'merchant_share_amount': float(response.get('merchantShareAmount', 0)),
            'max_refundable_amount': float(response.get('maxRefundableAmount', 0)),
            'organization_short_code': response.get('organizationShortCode'),
            'status_code': response.get('statusCode'),
            'status_message': response.get('statusMessage'),
            'full_response': json.dumps(response, indent=2),
            'error_message': False,
        })

    def _link_to_transaction(self):
        """Try to link this search with an existing payment transaction."""
        if not self.trx_id:
            return

        # Search for transaction by trxID
        transaction = self.env['payment.transaction'].search([
            ('bkash_trx_id', '=', self.trx_id),
            ('provider_code', '=', 'bkash')
        ], limit=1)

        if transaction:
            self.transaction_id = transaction.id
            _logger.info(f"Linked search record to transaction {transaction.reference}")

    def action_refund_transaction(self):
        """Direct refund of the bKash transaction without wizard."""
        self.ensure_one()

        if not self.transaction_id:
            raise ValidationError(_("Please link an Odoo transaction before creating a refund."))

        if self.state != 'searched':
            raise ValidationError(_("Transaction must be in 'Searched' state."))

        if self.max_refundable_amount <= 0:
            raise ValidationError(_("This transaction has no refundable amount."))

        try:
            from odoo.addons.dbsl_payment_bkash.bkash.refund import BkashRefundAPI

            provider = self.provider_id
            api_client = BkashRefundAPI(
                is_sandbox=provider.state == 'test',
                username=provider.bkash_username,
                password=provider.bkash_password,
                app_key=provider.bkash_app_key,
                app_secret=provider.bkash_app_secret
            )

            _logger.info(f"Processing refund for transaction {self.trx_id}, Amount: {self.max_refundable_amount}")

            response = api_client.refund_transaction(
                payment_id=self.transaction_id.bkash_payment_id,
                trx_id=self.trx_id,
                refund_amount=self.max_refundable_amount,
                sku='',
                reason='Full refund from transaction search'
            )

            if response.get('refundTransactionStatus') == 'Completed':
                self.env['bkash.refund'].create({
                    'transaction_id': self.transaction_id.id,
                    'refund_trx_id': response.get('refundTrxId'),
                    'original_trx_id': self.trx_id,
                    'amount': self.max_refundable_amount,
                    'currency_id': self.transaction_id.currency_id.id,
                    'reason': 'Full refund from transaction search',
                    'state': 'completed',
                    'completed_time': datetime.now(),
                })

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Refund Successful'),
                        'message': _('Refund TrxID: %s | Amount: %.2f BDT') % (
                            response.get('refundTrxId'),
                            self.max_refundable_amount
                        ),
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                error_msg = response.get('errorMessageEn', 'Unknown error')
                raise ValidationError(_(error_msg))

        except Exception as e:
            _logger.error(f"Refund error: {str(e)}")
            raise ValidationError(_("Refund failed: %s") % str(e))

    def action_create_manual_refund(self):
        """
        Create a manual refund for non-website transactions.
        This opens a manual refund form where Payment ID can be entered.
        """
        self.ensure_one()

        if self.state != 'searched':
            raise ValidationError(_("Please search the transaction first before creating a refund."))

        if self.transaction_status != 'Completed':
            raise ValidationError(_(
                "Only completed transactions can be refunded. Current status: %s"
            ) % self.transaction_status)

        if self.max_refundable_amount <= 0:
            raise ValidationError(_("This transaction has no refundable amount available."))

        # Create a manual refund record
        refund = self.env['bkash.refund'].create({
            'is_manual': True,
            'original_trx_id': self.trx_id,
            'transaction_id': self.transaction_id.id if self.transaction_id else False,
            'amount': self.max_refundable_amount,
            'currency_id': self.env.company.currency_id.id,
            'reason': '',  # User will fill this
            'sku': '',
            'state': 'draft',
        })

        # Open the refund form
        return {
            'type': 'ir.actions.act_window',
            'name': _('Create Manual Refund'),
            'res_model': 'bkash.refund',
            'view_mode': 'form',
            'res_id': refund.id,
            'target': 'current',
            'context': {
                'form_view_initial_mode': 'edit',
            }
        }

