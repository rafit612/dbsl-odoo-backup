"""
shurjoPay Payment Transaction Model
"""

import logging
import requests
import json
from datetime import datetime
from markupsafe import Markup
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError
from odoo.addons.payment import utils as payment_utils

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    """Enhanced payment transaction model for shurjoPay."""
    _inherit = 'payment.transaction'

    # shurjoPay Specific Fields
    shurjopay_order_id = fields.Char(
        string="shurjoPay Order ID",
        help="Unique order ID from shurjoPay"
    )

    shurjopay_sp_order_id = fields.Char(
        string="shurjoPay SP Order ID",
        help="SP Order ID from shurjoPay"
    )

    shurjopay_transaction_status = fields.Char(
        string="Transaction Status",
        help="Payment status from shurjoPay"
    )

    shurjopay_bank_status = fields.Char(
        string="Bank Status",
        help="Bank transaction status"
    )

    shurjopay_method = fields.Char(
        string="Payment Method",
        help="Payment method used (e.g., BKASH, NAGAD, CARD)"
    )

    shurjopay_customer_order_id = fields.Char(
        string="Customer Order ID",
        help="Customer reference from shurjoPay"
    )

    shurjopay_bank_trx_id = fields.Char(
        string="Bank Transaction ID",
        help="Bank transaction reference"
    )

    shurjopay_currency = fields.Char(
        string="Currency",
        help="Transaction currency from shurjoPay"
    )

    shurjopay_amount = fields.Float(
        string="Amount",
        help="Transaction amount from shurjoPay"
    )

    shurjopay_customer_name = fields.Char(
        string="Customer Name",
        help="Customer name from shurjoPay"
    )

    shurjopay_customer_email = fields.Char(
        string="Customer Email",
        help="Customer email from shurjoPay"
    )

    shurjopay_customer_phone = fields.Char(
        string="Customer Phone",
        help="Customer phone from shurjoPay"
    )

    shurjopay_customer_address = fields.Char(
        string="Customer Address",
        help="Customer address from shurjoPay"
    )

    shurjopay_customer_city = fields.Char(
        string="Customer City",
        help="Customer city from shurjoPay"
    )

    shurjopay_transaction_time = fields.Datetime(
        string="Transaction Time",
        help="When the transaction was processed in shurjoPay"
    )

    shurjopay_error_message = fields.Text(
        string="Error Message",
        help="Error message from shurjoPay if payment failed"
    )

    @api.model
    def _compute_reference(self, provider_code, prefix=None, separator='-', **kwargs):
        """Override to ensure shurjoPay reference requirements."""
        if provider_code == 'shurjopay':
            # shurjoPay allows max 50 characters for transaction ID
            prefix = payment_utils.singularize_reference_prefix(prefix='SHP')
        return super()._compute_reference(provider_code, prefix=prefix, separator=separator, **kwargs)

    def _get_specific_rendering_values(self, processing_values):
        """Override to return shurjoPay-specific processing values."""
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'shurjopay':
            return res

        provider = self.provider_id
        _logger.info(f"shurjoPay: Getting rendering values for transaction {self.reference}")

        try:
            # Prepare payment data
            payment_data = self._prepare_shurjopay_payment_data(provider)

            # Create payment request
            response = self._create_shurjopay_payment(provider, payment_data)

            if response.get('checkout_url'):
                payment_url = response.get('checkout_url')
                # Note: the Initiate Payment response has no 'id' field; the
                # shurjoPay payment id we need for verification is 'sp_order_id'.
                # 'shurjopay_order_id' (the internal numeric 'id') only becomes
                # available after the first verification call.
                self.write({
                    'shurjopay_sp_order_id': response.get('sp_order_id'),
                })

                _logger.info(f"shurjoPay payment created: {payment_url}")

                return {
                    'api_url': payment_url,
                }
            else:
                error_msg = response.get('message', 'Unknown error')
                raise ValidationError(_("shurjoPay payment creation failed: %s") % error_msg)

        except Exception as e:
            _logger.error(f"shurjoPay payment creation failed: {str(e)}")
            raise ValidationError(_("shurjoPay payment initialization failed: %s") % str(e))

    def _prepare_shurjopay_payment_data(self, provider):
        """Prepare payment data for shurjoPay API."""
        self.ensure_one()

        urls = provider._get_shurjopay_urls()
        partner = self.partner_id

        # Get customer address details
        cus_address = partner.street or 'N/A'
        cus_city = partner.city or 'Dhaka'
        cus_postcode = partner.zip or '1000'

        # Get the authentication token (this also refreshes store_id if needed)
        token = provider._get_shurjopay_token()

        # Get store_id from provider - must be string according to API docs
        store_id = provider.shurjopay_store_id
        if not store_id:
            raise ValidationError(_("Store ID not available. Please test the shurjoPay connection first."))

        payment_data = {
            'token': token,  # Token goes in both header AND body
            'prefix': provider.shurjopay_merchant_key_prefix,
            'store_id': str(store_id),  # Must be STRING according to API docs
            'return_url': urls['success_url'],
            'cancel_url': urls['cancel_url'],
            'amount': str(self.amount),  # String for consistency
            'order_id': self.reference,
            'currency': self.currency_id.name,
            'customer_name': partner.name or 'Guest',
            'customer_email': partner.email or 'guest@example.com',
            'customer_phone': partner.phone or partner.mobile or '+8801700000000',
            'customer_address': cus_address,
            'customer_city': cus_city,
            'client_ip': '127.0.0.1',  # This should be the actual client IP in production
        }

        return payment_data

    def _create_shurjopay_payment(self, provider, payment_data):
        """Create payment request to shurjoPay API."""
        try:
            payment_url = provider._get_shurjopay_payment_url()

            _logger.info(f"shurjoPay: Sending payment request to {payment_url}")
            _logger.debug(f"shurjoPay: Payment data: {payment_data}")

            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {payment_data["token"]}'
            }

            # According to shurjoPay API docs, token should be in both header AND body
            payload = {k: v for k, v in payment_data.items()}

            _logger.debug(f"shurjoPay: Payload being sent: {payload}")

            response = requests.post(
                payment_url,
                json=payload,
                headers=headers,
                timeout=30
            )

            _logger.info(f"shurjoPay: Response status: {response.status_code}")
            _logger.debug(f"shurjoPay: Response headers: {response.headers}")
            _logger.debug(f"shurjoPay: Response text: {response.text}")

            # Parse JSON response
            try:
                result = response.json()
            except json.JSONDecodeError as e:
                _logger.error(f"shurjoPay response is not valid JSON. Response text: {response.text}")
                raise

            _logger.info(f"shurjoPay: Response: {result}")

            # Production API returns a list, sandbox returns a dict
            # Normalize to dict for consistent handling
            if isinstance(result, list):
                if len(result) > 0:
                    result = result[0]
                else:
                    raise ValidationError(_("Empty response from shurjoPay"))

            # Check for shurjoPay-specific error codes
            if 'sp_code' in result and result['sp_code'] != '200':
                error_msg = result.get('message', 'Unknown error')
                _logger.error(f"shurjoPay error code {result['sp_code']}: {error_msg}")
                raise ValidationError(_("shurjoPay payment creation failed: %s") % error_msg)

            response.raise_for_status()
            return result

        except requests.exceptions.RequestException as e:
            _logger.error(f"shurjoPay API request failed: {str(e)}")
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_detail = e.response.json()
                    _logger.error(f"shurjoPay error response: {error_detail}")
                except:
                    _logger.error(f"shurjoPay response text: {e.response.text}")
            raise ValidationError(_("Failed to connect to shurjoPay: %s") % str(e))
        except json.JSONDecodeError as e:
            _logger.error(f"shurjoPay response JSON decode error: {str(e)}")
            raise ValidationError(_("Invalid response from shurjoPay: %s") % str(e))

    def _get_tx_from_notification_data(self, provider_code, notification_data):
        """Find transaction based on shurjoPay notification data."""
        if provider_code != 'shurjopay':
            return super()._get_tx_from_notification_data(provider_code, notification_data)

        # shurjoPay sends back its own payment id as 'order_id' in callbacks; that value
        # corresponds to the 'sp_order_id' we stored when initiating the payment.
        sp_order_id = notification_data.get('order_id') or notification_data.get('sp_order_id')

        tx = None
        if sp_order_id:
            tx = self.search([
                ('shurjopay_sp_order_id', '=', sp_order_id),
                ('provider_code', '=', 'shurjopay')
            ], limit=1)

        # Fall back to the internal numeric id (only set after a first verification)
        if not tx:
            internal_id = notification_data.get('id')
            if internal_id:
                tx = self.search([
                    ('shurjopay_order_id', '=', internal_id),
                    ('provider_code', '=', 'shurjopay')
                ], limit=1)

        if not tx:
            raise ValidationError(
                _("No shurjoPay transaction found for reference: %s") % sp_order_id
            )

        return tx

    def _process_notification_data(self, notification_data):
        """Process shurjoPay notification data."""
        if self.provider_code != 'shurjopay':
            super()._process_notification_data(notification_data)
            return

        _logger.info(f"Processing shurjoPay notification for transaction {self.reference}")
        _logger.debug(f"shurjoPay notification data: {notification_data}")

        # Update shurjoPay specific fields
        transaction_time = notification_data.get('transaction_time')
        if transaction_time:
            try:
                transaction_time_dt = datetime.strptime(transaction_time, '%Y-%m-%d %H:%M:%S')
            except:
                transaction_time_dt = datetime.now()
        else:
            transaction_time_dt = datetime.now()

        self.write({
            'shurjopay_order_id': notification_data.get('id'),
            # The Verify API response uses 'order_id' (not 'sp_order_id') for the same
            # shurjoPay payment id; fall back to the already-stored value so a verify
            # call can never clobber it with an empty value.
            'shurjopay_sp_order_id': notification_data.get('order_id') or self.shurjopay_sp_order_id,
            'shurjopay_transaction_status': notification_data.get('transaction_status'),
            'shurjopay_bank_status': notification_data.get('bank_status'),
            'shurjopay_method': notification_data.get('method'),
            'shurjopay_customer_order_id': notification_data.get('customer_order_id'),
            'shurjopay_bank_trx_id': notification_data.get('bank_trx_id'),
            'shurjopay_currency': notification_data.get('currency'),
            'shurjopay_amount': float(notification_data.get('amount', 0)),
            'shurjopay_customer_name': notification_data.get('customer_name'),
            'shurjopay_customer_email': notification_data.get('customer_email'),
            'shurjopay_customer_phone': notification_data.get('customer_phone'),
            'shurjopay_customer_address': notification_data.get('customer_address'),
            'shurjopay_customer_city': notification_data.get('customer_city'),
            'shurjopay_transaction_time': transaction_time_dt,
        })

        # Validate amount
        received_amount = float(notification_data.get('amount', 0))
        if abs(received_amount - self.amount) > 0.01:
            _logger.warning(
                f"shurjoPay amount mismatch for {self.reference}: "
                f"Expected {self.amount}, Got {received_amount}"
            )
            self.shurjopay_error_message = f"Amount mismatch: Expected {self.amount}, Got {received_amount}"
            self._set_error(_("Payment amount mismatch"))
            return

        # Process based on sp_code (1000 = success, 1001 = declined, 1002 = cancelled)
        sp_code = str(notification_data.get('sp_code', ''))
        sp_message = notification_data.get('sp_message', '')
        bank_status = notification_data.get('bank_status') or ''

        if sp_code == '1000' or (bank_status and bank_status.upper() == 'SUCCESS'):
            # Payment successful
            self._set_done()
            _logger.info(f"shurjoPay payment {self.reference} completed successfully (sp_code: {sp_code})")
        elif sp_code == '1002' or (bank_status and bank_status.upper() == 'CANCEL'):
            # Payment cancelled
            self._set_canceled()
            _logger.info(f"shurjoPay payment {self.reference} cancelled by customer")
        elif sp_code == '1001':
            # Payment declined by bank
            error_msg = sp_message or 'Payment declined by bank'
            self.shurjopay_error_message = error_msg
            self._set_error(error_msg)
            _logger.error(f"shurjoPay payment {self.reference} declined: {error_msg}")
        else:
            # Payment failed
            error_msg = sp_message or 'Payment failed'
            self.shurjopay_error_message = error_msg
            self._set_error(error_msg)
            _logger.error(f"shurjoPay payment {self.reference} failed: {error_msg} (sp_code: {sp_code})")

    def _verify_shurjopay_transaction(self, order_id=None):
        """Verify shurjoPay transaction using order_id."""
        self.ensure_one()

        if not order_id:
            # Per shurjoPay's docs, the verification API's "order_id" field must be the
            # shurjoPay payment id (sp_order_id), not our internal numeric record id.
            order_id = self.shurjopay_sp_order_id

        if not order_id:
            raise ValidationError(_("No shurjoPay order ID available for verification"))

        try:
            provider = self.provider_id
            verification_url = provider._get_shurjopay_verification_url()
            token = provider._get_shurjopay_token()

            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {token}'
            }

            payload = {
                'order_id': order_id
            }

            response = requests.post(
                verification_url,
                json=payload,
                headers=headers,
                timeout=30
            )

            response.raise_for_status()
            result = response.json()

            _logger.info(f"shurjoPay verification response: {result}")

            # Process the verification response (can be list or dict)
            if isinstance(result, list):
                if len(result) > 0:
                    verification_data = result[0]
                else:
                    _logger.warning(f"Empty verification response for order {order_id}")
                    return False
            elif isinstance(result, dict):
                verification_data = result
            else:
                _logger.warning(f"Unexpected verification response type for order {order_id}")
                return False

            self._process_notification_data(verification_data)
            return True

        except Exception as e:
            _logger.error(f"shurjoPay verification failed: {str(e)}")
            raise ValidationError(_("Transaction verification failed: %s") % str(e))

    def action_shurjopay_verify_transaction(self):
        """Manually verify shurjoPay transaction."""
        self.ensure_one()

        if self.provider_code != 'shurjopay':
            return

        try:
            if self._verify_shurjopay_transaction():
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Transaction Verified'),
                        'message': _('Transaction has been verified successfully.'),
                        'type': 'success',
                    }
                }
            else:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Verification Failed'),
                        'message': _('Could not verify transaction status.'),
                        'type': 'warning',
                    }
                }

        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Verification Error'),
                    'message': str(e),
                    'type': 'danger',
                }
            }

    def _get_received_message(self):
        """Add shurjoPay-specific details to the chatter message.

        The base message is also automatically posted on any linked invoice and sale order
        (see account_payment's and sale's `_log_message_on_linked_documents` overrides), so
        enriching it here is enough to surface shurjoPay's order id, bank status, and payment
        method on those documents too -- no extra plumbing needed.
        """
        message = super()._get_received_message()
        if self.provider_code != 'shurjopay':
            return message

        details = []
        if self.shurjopay_sp_order_id:
            details.append(_("shurjoPay Order ID: %s", self.shurjopay_sp_order_id))
        if self.shurjopay_method:
            details.append(_("Payment Method: %s", self.shurjopay_method))
        if self.shurjopay_bank_status:
            details.append(_("Bank Status: %s", self.shurjopay_bank_status))
        if self.shurjopay_bank_trx_id:
            details.append(_("Bank Transaction ID: %s", self.shurjopay_bank_trx_id))

        if details:
            message += Markup("<br/>") + Markup("<br/>").join(details)
        return message