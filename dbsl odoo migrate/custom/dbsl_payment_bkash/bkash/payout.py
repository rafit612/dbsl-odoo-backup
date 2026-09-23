"""
bKash B2C Payout API Client

Handles business-to-customer payments (disbursements).
"""

import json
import requests
import logging
from typing import Dict

from odoo.exceptions import ValidationError
from odoo.addons.dbsl_payment_bkash.bkash.auth import BkashAuth
from odoo.addons.dbsl_payment_bkash.bkash import _constants as const

_logger = logging.getLogger(__name__)


class BkashPayoutAPI:
    """
    bKash B2C Payout API client for sending money to customers.

    Supports:
    - B2C payments to personal bKash accounts
    - Automatic invoice number generation
    - Transaction tracking
    """

    def __init__(self, is_sandbox: bool = True, username: str = '', password: str = '',
                 app_key: str = '', app_secret: str = ''):
        """
        Initialize bKash Payout API client.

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
        self.b2c_payout_url = self.base_url + const.ENDPOINTS['b2c_payout']

    def b2c_payment(self, amount: float, receiver_msisdn: str,
                   merchant_invoice_number: str, currency: str = 'BDT') -> Dict:
        """
        Send money to a customer's personal bKash account (B2C Payout).

        Args:
            amount: Amount to send
            receiver_msisdn: Receiver's bKash wallet number (e.g., '01712345678')
            merchant_invoice_number: Unique invoice number for this payout
            currency: Currency code (default: 'BDT')

        Returns:
            dict: Payout response

        Response format:
        {
            'trxID': 'CJ123ABC',
            'transactionStatus': 'Completed',
            'amount': '100.00',
            'currency': 'BDT',
            'merchantInvoiceNumber': 'INV001',
            'completedTime': '2025-10-03T10:30:45:123 GMT+0600',
            'receiverMSISDN': '01712345678',
            'b2cFee': '5.00'
        }
        """
        # Build payload - format amount with 2 decimals
        payload = {
            'amount': f"{amount:.2f}",
            'currency': currency,
            'merchantInvoiceNumber': merchant_invoice_number,
            'receiverMSISDN': receiver_msisdn,
        }

        try:
            # Get auth headers - B2C payout uses id_token without "Bearer"
            token = self.auth.get_access_token()

            headers = {
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'Authorization': token,  # id_token value (no "Bearer" prefix)
                'X-App-Key': self.auth.app_key,
            }

            _logger.info(f"Processing bKash B2C payout: {amount} BDT to {receiver_msisdn}")
            _logger.info(f"Payout URL: {self.b2c_payout_url}")
            _logger.info(f"Invoice Number: {merchant_invoice_number}")
            _logger.info(f"Payload: {json.dumps(payload)}")

            response = requests.post(
                self.b2c_payout_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            _logger.info(f"B2C Payout response status: {response.status_code}")

            if response.status_code == 200:
                data = response.json()

                # Check transaction status
                if data.get('transactionStatus') == 'Completed':
                    _logger.info(f"B2C payout successful - TrxID: {data.get('trxID')}")
                    return {
                        'success': True,
                        **data
                    }
                else:
                    _logger.warning(f"B2C payout status: {data.get('transactionStatus')}")
                    return {
                        'success': False,
                        'errorMessage': f"Transaction status: {data.get('transactionStatus')}",
                        **data
                    }
            else:
                _logger.error(f"B2C payout failed with HTTP {response.status_code}")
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
            _logger.error(f"B2C payout network error: {str(e)}")
            return {
                'success': False,
                'errorMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"B2C payout error: {str(e)}")
            return {
                'success': False,
                'errorMessage': f'Error: {str(e)}',
            }

    def validate_msisdn(self, msisdn: str) -> tuple:
        """
        Validate and format Bangladesh mobile number.

        Args:
            msisdn: Mobile number to validate

        Returns:
            tuple: (is_valid, formatted_msisdn, error_message)
        """
        # Remove spaces and special characters
        msisdn = ''.join(filter(str.isdigit, msisdn))

        # Check if starts with country code
        if msisdn.startswith('880'):
            msisdn = '0' + msisdn[3:]  # Convert 8801712345678 to 01712345678
        elif msisdn.startswith('88'):
            msisdn = '0' + msisdn[2:]  # Convert 881712345678 to 01712345678

        # Validate length (should be 11 digits: 01XXXXXXXXX)
        if len(msisdn) != 11:
            return False, msisdn, f"Invalid mobile number length: {len(msisdn)}. Must be 11 digits."

        # Validate starts with 01
        if not msisdn.startswith('01'):
            return False, msisdn, "Mobile number must start with 01"

        # Validate operator prefix (01X where X is 3-9)
        valid_prefixes = ['013', '014', '015', '016', '017', '018', '019']
        if msisdn[:3] not in valid_prefixes:
            return False, msisdn, f"Invalid operator prefix: {msisdn[:3]}"

        return True, msisdn, None

    def validate_amount(self, amount: float) -> tuple:
        """
        Validate payout amount.

        Args:
            amount: Amount to validate

        Returns:
            tuple: (is_valid, error_message)
        """
        if amount <= 0:
            return False, "Amount must be greater than 0"

        # bKash might have minimum/maximum limits
        if amount < 10:
            return False, "Minimum payout amount is 10 BDT"

        if amount > 100000:
            return False, "Maximum payout amount is 100,000 BDT per transaction"

        return True, None
