from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
import requests
import json
import logging
from datetime import datetime
import base64
from urllib.parse import urlparse

_logger = logging.getLogger(__name__)

MONITOR_TYPES = [
    ('http', 'HTTP(s)'),
    ('keyword', 'Keyword'),
    ('ping', 'Ping'),
    ('port', 'Port'),
]

MONITOR_STATUS = [
    ('0', 'Paused'),
    ('1', 'Not checked yet'),
    ('2', 'Up'),
    ('8', 'Seems down'),
    ('9', 'Down'),
]


class UptimeMonitor(models.Model):
    _name = 'uptime.monitor'
    _description = 'Website Uptime Monitor'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'sequence, name'

    name = fields.Char(string='Monitor Name', required=True, tracking=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(default=True, tracking=True)

    # Monitor Details
    monitor_type = fields.Selection(MONITOR_TYPES, string='Type', required=True, default='http', tracking=True)
    url = fields.Char(string='URL', required=True, tracking=True)
    interval = fields.Integer(string='Check Interval (seconds)', default=300, help='Monitoring interval in seconds')
    timeout = fields.Integer(string='Timeout (seconds)', default=30)

    # Status & Statistics
    status = fields.Selection(MONITOR_STATUS, string='Status', readonly=True, tracking=True)
    status_label = fields.Char(string='Status Label', compute='_compute_status_label', store=True)
    uptime_ratio = fields.Float(string='Uptime %', readonly=True, digits=(5, 2))
    response_time = fields.Float(string='Response Time (ms)', readonly=True)

    # UptimeRobot Integration
    uptimerobot_id = fields.Char(string='UptimeRobot ID', readonly=True, copy=False)
    last_sync_date = fields.Datetime(string='Last Sync', readonly=True)

    # Dates
    create_datetime = fields.Datetime(string='Created On', readonly=True)
    last_check_datetime = fields.Datetime(string='Last Checked', readonly=True)

    # Relations
    tag_ids = fields.Many2many('uptime.monitor.tag', string='Tags')
    alert_contact_ids = fields.Many2many('uptime.monitor.alert.contact', string='Alert Contacts')
    status_log_ids = fields.One2many('uptime.monitor.status.log', 'monitor_id', string='Status Change Log')

    # Monitoring Settings
    keyword_type = fields.Selection([
        ('exists', 'Keyword Exists'),
        ('not_exists', 'Keyword Not Exists'),
    ], string='Keyword Type')
    keyword_value = fields.Char(string='Keyword Value')
    keyword_case_type = fields.Selection([
        ('0', 'Case Insensitive'),
        ('1', 'Case Sensitive'),
    ], string='Keyword Case', default='0')

    # Port monitoring
    port = fields.Integer(string='Port')
    sub_type = fields.Selection([
        ('1', 'HTTP (80)'),
        ('2', 'HTTPS (443)'),
        ('3', 'FTP (21)'),
        ('4', 'SMTP (25)'),
        ('5', 'POP3 (110)'),
        ('6', 'IMAP (143)'),
        ('99', 'Custom Port'),
    ], string='Port Type')

    # SSL Certificate Monitoring
    ssl_cert_days_left = fields.Integer(string='SSL Cert Days Left', readonly=True)
    ssl_cert_expiry_date = fields.Datetime(string='SSL Cert Expiry', readonly=True)

    # Analytics
    total_uptime_count = fields.Integer(string='Total Uptime Events', readonly=True)
    total_downtime_count = fields.Integer(string='Total Downtime Events', readonly=True)
    total_downtime_duration = fields.Float(string='Total Downtime (hours)', readonly=True)

    # Enhanced Uptime Statistics (Calculated by Cron)
    total_up_days = fields.Integer(string='Total Up Days', readonly=True, help='Total number of days the monitor was up')
    total_down_days = fields.Integer(string='Total Down Days', readonly=True, help='Total number of days the monitor was down')
    total_up_time_hours = fields.Float(string='Total Up Time (Hours)', readonly=True, digits=(12, 2), help='Total cumulative uptime in hours')
    total_down_time_hours = fields.Float(string='Total Down Time (Hours)', readonly=True, digits=(12, 2), help='Total cumulative downtime in hours')
    calculated_uptime_percentage = fields.Float(string='Calculated Uptime %', readonly=True, digits=(5, 2), help='Calculated uptime percentage based on actual checks')
    approx_uptime_percentage = fields.Float(string='Approx Uptime %', readonly=True, digits=(5, 2), help='Approximate uptime based on status duration')
    last_uptime_calculation = fields.Datetime(string='Last Uptime Calculation', readonly=True)

    # Current State
    current_state_duration = fields.Integer(string='Current State Duration (seconds)', readonly=True)

    # Last Incident
    # UptimeRobot hands out 18-digit snowflake ids, which overflow a
    # PostgreSQL integer.  It is an opaque identifier, never arithmetic.
    last_incident_id = fields.Char(string='Last Incident ID', readonly=True)
    last_incident_status = fields.Char(string='Last Incident Status', readonly=True)
    last_incident_cause = fields.Integer(string='Last Incident Cause', readonly=True)
    last_incident_reason = fields.Char(string='Last Incident Reason', readonly=True)
    last_incident_started = fields.Datetime(string='Last Incident Started', readonly=True)
    last_incident_duration = fields.Integer(string='Last Incident Duration (seconds)', readonly=True)

    # Notifications
    previous_status = fields.Selection(MONITOR_STATUS, string='Previous Status', readonly=True)
    notify_on_down = fields.Boolean(string='Notify When Down', default=True)
    notify_user_ids = fields.Many2many('res.users', 'uptime_monitor_notify_users_rel',
                                        'monitor_id', 'user_id', string='Notify Users',
                                        help='Users who will receive notifications when this monitor goes down')

    # UI
    color = fields.Integer(string='Color Index', compute='_compute_color')
    favicon = fields.Binary(string='Favicon', help='Website favicon icon', attachment=True)
    favicon_url = fields.Char(string='Favicon URL', compute='_compute_favicon_url', store=False)

    @api.depends('status')
    def _compute_status_label(self):
        status_map = dict(MONITOR_STATUS)
        for record in self:
            record.status_label = status_map.get(record.status, 'Unknown')

    @api.depends('status')
    def _compute_color(self):
        color_map = {
            '0': 4,  # Paused - blue
            '1': 3,  # Not checked - yellow
            '2': 10,  # Up - green
            '8': 2,  # Seems down - orange
            '9': 1,  # Down - red
        }
        for record in self:
            record.color = color_map.get(record.status, 0)

    @api.depends('url')
    def _compute_favicon_url(self):
        """Compute favicon URL for display purposes"""
        for record in self:
            if record.url:
                try:
                    parsed = urlparse(record.url)
                    base_url = f"{parsed.scheme}://{parsed.netloc}"
                    record.favicon_url = f"{base_url}/favicon.ico"
                except:
                    record.favicon_url = False
            else:
                record.favicon_url = False

    def _convert_api_datetime(self, dt_string):
        """Convert ISO 8601 datetime string from API to Odoo datetime format"""
        if not dt_string:
            return False
        try:
            # Parse ISO 8601 format: 2025-11-04T14:54:13.000Z
            dt = datetime.strptime(dt_string.replace('Z', '+00:00').split('+')[0].split('.')[0], '%Y-%m-%dT%H:%M:%S')
            # Return in Odoo format
            return dt.strftime('%Y-%m-%d %H:%M:%S')
        except (ValueError, AttributeError) as e:
            _logger.warning('Failed to parse datetime %s: %s', dt_string, str(e))
            return False

    def _fetch_favicon(self):
        """Fetch favicon from website URL"""
        self.ensure_one()

        if not self.url:
            return False

        try:
            parsed = urlparse(self.url)
            base_url = f"{parsed.scheme}://{parsed.netloc}"

            # Try multiple favicon locations
            favicon_urls = [
                f"{base_url}/favicon.ico",
                f"{base_url}/favicon.png",
                f"{self.url}/favicon.ico",
            ]

            for favicon_url in favicon_urls:
                try:
                    response = requests.get(favicon_url, timeout=5, allow_redirects=True)
                    if response.status_code == 200 and response.content:
                        # Encode to base64
                        favicon_base64 = base64.b64encode(response.content)
                        self.favicon = favicon_base64
                        _logger.info('Fetched favicon for %s from %s', self.name, favicon_url)
                        return True
                except requests.exceptions.RequestException:
                    continue

            _logger.warning('Could not fetch favicon for %s', self.name)
            return False

        except Exception as e:
            _logger.error('Error fetching favicon for %s: %s', self.name, str(e))
            return False

    def action_fetch_favicon(self):
        """Manual action to fetch favicon"""
        for record in self:
            record._fetch_favicon()
        return True

    @api.model
    def _get_api_config(self):
        """Get UptimeRobot API configuration"""
        ICP = self.env['ir.config_parameter'].sudo()
        api_key = ICP.get_str('uptime_monitor.api_key', '')
        if not api_key:
            raise UserError(_('UptimeRobot API key not configured. Please configure it in Settings.'))
        return {
            'api_key': api_key,
            'base_url': 'https://api.uptimerobot.com/v3/',
        }

    def _call_uptimerobot_api(self, endpoint, method='GET', params=None, data=None):
        """Make API call to UptimeRobot v3 API"""
        config = self._get_api_config()
        url = config['base_url'] + endpoint

        headers = {
            'Authorization': f"Bearer {config['api_key']}",
            'Content-Type': 'application/json',
        }

        try:
            if method == 'GET':
                response = requests.get(url, headers=headers, params=params or {}, timeout=30)
            elif method == 'POST':
                response = requests.post(url, headers=headers, json=data or {}, timeout=30)
            elif method == 'PATCH':
                response = requests.patch(url, headers=headers, json=data or {}, timeout=30)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers, timeout=30)
            else:
                raise ValueError(f'Unsupported HTTP method: {method}')

            response.raise_for_status()
            result = response.json()
            return result
        except requests.exceptions.RequestException as e:
            _logger.error('UptimeRobot API call failed: %s', str(e))
            raise UserError(_('Failed to connect to UptimeRobot API: %s') % str(e))

    def action_sync_from_uptimerobot(self):
        """Sync monitors from UptimeRobot"""
        self.ensure_one()

        if not self.uptimerobot_id:
            raise UserError(_('This monitor is not linked to UptimeRobot yet.'))

        # v3 API: GET /monitors/{id} returns the monitor object directly
        monitor_data = self._call_uptimerobot_api(f'monitors/{self.uptimerobot_id}', method='GET')

        if monitor_data:
            self._update_from_api_data(monitor_data)
            self.last_sync_date = fields.Datetime.now()
            self.message_post(body=_('Monitor synced successfully from UptimeRobot'))

    def _map_api_status(self, api_status):
        """Map v3 API status to internal status codes"""
        # v3 API may return numeric or string status values
        if isinstance(api_status, str):
            # Map string statuses
            status_map = {
                'PAUSED': '0',
                'NOT_CHECKED_YET': '1',
                'UP': '2',
                'SEEMS_DOWN': '8',
                'DOWN': '9',
            }
            return status_map.get(api_status.upper(), '1')
        else:
            # Already numeric, just convert to string
            return str(api_status)

    def _update_from_api_data(self, data):
        """Update monitor fields from API data (v3 structure)"""
        # v3 API uses camelCase field names
        vals = {
            'name': data.get('friendlyName', self.name),
            'url': data.get('url', self.url),
            'status': self._map_api_status(data.get('status', 1)),
            'interval': data.get('interval', 300),
            'timeout': data.get('timeout', 30),
        }

        # Update uptime ratio (v3 API field)
        if 'uptimeRatio' in data and data['uptimeRatio'] is not None:
            vals['uptime_ratio'] = float(data['uptimeRatio'])

        # Update response time (v3 API field)
        if 'responseTime' in data and data['responseTime'] is not None:
            vals['response_time'] = float(data['responseTime'])

        # SSL Certificate info (v3 structure)
        if data.get('ssl'):
            ssl_info = data['ssl']
            if 'expiryDate' in ssl_info:
                vals['ssl_cert_expiry_date'] = self._convert_api_datetime(ssl_info['expiryDate'])
            if 'daysLeft' in ssl_info:
                vals['ssl_cert_days_left'] = ssl_info['daysLeft']

        # Create/update datetime from v3 API
        if 'createDateTime' in data:
            vals['create_datetime'] = self._convert_api_datetime(data['createDateTime'])

        # Last check datetime
        if 'lastCheckDateTime' in data:
            vals['last_check_datetime'] = self._convert_api_datetime(data['lastCheckDateTime'])

        # Current state duration
        if 'currentStateDuration' in data:
            vals['current_state_duration'] = data['currentStateDuration']

        # Last incident information
        if 'lastIncident' in data and data['lastIncident']:
            incident = data['lastIncident']
            vals['last_incident_id'] = str(incident['id']) if incident.get('id') else False
            vals['last_incident_status'] = incident.get('status')
            vals['last_incident_cause'] = incident.get('cause')
            vals['last_incident_reason'] = incident.get('reason')
            if incident.get('startedAt'):
                vals['last_incident_started'] = self._convert_api_datetime(incident['startedAt'])
            if incident.get('duration'):
                vals['last_incident_duration'] = incident['duration']

        # Last incident ID from root
        if 'lastIncidentId' in data:
            vals['last_incident_id'] = str(data['lastIncidentId']) if data['lastIncidentId'] else False

        # Check for status changes and send notifications
        old_status = self.status
        new_status = vals.get('status', self.status)

        self.write(vals)

        # Log status change in Odoo database for independent tracking
        if old_status and old_status != new_status:
            self._log_status_change(old_status, new_status, vals.get('current_state_duration', 0))

        # Send notification if status changed to down or seems down
        if old_status != new_status and new_status in ['9', '8']:
            self._send_status_notification(old_status, new_status)

    def _log_status_change(self, old_status, new_status, duration_seconds):
        """Log status change in Odoo database for independent uptime tracking"""
        self.ensure_one()

        # Create status log entry
        self.env['uptime.monitor.status.log'].create({
            'monitor_id': self.id,
            'old_status': old_status,
            'new_status': new_status,
            'timestamp': fields.Datetime.now(),
            'duration_seconds': duration_seconds,
        })

        _logger.info(
            'Status change logged for %s: %s -> %s (duration: %ds)',
            self.name, old_status, new_status, duration_seconds
        )

    def _send_status_notification(self, old_status, new_status):
        """Send notification to selected users when monitor status changes"""
        self.ensure_one()

        if not self.notify_on_down:
            return

        # Get status labels
        status_map = dict(MONITOR_STATUS)
        old_status_label = status_map.get(old_status, 'Unknown')
        new_status_label = status_map.get(new_status, 'Unknown')

        # Prepare notification message
        if new_status == '9':
            message_type = 'danger'
            title = f'🔴 Monitor DOWN: {self.name}'
        elif new_status == '8':
            message_type = 'warning'
            title = f'⚠️ Monitor Seems Down: {self.name}'
        else:
            return

        message = f"""
        <p><strong>{self.name}</strong> status changed from <strong>{old_status_label}</strong> to <strong>{new_status_label}</strong></p>
        <p>URL: <a href="{self.url}" target="_blank">{self.url}</a></p>
        """

        if self.last_incident_reason:
            message += f"<p>Reason: {self.last_incident_reason}</p>"

        # Get OdooBot user
        odoobot = self.env.ref('base.partner_root')

        # Get global master notification users from settings
        ICP = self.env['ir.config_parameter'].sudo()
        global_users_param = ICP.get_str('uptime_monitor.global_notify_user_ids', '')
        global_user_ids = []
        if global_users_param:
            global_user_ids = [int(uid) for uid in global_users_param.split(',') if uid]

        # Combine monitor-specific users with global master users
        users_to_notify = self.notify_user_ids
        if global_user_ids:
            global_users = self.env['res.users'].browse(global_user_ids)
            users_to_notify = users_to_notify | global_users

        # If still no users, notify all system administrators
        if not users_to_notify:
            users_to_notify = self.env.ref('base.group_system').users

        for user in users_to_notify:
            self.env['mail.message'].sudo().create({
                'body': message,
                'subject': title,
                'message_type': 'notification',
                'subtype_id': self.env.ref('mail.mt_note').id,
                'author_id': odoobot.id,
                'model': self._name,
                'res_id': self.id,
                'partner_ids': [(4, user.partner_id.id)],
                'notification_ids': [(0, 0, {
                    'res_partner_id': user.partner_id.id,
                    'notification_type': 'inbox',
                })]
            })

    def action_create_in_uptimerobot(self):
        """Create monitor in UptimeRobot (v3 API)"""
        self.ensure_one()

        if self.uptimerobot_id:
            raise UserError(_('This monitor is already linked to UptimeRobot.'))

        monitor_type_map = {
            'http': 1,
            'keyword': 2,
            'ping': 3,
            'port': 4,
        }

        # v3 API uses camelCase
        data = {
            'friendlyName': self.name,
            'url': self.url,
            'type': monitor_type_map.get(self.monitor_type, 1),
            'interval': self.interval,
            'timeout': self.timeout,
        }

        # Add keyword monitoring params
        if self.monitor_type == 'keyword' and self.keyword_value:
            data['keywordType'] = 1 if self.keyword_type == 'exists' else 2
            data['keywordValue'] = self.keyword_value
            data['keywordCaseType'] = int(self.keyword_case_type) if self.keyword_case_type else 0

        # Add port monitoring params
        if self.monitor_type == 'port' and self.port:
            data['subType'] = int(self.sub_type) if self.sub_type else 99
            data['port'] = self.port

        # v3 API: POST /monitors returns the created monitor object
        result = self._call_uptimerobot_api('monitors', method='POST', data=data)

        if result and result.get('id'):
            self.uptimerobot_id = str(result['id'])
            self.last_sync_date = fields.Datetime.now()
            self._update_from_api_data(result)
            self.message_post(body=_('Monitor created successfully in UptimeRobot'))
            return True

        return False

    def action_delete_from_uptimerobot(self):
        """Delete monitor from UptimeRobot (v3 API)"""
        self.ensure_one()

        if not self.uptimerobot_id:
            raise UserError(_('This monitor is not linked to UptimeRobot.'))

        # v3 API: DELETE /monitors/{id}
        self._call_uptimerobot_api(f'monitors/{self.uptimerobot_id}', method='DELETE')

        self.uptimerobot_id = False
        self.message_post(body=_('Monitor deleted from UptimeRobot'))

    def action_pause_monitor(self):
        """Pause monitor in UptimeRobot (v3 API)"""
        self.ensure_one()

        if not self.uptimerobot_id:
            raise UserError(_('This monitor is not linked to UptimeRobot.'))

        # v3 API: PATCH /monitors/{id}
        self._call_uptimerobot_api(f'monitors/{self.uptimerobot_id}', method='PATCH', data={
            'status': 0,  # Pause
        })

        self.status = '0'
        self.last_sync_date = fields.Datetime.now()
        self.message_post(body=_('Monitor paused'))

    def action_resume_monitor(self):
        """Resume monitor in UptimeRobot (v3 API)"""
        self.ensure_one()

        if not self.uptimerobot_id:
            raise UserError(_('This monitor is not linked to UptimeRobot.'))

        # v3 API: PATCH /monitors/{id}
        self._call_uptimerobot_api(f'monitors/{self.uptimerobot_id}', method='PATCH', data={
            'status': 1,  # Resume
        })

        self.status = '1'
        self.last_sync_date = fields.Datetime.now()
        self.message_post(body=_('Monitor resumed'))

    def action_reset_monitor(self):
        """Reset monitor stats in UptimeRobot (v3 API)"""
        self.ensure_one()

        if not self.uptimerobot_id:
            raise UserError(_('This monitor is not linked to UptimeRobot.'))

        # v3 API: POST /monitors/{id}/reset
        self._call_uptimerobot_api(f'monitors/{self.uptimerobot_id}/reset', method='POST')

        self.last_sync_date = fields.Datetime.now()
        self.message_post(body=_('Monitor statistics reset'))

    @api.model
    def get_dashboard_data(self):
        """Get dashboard statistics for the OWL component"""
        # Count monitors by status
        total_monitors = self.search_count([])
        monitors_up = self.search_count([('status', '=', '2')])
        monitors_down = self.search_count([('status', '=', '9')])
        monitors_paused = self.search_count([('status', '=', '0')])

        # Calculate average uptime
        monitors = self.search([('uptime_ratio', '>', 0)])
        avg_uptime = sum(monitors.mapped('uptime_ratio')) / len(monitors) if monitors else 0

        # Calculate average response time
        avg_response = sum(monitors.mapped('response_time')) / len(monitors) if monitors else 0

        # Get status distribution
        status_data = {
            'up': monitors_up,
            'down': monitors_down,
            'paused': monitors_paused,
            'other': total_monitors - monitors_up - monitors_down - monitors_paused
        }

        # Get type distribution
        type_data = {}
        for monitor_type in ['http', 'ping', 'port', 'keyword']:
            type_data[monitor_type] = self.search_count([('monitor_type', '=', monitor_type)])

        # SSL expiring soon (< 30 days)
        ssl_expiring = self.search_count([('ssl_cert_days_left', '<', 30), ('ssl_cert_days_left', '>', 0)])

        return {
            'total_monitors': total_monitors,
            'monitors_up': monitors_up,
            'monitors_down': monitors_down,
            'monitors_paused': monitors_paused,
            'avg_uptime': round(avg_uptime, 2),
            'avg_response': round(avg_response, 2),
            'status_data': status_data,
            'type_data': type_data,
            'ssl_expiring': ssl_expiring,
        }

    def _calculate_uptime_statistics(self):
        """Calculate uptime statistics based on Odoo status logs (independent of API)"""
        self.ensure_one()
        from datetime import timedelta

        now = fields.Datetime.now()

        if not self.create_datetime:
            return

        # Total time monitored since creation
        total_monitored_seconds = (now - self.create_datetime).total_seconds()
        total_monitored_hours = total_monitored_seconds / 3600.0

        # Get all status log entries for this monitor, ordered by timestamp
        StatusLog = self.env['uptime.monitor.status.log']
        logs = StatusLog.search([('monitor_id', '=', self.id)], order='timestamp asc')

        # Calculate uptime/downtime from logs
        total_up_seconds = 0
        total_down_seconds = 0

        if logs:
            # Sum up durations from status logs
            for log in logs:
                # Status '2' = Up, all others considered not-up
                if log.old_status == '2':
                    total_up_seconds += log.duration_seconds
                elif log.old_status in ['9', '8']:  # Down or Seems Down
                    total_down_seconds += log.duration_seconds
                # Status '0' (Paused) and '1' (Not checked) are not counted as up or down

            # Add current state duration
            if self.current_state_duration:
                if self.status == '2':  # Currently Up
                    total_up_seconds += self.current_state_duration
                elif self.status in ['9', '8']:  # Currently Down or Seems Down
                    total_down_seconds += self.current_state_duration

        else:
            # No logs yet, use current state duration
            if self.current_state_duration:
                if self.status == '2':
                    total_up_seconds = self.current_state_duration
                elif self.status in ['9', '8']:
                    total_down_seconds = self.current_state_duration

        # Convert to hours
        self.total_up_time_hours = total_up_seconds / 3600.0
        self.total_down_time_hours = total_down_seconds / 3600.0

        # Calculate days
        self.total_up_days = int(self.total_up_time_hours / 24.0)
        self.total_down_days = int(self.total_down_time_hours / 24.0)

        # Calculate uptime percentage based on Odoo logs
        monitored_time = total_up_seconds + total_down_seconds
        if monitored_time > 0:
            self.calculated_uptime_percentage = (total_up_seconds / monitored_time) * 100.0
        else:
            self.calculated_uptime_percentage = 0.0

        # Keep API uptime ratio as approximate reference (30-day window)
        self.approx_uptime_percentage = self.uptime_ratio or 0.0

        self.last_uptime_calculation = now

        _logger.info(
            'Calculated uptime stats for %s (from %d logs): Up=%.2fh (%.2f%%), Down=%.2fh, Up Days=%d, Down Days=%d',
            self.name, len(logs), self.total_up_time_hours, self.calculated_uptime_percentage,
            self.total_down_time_hours, self.total_up_days, self.total_down_days
        )

    @api.model
    def cron_sync_all_monitors(self):
        """Cron job to sync all monitors (v3 API with pagination)"""
        monitors = self.search([('uptimerobot_id', '!=', False)])

        # v3 API: GET /monitors with pagination support
        all_api_monitors = []
        next_link = None

        while True:
            params = {
                'fields': 'id,friendlyName,url,type,status,interval,timeout,uptimeRatio,responseTime,currentStateDuration,lastIncident'
            }
            if next_link:
                # Extract cursor from nextLink URL
                params['cursor'] = next_link.split('cursor=')[-1] if 'cursor=' in next_link else next_link

            result = self._call_uptimerobot_api('monitors', method='GET', params=params)

            if result.get('data'):
                all_api_monitors.extend(result['data'])

            # Check for pagination
            if result.get('nextLink'):
                next_link = result['nextLink']
            else:
                break

        # Create a map of API monitors by ID
        api_monitors = {str(m['id']): m for m in all_api_monitors}

        # Update existing monitors
        for monitor in monitors:
            if monitor.uptimerobot_id in api_monitors:
                monitor._update_from_api_data(api_monitors[monitor.uptimerobot_id])
                monitor.last_sync_date = fields.Datetime.now()
                # Calculate uptime statistics after sync
                monitor._calculate_uptime_statistics()

        _logger.info('Synced %d monitors from UptimeRobot', len(monitors))

    @api.model
    def cron_calculate_uptime_statistics(self):
        """Cron job to calculate uptime statistics for all monitors"""
        monitors = self.search([('uptimerobot_id', '!=', False), ('active', '=', True)])

        for monitor in monitors:
            try:
                monitor._calculate_uptime_statistics()
            except Exception as e:
                _logger.error('Failed to calculate uptime stats for %s: %s', monitor.name, str(e))

        _logger.info('Calculated uptime statistics for %d monitors', len(monitors))

    @api.model
    def action_import_all_monitors(self):
        """Import all monitors from UptimeRobot (v3 API with pagination)"""
        # v3 API: GET /monitors with pagination support
        all_api_monitors = []
        next_link = None

        while True:
            params = {
                'fields': 'id,friendlyName,url,type,status,interval,timeout,uptimeRatio,responseTime,currentStateDuration,lastIncident'
            }
            if next_link:
                # Extract cursor from nextLink URL
                params['cursor'] = next_link.split('cursor=')[-1] if 'cursor=' in next_link else next_link

            result = self._call_uptimerobot_api('monitors', method='GET', params=params)

            if result.get('data'):
                all_api_monitors.extend(result['data'])

            # Check for pagination
            if result.get('nextLink'):
                next_link = result['nextLink']
            else:
                break

        imported_count = 0

        # Process all monitors
        for monitor_data in all_api_monitors:
            uptimerobot_id = str(monitor_data['id'])

            # Check if monitor already exists
            existing = self.search([('uptimerobot_id', '=', uptimerobot_id)], limit=1)

            if not existing:
                # Create new monitor
                monitor_type_map = {
                    1: 'http',
                    2: 'keyword',
                    3: 'ping',
                    4: 'port',
                }

                # Create a temporary record to use the status mapping method
                vals = {
                    'name': monitor_data.get('friendlyName', 'Unknown'),
                    'url': monitor_data.get('url', ''),
                    'monitor_type': monitor_type_map.get(monitor_data.get('type'), 'http'),
                    'uptimerobot_id': uptimerobot_id,
                    'status': self._map_api_status(monitor_data.get('status', 1)),
                    'interval': monitor_data.get('interval', 300),
                    'timeout': monitor_data.get('timeout', 30),
                    'last_sync_date': fields.Datetime.now(),
                }

                # Add datetime fields with conversion
                if 'createDateTime' in monitor_data:
                    create_dt = self._convert_api_datetime(monitor_data['createDateTime'])
                    if create_dt:
                        vals['create_datetime'] = create_dt

                if 'lastCheckDateTime' in monitor_data:
                    check_dt = self._convert_api_datetime(monitor_data['lastCheckDateTime'])
                    if check_dt:
                        vals['last_check_datetime'] = check_dt

                # Add uptime ratio if available
                if 'uptimeRatio' in monitor_data:
                    vals['uptime_ratio'] = monitor_data['uptimeRatio']

                # Add response time if available
                if 'responseTime' in monitor_data:
                    vals['response_time'] = monitor_data['responseTime']

                # Add current state duration if available
                if 'currentStateDuration' in monitor_data:
                    vals['current_state_duration'] = monitor_data['currentStateDuration']

                # Add last incident information if available
                if 'lastIncident' in monitor_data and monitor_data['lastIncident']:
                    incident = monitor_data['lastIncident']
                    vals['last_incident_id'] = str(incident['id']) if incident.get('id') else False
                    vals['last_incident_status'] = incident.get('status')
                    vals['last_incident_cause'] = incident.get('cause')
                    vals['last_incident_reason'] = incident.get('reason')
                    if incident.get('startedAt'):
                        vals['last_incident_started'] = self._convert_api_datetime(incident['startedAt'])
                    if incident.get('duration'):
                        vals['last_incident_duration'] = incident['duration']

                new_monitor = self.create(vals)
                # Auto-fetch favicon for new monitor
                try:
                    new_monitor._fetch_favicon()
                except Exception as e:
                    _logger.warning('Failed to fetch favicon for %s: %s', new_monitor.name, str(e))
                imported_count += 1
            else:
                # Update existing monitor
                existing._update_from_api_data(monitor_data)
                existing.last_sync_date = fields.Datetime.now()
                # Fetch favicon if not already present
                if not existing.favicon:
                    try:
                        existing._fetch_favicon()
                    except Exception as e:
                        _logger.warning('Failed to fetch favicon for %s: %s', existing.name, str(e))

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Imported %d new monitors from UptimeRobot') % imported_count,
                'type': 'success',
                'sticky': False,
            }
        }
