# -*- coding: utf-8 -*-

from odoo import http
from odoo.http import request
import logging

_logger = logging.getLogger(__name__)


class MessengerOAuthController(http.Controller):
    """
    OAuth callback handler for Instagram Business Login
    This endpoint is called after user authorizes the app
    """

    @http.route('/meta_callback', type='http', auth='public', methods=['GET'], csrf=False)
    def meta_oauth_callback(self, **kw):
        """
        Handle OAuth callback from Meta/Instagram

        URL: https://yourdomain.com/meta_callback

        Query parameters:
        - code: Authorization code
        - state: Security state parameter (optional)
        - error: Error code if authorization failed
        - error_description: Error description
        """
        _logger.info(f"OAuth callback received with params: {kw}")

        # Check for errors
        if 'error' in kw:
            error_msg = kw.get('error_description', kw.get('error', 'Unknown error'))
            _logger.error(f"OAuth error: {error_msg}")
            return request.render('messenger.oauth_error', {
                'error': kw.get('error'),
                'error_description': error_msg
            })

        # Get authorization code
        auth_code = kw.get('code')
        if not auth_code:
            _logger.error("No authorization code received")
            return request.render('messenger.oauth_error', {
                'error': 'missing_code',
                'error_description': 'No authorization code received from Meta'
            })

        _logger.info(f"Authorization code received: {auth_code[:20]}...")

        # Success page with instructions
        return request.render('messenger.oauth_success', {
            'auth_code': auth_code,
            'instructions': True
        })

    @http.route('/messenger/oauth/exchange_token', type='jsonrpc', auth='user')
    def exchange_token(self, code, app_id, app_secret):
        """
        Exchange authorization code for access token

        This is called from the success page JavaScript
        to exchange the code for a long-lived token
        """
        import requests

        try:
            # Exchange code for short-lived token
            url = "https://graph.facebook.com/v21.0/oauth/access_token"
            params = {
                'client_id': app_id,
                'client_secret': app_secret,
                'code': code,
                'redirect_uri': request.httprequest.url_root.rstrip('/') + '/meta_callback'
            }

            response = requests.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            short_token = data.get('access_token')

            # Exchange for long-lived token
            long_token_url = "https://graph.facebook.com/v21.0/oauth/access_token"
            long_params = {
                'grant_type': 'fb_exchange_token',
                'client_id': app_id,
                'client_secret': app_secret,
                'fb_exchange_token': short_token
            }

            long_response = requests.get(long_token_url, params=long_params)
            long_response.raise_for_status()
            long_data = long_response.json()

            return {
                'success': True,
                'access_token': long_data.get('access_token'),
                'token_type': long_data.get('token_type'),
                'expires_in': long_data.get('expires_in', 0)
            }

        except Exception as e:
            _logger.error(f"Token exchange error: {e}")
            return {
                'success': False,
                'error': str(e)
            }
