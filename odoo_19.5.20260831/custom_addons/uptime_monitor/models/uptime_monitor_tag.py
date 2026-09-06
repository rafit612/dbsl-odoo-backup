from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class UptimeMonitorTag(models.Model):
    _name = 'uptime.monitor.tag'
    _description = 'Monitor Tag'
    _order = 'name'

    name = fields.Char(string='Tag Name', required=True)
    color = fields.Integer(string='Color Index')
    active = fields.Boolean(default=True)
    last_sync_date = fields.Datetime(string='Last Sync', readonly=True)

    # UptimeRobot Integration
    uptimerobot_id = fields.Char(string='UptimeRobot Tag ID', readonly=True, copy=False)

    _name_uniq = models.Constraint(
        'unique (name)',
        "Tag name must be unique!",
    )

    @api.model
    def _get_api_config(self):
        """Get UptimeRobot API configuration"""
        return self.env['uptime.monitor']._get_api_config()

    def _call_uptimerobot_api(self, endpoint, method='GET', params=None, data=None):
        """Make API call to UptimeRobot v3 API"""
        return self.env['uptime.monitor']._call_uptimerobot_api(endpoint, method, params, data)

    def action_sync_from_uptimerobot(self):
        """Sync tag from UptimeRobot (v3 API)"""
        self.ensure_one()

        if not self.uptimerobot_id:
            raise UserError(_('This tag is not linked to UptimeRobot yet.'))

        # v3 API: GET /tags/{id} returns the tag object directly
        tag_data = self._call_uptimerobot_api(f'tags/{self.uptimerobot_id}', method='GET')

        if tag_data:
            self._update_from_api_data(tag_data)
            self.last_sync_date = fields.Datetime.now()

    def _update_from_api_data(self, data):
        """Update tag fields from API data (v3 structure)"""
        vals = {
            'name': data.get('name', self.name),
        }

        # Color mapping if available
        if 'color' in data:
            vals['color'] = data.get('color', 0)

        self.write(vals)

    @api.model
    def action_import_all_tags(self):
        """Import all tags from UptimeRobot (v3 API with pagination)"""
        all_api_tags = []
        next_link = None

        while True:
            params = {}
            if next_link:
                params['cursor'] = next_link.split('cursor=')[-1] if 'cursor=' in next_link else next_link

            result = self._call_uptimerobot_api('tags', method='GET', params=params)

            if result.get('data'):
                all_api_tags.extend(result['data'])

            if result.get('nextLink'):
                next_link = result['nextLink']
            else:
                break

        imported_count = 0

        for tag_data in all_api_tags:
            uptimerobot_id = str(tag_data['id'])
            existing = self.search([('uptimerobot_id', '=', uptimerobot_id)], limit=1)

            if not existing:
                vals = {
                    'name': tag_data.get('name', 'Unknown'),
                    'uptimerobot_id': uptimerobot_id,
                    'last_sync_date': fields.Datetime.now(),
                }

                if 'color' in tag_data:
                    vals['color'] = tag_data.get('color', 0)

                self.create(vals)
                imported_count += 1
            else:
                existing._update_from_api_data(tag_data)
                existing.last_sync_date = fields.Datetime.now()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Imported %d new tags from UptimeRobot') % imported_count,
                'type': 'success',
                'sticky': False,
            }
        }
