from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class UptimeMonitorMaintenance(models.Model):
    _name = 'uptime.monitor.maintenance'
    _description = 'Maintenance Window'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'start_date desc'

    name = fields.Char(string='Title', required=True, tracking=True)
    active = fields.Boolean(default=True)

    # Maintenance Details
    start_date = fields.Datetime(string='Start Date', required=True, tracking=True)
    duration = fields.Integer(string='Duration (minutes)', required=True, default=60)
    end_date = fields.Datetime(string='End Date', compute='_compute_end_date', store=True)

    # Type
    type = fields.Selection([
        ('once', 'Once'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
    ], string='Type', default='once', required=True)

    # UptimeRobot Integration
    uptimerobot_id = fields.Char(string='UptimeRobot MW ID', readonly=True, copy=False)
    last_sync_date = fields.Datetime(string='Last Sync', readonly=True)

    # Relations
    monitor_ids = fields.Many2many('uptime.monitor', string='Monitors')

    # Status
    state = fields.Selection([
        ('scheduled', 'Scheduled'),
        ('active', 'Active'),
        ('completed', 'Completed'),
    ], string='State', default='scheduled', tracking=True)

    @api.depends('start_date', 'duration')
    def _compute_end_date(self):
        from datetime import timedelta
        for record in self:
            if record.start_date and record.duration:
                record.end_date = record.start_date + timedelta(minutes=record.duration)
            else:
                record.end_date = False

    @api.model
    def _get_api_config(self):
        """Get UptimeRobot API configuration"""
        return self.env['uptime.monitor']._get_api_config()

    def _call_uptimerobot_api(self, endpoint, method='GET', params=None, data=None):
        """Make API call to UptimeRobot v3 API"""
        return self.env['uptime.monitor']._call_uptimerobot_api(endpoint, method, params, data)

    def action_sync_from_uptimerobot(self):
        """Sync maintenance window from UptimeRobot (v3 API)"""
        self.ensure_one()

        if not self.uptimerobot_id:
            raise UserError(_('This maintenance window is not linked to UptimeRobot yet.'))

        # v3 API: GET /maintenance-windows/{id} returns the MW object directly
        mw_data = self._call_uptimerobot_api(f'maintenance-windows/{self.uptimerobot_id}', method='GET')

        if mw_data:
            self._update_from_api_data(mw_data)
            self.last_sync_date = fields.Datetime.now()
            self.message_post(body=_('Maintenance window synced successfully from UptimeRobot'))

    def _update_from_api_data(self, data):
        """Update maintenance window fields from API data (v3 structure)"""
        vals = {
            'name': data.get('friendlyName', self.name),
            'start_date': data.get('startDateTime', self.start_date),
            'duration': data.get('duration', self.duration),
        }

        # Type mapping (v3 API field)
        type_map = {
            1: 'once',
            2: 'daily',
            3: 'weekly',
            4: 'monthly',
        }
        if 'type' in data:
            vals['type'] = type_map.get(data['type'], 'once')

        # State mapping
        if 'status' in data:
            status = data['status']
            if status == 1:
                vals['state'] = 'active'
            elif status == 2:
                vals['state'] = 'completed'
            else:
                vals['state'] = 'scheduled'

        self.write(vals)

    @api.model
    def action_import_all_maintenance_windows(self):
        """Import all maintenance windows from UptimeRobot (v3 API with pagination)"""
        all_api_mws = []
        next_link = None

        while True:
            params = {}
            if next_link:
                params['cursor'] = next_link.split('cursor=')[-1] if 'cursor=' in next_link else next_link

            result = self._call_uptimerobot_api('maintenance-windows', method='GET', params=params)

            if result.get('data'):
                all_api_mws.extend(result['data'])

            if result.get('nextLink'):
                next_link = result['nextLink']
            else:
                break

        imported_count = 0

        for mw_data in all_api_mws:
            uptimerobot_id = str(mw_data['id'])
            existing = self.search([('uptimerobot_id', '=', uptimerobot_id)], limit=1)

            if not existing:
                type_map = {
                    1: 'once',
                    2: 'daily',
                    3: 'weekly',
                    4: 'monthly',
                }

                vals = {
                    'name': mw_data.get('friendlyName', 'Unknown'),
                    'start_date': mw_data.get('startDateTime'),
                    'duration': mw_data.get('duration', 60),
                    'type': type_map.get(mw_data.get('type'), 'once'),
                    'uptimerobot_id': uptimerobot_id,
                    'last_sync_date': fields.Datetime.now(),
                }

                # State mapping
                if 'status' in mw_data:
                    status = mw_data['status']
                    if status == 1:
                        vals['state'] = 'active'
                    elif status == 2:
                        vals['state'] = 'completed'
                    else:
                        vals['state'] = 'scheduled'

                self.create(vals)
                imported_count += 1
            else:
                existing._update_from_api_data(mw_data)
                existing.last_sync_date = fields.Datetime.now()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Imported %d new maintenance windows from UptimeRobot') % imported_count,
                'type': 'success',
                'sticky': False,
            }
        }
