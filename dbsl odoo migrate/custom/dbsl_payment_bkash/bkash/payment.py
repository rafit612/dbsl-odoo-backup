"""
bKash Payment API Client

Handles all payment-related API calls to bKash.
"""

import json
import requests
import logging
from typing import Dict, Optional

from odoo.exceptions import ValidationError
from odoo.addons.dbsl_payment_bkash.bkash.auth import BkashAuth
from odoo.addons.dbsl_payment_bkash.bkash import _constants as const

_logger = logging.getLogger(__name__)


class BkashPaymentAPI:
    """
    bKash Payment API client for handling payment operations.

    Supports:
    - Tokenized payments (mode 0001)
    - Checkout payments (mode 0011)
    - Payment execution
    - Payment status queries
    - Transaction search
    """

    def __init__(self, is_sandbox: bool = True, username: str = '', password: str = '',
                 app_key: str = '', app_secret: str = ''):
        """
        Initialize bKash Payment API client.

        Args:
            is_sandbox: Whether to use sandbox environment
            username: bKash merchant username
            password: bKash merchant password
            app_key: Application key from bKash
            app_secret: Application secret from bKash
        """
        self.auth = BkashAuth(is_sandbox, username, password, app_key, app_secret)
        self.base_url = (const.BKASH_SANDBOX_BASE_URL if is_sandbox
                        else const.BKASH_PRODUCTION_BASE_URL)

        # API URLs
        self.create_payment_url = self.base_url + const.ENDPOINTS['create_payment']
        self.execute_payment_url = self.base_url + const.ENDPOINTS['execute_payment']
        self.query_payment_url = self.base_url + const.ENDPOINTS['query_payment']
        self.search_transaction_url = self.base_url + const.ENDPOINTS['search_transaction']

    def create_checkout_payment(self, amount: float, currency: str, merchant_invoice_number: str,
                               payer_reference: str = '', callback_url: str = '') -> Dict:
        """
        Create a checkout payment (mode 0011).

        Note: payerReference is optional in checkout mode (0011).
        - If provided (e.g., from invoice), it will be included
        - If empty/missing, it will be omitted (bKash error 2048 if empty string sent)

        Args:
            amount: Payment amount
            currency: Currency (BDT)
            merchant_invoice_number: Unique invoice number
            payer_reference: Customer reference (optional, e.g., phone number or invoice number)
            callback_url: Base callback URL (optional)

        Returns:
            dict: Payment creation response
        """
        payload = {
            'mode': const.PAYMENT_MODES['checkout'],
            'callbackURL': callback_url,
            'amount': str(amount),
            'currency': currency,
            'intent': 'sale',
            'merchantInvoiceNumber': merchant_invoice_number,
        }

        # Only include payerReference if it has a value
        # bKash returns error 2048 "Invalid Payer Reference" if empty string is sent
        if payer_reference and payer_reference.strip():
            payload['payerReference'] = payer_reference

        return self._create_payment(payload)

    def create_tokenized_payment(self, agreement_id: str, amount: float, currency: str,
                                merchant_invoice_number: str, payer_reference: str = '',
                                callback_url: str = '') -> Dict:
        """
        Create a tokenized payment (mode 0001) using existing agreement.

        Args:
            agreement_id: Customer's agreement ID
            amount: Payment amount
            currency: Currency (BDT)
            merchant_invoice_number: Unique invoice number
            payer_reference: Customer reference
            callback_url: Base callback URL

        Returns:
            dict: Payment creation response
        """
        payload = {
            'mode': const.PAYMENT_MODES['tokenized'],
            'agreementID': agreement_id,
            'payerReference': payer_reference,
            'callbackURL': callback_url,
            'amount': str(amount),
            'currency': currency,
            'intent': 'sale',
            'merchantInvoiceNumber': merchant_invoice_number,
        }

        return self._create_payment(payload)

    def _create_payment(self, payload: Dict) -> Dict:
        """
        Internal method to create payment.

        Args:
            payload: Payment creation payload

        Returns:
            dict: Payment creation response
        """
        try:
            headers = self.auth.get_auth_headers()

            _logger.info(f"Creating bKash payment with mode {payload.get('mode')}")
            _logger.info(f"Callback URL being sent: {payload.get('callbackURL')}")
            _logger.info(f"Full payload: {payload}")
            response = requests.post(
                self.create_payment_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()
                _logger.info(f"Payment creation response: {data.get('statusCode')}")
                _logger.info(f"Full bKash response: {data}")
                return data
            else:
                _logger.error(f"Payment creation failed with HTTP {response.status_code}")
                return {
                    'statusCode': str(response.status_code),
                    'statusMessage': f'HTTP Error: {response.status_code}',
                }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Payment creation network error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Payment creation error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Error: {str(e)}',
            }

    def execute_payment(self, payment_id: str) -> Dict:
        """
        Execute a payment after customer verification.

        Args:
            payment_id: Payment ID from create payment response

        Returns:
            dict: Payment execution response
        """
        payload = {
            'paymentID': payment_id,
        }

        try:
            headers = self.auth.get_auth_headers()

            _logger.info(f"Executing bKash payment {payment_id}")
            response = requests.post(
                self.execute_payment_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()
                _logger.info(f"Payment execution response: {data.get('statusCode')}")
                return data
            else:
                _logger.error(f"Payment execution failed with HTTP {response.status_code}")
                return {
                    'statusCode': str(response.status_code),
                    'statusMessage': f'HTTP Error: {response.status_code}',
                }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Payment execution network error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Payment execution error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Error: {str(e)}',
            }

    def query_payment(self, payment_id: str) -> Dict:
        """
        Query payment status.

        Args:
            payment_id: Payment ID to query

        Returns:
            dict: Payment status response
        """
        payload = {
            'paymentID': payment_id,
        }

        try:
            headers = self.auth.get_auth_headers()

            _logger.info(f"Querying bKash payment {payment_id}")
            response = requests.post(
                self.query_payment_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()
                return data
            else:
                _logger.error(f"Payment query failed with HTTP {response.status_code}")
                return {
                    'statusCode': str(response.status_code),
                    'statusMessage': f'HTTP Error: {response.status_code}',
                }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Payment query network error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Payment query error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Error: {str(e)}',
            }

    def search_transaction(self, trx_id: str) -> Dict:
        """
        Search transaction details by transaction ID.

        Args:
            trx_id: Transaction ID to search

        Returns:
            dict: Transaction search response
        """
        payload = {
            'trxID': trx_id,
        }

        try:
            headers = self.auth.get_auth_headers()

            _logger.info(f"Searching bKash transaction {trx_id}")
            response = requests.post(
                self.search_transaction_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()
                return data
            else:
                _logger.error(f"Transaction search failed with HTTP {response.status_code}")
                return {
                    'statusCode': str(response.status_code),
                    'statusMessage': f'HTTP Error: {response.status_code}',
                }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Transaction search network error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Transaction search error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Error: {str(e)}',
            }

    def validate_payment_data(self, amount: float, currency: str, merchant_invoice: str) -> bool:
        """
        Validate payment data before creating payment.

        Args:
            amount: Payment amount
            currency: Payment currency
            merchant_invoice: Merchant invoice number

        Returns:
            bool: True if valid

        Raises:
            ValidationError: If data is invalid
        """
        # Validate amount
        if amount <= 0:
            raise ValidationError("Payment amount must be greater than 0")

        # Validate currency
        if currency != const.SUPPORTED_CURRENCY:
            raise ValidationError(f"Only {const.SUPPORTED_CURRENCY} currency is supported")

        # Validate invoice number
        if not merchant_invoice or len(merchant_invoice) > const.MAX_INVOICE_LENGTH:
            raise ValidationError(
                f"Merchant invoice number is required and must be less than {const.MAX_INVOICE_LENGTH} characters"
            )

        # Check for forbidden characters
        for char in const.FORBIDDEN_CHARS:
            if char in merchant_invoice:
                raise ValidationError(f"Merchant invoice number cannot contain '{char}' character")

        return True