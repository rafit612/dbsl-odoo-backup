"""
bKash B2B Payout API Client

Handles business-to-business merchant payments.
"""

import json
import requests
import logging
from typing import Dict

from odoo.exceptions import ValidationError
from odoo.addons.dbsl_payment_bkash.bkash.auth import BkashAuth
from odoo.addons.dbsl_payment_bkash.bkash import _constants as const

_logger = logging.getLogger(__name__)


class BkashB2BPayoutAPI:
    """
    bKash B2B Payout API client for merchant-to-merchant payments.

    Supports:
    - Initiate payout (get payout ID)
    - B2B payment to merchant accounts
    - Transaction tracking
    """

    def __init__(self, is_sandbox: bool = True, username: str = '', password: str = '',
                 app_key: str = '', app_secret: str = ''):
        """
        Initialize bKash B2B Payout API client.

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
        self.initiate_url = self.base_url + const.ENDPOINTS['initiate_payout']
        self.b2b_url = self.base_url + const.ENDPOINTS['b2b_payout']
        self.query_url = self.base_url + const.ENDPOINTS['query_payout']

    def initiate_payout(self, reference: str = '') -> Dict:
        """
        Initiate B2B payout to get payout ID.

        Args:
            reference: Optional reference (max 256 chars, only _ and - allowed)

        Returns:
            dict: Payout initiation response

        Response format:
        {
            'payoutID': 'eyJwYXltZW50VHlwZSI6IkIyQasdfIsImhhsdfggiOiJHY1lPQXcifQ==',
            'statusCode': '0000',
            'statusMessage': 'Successful'
        }
        """
        # Build payload
        payload = {
            'type': 'B2B',
        }

        if reference:
            payload['reference'] = reference

        try:
            # Get auth headers
            token = self.auth.get_access_token()

            headers = {
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'Authorization': token,
                'X-App-Key': self.auth.app_key,
            }

            _logger.info(f"Initiating B2B payout")
            _logger.info(f"Initiate URL: {self.initiate_url}")
            _logger.info(f"Payload: {json.dumps(payload)}")

            response = requests.post(
                self.initiate_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            _logger.info(f"Payout initiation response status: {response.status_code}")
            _logger.info(f"Payout initiation response body: {response.text}")

            if response.status_code == 200:
                data = response.json()
                _logger.info(f"Payout initiation parsed data: {data}")

                # Handle both response formats:
                # - Sandbox: {"payoutID": "..."}
                # - Production: {"payoutID": "...", "statusCode": "0000", "statusMessage": "Successful"}
                if data.get('payoutID') and (not data.get('statusCode') or data.get('statusCode') == '0000'):
                    _logger.info(f"Payout initiated - PayoutID: {data.get('payoutID')}")
                    return {
                        'success': True,
                        **data
                    }
                else:
                    _logger.warning(f"Payout initiation failed: {data.get('statusMessage', 'No payoutID received')}")
                    return {
                        'success': False,
                        'errorMessage': data.get('statusMessage', 'No payoutID received'),
                        **data
                    }
            else:
                _logger.error(f"Payout initiation failed with HTTP {response.status_code}")
                _logger.error(f"Response body: {response.text}")

                try:
                    error_data = response.json()
                    return {
                        'success': False,
                        'statusCode': error_data.get('statusCode', ''),
                        'errorMessage': error_data.get('statusMessage', f'HTTP Error: {response.status_code}'),
                    }
                except:
                    return {
                        'success': False,
                        'errorMessage': f'HTTP Error: {response.status_code}',
                        'errorDetails': response.text,
                    }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Payout initiation network error: {str(e)}")
            return {
                'success': False,
                'errorMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Payout initiation error: {str(e)}")
            return {
                'success': False,
                'errorMessage': f'Error: {str(e)}',
            }

    def b2b_payment(self, payout_id: str, amount: float, receiver_msisdn: str,
                   merchant_invoice_number: str, currency: str = 'BDT') -> Dict:
        """
        Send B2B payment to merchant account.

        Args:
            payout_id: Payout ID from initiate_payout
            amount: Amount to send (minimum 1.00)
            receiver_msisdn: Receiver merchant's bKash account number
            merchant_invoice_number: Unique invoice number
            currency: Currency code (default: 'BDT')

        Returns:
            dict: B2B payment response

        Response format:
        {
            'trxID': '{transaction_id}',
            'payoutID': '{payout_id}',
            'transactionStatus': 'Completed',
            'amount': '100.00',
            'currency': 'BDT',
            'merchantInvoiceNumber': 'Sample-Invoice_123',
            'completedTime': '2021-10-19T16:15:35:527 GMT+0600',
            'senderMSISDN': '{sender_msisdn}',
            'receiverMSISDN': '{receiver_msisdn}',
            'b2bFee': '10.00'
        }
        """
        # Build payload
        payload = {
            'payoutID': payout_id,
            'amount': f"{amount:.2f}",
            'currency': currency,
            'merchantInvoiceNumber': merchant_invoice_number,
            'receiverMSISDN': receiver_msisdn,
        }

        try:
            # Get auth headers
            token = self.auth.get_access_token()

            headers = {
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'Authorization': token,
                'X-App-Key': self.auth.app_key,
            }

            _logger.info(f"Processing B2B payout: {amount} BDT to {receiver_msisdn}")
            _logger.info(f"B2B URL: {self.b2b_url}")
            _logger.info(f"Payout ID: {payout_id}")
            _logger.info(f"Payload: {json.dumps(payload)}")

            response = requests.post(
                self.b2b_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            _logger.info(f"B2B payout response status: {response.status_code}")

            if response.status_code == 200:
                data = response.json()

                if data.get('transactionStatus') == 'Completed':
                    _logger.info(f"B2B payout successful - TrxID: {data.get('trxID')}")
                    return {
                        'success': True,
                        **data
                    }
                else:
                    _logger.warning(f"B2B payout status: {data.get('transactionStatus')}")
                    return {
                        'success': False,
                        'errorMessage': f"Transaction status: {data.get('transactionStatus')}",
                        **data
                    }
            else:
                _logger.error(f"B2B payout failed with HTTP {response.status_code}")
                _logger.error(f"Response body: {response.text}")

                try:
                    error_data = response.json()
                    return {
                        'success': False,
                        'statusCode': error_data.get('statusCode', ''),
                        'errorMessage': error_data.get('statusMessage', f'HTTP Error: {response.status_code}'),
                    }
                except:
                    return {
                        'success': False,
                        'errorMessage': f'HTTP Error: {response.status_code}',
                        'errorDetails': response.text,
                    }

        except requests.exceptions.RequestException as e:
            _logger.error(f"B2B payout network error: {str(e)}")
            return {
                'success': False,
                'errorMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"B2B payout error: {str(e)}")
            return {
                'success': False,
                'errorMessage': f'Error: {str(e)}',
            }

    def validate_msisdn(self, msisdn: str) -> tuple:
        """
        Validate Bangladesh merchant mobile number.

        Args:
            msisdn: Mobile number to validate

        Returns:
            tuple: (is_valid, formatted_msisdn, error_message)
        """
        # Remove spaces and special characters
        msisdn = ''.join(filter(str.isdigit, msisdn))

        # Check if starts with country code
        if msisdn.startswith('880'):
            msisdn = '0' + msisdn[3:]
        elif msisdn.startswith('88'):
            msisdn = '0' + msisdn[2:]

        # Validate length (11 digits)
        if len(msisdn) != 11:
            return False, msisdn, f"Invalid mobile number length: {len(msisdn)}. Must be 11 digits."

        # Validate starts with 01
        if not msisdn.startswith('01'):
            return False, msisdn, "Mobile number must start with 01"

        return True, msisdn, None

    def validate_amount(self, amount: float) -> tuple:
        """
        Validate B2B payout amount.

        Args:
            amount: Amount to validate

        Returns:
            tuple: (is_valid, error_message)
        """
        if amount < 1.00:
            return False, "Minimum B2B payout amount is 1.00 BDT"

        return True, None
