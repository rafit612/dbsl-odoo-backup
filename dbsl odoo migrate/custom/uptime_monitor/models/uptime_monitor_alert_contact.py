from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class UptimeMonitorAlertContact(models.Model):
    _name = 'uptime.monitor.alert.contact'
    _description = 'Alert Contact'
    _order = 'name'

    name = fields.Char(string='Contact Name', required=True)
    active = fields.Boolean(default=True)

    # Contact Details
    type = fields.Selection([
        ('email', 'Email'),
        ('sms', 'SMS'),
        ('voice', 'Voice Call'),
        ('webhook', 'Webhook'),
    ], string='Type', required=True)

    value = fields.Char(string='Contact Value', required=True, help='Email address, phone number, or webhook URL')

    # UptimeRobot Integration
    uptimerobot_id = fields.Char(string='UptimeRobot Contact ID', readonly=True, copy=False)
    last_sync_date = fields.Datetime(string='Last Sync', readonly=True)

    # Status
    status = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive'),
    ], string='Status', default='active')

    @api.model
    def _get_api_config(self):
        """Get UptimeRobot API configuration"""
        return self.env['uptime.monitor']._get_api_config()

    def _call_uptimerobot_api(self, endpoint, method='GET', params=None, data=None):
        """Make API call to UptimeRobot v3 API"""
        return self.env['uptime.monitor']._call_uptimerobot_api(endpoint, method, params, data)

    def _update_from_api_data(self, data):
        """Update alert contact fields from API data (v3 structure)"""
        type_map = {
            1: 'email',
            2: 'sms',
            3: 'voice',
            4: 'webhook',
        }

        vals = {
            'name': data.get('friendlyName', self.name),
            'type': type_map.get(data.get('type'), self.type),
            'value': data.get('value', self.value),
            'status': 'active' if data.get('status') == 2 else 'inactive',
        }

        self.write(vals)

    @api.model
    def action_import_all_alert_contacts(self):
        """Import all alert contacts from UptimeRobot (v3 API)"""
        # v3 API: GET /user/alert-contacts
        result = self._call_uptimerobot_api('user/alert-contacts', method='GET')

        imported_count = 0

        if result.get('data'):
            for contact_data in result['data']:
                uptimerobot_id = str(contact_data['id'])
                existing = self.search([('uptimerobot_id', '=', uptimerobot_id)], limit=1)

                if not existing:
                    type_map = {
                        1: 'email',
                        2: 'sms',
                        3: 'voice',
                        4: 'webhook',
                    }

                    vals = {
                        'name': contact_data.get('friendlyName', 'Unknown'),
                        'type': type_map.get(contact_data.get('type'), 'email'),
                        'value': contact_data.get('value', ''),
                        'uptimerobot_id': uptimerobot_id,
                        'status': 'active' if contact_data.get('status') == 2 else 'inactive',
                        'last_sync_date': fields.Datetime.now(),
                    }
                    self.create(vals)
                    imported_count += 1
                else:
                    existing._update_from_api_data(contact_data)
                    existing.last_sync_date = fields.Datetime.now()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Imported %d new alert contacts from UptimeRobot') % imported_count,
                'type': 'success',
                'sticky': False,
            }
        }
