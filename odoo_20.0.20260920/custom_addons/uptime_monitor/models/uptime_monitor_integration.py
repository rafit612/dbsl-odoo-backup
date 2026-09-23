from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class UptimeMonitorIntegration(models.Model):
    _name = 'uptime.monitor.integration'
    _description = 'Monitor Integration'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'

    name = fields.Char(string='Integration Name', required=True, tracking=True)
    active = fields.Boolean(default=True)

    # Integration Details
    type = fields.Selection([
        ('slack', 'Slack'),
        ('webhook', 'Webhook'),
        ('email', 'Email'),
        ('telegram', 'Telegram'),
        ('discord', 'Discord'),
        ('pagerduty', 'PagerDuty'),
    ], string='Type', required=True)

    url = fields.Char(string='Webhook URL')
    value = fields.Text(string='Configuration Value')

    # UptimeRobot Integration
    uptimerobot_id = fields.Char(string='UptimeRobot Integration ID', readonly=True, copy=False)
    last_sync_date = fields.Datetime(string='Last Sync', readonly=True)

    # Status
    status = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive'),
    ], string='Status', default='active', tracking=True)

    @api.model
    def _get_api_config(self):
        """Get UptimeRobot API configuration"""
        return self.env['uptime.monitor']._get_api_config()

    def _call_uptimerobot_api(self, endpoint, method='GET', params=None, data=None):
        """Make API call to UptimeRobot v3 API"""
        return self.env['uptime.monitor']._call_uptimerobot_api(endpoint, method, params, data)

    def action_sync_from_uptimerobot(self):
        """Sync integration from UptimeRobot (v3 API)"""
        self.ensure_one()

        if not self.uptimerobot_id:
            raise UserError(_('This integration is not linked to UptimeRobot yet.'))

        # v3 API: GET /integrations/{id} returns the integration object directly
        integration_data = self._call_uptimerobot_api(f'integrations/{self.uptimerobot_id}', method='GET')

        if integration_data:
            self._update_from_api_data(integration_data)
            self.last_sync_date = fields.Datetime.now()
            self.message_post(body=_('Integration synced successfully from UptimeRobot'))

    def _update_from_api_data(self, data):
        """Update integration fields from API data (v3 structure)"""
        type_map = {
            1: 'slack',
            2: 'webhook',
            3: 'email',
            4: 'telegram',
            5: 'discord',
            6: 'pagerduty',
        }

        vals = {
            'name': data.get('name', self.name),
            'type': type_map.get(data.get('type'), self.type),
            'url': data.get('url', ''),
            'value': data.get('value', ''),
            'status': 'active' if data.get('status') == 1 else 'inactive',
        }

        self.write(vals)

    @api.model
    def action_import_all_integrations(self):
        """Import all integrations from UptimeRobot (v3 API with pagination)"""
        all_api_integrations = []
        next_link = None

        while True:
            params = {}
            if next_link:
                params['cursor'] = next_link.split('cursor=')[-1] if 'cursor=' in next_link else next_link

            result = self._call_uptimerobot_api('integrations', method='GET', params=params)

            if result.get('data'):
                all_api_integrations.extend(result['data'])

            if result.get('nextLink'):
                next_link = result['nextLink']
            else:
                break

        imported_count = 0

        for integration_data in all_api_integrations:
            uptimerobot_id = str(integration_data['id'])
            existing = self.search([('uptimerobot_id', '=', uptimerobot_id)], limit=1)

            if not existing:
                type_map = {
                    1: 'slack',
                    2: 'webhook',
                    3: 'email',
                    4: 'telegram',
                    5: 'discord',
                    6: 'pagerduty',
                }

                vals = {
                    'name': integration_data.get('name', 'Unknown'),
                    'type': type_map.get(integration_data.get('type'), 'webhook'),
                    'url': integration_data.get('url', ''),
                    'value': integration_data.get('value', ''),
                    'uptimerobot_id': uptimerobot_id,
                    'status': 'active' if integration_data.get('status') == 1 else 'inactive',
                    'last_sync_date': fields.Datetime.now(),
                }
                self.create(vals)
                imported_count += 1
            else:
                existing._update_from_api_data(integration_data)
                existing.last_sync_date = fields.Datetime.now()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Imported %d new integrations from UptimeRobot') % imported_count,
                'type': 'success',
                'sticky': False,
            }
        }
