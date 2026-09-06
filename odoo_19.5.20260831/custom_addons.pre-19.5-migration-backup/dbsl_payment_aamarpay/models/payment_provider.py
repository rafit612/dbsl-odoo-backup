"""
aamarPay Payment Provider Model
"""

import logging
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class PaymentProvider(models.Model):
    """aamarPay Payment Provider with secure payment processing."""
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('aamarpay', "aamarPay")],
        ondelete={'aamarpay': 'set default'}
    )

    # aamarPay Credentials
    aamarpay_store_id = fields.Char(
        string="Store ID",
        required_if_provider='aamarpay',
        groups='base.group_system',
        help="Store ID provided by aamarPay (e.g., aamarpaytest for sandbox)"
    )

    aamarpay_signature_key = fields.Char(
        string="Signature Key",
        required_if_provider='aamarpay',
        groups='base.group_system',
        help="Signature Key provided by aamarPay for authentication"
    )

    # API Configuration
    aamarpay_api_url = fields.Char(
        string="API URL",
        compute='_compute_aamarpay_api_url',
        help="aamarPay API endpoint based on environment"
    )

    # Callback URLs
    aamarpay_success_url = fields.Char(
        string="Success URL",
        compute='_compute_aamarpay_urls',
        store=True,
        readonly=False,
        help="URL where aamarPay redirects after successful payment"
    )

    aamarpay_fail_url = fields.Char(
        string="Failure URL",
        compute='_compute_aamarpay_urls',
        store=True,
        readonly=False,
        help="URL where aamarPay redirects after failed payment"
    )

    aamarpay_cancel_url = fields.Char(
        string="Cancel URL",
        compute='_compute_aamarpay_urls',
        store=True,
        readonly=False,
        help="URL where aamarPay redirects after cancelled payment"
    )

    aamarpay_ipn_url = fields.Char(
        string="IPN Webhook URL",
        compute='_compute_aamarpay_urls',
        store=True,
        readonly=False,
        help="Instant Payment Notification webhook URL - Provide this to aamarPay support team for webhook configuration"
    )

    @api.depends('state')
    def _compute_aamarpay_api_url(self):
        """Compute aamarPay API URL based on environment."""
        for provider in self:
            if provider.code == 'aamarpay':
                if provider.state == 'test':
                    provider.aamarpay_api_url = 'https://sandbox.aamarpay.com/index.php'
                else:
                    provider.aamarpay_api_url = 'https://secure.aamarpay.com/index.php'
            else:
                provider.aamarpay_api_url = False

    def _get_aamarpay_search_url(self):
        """Get aamarPay transaction search URL based on environment."""
        self.ensure_one()
        if self.state == 'test':
            return 'https://sandbox.aamarpay.com/api/v1/trxcheck/request.php'
        else:
            return 'https://secure.aamarpay.com/api/v1/trxcheck/request.php'

    @api.depends('code')
    def _compute_aamarpay_urls(self):
        """Compute all aamarPay callback URLs."""
        for provider in self:
            if provider.code == 'aamarpay':
                urls = provider._get_aamarpay_urls()
                provider.aamarpay_success_url = urls['success_url']
                provider.aamarpay_fail_url = urls['fail_url']
                provider.aamarpay_cancel_url = urls['cancel_url']
                provider.aamarpay_ipn_url = urls['ipn_url']
            else:
                provider.aamarpay_success_url = False
                provider.aamarpay_fail_url = False
                provider.aamarpay_cancel_url = False
                provider.aamarpay_ipn_url = False

    def _get_aamarpay_urls(self):
        """Get aamarPay callback URLs - use custom URLs if set, otherwise compute default."""
        self.ensure_one()

        # If custom URLs are already set, use them
        if self.aamarpay_success_url and self.aamarpay_fail_url and self.aamarpay_cancel_url and self.aamarpay_ipn_url:
            return {
                'success_url': self.aamarpay_success_url,
                'fail_url': self.aamarpay_fail_url,
                'cancel_url': self.aamarpay_cancel_url,
                'ipn_url': self.aamarpay_ipn_url,
            }

        # Otherwise compute default URLs
        base_url = self.get_base_url()

        # Ensure HTTPS for production
        if self.state == 'enabled' and base_url.startswith('http://'):
            base_url = base_url.replace('http://', 'https://', 1)

        base_url = base_url.rstrip('/')

        return {
            'success_url': f"{base_url}/payment/aamarpay/success",
            'fail_url': f"{base_url}/payment/aamarpay/fail",
            'cancel_url': f"{base_url}/payment/aamarpay/cancel",
            'ipn_url': f"{base_url}/payment/aamarpay/ipn",
        }

    def _get_default_payment_method_codes(self):
        """Return default payment method codes for aamarPay."""
        if self.code == 'aamarpay':
            return ['aamarpay']
        return super()._get_default_payment_method_codes()

    def _get_supported_currencies(self):
        """Return supported currencies for aamarPay."""
        if self.code == 'aamarpay':
            # aamarPay primarily supports BDT and USD
            supported = ['BDT', 'USD']
            return self.env['res.currency'].search([('name', 'in', supported)])
        return super()._get_supported_currencies()

    def _get_feature_support(self):
        """Return supported features for aamarPay."""
        if self.code == 'aamarpay':
            return {
                'fees': False,
                'authorize': False,
                'capture': False,
                'partial_capture': False,
                'void': False,
                'refund': 'full_only',
                'tokenization': False,
            }
        return super()._get_feature_support()

    @api.constrains('aamarpay_store_id', 'aamarpay_signature_key')
    def _check_aamarpay_credentials(self):
        """Validate aamarPay credentials."""
        for provider in self:
            if provider.code == 'aamarpay' and provider.state == 'enabled':
                if not provider.aamarpay_store_id or not provider.aamarpay_signature_key:
                    raise ValidationError(
                        _("Store ID and Signature Key are required for aamarPay in production mode.")
                    )

    def action_test_aamarpay_connection(self):
        """Test aamarPay configuration."""
        self.ensure_one()
        if self.code != 'aamarpay':
            return

        if not self.aamarpay_store_id or not self.aamarpay_signature_key:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('aamarPay Connection Test'),
                    'message': _('Please configure Store ID and Signature Key first.'),
                    'type': 'warning',
                    'sticky': False,
                }
            }

        message = _(
            "aamarPay Configuration:\n\n"
            "Environment: %s\n"
            "API URL: %s\n"
            "Store ID: %s\n"
            "Success URL: %s\n\n"
            "✓ Configuration looks good!\n"
            "Please test with a real transaction to verify connectivity."
        ) % (
            'Sandbox' if self.state == 'test' else 'Production',
            self.aamarpay_api_url,
            self.aamarpay_store_id,
            self.aamarpay_success_url,
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('aamarPay Configuration'),
                'message': message,
                'type': 'success',
                'sticky': True,
            }
        }
