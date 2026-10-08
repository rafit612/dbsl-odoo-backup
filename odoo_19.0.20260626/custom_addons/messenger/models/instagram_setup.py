# -*- coding: utf-8 -*-

from odoo import models, fields, api
import requests
import logging

_logger = logging.getLogger(__name__)


class InstagramSetup(models.Model):
    """Instagram Business API Setup - Separate from Messenger Setup"""
    _name = 'instagram.setup'
    _description = 'Instagram Business API Setup'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string="Setup Name",
        default="Instagram Business API Configuration",
        required=True
    )

    # Instagram App Credentials
    app_id = fields.Char(
        string="Instagram App ID",
        required=True,
        tracking=True,
        help="Your Instagram/Facebook App ID from Meta Developer Console"
    )
    app_secret = fields.Char(
        string="Instagram App Secret",
        required=True,
        tracking=True,
        help="Your Instagram/Facebook App Secret (hidden for security)"
    )

    # OAuth Configuration
    redirect_uri = fields.Char(
        string="OAuth Redirect URI",
        required=True,
        tracking=True,
        default="https://yourdomain.com/instagram_callback",
        help="OAuth redirect URI for Instagram login (e.g., https://yourdomain.com/instagram_callback)"
    )

    # API URLs
    graph_url = fields.Char(
        string="Graph API URL",
        default="https://graph.instagram.com/v21.0/",
        required=True,
        tracking=True,
        help="Instagram Graph API base URL (use graph.instagram.com for Instagram messaging)"
    )

    # Access Token
    access_token = fields.Char(
        string="Instagram Access Token",
        required=True,
        tracking=True,
        help="Long-lived Instagram access token (hidden for security)"
    )

    # Webhook Configuration
    verify_token = fields.Char(
        string="Webhook Verify Token",
        default="InstagramWebhook2024",
        required=True,
        tracking=True,
        help="Webhook verification token (must match the token in your Meta App webhook settings)"
    )

    callback_url = fields.Char(
        string="Webhook Callback URL",
        compute='_compute_callback_url',
        store=True,
        readonly=False,
        help="Webhook callback URL to configure in Meta Developer Console"
    )

    # Active Status
    active = fields.Boolean(
        string="Active",
        default=True,
        tracking=True,
        help="Enable or disable this Instagram setup"
    )

    # Statistics - Smart Buttons
    instagram_account_count = fields.Integer(
        string="Instagram Accounts",
        compute='_compute_instagram_account_count'
    )

    @api.depends()
    def _compute_instagram_account_count(self):
        """Count connected Instagram accounts"""
        for record in self:
            record.instagram_account_count = self.env['messenger.instagram.account'].search_count([])

    @api.depends()
    def _compute_callback_url(self):
        """Compute webhook callback URL"""
        for record in self:
            if not record.callback_url:
                base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', 'https://yourdomain.com')
                base_url = base_url.rstrip('/')
                record.callback_url = f"{base_url}/webhook/instagram"

    @api.model_create_multi
    def create(self, vals_list):
        """Create Instagram setup - supports multiple active setups"""
        return super().create(vals_list)

    def action_view_instagram_accounts(self):
        """Smart button action to view Instagram accounts"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Instagram Accounts',
            'res_model': 'messenger.instagram.account',
            'view_mode': 'list,form',
            'target': 'current',
            'domain': [],
        }

    def action_test_connection(self):
        """Test Instagram API connection"""
        self.ensure_one()

        try:
            # Test Instagram Graph API connection with access token
            # For Instagram Graph API GET requests, use access_token as query parameter
            url = f"{self.graph_url}me"
            params = {
                'fields': 'id,username,account_type',
                'access_token': self.access_token
            }

            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            username = data.get('username', 'Unknown')
            account_id = data.get('id', 'Unknown')
            account_type = data.get('account_type', 'Unknown')

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Connection Successful',
                    'message': f"Connected to Instagram API successfully!\n\nUsername: @{username}\nAccount ID: {account_id}\nAccount Type: {account_type}",
                    'type': 'success',
                    'sticky': False,
                }
            }

        except requests.exceptions.HTTPError as e:
            error_msg = str(e)
            error_detail = ""
            try:
                error_data = e.response.json()
                error_info = error_data.get('error', {})
                error_msg = error_info.get('message', str(e))
                error_type = error_info.get('type', '')
                error_code = error_info.get('code', '')
                error_detail = f"\n\nError Type: {error_type}\nError Code: {error_code}" if error_type else ""
            except:
                pass

            _logger.error(f"Instagram API connection test failed: {error_msg}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Connection Failed',
                    'message': f"Failed to connect to Instagram API: {error_msg}{error_detail}\n\nTroubleshooting:\n• Verify your access token is valid and not expired\n• Ensure Graph API URL is: https://graph.instagram.com/v21.0/\n• Check that token has required permissions",
                    'type': 'danger',
                    'sticky': True,
                }
            }

        except requests.exceptions.RequestException as e:
            _logger.error(f"Instagram API connection test failed: {e}")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Connection Failed',
                    'message': f"Failed to connect to Instagram API: {str(e)}\n\nPlease check your network connection and API URL.",
                    'type': 'danger',
                    'sticky': True,
                }
            }

    def action_generate_instagram_login_url(self):
        """Generate Instagram OAuth login URL"""
        self.ensure_one()

        # Instagram Business Login requires these permissions
        scope = 'instagram_basic,instagram_manage_messages,instagram_manage_comments,pages_show_list,pages_read_engagement'

        instagram_auth_url = (
            f"https://www.facebook.com/v21.0/dialog/oauth?"
            f"client_id={self.app_id}&"
            f"redirect_uri={self.redirect_uri}&"
            f"scope={scope}&"
            f"response_type=code"
        )

        return {
            'type': 'ir.actions.act_url',
            'url': instagram_auth_url,
            'target': 'new',
        }
