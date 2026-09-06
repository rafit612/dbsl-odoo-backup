from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    uptime_monitor_api_key = fields.Char(
        string='UptimeRobot API Key',
        config_parameter='uptime_monitor.api_key',
        help='Your UptimeRobot API key from https://uptimerobot.com/dashboard#mySettings'
    )

    uptime_monitor_sync_interval = fields.Integer(
        string='Sync Interval (minutes)',
        config_parameter='uptime_monitor.sync_interval',
        default=10,
        help='Minimum 10 minutes. How often to sync monitors from UptimeRobot'
    )

    uptime_monitor_auto_sync = fields.Boolean(
        string='Enable Automatic Sync',
        config_parameter='uptime_monitor.auto_sync',
        default=True,
        help='Automatically sync monitors from UptimeRobot at regular intervals'
    )

    uptime_monitor_stats_interval = fields.Integer(
        string='Statistics Calculation Interval (minutes)',
        config_parameter='uptime_monitor.stats_interval',
        default=15,
        help='How often to calculate uptime statistics (minimum 5 minutes)'
    )

    uptime_monitor_global_notify_user_ids = fields.Many2many(
        'res.users',
        'uptime_monitor_global_notify_users_rel',
        'config_id',
        'user_id',
        string='Master Users for All Alerts',
        help='These users will receive notifications for ALL monitors regardless of individual monitor settings'
    )

    @api.constrains('uptime_monitor_sync_interval')
    def _check_sync_interval(self):
        for record in self:
            if record.uptime_monitor_sync_interval and record.uptime_monitor_sync_interval < 10:
                raise ValidationError(_('Sync interval must be at least 10 minutes.'))

    @api.constrains('uptime_monitor_stats_interval')
    def _check_stats_interval(self):
        for record in self:
            if record.uptime_monitor_stats_interval and record.uptime_monitor_stats_interval < 5:
                raise ValidationError(_('Statistics calculation interval must be at least 5 minutes.'))

    @api.model
    def get_values(self):
        res = super(ResConfigSettings, self).get_values()
        ICP = self.env['ir.config_parameter'].sudo()

        # Load global notification users
        global_users_param = ICP.get_param('uptime_monitor.global_notify_user_ids', '')
        if global_users_param:
            user_ids = [int(uid) for uid in global_users_param.split(',') if uid]
            res['uptime_monitor_global_notify_user_ids'] = [(6, 0, user_ids)]

        return res

    def set_values(self):
        super(ResConfigSettings, self).set_values()

        # Update sync cron job interval when settings are saved
        if self.uptime_monitor_sync_interval:
            cron = self.env.ref('uptime_monitor.ir_cron_sync_monitors', raise_if_not_found=False)
            if cron:
                cron.interval_number = self.uptime_monitor_sync_interval
                cron.interval_type = 'minutes'
                cron.active = self.uptime_monitor_auto_sync

        # Update statistics calculation cron job interval
        if self.uptime_monitor_stats_interval:
            stats_cron = self.env.ref('uptime_monitor.ir_cron_calculate_uptime_statistics', raise_if_not_found=False)
            if stats_cron:
                stats_cron.interval_number = self.uptime_monitor_stats_interval
                stats_cron.interval_type = 'minutes'

        # Save global notification users
        if self.uptime_monitor_global_notify_user_ids:
            self.env['ir.config_parameter'].sudo().set_param(
                'uptime_monitor.global_notify_user_ids',
                ','.join(str(uid) for uid in self.uptime_monitor_global_notify_user_ids.ids)
            )
        else:
            self.env['ir.config_parameter'].sudo().set_param('uptime_monitor.global_notify_user_ids', '')

    def action_test_connection(self):
        """Test UptimeRobot API connection using /user/me endpoint"""
        self.ensure_one()

        if not self.uptime_monitor_api_key:
            raise ValidationError(_('Please enter an API key before testing the connection.'))

        try:
            # Use the uptime.monitor model's API helper
            monitor_model = self.env['uptime.monitor']

            # Call v3 API: GET /user/me
            user_data = monitor_model._call_uptimerobot_api('user/me', method='GET')

            if user_data:
                # Extract user info
                email = user_data.get('email', 'N/A')
                plan = user_data.get('plan', {})
                plan_name = plan.get('name', 'Unknown') if isinstance(plan, dict) else 'Unknown'

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Connection Successful'),
                        'message': _('API connection successful!\nUser: %s\nPlan: %s') % (email, plan_name),
                        'type': 'success',
                        'sticky': False,
                    }
                }
        except Exception as e:
            raise ValidationError(_('Connection failed: %s') % str(e))
