"""
bKash Refund API Client

Handles refund operations with bKash.
"""

import json
import requests
import logging
from typing import Dict

from odoo.exceptions import ValidationError
from odoo.addons.dbsl_payment_bkash.bkash.auth import BkashAuth
from odoo.addons.dbsl_payment_bkash.bkash import _constants as const

_logger = logging.getLogger(__name__)


class BkashRefundAPI:
    """
    bKash Refund API client for processing refunds.

    Supports:
    - Transaction refunds (partial and multiple)
    - Refund status queries
    - Up to 10 refunds per transaction
    """

    def __init__(self, is_sandbox: bool = True, username: str = '', password: str = '',
                 app_key: str = '', app_secret: str = ''):
        """
        Initialize bKash Refund API client.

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
        self.refund_transaction_url = self.base_url + const.ENDPOINTS['refund_transaction']
        self.refund_status_url = self.base_url + const.ENDPOINTS['refund_status']

    def refund_transaction(self, payment_id: str, trx_id: str, refund_amount: float,
                          sku: str = '', reason: str = '') -> Dict:
        """
        Process a transaction refund.

        Args:
            payment_id: Original payment ID
            trx_id: Original transaction ID
            refund_amount: Amount to refund
            sku: Product SKU (optional)
            reason: Refund reason

        Returns:
            dict: Refund processing response
        """
        # Build payload - format amount with exactly 2 decimals as per bKash spec
        # bKash requires sku field even if empty
        payload = {
            'paymentId': payment_id,
            'trxId': trx_id,
            'refundAmount': f"{refund_amount:.2f}",
            'sku': sku or 'N/A',  # bKash requires this field
            'reason': reason,
        }

        try:
            # bKash v2 refund API expects just the id_token, not "Bearer {token}"
            headers = self.auth.get_auth_headers(use_bearer=False)

            _logger.info(f"Processing bKash refund for transaction {trx_id}, amount: {refund_amount}")
            _logger.info(f"Refund URL: {self.refund_transaction_url}")
            _logger.info(f"Refund payload: {payload}")
            _logger.info(f"Refund headers: {dict(headers, **{'Authorization': 'Bearer ***'})}")  # Mask token for security

            import json
            _logger.info(f"JSON payload being sent: {json.dumps(payload)}")

            response = requests.post(
                self.refund_transaction_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()
                _logger.info(f"Refund response: {data.get('refundTransactionStatus')}")
                return data
            else:
                _logger.error(f"Refund failed with HTTP {response.status_code}")
                _logger.error(f"Response body: {response.text}")

                # Try to parse error response
                try:
                    error_data = response.json()
                    _logger.error(f"Parsed error response: {error_data}")
                    return {
                        'refundTransactionStatus': 'Failed',
                        'errorMessageEn': error_data.get('message', f'HTTP Error: {response.status_code}'),
                        'errorMessage': error_data.get('errorMessage', ''),
                        'errorCode': error_data.get('errorCode', ''),
                        'statusCode': error_data.get('statusCode', ''),
                        'statusMessage': error_data.get('statusMessage', ''),
                        'errorDetails': response.text,
                    }
                except:
                    return {
                        'refundTransactionStatus': 'Failed',
                        'errorMessageEn': f'HTTP Error: {response.status_code}',
                        'errorDetails': response.text,
                    }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Refund network error: {str(e)}")
            return {
                'refundTransactionStatus': 'Failed',
                'errorMessageEn': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Refund error: {str(e)}")
            return {
                'refundTransactionStatus': 'Failed',
                'errorMessageEn': f'Error: {str(e)}',
            }

    def refund_status(self, payment_id: str, trx_id: str) -> Dict:
        """
        Check refund status for a transaction.

        Args:
            payment_id: Original payment ID
            trx_id: Original transaction ID

        Returns:
            dict: Refund status response
        """
        payload = {
            'paymentId': payment_id,
            'trxId': trx_id,
        }

        try:
            headers = self.auth.get_auth_headers()

            _logger.info(f"Checking bKash refund status for transaction {trx_id}")
            response = requests.post(
                self.refund_status_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()
                return data
            else:
                _logger.error(f"Refund status check failed with HTTP {response.status_code}")
                return {
                    'errorMessageEn': f'HTTP Error: {response.status_code}',
                }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Refund status check network error: {str(e)}")
            return {
                'errorMessageEn': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Refund status check error: {str(e)}")
            return {
                'errorMessageEn': f'Error: {str(e)}',
            }