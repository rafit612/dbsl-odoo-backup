"""
bKash Intra-Account Transfer API Client

Handles transfers between collection and disbursement wallets.
"""

import json
import requests
import logging
from typing import Dict

from odoo.exceptions import ValidationError
from odoo.addons.dbsl_payment_bkash.bkash.auth import BkashAuth
from odoo.addons.dbsl_payment_bkash.bkash import _constants as const

_logger = logging.getLogger(__name__)


class BkashIntraTransferAPI:
    """
    bKash Intra-Account Transfer API client.

    Supports:
    - Collection to Disbursement wallet transfer
    - Disbursement to Collection wallet transfer
    """

    def __init__(self, is_sandbox: bool = True, username: str = '', password: str = '',
                 app_key: str = '', app_secret: str = ''):
        """
        Initialize bKash Intra-Account Transfer API client.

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

        # API URL
        self.intra_transfer_url = self.base_url + const.ENDPOINTS['intra_account_transfer']

    def transfer(self, amount: float, transfer_type: str, currency: str = 'BDT') -> Dict:
        """
        Transfer money between collection and disbursement wallets.

        Args:
            amount: Amount to transfer
            transfer_type: 'Collection2Disbursement' or 'Disbursement2Collection'
            currency: Currency code (default: 'BDT')

        Returns:
            dict: Transfer response

        Response format:
        {
            'trxID': '6GE501PHX9',
            'transactionStatus': 'Completed',
            'amount': '10',
            'currency': 'BDT',
            'transferType': 'Collection2Disbursement',
            'completedTime': '2019-07-14T09:51:19:461 GMT+0000'
        }
        """
        # Validate transfer type
        valid_types = ['Collection2Disbursement', 'Disbursement2Collection']
        if transfer_type not in valid_types:
            return {
                'success': False,
                'errorMessage': f'Invalid transfer type. Must be one of: {", ".join(valid_types)}'
            }

        # Build payload
        payload = {
            'amount': f"{amount:.2f}",
            'currency': currency,
            'transferType': transfer_type,
        }

        try:
            # Get auth headers
            token = self.auth.get_access_token()

            headers = {
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'Authorization': token,  # id_token value (no "Bearer" prefix)
                'X-App-Key': self.auth.app_key,
            }

            _logger.info(f"Processing bKash intra-account transfer: {amount} BDT ({transfer_type})")
            _logger.info(f"Transfer URL: {self.intra_transfer_url}")
            _logger.info(f"Payload: {json.dumps(payload)}")

            response = requests.post(
                self.intra_transfer_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            _logger.info(f"Intra-account transfer response status: {response.status_code}")

            if response.status_code == 200:
                data = response.json()

                # Check transaction status
                if data.get('transactionStatus') == 'Completed':
                    _logger.info(f"Intra-account transfer successful - TrxID: {data.get('trxID')}")
                    return {
                        'success': True,
                        **data
                    }
                else:
                    _logger.warning(f"Intra-account transfer status: {data.get('transactionStatus')}")
                    return {
                        'success': False,
                        'errorMessage': f"Transaction status: {data.get('transactionStatus')}",
                        **data
                    }
            else:
                _logger.error(f"Intra-account transfer failed with HTTP {response.status_code}")
                _logger.error(f"Response body: {response.text}")

                # Try to parse error response
                try:
                    error_data = response.json()
                    return {
                        'success': False,
                        'errorCode': error_data.get('errorCode', ''),
                        'errorMessage': error_data.get('errorMessage', f'HTTP Error: {response.status_code}'),
                        'statusCode': response.status_code,
                    }
                except:
                    return {
                        'success': False,
                        'errorMessage': f'HTTP Error: {response.status_code}',
                        'errorDetails': response.text,
                    }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Intra-account transfer network error: {str(e)}")
            return {
                'success': False,
                'errorMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Intra-account transfer error: {str(e)}")
            return {
                'success': False,
                'errorMessage': f'Error: {str(e)}',
            }

    def validate_amount(self, amount: float) -> tuple:
        """
        Validate transfer amount.

        Args:
            amount: Amount to validate

        Returns:
            tuple: (is_valid, error_message)
        """
        if amount <= 0:
            return False, "Amount must be greater than 0"

        # Minimum transfer amount
        if amount < 10:
            return False, "Minimum transfer amount is 10 BDT"

        return True, None
