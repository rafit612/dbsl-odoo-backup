"""
bKash Organization Balance API Client

Handles wallet balance queries for collection and disbursement accounts.
"""

import json
import requests
import logging
from typing import Dict
from datetime import datetime, timedelta

from odoo.exceptions import ValidationError
from odoo.addons.dbsl_payment_bkash.bkash.auth import BkashAuth
from odoo.addons.dbsl_payment_bkash.bkash import _constants as const

_logger = logging.getLogger(__name__)


class BkashBalanceAPI:
    """
    bKash Balance API client for checking organization wallet balances.

    Supports:
    - Collection wallet balance
    - Disbursement wallet balance
    - Rate limiting (1 minute interval)
    """

    # Class-level cache for rate limiting
    _last_check_time = None
    _min_interval = 60  # 1 minute in seconds

    def __init__(self, is_sandbox: bool = True, username: str = '', password: str = '',
                 app_key: str = '', app_secret: str = ''):
        """
        Initialize bKash Balance API client.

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
        self.balance_url = self.base_url + const.ENDPOINTS['organization_balance']

    def check_rate_limit(self) -> bool:
        """
        Check if enough time has passed since last balance check.
        bKash requires 1 minute interval between consecutive calls.

        Returns:
            bool: True if can proceed, False if need to wait
        """
        if BkashBalanceAPI._last_check_time is None:
            return True

        time_elapsed = (datetime.now() - BkashBalanceAPI._last_check_time).total_seconds()
        return time_elapsed >= BkashBalanceAPI._min_interval

    def get_remaining_wait_time(self) -> int:
        """
        Get remaining seconds to wait before next balance check.

        Returns:
            int: Seconds to wait, 0 if can check now
        """
        if BkashBalanceAPI._last_check_time is None:
            return 0

        time_elapsed = (datetime.now() - BkashBalanceAPI._last_check_time).total_seconds()
        remaining = BkashBalanceAPI._min_interval - time_elapsed

        return max(0, int(remaining))

    def query_organization_balance(self, force: bool = False) -> Dict:
        """
        Query organization wallet balances (collection and disbursement).

        Args:
            force: If True, bypass rate limiting (use with caution)

        Returns:
            dict: Organization balance response with both wallet details

        Response format:
        {
            'organizationBalance': [
                {
                    'accountTypeName': 'Organization eMoney Account',
                    'accountStatus': 'Active',
                    'accountHolderName': '...',
                    'currency': 'BDT',
                    'currentBalance': '242677.22',
                    'availableBalance': '242677.22',
                    'updateTime': '2019-07-14T09:46:45:112 GMT+0000'
                },
                {
                    'accountTypeName': 'Organization Disbursement eMoney Account',
                    ...
                }
            ]
        }
        """
        # Check rate limiting
        if not force and not self.check_rate_limit():
            wait_time = self.get_remaining_wait_time()
            raise ValidationError(
                f"Please wait {wait_time} seconds before checking balance again. "
                f"bKash requires 1 minute interval between balance checks for security."
            )

        try:
            # Get auth headers - organization balance API only needs 4 headers:
            # Content-Type, Accept, Authorization (id_token), X-App-Key
            token = self.auth.get_access_token()

            headers = {
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'Authorization': token,  # id_token value (no "Bearer" prefix)
                'X-App-Key': self.auth.app_key,
            }

            _logger.info("Querying bKash organization balance")
            _logger.info(f"Balance URL: {self.balance_url}")
            _logger.info(f"Request Headers:")
            _logger.info(f"  Content-Type: {headers['Content-Type']}")
            _logger.info(f"  Accept: {headers['Accept']}")
            _logger.info(f"  Authorization: {token[:20]}... (masked)")
            _logger.info(f"  X-App-Key: {self.auth.app_key}")

            response = requests.get(
                self.balance_url,
                headers=headers,
                timeout=const.DEFAULT_TIMEOUT
            )

            # Update last check time
            BkashBalanceAPI._last_check_time = datetime.now()

            _logger.info(f"Balance API response status: {response.status_code}")

            if response.status_code == 200:
                data = response.json()
                _logger.info(f"Balance query successful: {len(data.get('organizationBalance', []))} accounts found")
                return data
            else:
                _logger.error(f"Balance query failed with HTTP {response.status_code}")
                _logger.error(f"Response body: {response.text}")

                # Try to parse error response
                try:
                    error_data = response.json()
                    return {
                        'error': True,
                        'errorCode': error_data.get('errorCode', ''),
                        'errorMessage': error_data.get('errorMessage', f'HTTP Error: {response.status_code}'),
                    }
                except:
                    return {
                        'error': True,
                        'errorMessage': f'HTTP Error: {response.status_code}',
                        'errorDetails': response.text,
                    }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Balance query network error: {str(e)}")
            return {
                'error': True,
                'errorMessage': f'Network error: {str(e)}',
            }
        except Exception as e:
            _logger.error(f"Balance query error: {str(e)}")
            return {
                'error': True,
                'errorMessage': f'Error: {str(e)}',
            }

    def get_collection_balance(self) -> Dict:
        """
        Get collection wallet balance only.

        Returns:
            dict: Collection wallet details or error
        """
        response = self.query_organization_balance()

        if response.get('error'):
            return response

        balances = response.get('organizationBalance', [])
        for account in balances:
            if account.get('accountTypeName') == 'Organization eMoney Account':
                return account

        return {
            'error': True,
            'errorMessage': 'Collection wallet not found in response'
        }

    def get_disbursement_balance(self) -> Dict:
        """
        Get disbursement wallet balance only.

        Returns:
            dict: Disbursement wallet details or error
        """
        response = self.query_organization_balance()

        if response.get('error'):
            return response

        balances = response.get('organizationBalance', [])
        for account in balances:
            if account.get('accountTypeName') == 'Organization Disbursement eMoney Account':
                return account

        return {
            'error': True,
            'errorMessage': 'Disbursement wallet not found in response'
        }

    def format_balance_summary(self, response: Dict) -> str:
        """
        Format balance response into a human-readable summary.

        Args:
            response: API response from query_organization_balance

        Returns:
            str: Formatted summary text
        """
        if response.get('error'):
            return f"Error: {response.get('errorMessage', 'Unknown error')}"

        balances = response.get('organizationBalance', [])
        if not balances:
            return "No wallet information available"

        summary_lines = []
        for account in balances:
            account_type = account.get('accountTypeName', 'Unknown Account')
            if 'Disbursement' in account_type:
                wallet_name = "💳 Disbursement Wallet"
            else:
                wallet_name = "💰 Collection Wallet"

            summary_lines.append(f"{wallet_name}:")
            summary_lines.append(f"  Status: {account.get('accountStatus', 'N/A')}")
            summary_lines.append(f"  Current Balance: {account.get('currentBalance', '0')} {account.get('currency', 'BDT')}")
            summary_lines.append(f"  Available Balance: {account.get('availableBalance', '0')} {account.get('currency', 'BDT')}")
            summary_lines.append(f"  Last Update: {account.get('updateTime', 'N/A')}")
            summary_lines.append("")

        return "\n".join(summary_lines)
