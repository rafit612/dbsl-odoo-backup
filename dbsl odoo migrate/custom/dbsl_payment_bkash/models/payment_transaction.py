"""
bKash Payment Transaction Model

Enhanced payment transaction handling for bKash with multi-mode support.
"""

import logging
from datetime import datetime
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError
from odoo.addons.payment import utils as payment_utils

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    """Enhanced payment transaction model with bKash multi-mode support."""
    _inherit = 'payment.transaction'

    # bKash Specific Fields
    bkash_payment_mode = fields.Selection([
        ('0000', 'Agreement Creation'),
        ('0001', 'Tokenized Payment'),
        ('0011', 'Checkout Payment'),
    ],
        string="bKash Payment Mode",
        help="Payment mode used for this bKash transaction"
    )

    bkash_agreement_id = fields.Many2one(
        'bkash.agreement',
        string="bKash Agreement",
        help="Customer agreement used for tokenized payments"
    )

    bkash_trx_id = fields.Char(
        string="bKash Transaction ID",
        help="Unique transaction ID from bKash (different from payment ID)"
    )

    bkash_payment_id = fields.Char(
        string="bKash Payment ID",
        help="Payment ID from bKash (used for API calls)"
    )

    bkash_customer_msisdn = fields.Char(
        string="Customer Phone",
        help="Customer's bKash wallet number"
    )

    bkash_payment_url = fields.Char(
        string="bKash Payment URL",
        help="URL where customer completes the payment"
    )

    bkash_callback_urls = fields.Text(
        string="Callback URLs",
        help="JSON data of callback URLs from bKash"
    )

    # Enhanced tracking
    bkash_create_time = fields.Datetime(
        string="bKash Create Time",
        help="When the payment was created in bKash"
    )

    bkash_execute_time = fields.Datetime(
        string="bKash Execute Time",
        help="When the payment was executed in bKash"
    )

    bkash_verification_status = fields.Selection([
        ('incomplete', 'Incomplete'),
        ('complete', 'Complete'),
    ],
        string="Verification Status",
        help="Customer verification status in bKash"
    )

    # Error handling
    bkash_error_code = fields.Char(
        string="bKash Error Code",
        help="Error code from bKash if payment failed"
    )

    bkash_error_message = fields.Char(
        string="bKash Error Message",
        help="Error message from bKash if payment failed"
    )

    # Refund tracking
    bkash_refund_ids = fields.One2many(
        'bkash.refund',
        'transaction_id',
        string="bKash Refunds",
        help="Refunds processed for this transaction"
    )

    bkash_refunded_amount = fields.Monetary(
        string="Refunded Amount",
        currency_field='currency_id',
        compute='_compute_bkash_refunded_amount',
        help="Total amount refunded through bKash"
    )

    bkash_refundable_amount = fields.Monetary(
        string="Refundable Amount",
        currency_field='currency_id',
        compute='_compute_bkash_refundable_amount',
        help="Amount available for refund"
    )

    @api.depends('bkash_refund_ids.amount')
    def _compute_bkash_refunded_amount(self):
        """Compute total refunded amount."""
        for transaction in self:
            if transaction.provider_code == 'bkash':
                completed_refunds = transaction.bkash_refund_ids.filtered(
                    lambda r: r.state == 'completed'
                )
                transaction.bkash_refunded_amount = sum(completed_refunds.mapped('amount'))
            else:
                transaction.bkash_refunded_amount = 0.0

    @api.depends('amount', 'bkash_refunded_amount')
    def _compute_bkash_refundable_amount(self):
        """Compute refundable amount."""
        for transaction in self:
            if transaction.provider_code == 'bkash':
                transaction.bkash_refundable_amount = transaction.amount - transaction.bkash_refunded_amount
            else:
                transaction.bkash_refundable_amount = 0.0

    @api.model
    def _compute_reference(self, provider_code, prefix=None, separator='-', **kwargs):
        """Override to ensure bKash reference requirements."""
        if provider_code == 'bkash':
            # bKash requires alphanumeric characters and/or '-' and '_' only
            prefix = payment_utils.singularize_reference_prefix(prefix='bk')

        return super()._compute_reference(provider_code, prefix=prefix, separator=separator, **kwargs)

    def _get_specific_rendering_values(self, processing_values):
        """Override to return bKash-specific processing values."""
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'bkash':
            return res

        provider = self.provider_id
        _logger.info(f"bKash: Getting rendering values for transaction {self.reference}")
        _logger.info(f"bKash: Redirect form view ID: {provider.redirect_form_view_id}")

        # Determine payment mode based on provider configuration and customer history
        payment_mode = self._determine_bkash_payment_mode()

        try:
            if payment_mode == '0000':
                # Agreement creation mode
                rendering_values = self._create_bkash_agreement(provider)
            elif payment_mode == '0001':
                # Tokenized payment mode
                rendering_values = self._create_bkash_tokenized_payment(provider)
            else:
                # Checkout payment mode (0011)
                rendering_values = self._create_bkash_checkout_payment(provider)

            self.bkash_payment_mode = payment_mode
            _logger.info(f"bKash: Rendering values: {rendering_values}")
            return rendering_values

        except Exception as e:
            _logger.error(f"bKash payment creation failed: {str(e)}")
            raise ValidationError(_("bKash payment initialization failed: %s") % str(e))

    def _determine_bkash_payment_mode(self):
        """Determine the appropriate bKash payment mode for this transaction."""
        provider = self.provider_id

        if provider.bkash_payment_mode == 'checkout':
            return '0011'
        elif provider.bkash_payment_mode == 'tokenized':
            # Check if customer has an active agreement
            agreement = self._get_customer_bkash_agreement()
            if agreement:
                return '0001'
            else:
                # Need to create agreement first
                return '0000'
        elif provider.bkash_payment_mode == 'auto':
            # Auto mode: use tokenized if agreement exists, otherwise checkout
            agreement = self._get_customer_bkash_agreement()
            if agreement:
                return '0001'
            else:
                return '0011'
        else:  # 'both'
            # Let customer choose (default to checkout for now)
            return '0011'

    def _get_customer_bkash_agreement(self):
        """Get active bKash agreement for the customer."""
        if not self.partner_id:
            return None

        agreement = self.env['bkash.agreement'].search([
            ('partner_id', '=', self.partner_id.id),
            ('provider_id', '=', self.provider_id.id),
            ('state', '=', 'active'),
        ], limit=1, order='last_used_time desc')

        return agreement

    def _create_bkash_agreement(self, provider):
        """Create bKash agreement for customer."""
        from odoo.addons.dbsl_payment_bkash.bkash.agreement import BkashAgreementAPI

        api_client = BkashAgreementAPI(
            is_sandbox=provider.state == 'test',
            username=provider.bkash_username,
            password=provider.bkash_password,
            app_key=provider.bkash_app_key,
            app_secret=provider.bkash_app_secret
        )

        urls = provider._get_bkash_urls()
        # Use the full success URL as callback (bKash will use this base for success/fail/cancel)
        callback_url = urls['success_url']

        response = api_client.create_agreement(
            payer_reference=self.partner_id.phone or '',
            callback_url=callback_url,
            amount=self.amount,
            currency=self.currency_id.name,
            merchant_invoice_number=self.reference
        )

        if response.get('statusCode') == '0000':
            self.write({
                'bkash_payment_id': response.get('paymentID'),
                'bkash_payment_url': response.get('bkashURL'),
                'bkash_callback_urls': str(response.get('callbackURL', {})),
                'bkash_create_time': datetime.now(),
            })

            return {
                'api_url': response.get('bkashURL'),
                'payment_id': response.get('paymentID'),
            }
        else:
            raise ValidationError(
                _("bKash agreement creation failed: %s") % response.get('statusMessage', 'Unknown error')
            )

    def _create_bkash_tokenized_payment(self, provider):
        """Create bKash tokenized payment using existing agreement."""
        agreement = self._get_customer_bkash_agreement()
        if not agreement:
            raise ValidationError(_("No active bKash agreement found for customer"))

        from odoo.addons.dbsl_payment_bkash.bkash.payment import BkashPaymentAPI

        api_client = BkashPaymentAPI(
            is_sandbox=provider.state == 'test',
            username=provider.bkash_username,
            password=provider.bkash_password,
            app_key=provider.bkash_app_key,
            app_secret=provider.bkash_app_secret
        )

        urls = provider._get_bkash_urls()
        # Use the full success URL as callback (bKash will use this base for success/fail/cancel)
        callback_url = urls['success_url']

        response = api_client.create_tokenized_payment(
            agreement_id=agreement.agreement_id,
            amount=self.amount,
            currency=self.currency_id.name,
            merchant_invoice_number=self.reference,
            payer_reference=self.partner_id.phone or '',
            callback_url=callback_url
        )

        if response.get('statusCode') == '0000':
            self.write({
                'bkash_agreement_id': agreement.id,
                'bkash_payment_id': response.get('paymentID'),
                'bkash_payment_url': response.get('bkashURL'),
                'bkash_callback_urls': str(response.get('callbackURL', {})),
                'bkash_create_time': datetime.now(),
            })

            return {
                'api_url': response.get('bkashURL'),
                'payment_id': response.get('paymentID'),
                'agreement_id': agreement.agreement_id,
            }
        else:
            raise ValidationError(
                _("bKash tokenized payment creation failed: %s") % response.get('statusMessage', 'Unknown error')
            )

    def _create_bkash_checkout_payment(self, provider):
        """Create bKash checkout payment."""
        from odoo.addons.dbsl_payment_bkash.bkash.payment import BkashPaymentAPI

        api_client = BkashPaymentAPI(
            is_sandbox=provider.state == 'test',
            username=provider.bkash_username,
            password=provider.bkash_password,
            app_key=provider.bkash_app_key,
            app_secret=provider.bkash_app_secret
        )

        urls = provider._get_bkash_urls()
        # Use the full success URL as callback (bKash will use this base for success/fail/cancel)
        callback_url = urls['success_url']

        # Use phone number as payer reference, fallback to invoice number if no phone
        payer_ref = self.partner_id.phone or self.reference or ''

        response = api_client.create_checkout_payment(
            amount=self.amount,
            currency=self.currency_id.name,
            merchant_invoice_number=self.reference,
            payer_reference=payer_ref,
            callback_url=callback_url
        )

        if response.get('statusCode') == '0000':
            self.write({
                'bkash_payment_id': response.get('paymentID'),
                'bkash_payment_url': response.get('bkashURL'),
                'bkash_callback_urls': str(response.get('callbackURL', {})),
                'bkash_create_time': datetime.now(),
            })

            return {
                'api_url': response.get('bkashURL'),
                'payment_id': response.get('paymentID'),
            }
        else:
            raise ValidationError(
                _("bKash checkout payment creation failed: %s") % response.get('statusMessage', 'Unknown error')
            )

    def _get_tx_from_notification_data(self, provider_code, notification_data):
        """Find transaction based on bKash notification data."""
        if provider_code != 'bkash':
            # Only call super() for non-bKash transactions
            return super()._get_tx_from_notification_data(provider_code, notification_data)

        # For bKash, directly search without calling super() to avoid conflicts
        payment_id = notification_data.get('paymentID')
        reference = notification_data.get('tran_id')

        tx = None
        if payment_id:
            tx = self.search([
                ('bkash_payment_id', '=', payment_id),
                ('provider_code', '=', 'bkash')
            ], limit=1)

        if not tx and reference:
            tx = self.search([
                ('reference', '=', reference),
                ('provider_code', '=', 'bkash')
            ], limit=1)

        if not tx:
            raise ValidationError(
                _("No bKash transaction found for payment ID: %s") % payment_id
            )

        return tx

    def _process_notification_data(self, notification_data):
        """Process bKash notification data."""
        if self.provider_code != 'bkash':
            # Only call super() for non-bKash transactions
            super()._process_notification_data(notification_data)
            return

        _logger.info(f"Processing bKash notification for transaction {self.reference}")

        # Update bKash specific fields
        self.bkash_trx_id = notification_data.get('trxID')
        self.bkash_customer_msisdn = notification_data.get('customerMsisdn')
        self.bkash_verification_status = notification_data.get('verificationStatus', 'incomplete')

        # Validate transaction with bKash
        try:
            from odoo.addons.dbsl_payment_bkash.bkash.payment import BkashPaymentAPI

            api_client = BkashPaymentAPI(
                is_sandbox=self.provider_id.state == 'test',
                username=self.provider_id.bkash_username,
                password=self.provider_id.bkash_password,
                app_key=self.provider_id.bkash_app_key,
                app_secret=self.provider_id.bkash_app_secret
            )

            # Execute payment to finalize
            if self.bkash_payment_mode in ['0001', '0011']:
                response = api_client.execute_payment(self.bkash_payment_id)
            else:
                # Agreement mode
                response = api_client.execute_agreement(self.bkash_payment_id)

            if response.get('statusCode') == '0000':
                # Update trxID from execute response if not already set
                if not self.bkash_trx_id and response.get('trxID'):
                    self.bkash_trx_id = response.get('trxID')

                # Update customer msisdn if not already set
                if not self.bkash_customer_msisdn and response.get('customerMsisdn'):
                    self.bkash_customer_msisdn = response.get('customerMsisdn')

                self._set_done()
                self.bkash_execute_time = datetime.now()

                # Update agreement usage if applicable
                if self.bkash_agreement_id:
                    self.bkash_agreement_id.record_usage(self.amount)

                _logger.info(f"bKash payment {self.reference} completed successfully with trxID: {self.bkash_trx_id}")
            else:
                error_msg = response.get('statusMessage', 'Unknown error')
                self.bkash_error_code = response.get('errorCode')
                self.bkash_error_message = error_msg
                self._set_error(error_msg)

                _logger.error(f"bKash payment {self.reference} failed: {error_msg}")

        except Exception as e:
            error_msg = str(e)
            self.bkash_error_message = error_msg
            self._set_error(error_msg)
            _logger.error(f"bKash payment processing failed: {error_msg}")

    def action_bkash_refund(self):
        """Initiate bKash refund."""
        self.ensure_one()

        if self.provider_code != 'bkash':
            raise ValidationError(_("This is not a bKash transaction"))

        if self.state != 'done':
            raise ValidationError(_("Only completed transactions can be refunded"))

        if self.bkash_refundable_amount <= 0:
            raise ValidationError(_("No refundable amount available"))

        return {
            'type': 'ir.actions.act_window',
            'name': _('bKash Refund'),
            'res_model': 'bkash.refund.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_transaction_id': self.id,
                'default_max_amount': self.bkash_refundable_amount,
            },
        }

    def action_view_bkash_refunds(self):
        """View bKash refunds for this transaction."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('bKash Refunds'),
            'res_model': 'bkash.refund',
            'view_mode': 'list,form',
            'domain': [('transaction_id', '=', self.id)],
            'context': {'default_transaction_id': self.id},
        }

    def action_bkash_search_transaction(self):
        """
        Search bKash transaction details by transaction ID.

        This fetches detailed information from bKash about the transaction including:
        - Transaction status
        - Payment amounts (actual, credited, service fee, coupon, etc.)
        - Customer information
        - Transaction timestamps
        - Refundable amount

        Returns:
            dict: Transaction details from bKash API
        """
        self.ensure_one()

        if self.provider_code != 'bkash':
            raise ValidationError(_("This is not a bKash transaction"))

        if not self.bkash_trx_id:
            raise ValidationError(_("No bKash transaction ID found for this transaction"))

        from odoo.addons.dbsl_payment_bkash.bkash.payment import BkashPaymentAPI

        api_client = BkashPaymentAPI(
            is_sandbox=self.provider_id.state == 'test',
            username=self.provider_id.bkash_username,
            password=self.provider_id.bkash_password,
            app_key=self.provider_id.bkash_app_key,
            app_secret=self.provider_id.bkash_app_secret
        )

        _logger.info(f"Searching bKash transaction details for trxID: {self.bkash_trx_id}")
        response = api_client.search_transaction(self.bkash_trx_id)

        if response.get('statusCode') == '0000':
            _logger.info(f"bKash transaction search successful: {response}")

            # Update transaction with latest details if needed
            if response.get('transactionStatus') == 'Completed' and self.state != 'done':
                self._set_done()
                self.bkash_execute_time = datetime.now()

            return response
        else:
            error_msg = response.get('statusMessage', 'Unknown error')
            _logger.error(f"bKash transaction search failed: {error_msg}")
            raise ValidationError(_("Failed to search transaction: %s") % error_msg)

    def bkash_get_transaction_details(self):
        """
        Get bKash transaction details in a user-friendly format.

        Returns:
            dict: Formatted transaction details
        """
        self.ensure_one()

        if self.provider_code != 'bkash':
            raise ValidationError(_("This is not a bKash transaction"))

        try:
            response = self.action_bkash_search_transaction()

            return {
                'trx_id': response.get('trxID'),
                'initiation_time': response.get('initiationTime'),
                'completed_time': response.get('completedTime'),
                'transaction_type': response.get('transactionType'),
                'customer_msisdn': response.get('customerMsisdn'),
                'payer_account': response.get('payerAccount'),
                'transaction_status': response.get('transactionStatus'),
                'amount': response.get('amount'),
                'currency': response.get('currency'),
                'organization_short_code': response.get('organizationShortCode'),
                'service_fee': response.get('serviceFee'),
                'payer_type': response.get('payerType'),
                'credited_amount': response.get('creditedAmount'),
                'coupon_amount': response.get('couponAmount'),
                'merchant_share_amount': response.get('merchantShareAmount'),
                'max_refundable_amount': response.get('maxRefundableAmount'),
                'status_code': response.get('statusCode'),
                'status_message': response.get('statusMessage'),
            }
        except Exception as e:
            _logger.error(f"Error getting bKash transaction details: {str(e)}")
            raise ValidationError(_("Failed to get transaction details: %s") % str(e))

    def action_check_bkash_refund_status(self):
        """
        Check refund status for this bKash transaction.

        Calls bKash API to get the status of all refunds for this transaction.
        Displays information about:
        - Original transaction details
        - List of all refund transactions with their status
        - Refund amounts and completion times

        Returns:
            Opens a wizard showing refund status information
        """
        self.ensure_one()

        if self.provider_code != 'bkash':
            raise ValidationError(_("This is not a bKash transaction"))

        if not self.bkash_trx_id:
            raise ValidationError(_("No bKash transaction ID found for this transaction"))

        if not self.bkash_payment_id:
            raise ValidationError(_("No bKash payment ID found for this transaction"))

        from odoo.addons.dbsl_payment_bkash.bkash.refund import BkashRefundAPI

        api_client = BkashRefundAPI(
            is_sandbox=self.provider_id.state == 'test',
            username=self.provider_id.bkash_username,
            password=self.provider_id.bkash_password,
            app_key=self.provider_id.bkash_app_key,
            app_secret=self.provider_id.bkash_app_secret
        )

        _logger.info(f"Checking bKash refund status for trxID: {self.bkash_trx_id}, paymentID: {self.bkash_payment_id}")
        response = api_client.refund_status(self.bkash_payment_id, self.bkash_trx_id)

        # Check if the response has an error
        if 'errorMessageEn' in response or 'errorMessage' in response:
            error_msg = response.get('errorMessageEn') or response.get('errorMessage', 'Unknown error')
            _logger.error(f"bKash refund status check failed: {error_msg}")
            raise ValidationError(_("Failed to check refund status: %s") % error_msg)

        # Success - format the response for display
        _logger.info(f"bKash refund status check successful: {response}")

        # Store the response in context and open wizard
        return {
            'type': 'ir.actions.act_window',
            'name': _('bKash Refund Status'),
            'res_model': 'bkash.refund.status.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_transaction_id': self.id,
                'default_original_trx_id': response.get('originalTrxId', ''),
                'default_original_amount': float(response.get('originalTrxAmount', 0)),
                'default_original_completed_time': response.get('originalTrxCompletedTime', ''),
                'refund_transactions_data': response.get('refundTransactions', []),
            },
        }