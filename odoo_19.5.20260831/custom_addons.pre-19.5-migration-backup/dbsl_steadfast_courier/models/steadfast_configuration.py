from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class SteadfastConfiguration(models.Model):
    _name = 'steadfast.configuration'
    _description = 'Steadfast API Configuration'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'

    name = fields.Char(string='Configuration Name', required=True, tracking=True)
    active = fields.Boolean(string='Active', default=True, tracking=True)

    # API Configuration
    api_key = fields.Char(string='API Key', required=True, tracking=True,
                         help="API Key provided by Steadfast Courier Ltd.")
    secret_key = fields.Char(string='Secret Key', required=True, tracking=True,
                            help="Secret Key provided by Steadfast Courier Ltd.")
    base_url = fields.Char(string='Base URL', required=True, tracking=True,
                          default='https://portal.packzy.com/api/v1',
                          help="Steadfast API Base URL")

    # Connection Status
    connection_status = fields.Selection([
        ('not_tested', 'Not Tested'),
        ('connected', 'Connected'),
        ('failed', 'Connection Failed')
    ], string='Connection Status', default='not_tested', tracking=True)

    last_connection_test = fields.Datetime(string='Last Connection Test')
    current_balance = fields.Char(string='Current Balance', readonly=True,
                                  help="Current balance in Steadfast account")
    last_balance_update = fields.Datetime(string='Last Balance Update')

    # Default Settings
    default_delivery_type = fields.Selection([
        ('0', 'Home Delivery'),
        ('1', 'Point Delivery/Steadfast Hub Pick Up')
    ], string='Default Delivery Type', default='0', tracking=True)

    # Notification Settings
    auto_sync_enabled = fields.Boolean(string='Enable Auto Sync', default=True, tracking=True,
                                      help="Automatically sync delivery status")
    sync_interval = fields.Integer(string='Sync Interval (minutes)', default=30,
                                  help="Interval for automatic status synchronization")

    notify_customers = fields.Boolean(string='Notify Customers', default=True, tracking=True,
                                     help="Send notifications to customers on status updates")

    # Webhook Configuration
    webhook_url = fields.Char(string='Legacy Webhook URL', compute='_compute_webhook_url', store=True,
                             help='URL for receiving status updates from Steadfast (Legacy)')
    webhook_url_v2 = fields.Char(string='Enhanced Webhook URL (V2)', compute='_compute_webhook_url', store=True,
                                help='URL for enhanced webhook with official API format (Recommended)')
    webhook_secret = fields.Char(string='Webhook Secret', default='steadfast-webhook-secret-2024',
                                help='Secret for HMAC signature verification (Legacy webhooks)')
    webhook_auth_token = fields.Char(string='Bearer Authentication Token',
                                   help='Bearer token for webhook authentication (V2 webhooks)')

    # Company Information
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                default=lambda self: self.env.company)

    def _compute_webhook_url(self):
        """Compute the webhook URLs based on system base URL"""
        for record in self:
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', 'http://localhost:8069')
            record.webhook_url = f"{base_url}/steadfast/webhook"
            record.webhook_url_v2 = f"{base_url}/steadfast/webhook/v2"

    @api.model
    def get_default_config(self):
        """Get the default active configuration"""
        config = self.search([('active', '=', True)], limit=1)
        if not config:
            raise UserError(_("No active Steadfast configuration found. Please configure the API settings first."))
        return config

    def test_connection(self):
        """Test API connection and update balance"""
        self.ensure_one()
        try:
            from .steadfast_api import SteadfastAPI
            api = SteadfastAPI(self)

            # Test connection by checking balance
            balance_data = api.get_balance()

            if balance_data and balance_data.get('status') == 200:
                # Extract balance value from response
                current_balance = balance_data.get('current_balance')

                # Ensure it's not a dict before converting to string
                if isinstance(current_balance, dict):
                    current_balance = '0'
                else:
                    current_balance = str(current_balance)

                self.write({
                    'connection_status': 'connected',
                    'last_connection_test': fields.Datetime.now(),
                    'current_balance': current_balance,
                    'last_balance_update': fields.Datetime.now(),
                })

                # Log to chatter
                self.message_post(
                    body=_("✅ API Connection Test Successful\n"
                          "Current Balance: %s BDT\n"
                          "API URL: %s") % (current_balance, self.base_url),
                    message_type='notification'
                )

                return {
                    'type': 'ir.actions.act_window',
                    'res_model': 'steadfast.configuration',
                    'res_id': self.id,
                    'view_mode': 'form',
                    'target': 'current',
                    'context': {
                        'show_notification': True,
                        'notification_message': _('Successfully connected to Steadfast API. Current balance: %s BDT') % current_balance,
                        'notification_type': 'success'
                    }
                }
            else:
                raise Exception(_("Invalid response from API"))

        except Exception as e:
            self.write({
                'connection_status': 'failed',
                'last_connection_test': fields.Datetime.now(),
            })

            # Log error to chatter
            self.message_post(
                body=_("❌ API Connection Test Failed\n"
                      "Error: %s\n"
                      "API URL: %s") % (str(e), self.base_url),
                message_type='notification'
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Connection Failed'),
                    'message': _('Failed to connect to Steadfast API: %s') % str(e),
                    'type': 'danger'
                }
            }

    def update_balance(self):
        """Update current balance from API"""
        self.ensure_one()
        try:
            from .steadfast_api import SteadfastAPI
            api = SteadfastAPI(self)
            balance_data = api.get_balance()

            if balance_data and balance_data.get('status') == 200:
                # Extract balance value from response
                current_balance = balance_data.get('current_balance')

                # Ensure it's not a dict before converting to string
                if isinstance(current_balance, dict):
                    current_balance = '0'
                else:
                    current_balance = str(current_balance)

                self.write({
                    'current_balance': current_balance,
                    'last_balance_update': fields.Datetime.now(),
                })

                # Log to chatter
                self.message_post(
                    body=_("💰 Balance Updated\n"
                          "Current Balance: %s BDT\n"
                          "Last Update: %s") % (current_balance, fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
                    message_type='notification'
                )

                return {
                    'type': 'ir.actions.act_window',
                    'res_model': 'steadfast.configuration',
                    'res_id': self.id,
                    'view_mode': 'form',
                    'target': 'current',
                    'context': {
                        'show_notification': True,
                        'notification_message': _('Current balance: %s BDT') % current_balance,
                        'notification_type': 'success'
                    }
                }
            else:
                raise Exception(_("Invalid response from API"))

        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Update Failed'),
                    'message': _('Failed to update balance: %s') % str(e),
                    'type': 'warning'
                }
            }

    @api.constrains('api_key', 'secret_key')
    def _check_api_credentials(self):
        for record in self:
            if record.api_key and len(record.api_key) < 10:
                raise ValidationError(_("API Key must be at least 10 characters long."))
            if record.secret_key and len(record.secret_key) < 10:
                raise ValidationError(_("Secret Key must be at least 10 characters long."))

    @api.constrains('sync_interval')
    def _check_sync_interval(self):
        for record in self:
            if record.sync_interval < 5:
                raise ValidationError(_("Sync interval must be at least 5 minutes."))

    @api.model
    def create(self, vals_list):
        # Ensure only one active configuration per company
        if not isinstance(vals_list, list):
            vals_list = [vals_list]

        for vals in vals_list:
            if vals.get('active', True):
                existing = self.search([
                    ('company_id', '=', vals.get('company_id', self.env.company.id)),
                    ('active', '=', True)
                ])
                if existing:
                    existing.write({'active': False})

        return super(SteadfastConfiguration, self).create(vals_list)

    def write(self, vals):
        # Ensure only one active configuration per company
        if vals.get('active', False):
            for record in self:
                existing = self.search([
                    ('company_id', '=', record.company_id.id),
                    ('active', '=', True),
                    ('id', '!=', record.id)
                ])
                if existing:
                    existing.write({'active': False})

        return super(SteadfastConfiguration, self).write(vals)