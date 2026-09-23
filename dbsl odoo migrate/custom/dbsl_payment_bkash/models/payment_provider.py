"""
bKash Payment Provider Model
"""

import logging
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class PaymentProvider(models.Model):
    """
    bKash Payment Provider with multi-mode support.

    Supports three payment modes:
    - Agreement Mode (0000): For creating customer agreements
    - Tokenized Mode (0001): For repeat customers with stored agreements
    - Checkout Mode (0011): For new customers or one-time payments
    """
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('bkash', "bKash Payment Gateway")],
        ondelete={'bkash': 'set default'}
    )

    # bKash Credentials
    bkash_username = fields.Char(
        string="bKash Username",
        required_if_provider='bkash',
        groups='base.group_system',
        help="Username provided by bKash during merchant onboarding"
    )
    bkash_password = fields.Char(
        string="bKash Password",
        required_if_provider='bkash',
        groups='base.group_system',
        help="Password provided by bKash during merchant onboarding"
    )
    bkash_app_key = fields.Char(
        string="Application Key",
        required_if_provider='bkash',
        groups='base.group_system',
        help="Application Key provided by bKash during merchant onboarding"
    )
    bkash_app_secret = fields.Char(
        string="Application Secret",
        required_if_provider='bkash',
        groups='base.group_system',
        help="Application Secret provided by bKash during merchant onboarding"
    )

    # Payment Configuration
    bkash_payment_mode = fields.Selection([
        ('auto', 'Automatic (Tokenized for returning customers, Checkout for new)'),
        ('tokenized', 'Tokenized Only (Requires customer agreements)'),
        ('checkout', 'Checkout Only (Standard flow for all customers)'),
        ('both', 'Both (Allow customer to choose)')
    ],
        string="Payment Mode",
        default='auto',
        required_if_provider='bkash',
        help="""
        - Automatic: Best UX - tokenized for returning customers, checkout for new
        - Tokenized Only: Fast payments but requires agreement creation first
        - Checkout Only: Standard flow for all customers (phone + OTP + PIN)
        - Both: Show both options to customers
        """
    )

    bkash_enable_agreements = fields.Boolean(
        string="Enable Customer Agreements",
        default=True,
        help="Allow customers to save their bKash account for future payments"
    )

    bkash_enable_refunds = fields.Boolean(
        string="Enable Refunds",
        default=True,
        help="Allow partial and multiple refunds through bKash"
    )

    bkash_enable_disbursements = fields.Boolean(
        string="Enable Disbursements",
        default=False,
        help="Enable B2C payouts and B2B transfers (requires special permissions)"
    )

    # Callback URLs (computed)
    bkash_callback_url = fields.Char(
        string="Callback URL",
        compute='_compute_bkash_urls',
        help="Base callback URL to whitelist in bKash merchant dashboard"
    )

    bkash_success_url = fields.Char(
        string="Success URL",
        compute='_compute_bkash_urls',
        help="URL where bKash redirects after successful payment"
    )

    bkash_fail_url = fields.Char(
        string="Failure URL",
        compute='_compute_bkash_urls',
        help="URL where bKash redirects after failed payment"
    )

    bkash_cancel_url = fields.Char(
        string="Cancel URL",
        compute='_compute_bkash_urls',
        help="URL where bKash redirects after cancelled payment"
    )

    # Webhook Configuration
    bkash_webhook_url = fields.Char(
        string="Webhook URL",
        compute='_compute_bkash_urls',
        help="URL for receiving real-time payment notifications"
    )

    bkash_enable_webhooks = fields.Boolean(
        string="Enable Webhooks",
        default=True,
        help="Receive real-time payment notifications for better customer experience"
    )

    # Advanced Settings
    bkash_timeout = fields.Integer(
        string="API Timeout (seconds)",
        default=30,
        help="Timeout for bKash API calls"
    )

    bkash_max_refunds = fields.Integer(
        string="Maximum Refunds per Transaction",
        default=10,
        help="Maximum number of partial refunds allowed per transaction"
    )

    # Statistics and Monitoring
    bkash_total_transactions = fields.Integer(
        string="Total Transactions",
        compute='_compute_bkash_stats',
        help="Total number of bKash transactions processed"
    )

    bkash_total_amount = fields.Monetary(
        string="Total Amount Processed",
        currency_field='company_currency_id',
        compute='_compute_bkash_stats',
        help="Total amount processed through bKash"
    )

    company_currency_id = fields.Many2one(
        'res.currency',
        string="Company Currency",
        related='company_id.currency_id',
        store=True,
        readonly=True
    )

    bkash_agreement_count = fields.Integer(
        string="Active Agreements",
        compute='_compute_bkash_stats',
        help="Number of active customer agreements"
    )

    # API Endpoint Configuration
    bkash_api_base_url = fields.Char(
        string="API Base URL",
        compute='_compute_bkash_api_urls',
        store=False,
        help="bKash API base URL (automatically set based on environment)"
    )

    # Authentication Endpoints
    bkash_endpoint_grant_token = fields.Char(
        string="Grant Token Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/token/grant',
        help="Endpoint for obtaining access token"
    )
    bkash_endpoint_refresh_token = fields.Char(
        string="Refresh Token Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/token/refresh',
        help="Endpoint for refreshing access token"
    )

    # Payment Endpoints
    bkash_endpoint_create_payment = fields.Char(
        string="Create Payment Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/create',
        help="Endpoint for creating payment"
    )
    bkash_endpoint_execute_payment = fields.Char(
        string="Execute Payment Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/execute',
        help="Endpoint for executing payment"
    )
    bkash_endpoint_query_payment = fields.Char(
        string="Query Payment Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/payment/status',
        help="Endpoint for querying payment status"
    )

    # Agreement Endpoints
    bkash_endpoint_create_agreement = fields.Char(
        string="Create Agreement Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/create',
        help="Endpoint for creating agreement"
    )
    bkash_endpoint_execute_agreement = fields.Char(
        string="Execute Agreement Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/execute',
        help="Endpoint for executing agreement"
    )
    bkash_endpoint_query_agreement = fields.Char(
        string="Query Agreement Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/agreement/status',
        help="Endpoint for querying agreement status"
    )
    bkash_endpoint_cancel_agreement = fields.Char(
        string="Cancel Agreement Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/agreement/cancel',
        help="Endpoint for cancelling agreement"
    )

    # Transaction Management Endpoints
    bkash_endpoint_search_transaction = fields.Char(
        string="Search Transaction Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/general/searchTransaction',
        help="Endpoint for searching transactions"
    )

    # Refund Endpoints
    bkash_endpoint_refund_transaction = fields.Char(
        string="Refund Transaction Endpoint",
        default='/v2/tokenized-checkout/refund/payment/transaction',
        help="Endpoint for processing refund"
    )
    bkash_endpoint_refund_status = fields.Char(
        string="Refund Status Endpoint",
        default='/v2/tokenized-checkout/refund/payment/status',
        help="Endpoint for checking refund status"
    )

    # Disbursement - Organization Endpoints
    bkash_endpoint_organization_balance = fields.Char(
        string="Organization Balance Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/payment/organizationBalance',
        help="Endpoint for checking organization balance"
    )
    bkash_endpoint_intra_account_transfer = fields.Char(
        string="Intra Account Transfer Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/payment/intraAccountTransfer',
        help="Endpoint for intra-account transfers"
    )
    bkash_endpoint_b2c_payout = fields.Char(
        string="B2C Payout Endpoint",
        default='/v1.2.0-beta/tokenized/checkout/payment/b2cPayment',
        help="Endpoint for B2C payouts"
    )

    # Disbursement - B2B Endpoints
    bkash_endpoint_initiate_payout = fields.Char(
        string="Initiate Payout Endpoint",
        default='/v1.2.0-beta/tokenized/payout/initiate',
        help="Endpoint for initiating B2B payout"
    )
    bkash_endpoint_b2b_payout = fields.Char(
        string="B2B Payout Endpoint",
        default='/v1.2.0-beta/tokenized/payout/b2b',
        help="Endpoint for B2B payout"
    )
    bkash_endpoint_query_payout = fields.Char(
        string="Query Payout Endpoint",
        default='/v1.2.0-beta/tokenized/payout/status',
        help="Endpoint for querying payout status"
    )

    # Display Fields (Read-only computed fields)
    bkash_show_api_info = fields.Boolean(
        string="Show API Configuration",
        default=False,
        help="Show advanced API endpoint configuration"
    )

    @api.depends('code', 'state')
    def _compute_bkash_api_urls(self):
        """Compute bKash API base URL based on environment."""
        for provider in self:
            if provider.code == 'bkash':
                if provider.state == 'test':
                    provider.bkash_api_base_url = "https://tokenized.sandbox.bka.sh"
                else:
                    provider.bkash_api_base_url = "https://tokenized.pay.bka.sh"
            else:
                provider.bkash_api_base_url = False

    @api.depends('code')
    def _compute_bkash_urls(self):
        """Compute all bKash URLs for display and configuration."""
        for provider in self:
            if provider.code == 'bkash':
                urls = provider._get_bkash_urls()
                provider.bkash_callback_url = urls['success_url']  # Base URL for whitelisting
                provider.bkash_success_url = urls['success_url']
                provider.bkash_fail_url = urls['fail_url']
                provider.bkash_cancel_url = urls['cancel_url']
                provider.bkash_webhook_url = urls['webhook_url']
            else:
                provider.bkash_callback_url = False
                provider.bkash_success_url = False
                provider.bkash_fail_url = False
                provider.bkash_cancel_url = False
                provider.bkash_webhook_url = False

    def _compute_bkash_stats(self):
        """Compute bKash statistics for monitoring."""
        for provider in self:
            if provider.code == 'bkash':
                # Get transaction statistics
                transactions = self.env['payment.transaction'].search([
                    ('provider_id', '=', provider.id),
                    ('state', 'in', ['done', 'authorized'])
                ])

                provider.bkash_total_transactions = len(transactions)
                provider.bkash_total_amount = sum(transactions.mapped('amount'))

                # Get agreement count
                agreements = self.env['bkash.agreement'].search([
                    ('provider_id', '=', provider.id),
                    ('state', '=', 'active')
                ])
                provider.bkash_agreement_count = len(agreements)
            else:
                provider.bkash_total_transactions = 0
                provider.bkash_total_amount = 0
                provider.bkash_agreement_count = 0

    @api.constrains('bkash_timeout')
    def _check_bkash_timeout(self):
        """Validate bKash timeout setting."""
        for provider in self:
            if provider.code == 'bkash' and provider.bkash_timeout:
                if not (5 <= provider.bkash_timeout <= 120):
                    raise ValidationError(_("bKash API timeout must be between 5 and 120 seconds."))

    @api.constrains('bkash_max_refunds')
    def _check_bkash_max_refunds(self):
        """Validate bKash max refunds setting."""
        for provider in self:
            if provider.code == 'bkash' and provider.bkash_max_refunds:
                if not (1 <= provider.bkash_max_refunds <= 10):
                    raise ValidationError(_("Maximum refunds per transaction must be between 1 and 10."))

    def _get_bkash_urls(self):
        """Get bKash callback URLs."""
        self.ensure_one()
        base_url = self.get_base_url()

        # Ensure HTTPS for bKash (required by their API)
        if base_url.startswith('http://'):
            base_url = base_url.replace('http://', 'https://', 1)

        # Remove trailing slash to avoid double slashes
        base_url = base_url.rstrip('/')

        return {
            'success_url': f"{base_url}/payment/bkash/success",
            'fail_url': f"{base_url}/payment/bkash/fail",
            'cancel_url': f"{base_url}/payment/bkash/cancel",
            'webhook_url': f"{base_url}/payment/bkash/webhook",
        }

    def _get_default_payment_method_codes(self):
        """Return default payment method codes for bKash."""
        if self.code == 'bkash':
            return ['bkash']
        return super()._get_default_payment_method_codes()

    def _get_supported_currencies(self):
        """Return supported currencies for bKash (all currencies for testing)."""
        if self.code == 'bkash':
            # Return all active currencies to allow testing with any currency
            return self.env['res.currency'].search([('active', '=', True)])
        return super()._get_supported_currencies()

    def _get_feature_support(self):
        """Return supported features for bKash."""
        if self.code == 'bkash':
            return {
                'fees': False,
                'authorize': True,
                'capture': True,
                'partial_capture': False,
                'void': True,
                'refund': 'partial',
                'tokenization': True,
            }
        return super()._get_feature_support()

    def get_bkash_api_endpoints(self):
        """
        Get bKash API endpoints configuration.

        Returns:
            dict: Dictionary of all API endpoints
        """
        self.ensure_one()

        # Get base URL based on environment
        base_url = self.bkash_api_base_url or (
            "https://tokenized.sandbox.bka.sh" if self.state == 'test'
            else "https://tokenized.pay.bka.sh"
        )

        return {
            'base_url': base_url,
            'endpoints': {
                # Authentication
                'grant_token': self.bkash_endpoint_grant_token or '/v1.2.0-beta/tokenized/checkout/token/grant',
                'refresh_token': self.bkash_endpoint_refresh_token or '/v1.2.0-beta/tokenized/checkout/token/refresh',

                # Payments
                'create_payment': self.bkash_endpoint_create_payment or '/v1.2.0-beta/tokenized/checkout/create',
                'execute_payment': self.bkash_endpoint_execute_payment or '/v1.2.0-beta/tokenized/checkout/execute',
                'query_payment': self.bkash_endpoint_query_payment or '/v1.2.0-beta/tokenized/checkout/payment/status',

                # Agreements
                'create_agreement': self.bkash_endpoint_create_agreement or '/v1.2.0-beta/tokenized/checkout/create',
                'execute_agreement': self.bkash_endpoint_execute_agreement or '/v1.2.0-beta/tokenized/checkout/execute',
                'query_agreement': self.bkash_endpoint_query_agreement or '/v1.2.0-beta/tokenized/checkout/agreement/status',
                'cancel_agreement': self.bkash_endpoint_cancel_agreement or '/v1.2.0-beta/tokenized/checkout/agreement/cancel',

                # Transaction Management
                'search_transaction': self.bkash_endpoint_search_transaction or '/v1.2.0-beta/tokenized/checkout/general/searchTransaction',

                # Refunds
                'refund_transaction': self.bkash_endpoint_refund_transaction or '/v2/tokenized-checkout/refund/payment/transaction',
                'refund_status': self.bkash_endpoint_refund_status or '/v2/tokenized-checkout/refund/payment/status',

                # Disbursement - Organization
                'organization_balance': self.bkash_endpoint_organization_balance or '/v1.2.0-beta/tokenized/checkout/payment/organizationBalance',
                'intra_account_transfer': self.bkash_endpoint_intra_account_transfer or '/v1.2.0-beta/tokenized/checkout/payment/intraAccountTransfer',
                'b2c_payout': self.bkash_endpoint_b2c_payout or '/v1.2.0-beta/tokenized/checkout/payment/b2cPayment',

                # Disbursement - B2B
                'initiate_payout': self.bkash_endpoint_initiate_payout or '/v1.2.0-beta/tokenized/payout/initiate',
                'b2b_payout': self.bkash_endpoint_b2b_payout or '/v1.2.0-beta/tokenized/payout/b2b',
                'query_payout': self.bkash_endpoint_query_payout or '/v1.2.0-beta/tokenized/payout/status',
            }
        }

    def action_reset_bkash_endpoints(self):
        """Reset all bKash API endpoints to default values."""
        self.ensure_one()
        if self.code != 'bkash':
            return

        self.write({
            # Authentication
            'bkash_endpoint_grant_token': '/v1.2.0-beta/tokenized/checkout/token/grant',
            'bkash_endpoint_refresh_token': '/v1.2.0-beta/tokenized/checkout/token/refresh',

            # Payments
            'bkash_endpoint_create_payment': '/v1.2.0-beta/tokenized/checkout/create',
            'bkash_endpoint_execute_payment': '/v1.2.0-beta/tokenized/checkout/execute',
            'bkash_endpoint_query_payment': '/v1.2.0-beta/tokenized/checkout/payment/status',

            # Agreements
            'bkash_endpoint_create_agreement': '/v1.2.0-beta/tokenized/checkout/create',
            'bkash_endpoint_execute_agreement': '/v1.2.0-beta/tokenized/checkout/execute',
            'bkash_endpoint_query_agreement': '/v1.2.0-beta/tokenized/checkout/agreement/status',
            'bkash_endpoint_cancel_agreement': '/v1.2.0-beta/tokenized/checkout/agreement/cancel',

            # Transaction Management
            'bkash_endpoint_search_transaction': '/v1.2.0-beta/tokenized/checkout/general/searchTransaction',

            # Refunds
            'bkash_endpoint_refund_transaction': '/v2/tokenized-checkout/refund/payment/transaction',
            'bkash_endpoint_refund_status': '/v2/tokenized-checkout/refund/payment/status',

            # Disbursement - Organization
            'bkash_endpoint_organization_balance': '/v1.2.0-beta/tokenized/checkout/payment/organizationBalance',
            'bkash_endpoint_intra_account_transfer': '/v1.2.0-beta/tokenized/checkout/payment/intraAccountTransfer',
            'bkash_endpoint_b2c_payout': '/v1.2.0-beta/tokenized/checkout/payment/b2cPayment',

            # Disbursement - B2B
            'bkash_endpoint_initiate_payout': '/v1.2.0-beta/tokenized/payout/initiate',
            'bkash_endpoint_b2b_payout': '/v1.2.0-beta/tokenized/payout/b2b',
            'bkash_endpoint_query_payout': '/v1.2.0-beta/tokenized/payout/status',
        })

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Endpoints Reset'),
                'message': _('All API endpoints have been reset to default values'),
                'type': 'success',
            }
        }

    def action_view_bkash_agreements(self):
        """Open bKash agreements view."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('bKash Agreements'),
            'res_model': 'bkash.agreement',
            'view_mode': 'list,form',
            'domain': [('provider_id', '=', self.id)],
            'context': {'default_provider_id': self.id},
        }

    def action_view_bkash_transactions(self):
        """Open bKash transactions view."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('bKash Transactions'),
            'res_model': 'payment.transaction',
            'view_mode': 'list,form',
            'domain': [('provider_id', '=', self.id)],
            'context': {'default_provider_id': self.id},
        }

    def action_test_bkash_connection(self):
        """Test bKash API connection."""
        self.ensure_one()
        if self.code != 'bkash':
            return

        try:
            from odoo.addons.dbsl_payment_bkash.bkash.auth import BkashAuth

            auth = BkashAuth(
                is_sandbox=self.state == 'test',
                username=self.bkash_username,
                password=self.bkash_password,
                app_key=self.bkash_app_key,
                app_secret=self.bkash_app_secret
            )

            # Try to get a token
            token = auth.get_access_token()
            token_info = auth.get_token_info()

            message = _(
                "✅ bKash connection successful!\n\n"
                "Environment: %s\n"
                "Token Type: %s\n"
                "Token Valid: %s\n"
                "Expires At: %s"
            ) % (
                token_info.get('environment', 'Unknown'),
                token_info.get('token_type', 'Unknown'),
                token_info.get('is_valid', False),
                token_info.get('expires_at', 'Unknown')
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('bKash Connection Test'),
                    'message': message,
                    'type': 'success',
                    'sticky': True,
                }
            }

        except Exception as e:
            error_message = _("❌ bKash connection failed:\n\n%s") % str(e)
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('bKash Connection Test'),
                    'message': error_message,
                    'type': 'danger',
                    'sticky': True,
                }
            }

    def action_check_bkash_balance(self):
        """
        Check bKash wallet balances (collection and disbursement).

        Opens a wizard showing:
        - Collection wallet balance
        - Disbursement wallet balance
        - Account status and update times

        Returns:
            dict: Action to open balance wizard
        """
        self.ensure_one()

        if self.code != 'bkash':
            raise ValidationError(_("This is not a bKash payment provider"))

        from odoo.addons.dbsl_payment_bkash.bkash.balance import BkashBalanceAPI

        # Create API client
        api_client = BkashBalanceAPI(
            is_sandbox=self.state == 'test',
            username=self.bkash_username,
            password=self.bkash_password,
            app_key=self.bkash_app_key,
            app_secret=self.bkash_app_secret
        )

        # Check rate limiting
        if not api_client.check_rate_limit():
            wait_time = api_client.get_remaining_wait_time()
            raise ValidationError(
                _("Please wait %d seconds before checking balance again.\n\n"
                  "bKash requires 1 minute interval between balance checks for security.") % wait_time
            )

        # Query balance
        _logger.info("Checking bKash wallet balances")
        response = api_client.query_organization_balance()

        if response.get('error'):
            raise ValidationError(
                _("Failed to check balance: %s") % response.get('errorMessage', 'Unknown error')
            )

        # Store balance history
        self.env['bkash.wallet.balance'].create_from_api_response(self.id, response)

        # Prepare wizard data
        balances = response.get('organizationBalance', [])

        collection_data = {}
        disbursement_data = {}

        for account in balances:
            account_type = account.get('accountTypeName', '')
            data = {
                'status': account.get('accountStatus', ''),
                'current_balance': float(account.get('currentBalance', 0)),
                'available_balance': float(account.get('availableBalance', 0)),
                'update_time': account.get('updateTime', ''),
            }

            if 'Disbursement' in account_type:
                disbursement_data = data
            else:
                collection_data = data

        # Create and open wizard
        wizard = self.env['bkash.wallet.balance.wizard'].create({
            'provider_id': self.id,
            'collection_status': collection_data.get('status', ''),
            'collection_current_balance': collection_data.get('current_balance', 0),
            'collection_available_balance': collection_data.get('available_balance', 0),
            'collection_update_time': collection_data.get('update_time', ''),
            'disbursement_status': disbursement_data.get('status', ''),
            'disbursement_current_balance': disbursement_data.get('current_balance', 0),
            'disbursement_available_balance': disbursement_data.get('available_balance', 0),
            'disbursement_update_time': disbursement_data.get('update_time', ''),
        })

        return {
            'type': 'ir.actions.act_window',
            'name': _('bKash Wallet Balance'),
            'res_model': 'bkash.wallet.balance.wizard',
            'view_mode': 'form',
            'res_id': wizard.id,
            'target': 'new',
        }