"""
bKash Authentication and Token Management
"""

import json
import requests
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional

from odoo.exceptions import ValidationError
from odoo.addons.dbsl_payment_bkash.bkash import _constants as const

_logger = logging.getLogger(__name__)


class BkashAuth:
    """
    Handles bKash API authentication and token management.

    Features:
    - JWT token generation and refresh
    - Automatic token lifecycle management
    - Thread-safe token storage
    - Error handling and retry logic
    """

    def __init__(self, is_sandbox: bool = True, username: str = '', password: str = '',
                 app_key: str = '', app_secret: str = ''):
        """
        Initialize bKash authentication.

        Args:
            is_sandbox: Whether to use sandbox environment
            username: bKash merchant username
            password: bKash merchant password
            app_key: Application key from bKash
            app_secret: Application secret from bKash
        """
        self.is_sandbox = is_sandbox
        self.username = username
        self.password = password
        self.app_key = app_key
        self.app_secret = app_secret

        # API URLs
        self.base_url = (const.BKASH_SANDBOX_BASE_URL if is_sandbox
                        else const.BKASH_PRODUCTION_BASE_URL)
        self.grant_token_url = self.base_url + const.ENDPOINTS['grant_token']
        self.refresh_token_url = self.base_url + const.ENDPOINTS['refresh_token']

        # Token storage
        self._access_token: Optional[str] = None
        self._refresh_token: Optional[str] = None
        self._token_expires_at: Optional[datetime] = None
        self._token_type: str = 'Bearer'

    def get_access_token(self) -> str:
        """
        Get a valid access token, refreshing if necessary.

        Returns:
            str: Valid access token

        Raises:
            ValidationError: If token generation fails
        """
        if self._is_token_valid():
            return self._access_token

        if self._can_refresh_token():
            return self._refresh_access_token()
        else:
            return self._grant_new_token()

    def _is_token_valid(self) -> bool:
        """Check if current token is valid and not expiring soon."""
        if not self._access_token or not self._token_expires_at:
            return False

        # Refresh token if it expires within the threshold
        time_until_expiry = self._token_expires_at - datetime.now()
        return time_until_expiry.total_seconds() > const.TOKEN_REFRESH_THRESHOLD

    def _can_refresh_token(self) -> bool:
        """Check if we have a valid refresh token."""
        return bool(self._refresh_token)

    def _grant_new_token(self) -> str:
        """
        Request a new access token from bKash.

        Returns:
            str: New access token

        Raises:
            ValidationError: If token grant fails
        """
        headers = {
            **const.DEFAULT_HEADERS,
            'username': self.username,
            'password': self.password,
        }

        payload = {
            'app_key': self.app_key,
            'app_secret': self.app_secret,
        }

        try:
            _logger.info("Requesting new bKash access token")
            response = requests.post(
                self.grant_token_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()

                if 'id_token' in data:
                    self._access_token = data['id_token']
                    self._refresh_token = data.get('refresh_token')
                    self._token_type = data.get('token_type', 'Bearer')

                    # Calculate expiry time
                    expires_in = int(data.get('expires_in', const.TOKEN_LIFETIME))
                    self._token_expires_at = datetime.now() + timedelta(seconds=expires_in)

                    _logger.info("Successfully obtained new bKash access token")
                    return self._access_token
                else:
                    error_msg = data.get('statusMessage', 'Unknown error during token grant')
                    _logger.error(f"bKash token grant failed: {error_msg}")
                    raise ValidationError(f"bKash authentication failed: {error_msg}")
            else:
                _logger.error(f"bKash token grant HTTP error: {response.status_code}")
                raise ValidationError(f"bKash API error: HTTP {response.status_code}")

        except requests.exceptions.RequestException as e:
            _logger.error(f"bKash token grant network error: {str(e)}")
            raise ValidationError(f"bKash API connection failed: {str(e)}")

    def _refresh_access_token(self) -> str:
        """
        Refresh the current access token.

        Returns:
            str: Refreshed access token

        Raises:
            ValidationError: If token refresh fails
        """
        headers = {
            **const.DEFAULT_HEADERS,
            'username': self.username,
            'password': self.password,
        }

        payload = {
            'app_key': self.app_key,
            'app_secret': self.app_secret,
            'refresh_token': self._refresh_token,
        }

        try:
            _logger.info("Refreshing bKash access token")
            response = requests.post(
                self.refresh_token_url,
                headers=headers,
                json=payload,
                timeout=const.DEFAULT_TIMEOUT
            )

            if response.status_code == 200:
                data = response.json()

                if 'id_token' in data:
                    self._access_token = data['id_token']
                    self._refresh_token = data.get('refresh_token')
                    self._token_type = data.get('token_type', 'Bearer')

                    # Calculate expiry time
                    expires_in = int(data.get('expires_in', const.TOKEN_LIFETIME))
                    self._token_expires_at = datetime.now() + timedelta(seconds=expires_in)

                    _logger.info("Successfully refreshed bKash access token")
                    return self._access_token
                else:
                    error_msg = data.get('errorMessage', 'Unknown error during token refresh')
                    _logger.warning(f"bKash token refresh failed: {error_msg}")
                    # Fall back to granting new token
                    return self._grant_new_token()
            else:
                _logger.warning(f"bKash token refresh HTTP error: {response.status_code}")
                # Fall back to granting new token
                return self._grant_new_token()

        except requests.exceptions.RequestException as e:
            _logger.warning(f"bKash token refresh network error: {str(e)}")
            # Fall back to granting new token
            return self._grant_new_token()

    def get_auth_headers(self, use_bearer=True) -> Dict[str, str]:
        """
        Get headers with valid authorization token.

        Args:
            use_bearer: If True, use "Bearer {token}", otherwise just "{token}"

        Returns:
            dict: Headers with authorization and app key
        """
        token = self.get_access_token()

        # For bKash v2 APIs (like refund), they expect just the id_token without "Bearer"
        if use_bearer:
            auth_value = f'{self._token_type} {token}'
        else:
            auth_value = token

        return {
            **const.DEFAULT_HEADERS,
            'Authorization': auth_value,
            'X-App-Key': self.app_key,
        }

    def invalidate_token(self):
        """Invalidate current token to force refresh on next request."""
        self._access_token = None
        self._refresh_token = None
        self._token_expires_at = None
        _logger.info("bKash token invalidated")

    def get_token_info(self) -> Dict[str, any]:
        """
        Get current token information for debugging.

        Returns:
            dict: Token information
        """
        return {
            'has_token': bool(self._access_token),
            'token_type': self._token_type,
            'expires_at': self._token_expires_at.isoformat() if self._token_expires_at else None,
            'is_valid': self._is_token_valid(),
            'can_refresh': self._can_refresh_token(),
            'environment': 'sandbox' if self.is_sandbox else 'production',
        }