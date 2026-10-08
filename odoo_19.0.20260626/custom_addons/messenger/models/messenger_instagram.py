# -*- coding: utf-8 -*-

from odoo import models, fields, api
import requests
import logging

_logger = logging.getLogger(__name__)


class MessengerInstagramAccount(models.Model):
    """Instagram Business Account linked to Facebook Page"""
    _name = 'messenger.instagram.account'
    _description = 'Instagram Business Account'

    name = fields.Char('Instagram Username', compute='_compute_name', store=True)
    instagram_id = fields.Char('Instagram Account ID', required=True, index=True)
    username = fields.Char('Username', help='Instagram username (@handle)')
    profile_picture_url = fields.Char('Profile Picture URL')
    profile_picture = fields.Binary('Profile Picture', attachment=True)
    followers_count = fields.Integer('Followers')

    # Link to Facebook Page
    page_id = fields.Many2one('messenger.page', 'Facebook Page', required=True, ondelete='cascade')

    # Statistics
    total_conversations = fields.Integer('Total Conversations', compute='_compute_statistics')
    active_conversations = fields.Integer('Active Conversations', compute='_compute_statistics')

    _instagram_id_unique = models.Constraint(
        'unique(instagram_id)',
        'Instagram Account ID must be unique!',
    )

    @api.depends('username', 'instagram_id')
    def _compute_name(self):
        for record in self:
            record.name = f"@{record.username}" if record.username else record.instagram_id

    def _compute_statistics(self):
        """Compute Instagram conversation statistics"""
        for instagram in self:
            # Count conversations from Instagram senders
            senders = self.env['messenger.sender'].sudo().search([
                ('platform', '=', 'instagram'),
                ('page_id', '=', instagram.page_id.name)
            ])

            instagram.total_conversations = len(senders)
            instagram.active_conversations = len(senders.filtered(lambda s: s.discuss_channel_id))

    def action_refresh_info(self):
        """Refresh Instagram account info from Graph API"""
        self.ensure_one()

        # Use Instagram Setup instead of Messenger Setup
        setup = self.env['instagram.setup'].sudo().search([('active', '=', True)], limit=1)
        if not setup or not setup.access_token:
            raise ValueError("No active Instagram setup found or access token not configured")

        # Get Instagram account details
        url = f"{setup.graph_url}{self.instagram_id}"
        params = {
            'fields': 'id,username,name,profile_picture_url,followers_count',
            'access_token': setup.access_token
        }

        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            # Prepare update values
            update_vals = {
                'username': data.get('username', ''),
                'profile_picture_url': data.get('profile_picture_url', ''),
                'followers_count': data.get('followers_count', 0),
            }

            # Download and store profile picture
            picture_url = data.get('profile_picture_url')
            if picture_url:
                try:
                    import base64
                    pic_response = requests.get(picture_url, timeout=10)
                    if pic_response.status_code == 200:
                        update_vals['profile_picture'] = base64.b64encode(pic_response.content)
                except Exception as pic_error:
                    _logger.warning(f"Failed to download profile picture: {pic_error}")

            self.write(update_vals)

            _logger.info(f"Refreshed Instagram account info for @{self.username}")

        except Exception as e:
            _logger.error(f"Failed to refresh Instagram account: {e}")
            raise

    def action_view_conversations(self):
        """View conversations from this Instagram account"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': f'Instagram Conversations - @{self.username}',
            'res_model': 'messenger.sender',
            'view_mode': 'list,form',
            'domain': [
                ('platform', '=', 'instagram'),
                ('page_id', '=', self.page_id.name)
            ],
        }
