"""
shurjoPay Payment Provider Model
"""

import logging
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class PaymentProvider(models.Model):
    """shurjoPay Payment Provider with secure payment processing."""
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('shurjopay', "shurjoPay")],
        ondelete={'shurjopay': 'set default'}
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Auto-provision a dedicated shurjoPay journal for every new shurjoPay provider.

        This covers multi-company/branch setups: whenever a shurjoPay provider is created
        for a company or branch (e.g. by duplicating the provider into a new company), that
        company gets its own dedicated journal automatically, without manual configuration.
        """
        providers = super().create(vals_list)
        providers.filtered(lambda p: p.code == 'shurjopay')._ensure_shurjopay_journal()
        return providers

    def _ensure_shurjopay_journal(self):
        """Create (if needed) and link a dedicated shurjoPay bank journal per company."""
        for provider in self:
            company = provider.company_id or self.env.company
            try:
                account = self.env['account.account'].search([
                    ('code', '=', '101004'),
                    ('company_id', '=', company.id),
                ], limit=1)
                if not account:
                    account = self.env['account.account'].create({
                        'name': 'shurjoPay',
                        'code': '101004',
                        'account_type': 'asset_cash',
                        'company_id': company.id,
                    })

                journal = self.env['account.journal'].search([
                    ('code', '=', 'BNK3'),
                    ('company_id', '=', company.id),
                ], limit=1)
                if not journal:
                    journal = self.env['account.journal'].create({
                        'name': 'shurjoPay',
                        'code': 'BNK3',
                        'type': 'bank',
                        'company_id': company.id,
                        'default_account_id': account.id,
                    })

                provider.journal_id = journal.id
                _logger.info(
                    f"shurjoPay: journal BNK3 ensured and linked for provider {provider.id} "
                    f"(company {company.id})"
                )
            except Exception as e:
                _logger.warning(
                    f"shurjoPay: could not auto-configure journal for provider {provider.id} "
                    f"(company {company.id}): {e}"
                )

    # shurjoPay Credentials
    shurjopay_merchant_username = fields.Char(
        string="Merchant Username",
        required_if_provider='shurjopay',
        groups='base.group_system',
        help="Merchant username provided by shurjoPay"
    )

    shurjopay_merchant_password = fields.Char(
        string="Merchant Password",
        required_if_provider='shurjopay',
        groups='base.group_system',
        help="Merchant password provided by shurjoPay"
    )

    shurjopay_merchant_key_prefix = fields.Char(
        string="Merchant Key Prefix",
        required_if_provider='shurjopay',
        groups='base.group_system',
        help="Merchant key prefix provided by shurjoPay"
    )

    # API Configuration
    shurjopay_api_url = fields.Char(
        string="API URL",
        compute='_compute_shurjopay_api_url',
        help="shurjoPay API endpoint based on environment"
    )

    shurjopay_token = fields.Char(
        string="Access Token",
        help="Authentication token for shurjoPay API",
        readonly=True
    )

    shurjopay_token_expiry = fields.Datetime(
        string="Token Expiry",
        help="When the access token expires",
        readonly=True
    )

    shurjopay_store_id = fields.Integer(
        string="Store ID",
        help="Store ID from shurjoPay token response",
        readonly=True
    )

    # Callback URLs
    shurjopay_success_url = fields.Char(
        string="Success URL",
        compute='_compute_shurjopay_urls',
        store=True,
        readonly=False,
        help="URL where shurjoPay redirects after successful payment"
    )

    shurjopay_fail_url = fields.Char(
        string="Failure URL",
        compute='_compute_shurjopay_urls',
        store=True,
        readonly=False,
        help="URL where shurjoPay redirects after failed payment"
    )

    shurjopay_cancel_url = fields.Char(
        string="Cancel URL",
        compute='_compute_shurjopay_urls',
        store=True,
        readonly=False,
        help="URL where shurjoPay redirects after cancelled payment"
    )

    shurjopay_ipn_url = fields.Char(
        string="IPN Webhook URL",
        compute='_compute_shurjopay_urls',
        store=True,
        readonly=False,
        help="Instant Payment Notification webhook URL for shurjoPay"
    )

    def write(self, vals):
        """Override write to clear token when state changes."""
        # If state is being changed for shurjoPay providers, clear the cached token
        if 'state' in vals:
            for provider in self:
                if provider.code == 'shurjopay':
                    vals.update({
                        'shurjopay_token': False,
                        'shurjopay_token_expiry': False,
                        'shurjopay_store_id': False,
                    })
                    _logger.info(f"shurjoPay: State changed for provider {provider.id}, clearing cached token and store_id")
                    break  # Only need to update vals once
        return super().write(vals)

    @api.depends('state')
    def _compute_shurjopay_api_url(self):
        """Compute shurjoPay API URL based on environment."""
        for provider in self:
            if provider.code == 'shurjopay':
                if provider.state == 'test':
                    provider.shurjopay_api_url = 'https://sandbox.shurjopayment.com'
                else:
                    provider.shurjopay_api_url = 'https://engine.shurjopayment.com'
            else:
                provider.shurjopay_api_url = False

    @api.depends('code')
    def _compute_shurjopay_urls(self):
        """Compute all shurjoPay callback URLs."""
        for provider in self:
            if provider.code == 'shurjopay':
                urls = provider._get_shurjopay_urls()
                provider.shurjopay_success_url = urls['success_url']
                provider.shurjopay_fail_url = urls['fail_url']
                provider.shurjopay_cancel_url = urls['cancel_url']
                provider.shurjopay_ipn_url = urls['ipn_url']
            else:
                provider.shurjopay_success_url = False
                provider.shurjopay_fail_url = False
                provider.shurjopay_cancel_url = False
                provider.shurjopay_ipn_url = False

    def _get_shurjopay_urls(self):
        """Get shurjoPay callback URLs."""
        self.ensure_one()

        # If custom URLs are already set, use them
        if (self.shurjopay_success_url and self.shurjopay_fail_url and
                self.shurjopay_cancel_url and self.shurjopay_ipn_url):
            return {
                'success_url': self.shurjopay_success_url,
                'fail_url': self.shurjopay_fail_url,
                'cancel_url': self.shurjopay_cancel_url,
                'ipn_url': self.shurjopay_ipn_url,
            }

        # Otherwise compute default URLs
        base_url = self.get_base_url()

        # Ensure HTTPS for production
        if self.state == 'enabled' and base_url.startswith('http://'):
            base_url = base_url.replace('http://', 'https://', 1)

        base_url = base_url.rstrip('/')

        return {
            'success_url': f"{base_url}/payment/shurjopay/success",
            'fail_url': f"{base_url}/payment/shurjopay/fail",
            'cancel_url': f"{base_url}/payment/shurjopay/cancel",
            'ipn_url': f"{base_url}/payment/shurjopay/ipn",
        }

    def _get_shurjopay_verification_url(self):
        """Get shurjoPay verification API URL."""
        self.ensure_one()
        base_url = self.shurjopay_api_url.rstrip('/')
        return f"{base_url}/api/verification"

    def _get_shurjopay_payment_url(self):
        """Get shurjoPay payment initiation API URL."""
        self.ensure_one()
        base_url = self.shurjopay_api_url.rstrip('/')
        return f"{base_url}/api/secret-pay"

    def _get_shurjopay_token_url(self):
        """Get shurjoPay token generation API URL."""
        self.ensure_one()
        base_url = self.shurjopay_api_url.rstrip('/')
        return f"{base_url}/api/get_token"

    def _get_default_payment_method_codes(self):
        """Return default payment method codes for shurjoPay."""
        if self.code == 'shurjopay':
            return ['shurjopay']
        return super()._get_default_payment_method_codes()

    def _get_supported_currencies(self):
        """Return supported currencies for shurjoPay."""
        if self.code == 'shurjopay':
            # shurjoPay primarily supports BDT
            supported = ['BDT']
            return self.env['res.currency'].search([('name', 'in', supported)])
        return super()._get_supported_currencies()

    def _get_shurjopay_token(self):
        """Get or refresh shurjoPay authentication token."""
        self.ensure_one()

        # Check if we have a valid token and store_id
        if (self.shurjopay_token and self.shurjopay_token_expiry and
                self.shurjopay_store_id and
                fields.Datetime.now() < self.shurjopay_token_expiry):
            return self.shurjopay_token

        # Get new token
        import requests
        import json
        from datetime import datetime, timedelta

        try:
            token_url = self._get_shurjopay_token_url()

            payload = {
                'username': self.shurjopay_merchant_username,
                'password': self.shurjopay_merchant_password
            }

            headers = {
                'Content-Type': 'application/json'
            }

            response = requests.post(token_url, json=payload, headers=headers, timeout=30)
            response.raise_for_status()

            result = response.json()

            _logger.info(f"shurjoPay token response: sp_code={result.get('sp_code')}, message={result.get('message')}")

            # Check for successful response (sp_code should be "200")
            sp_code = str(result.get('sp_code', ''))
            if sp_code != '200' and not result.get('token'):
                error_msg = result.get('message', 'Unknown error')
                raise ValidationError(_("Failed to get shurjoPay token: %s (code: %s)") % (error_msg, sp_code))

            if result.get('token'):
                # Token expires in 3600 milliseconds (1 hour) according to API
                expiry_time = fields.Datetime.now() + timedelta(minutes=55)  # Refresh 5 minutes early

                # Get store_id from response (it's an integer)
                store_id = result.get('store_id')
                if not store_id:
                    raise ValidationError(_("No store_id in shurjoPay token response"))

                if isinstance(store_id, str):
                    store_id = int(store_id)

                self.write({
                    'shurjopay_token': result['token'],
                    'shurjopay_token_expiry': expiry_time,
                    'shurjopay_store_id': store_id
                })

                _logger.info(f"shurjoPay token refreshed successfully. Store ID: {store_id}, Token type: {result.get('token_type')}")
                return result['token']
            else:
                raise ValidationError(_("Failed to get shurjoPay token: %s") % result.get('message', 'Unknown error'))

        except requests.exceptions.RequestException as e:
            _logger.error(f"shurjoPay token request failed: {str(e)}")
            raise ValidationError(_("Failed to connect to shurjoPay: %s") % str(e))
        except Exception as e:
            _logger.error(f"shurjoPay token error: {str(e)}")
            raise ValidationError(_("shurjoPay authentication failed: %s") % str(e))

    def action_test_shurjopay_connection(self):
        """Test shurjoPay configuration and connection."""
        self.ensure_one()
        if self.code != 'shurjopay':
            return

        if not all([self.shurjopay_merchant_username, self.shurjopay_merchant_password,
                    self.shurjopay_merchant_key_prefix]):
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('shurjoPay Connection Test'),
                    'message': _('Please configure Merchant Username, Password, and Key Prefix first.'),
                    'type': 'warning',
                    'sticky': False,
                }
            }

        try:
            # Test token generation
            token = self._get_shurjopay_token()

            message = _(
                "shurjoPay Configuration Test:\n\n"
                "✓ Connection Successful!\n"
                "Environment: %s\n"
                "API URL: %s\n"
                "Merchant Username: %s\n"
                "Token: %s\n\n"
                "Configuration is working correctly."
            ) % (
                          'Sandbox' if self.state == 'test' else 'Production',
                          self.shurjopay_api_url,
                          self.shurjopay_merchant_username,
                          token[:20] + '...' if token else 'Not available'
                      )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('shurjoPay Connection Successful'),
                    'message': message,
                    'type': 'success',
                    'sticky': True,
                }
            }

        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('shurjoPay Connection Failed'),
                    'message': _('Connection test failed: %s') % str(e),
                    'type': 'danger',
                    'sticky': True,
                }
            }