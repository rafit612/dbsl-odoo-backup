"""
aamarPay Payment Transaction Model
"""

import logging
import requests
import json
from datetime import datetime
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError
from odoo.addons.payment import utils as payment_utils

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    """Enhanced payment transaction model for aamarPay."""
    _inherit = 'payment.transaction'

    # aamarPay Specific Fields
    aamarpay_pg_txnid = fields.Char(
        string="aamarPay Transaction ID",
        help="Unique transaction ID from aamarPay (pg_txnid)"
    )

    aamarpay_mer_txnid = fields.Char(
        string="Merchant Transaction ID",
        help="Transaction ID sent to aamarPay (mer_txnid)"
    )

    aamarpay_payment_url = fields.Char(
        string="Payment URL",
        help="URL where customer completes the payment"
    )

    aamarpay_status_code = fields.Char(
        string="Status Code",
        help="Status code from aamarPay (0=Initiated, 2=Successful, 3=Expired, 7=Failed)"
    )

    aamarpay_pay_status = fields.Char(
        string="Payment Status",
        help="Payment status text from aamarPay"
    )

    aamarpay_pay_time = fields.Datetime(
        string="Payment Time",
        help="When the payment was completed in aamarPay"
    )

    aamarpay_card_type = fields.Char(
        string="Card Type",
        help="Payment method used (e.g., DBBL-VISA, bKash, etc.)"
    )

    aamarpay_bank_txn = fields.Char(
        string="Bank Transaction",
        help="Bank transaction number from aamarPay"
    )

    aamarpay_currency_merchant = fields.Char(
        string="Merchant Currency",
        help="Currency sent to aamarPay"
    )

    aamarpay_store_amount = fields.Monetary(
        string="Store Amount",
        currency_field='currency_id',
        help="Amount merchant receives after gateway charges"
    )

    aamarpay_pg_service_charge = fields.Monetary(
        string="Gateway Charge",
        currency_field='currency_id',
        help="Payment gateway service charge"
    )

    aamarpay_error_message = fields.Text(
        string="Error Message",
        help="Error message from aamarPay if payment failed"
    )

    @api.model
    def _compute_reference(self, provider_code, prefix=None, separator='-', **kwargs):
        """Override to ensure aamarPay reference requirements."""
        if provider_code == 'aamarpay':
            # aamarPay allows max 32 characters for transaction ID
            prefix = payment_utils.singularize_reference_prefix(prefix='AMP')
        return super()._compute_reference(provider_code, prefix=prefix, separator=separator, **kwargs)

    def _get_specific_rendering_values(self, processing_values):
        """Override to return aamarPay-specific processing values."""
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'aamarpay':
            return res

        provider = self.provider_id
        _logger.info(f"aamarPay: Getting rendering values for transaction {self.reference}")

        try:
            # Prepare payment data
            payment_data = self._prepare_aamarpay_payment_data(provider)

            # Create payment request using form data
            response = self._create_aamarpay_payment(provider, payment_data)

            if response.get('result') == 'true':
                payment_url = response.get('payment_url')
                self.write({
                    'aamarpay_payment_url': payment_url,
                    'aamarpay_mer_txnid': self.reference,
                })

                _logger.info(f"aamarPay payment created: {payment_url}")
                _logger.info(f"aamarPay payment_url type: {type(payment_url)}, value: {repr(payment_url)}")

                return {
                    'api_url': payment_url,
                }
            else:
                error_msg = response.get('error', 'Unknown error')
                raise ValidationError(_("aamarPay payment creation failed: %s") % error_msg)

        except Exception as e:
            _logger.error(f"aamarPay payment creation failed: {str(e)}")
            raise ValidationError(_("aamarPay payment initialization failed: %s") % str(e))

    def _prepare_aamarpay_payment_data(self, provider):
        """Prepare payment data for aamarPay API."""
        self.ensure_one()

        urls = provider._get_aamarpay_urls()
        partner = self.partner_id

        # Get customer address details
        cus_add1 = partner.street or 'N/A'
        cus_add2 = partner.street2 or 'N/A'
        cus_city = partner.city or 'Dhaka'
        cus_state = partner.state_id.name if partner.state_id else 'Dhaka'
        cus_country = partner.country_id.name if partner.country_id else 'Bangladesh'
        cus_postcode = partner.zip or '1000'

        payment_data = {
            'store_id': provider.aamarpay_store_id,
            'signature_key': provider.aamarpay_signature_key,
            'tran_id': self.reference,
            'amount': str(self.amount),
            'currency': self.currency_id.name,
            'desc': f"Payment for Order {self.reference}",
            'cus_name': partner.name or 'Guest',
            'cus_email': partner.email or 'guest@example.com',
            'cus_phone': partner.phone or partner.mobile or '+8801700000000',
            'cus_add1': cus_add1,
            'cus_add2': cus_add2,
            'cus_city': cus_city,
            'cus_state': cus_state,
            'cus_postcode': cus_postcode,
            'cus_country': cus_country,
            'success_url': urls['success_url'],
            'fail_url': urls['fail_url'],
            'cancel_url': urls['cancel_url'],
            'type': 'json',
        }

        return payment_data

    def _create_aamarpay_payment(self, provider, payment_data):
        """Create payment request to aamarPay API using form data."""
        try:
            api_url = provider.aamarpay_api_url

            _logger.info(f"aamarPay: Sending payment request to {api_url}")
            _logger.debug(f"aamarPay: Payment data: {payment_data}")

            # Use form data (not JSON)
            response = requests.post(
                api_url,
                data=payment_data,  # Send as form data, not JSON
                timeout=30
            )

            response.raise_for_status()
            result = response.json()

            _logger.info(f"aamarPay: Response: {result}")
            return result

        except requests.exceptions.RequestException as e:
            _logger.error(f"aamarPay API request failed: {str(e)}")
            raise ValidationError(_("Failed to connect to aamarPay: %s") % str(e))
        except json.JSONDecodeError as e:
            _logger.error(f"aamarPay response JSON decode error: {str(e)}")
            raise ValidationError(_("Invalid response from aamarPay: %s") % str(e))

    def _get_tx_from_notification_data(self, provider_code, notification_data):
        """Find transaction based on aamarPay notification data."""
        if provider_code != 'aamarpay':
            return super()._get_tx_from_notification_data(provider_code, notification_data)

        # aamarPay sends mer_txnid which is our reference
        reference = notification_data.get('mer_txnid') or notification_data.get('tran_id')

        tx = None
        if reference:
            tx = self.search([
                ('reference', '=', reference),
                ('provider_code', '=', 'aamarpay')
            ], limit=1)

        # Also try to find by aamarPay transaction ID
        if not tx:
            pg_txnid = notification_data.get('pg_txnid')
            if pg_txnid:
                tx = self.search([
                    ('aamarpay_pg_txnid', '=', pg_txnid),
                    ('provider_code', '=', 'aamarpay')
                ], limit=1)

        if not tx:
            raise ValidationError(
                _("No aamarPay transaction found for reference: %s") % reference
            )

        return tx

    def _process_notification_data(self, notification_data):
        """Process aamarPay notification data."""
        if self.provider_code != 'aamarpay':
            super()._process_notification_data(notification_data)
            return

        _logger.info(f"Processing aamarPay notification for transaction {self.reference}")
        _logger.debug(f"aamarPay notification data: {notification_data}")

        # Update aamarPay specific fields
        status_code = notification_data.get('status_code', '7')
        pay_status = notification_data.get('pay_status', 'Failed')

        # Convert pay_time string to datetime if present
        pay_time = notification_data.get('pay_time')
        if pay_time:
            try:
                pay_time_dt = datetime.strptime(pay_time, '%Y-%m-%d %H:%M:%S')
            except:
                pay_time_dt = datetime.now()
        else:
            pay_time_dt = datetime.now()

        # Calculate gateway charges
        amount_paid = float(notification_data.get('amount', 0))
        store_amount = float(notification_data.get('store_amount', 0))
        pg_charge = amount_paid - store_amount if store_amount else 0

        self.write({
            'aamarpay_pg_txnid': notification_data.get('pg_txnid'),
            'aamarpay_mer_txnid': notification_data.get('mer_txnid'),
            'aamarpay_status_code': status_code,
            'aamarpay_pay_status': pay_status,
            'aamarpay_pay_time': pay_time_dt,
            'aamarpay_card_type': notification_data.get('card_type'),
            'aamarpay_bank_txn': notification_data.get('bank_txn'),
            'aamarpay_currency_merchant': notification_data.get('currency_merchant'),
            'aamarpay_store_amount': store_amount,
            'aamarpay_pg_service_charge': pg_charge,
        })

        # Validate amount
        received_amount = float(notification_data.get('amount_original', notification_data.get('amount', 0)))
        if abs(received_amount - self.amount) > 0.01:
            _logger.warning(
                f"aamarPay amount mismatch for {self.reference}: "
                f"Expected {self.amount}, Got {received_amount}"
            )
            self.aamarpay_error_message = f"Amount mismatch: Expected {self.amount}, Got {received_amount}"
            self._set_error(_("Payment amount mismatch"))
            return

        # Process based on status code
        # Status codes: 0=Initiated, 2=Successful, 3=Expired, 7=Failed
        if status_code == '2':
            # Payment successful
            self._set_done()
            _logger.info(f"aamarPay payment {self.reference} completed successfully")
        elif status_code == '0':
            # Payment initiated but not completed
            self._set_pending()
            _logger.info(f"aamarPay payment {self.reference} is pending")
        elif status_code == '3':
            # Payment expired
            self.aamarpay_error_message = "Payment session expired"
            self._set_canceled()
            _logger.warning(f"aamarPay payment {self.reference} expired")
        else:
            # Payment failed (status_code == '7' or others)
            error_msg = notification_data.get('reason', 'Payment failed')
            self.aamarpay_error_message = error_msg
            self._set_error(error_msg)
            _logger.error(f"aamarPay payment {self.reference} failed: {error_msg}")

    def action_aamarpay_search_transaction(self):
        """Open transaction search wizard for this transaction."""
        self.ensure_one()

        if self.provider_code != 'aamarpay':
            return

        # Create search record
        search = self.env['aamarpay.transaction.search'].create({
            'provider_id': self.provider_id.id,
            'merchant_txn_id': self.reference,
            'transaction_id': self.id,
        })

        # Open the search form
        return {
            'type': 'ir.actions.act_window',
            'name': _('Search aamarPay Transaction'),
            'res_model': 'aamarpay.transaction.search',
            'res_id': search.id,
            'view_mode': 'form',
            'target': 'new',
        }
