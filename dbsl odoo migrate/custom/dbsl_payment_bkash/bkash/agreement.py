"""
bKash Agreement API Client

Handles customer agreement operations for tokenized payments.
"""

import json
import requests
import logging
from typing import Dict

from odoo.exceptions import ValidationError
from odoo.addons.dbsl_payment_bkash.bkash.auth import BkashAuth
from odoo.addons.dbsl_payment_bkash.bkash import _constants as const

_logger = logging.getLogger(__name__)


class BkashAgreementAPI:
    """
    bKash Agreement API client for managing customer agreements.

    Supports:
    - Agreement creation (mode 0000)
    - Agreement execution
    - Agreement status queries
    - Agreement cancellation
    """

    def __init__(self, is_sandbox: bool = True, username: str = '', password: str = '',
                 app_key: str = '', app_secret: str = ''):
        """
        Initialize bKash Agreement API client.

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
        self.create_agreement_url = self.base_url + const.ENDPOINTS['create_agreement']
        self.execute_agreement_url = self.base_url + const.ENDPOINTS['execute_agreement']
        self.query_agreement_url = self.base_url + const.ENDPOINTS['query_agreement']
        self.cancel_agreement_url = self.base_url + const.ENDPOINTS['cancel_agreement']

    def create_agreement(self, payer_reference: str, callback_url: str,
                        amount: float = 1.0, currency: str = 'BDT',
                        merchant_invoice_number: str = None) -> Dict:
        """
        Create a customer agreement for tokenized payments.

        Args:
            payer_reference: Customer reference (usually phone number)
            callback_url: Base callback URL
            amount: Nominal amount for agreement (default 1.0)
            currency: Currency (BDT)
            merchant_invoice_number: Unique invoice number

        Returns:
            dict: Agreement creation response
        """
        if not merchant_invoice_number:
            from datetime import datetime
            merchant_invoice_number = f"AGR_{datetime.now().strftime('%Y%m%d%H%M%S')}"

        payload = {
            'mode': const.PAYMENT_MODES['agreement'],
            'payerReference': payer_reference,
            'callbackURL': callback_url,
            'amount': str(amount),
            'currency': currency,
            'intent': 'sale',
            'merchantInvoiceNumber': merchant_invoice_number,
        }

        try:
            headers = self.auth.get_auth_headers()

            _logger.info(f"Creating bKash agreement for {payer_reference}")
            response = requests.post(
                self.create_agreement_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()
                _logger.info(f"Agreement creation response: {data.get('statusCode')}")
                return data
            else:
                _logger.error(f"Agreement creation failed with HTTP {response.status_code}")
                return {
                    'statusCode': str(response.status_code),
                    'statusMessage': f'HTTP Error: {response.status_code}',
                }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Agreement creation network error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Agreement creation error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Error: {str(e)}',
            }

    def execute_agreement(self, payment_id: str) -> Dict:
        """
        Execute an agreement after customer verification.

        Args:
            payment_id: Payment ID from create agreement response

        Returns:
            dict: Agreement execution response
        """
        payload = {
            'paymentID': payment_id,
        }

        try:
            headers = self.auth.get_auth_headers()

            _logger.info(f"Executing bKash agreement {payment_id}")
            response = requests.post(
                self.execute_agreement_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()
                _logger.info(f"Agreement execution response: {data.get('statusCode')}")
                return data
            else:
                _logger.error(f"Agreement execution failed with HTTP {response.status_code}")
                return {
                    'statusCode': str(response.status_code),
                    'statusMessage': f'HTTP Error: {response.status_code}',
                }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Agreement execution network error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Agreement execution error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Error: {str(e)}',
            }

    def query_agreement(self, agreement_id: str) -> Dict:
        """
        Query agreement status.

        Args:
            agreement_id: Agreement ID to query

        Returns:
            dict: Agreement status response
        """
        payload = {
            'agreementID': agreement_id,
        }

        try:
            headers = self.auth.get_auth_headers()

            _logger.info(f"Querying bKash agreement {agreement_id}")
            response = requests.post(
                self.query_agreement_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()
                return data
            else:
                _logger.error(f"Agreement query failed with HTTP {response.status_code}")
                return {
                    'statusCode': str(response.status_code),
                    'statusMessage': f'HTTP Error: {response.status_code}',
                }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Agreement query network error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Agreement query error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Error: {str(e)}',
            }

    def cancel_agreement(self, agreement_id: str) -> Dict:
        """
        Cancel an existing agreement.

        Args:
            agreement_id: Agreement ID to cancel

        Returns:
            dict: Agreement cancellation response
        """
        payload = {
            'agreementID': agreement_id,
        }

        try:
            headers = self.auth.get_auth_headers()

            _logger.info(f"Cancelling bKash agreement {agreement_id}")
            response = requests.post(
                self.cancel_agreement_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()
                _logger.info(f"Agreement cancellation response: {data.get('statusCode')}")
                return data
            else:
                _logger.error(f"Agreement cancellation failed with HTTP {response.status_code}")
                return {
                    'statusCode': str(response.status_code),
                    'statusMessage': f'HTTP Error: {response.status_code}',
                }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Agreement cancellation network error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Agreement cancellation error: {str(e)}")
            return {
                'statusCode': '9999',
                'statusMessage': f'Error: {str(e)}',
            }

    def validate_agreement_data(self, payer_reference: str) -> bool:
        """
        Validate agreement data before creating agreement.

        Args:
            payer_reference: Customer reference

        Returns:
            bool: True if valid

        Raises:
            ValidationError: If data is invalid
        """
        # Validate payer reference
        if not payer_reference or len(payer_reference) > const.MAX_REFERENCE_LENGTH:
            raise ValidationError(
                f"Payer reference is required and must be less than {const.MAX_REFERENCE_LENGTH} characters"
            )

        # Check for forbidden characters
        for char in const.FORBIDDEN_CHARS:
            if char in payer_reference:
                raise ValidationError(f"Payer reference cannot contain '{char}' character")

        return True