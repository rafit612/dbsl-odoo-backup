from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class UptimeMonitorPSP(models.Model):
    _name = 'uptime.monitor.psp'
    _description = 'Public Status Page'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'

    name = fields.Char(string='Status Page Name', required=True, tracking=True)
    active = fields.Boolean(default=True, tracking=True)

    # PSP Details
    friendly_name = fields.Char(string='Friendly Name', required=True)
    custom_domain = fields.Char(string='Custom Domain')
    standard_url = fields.Char(string='Standard URL', readonly=True)
    sort = fields.Selection([
        ('1', 'Friendly Name (A-Z)'),
        ('2', 'Friendly Name (Z-A)'),
        ('3', 'URL (A-Z)'),
        ('4', 'URL (Z-A)'),
    ], string='Sort Order', default='1')

    # UptimeRobot Integration
    uptimerobot_id = fields.Char(string='UptimeRobot PSP ID', readonly=True, copy=False)
    last_sync_date = fields.Datetime(string='Last Sync', readonly=True)

    # Relations
    monitor_ids = fields.Many2many('uptime.monitor', string='Monitors')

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
        """Sync PSP from UptimeRobot (v3 API)"""
        self.ensure_one()

        if not self.uptimerobot_id:
            raise UserError(_('This status page is not linked to UptimeRobot yet.'))

        # v3 API: GET /psps/{id} returns the PSP object directly
        psp_data = self._call_uptimerobot_api(f'psps/{self.uptimerobot_id}', method='GET')

        if psp_data:
            self._update_from_api_data(psp_data)
            self.last_sync_date = fields.Datetime.now()
            self.message_post(body=_('Status page synced successfully from UptimeRobot'))

    def _update_from_api_data(self, data):
        """Update PSP fields from API data (v3 structure)"""
        vals = {
            'name': data.get('friendlyName', self.name),
            'friendly_name': data.get('friendlyName', self.friendly_name),
            'custom_domain': data.get('customDomain', ''),
            'standard_url': data.get('standardUrl', ''),
            'sort': str(data.get('sort', 1)),
        }

        # Status mapping
        if 'status' in data:
            vals['status'] = 'active' if data['status'] == 1 else 'inactive'

        self.write(vals)

    @api.model
    def action_import_all_psps(self):
        """Import all PSPs from UptimeRobot (v3 API with pagination)"""
        all_api_psps = []
        next_link = None

        while True:
            params = {}
            if next_link:
                params['cursor'] = next_link.split('cursor=')[-1] if 'cursor=' in next_link else next_link

            result = self._call_uptimerobot_api('psps', method='GET', params=params)

            if result.get('data'):
                all_api_psps.extend(result['data'])

            if result.get('nextLink'):
                next_link = result['nextLink']
            else:
                break

        imported_count = 0

        for psp_data in all_api_psps:
            uptimerobot_id = str(psp_data['id'])
            existing = self.search([('uptimerobot_id', '=', uptimerobot_id)], limit=1)

            if not existing:
                vals = {
                    'name': psp_data.get('friendlyName', 'Unknown'),
                    'friendly_name': psp_data.get('friendlyName', ''),
                    'custom_domain': psp_data.get('customDomain', ''),
                    'standard_url': psp_data.get('standardUrl', ''),
                    'sort': str(psp_data.get('sort', 1)),
                    'uptimerobot_id': uptimerobot_id,
                    'status': 'active' if psp_data.get('status') == 1 else 'inactive',
                    'last_sync_date': fields.Datetime.now(),
                }
                self.create(vals)
                imported_count += 1
            else:
                existing._update_from_api_data(psp_data)
                existing.last_sync_date = fields.Datetime.now()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Imported %d new status pages from UptimeRobot') % imported_count,
                'type': 'success',
                'sticky': False,
            }
        }

    def action_open_public_page(self):
        """Open public status page in browser"""
        self.ensure_one()
        if self.custom_domain:
            url = f'https://{self.custom_domain}'
        elif self.standard_url:
            url = self.standard_url
        else:
            raise UserError(_('No URL available for this status page'))

        return {
            'type': 'ir.actions.act_url',
            'url': url,
            'target': 'new',
        }
