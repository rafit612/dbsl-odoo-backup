from odoo import http
from odoo.http import request
import json
from datetime import datetime, timedelta


class UptimeMonitorController(http.Controller):

    @http.route('/uptime_monitor/dashboard/data', type='jsonrpc', auth='user')
    def get_dashboard_data(self, **kwargs):
        """Get dashboard statistics and data"""
        Monitor = request.env['uptime.monitor']

        # Count monitors by status
        total_monitors = Monitor.search_count([])
        monitors_up = Monitor.search_count([('status', '=', '2')])
        monitors_down = Monitor.search_count([('status', '=', '9')])
        monitors_paused = Monitor.search_count([('status', '=', '0')])

        # Calculate average uptime
        monitors = Monitor.search([('uptime_ratio', '>', 0)])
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
            type_data[monitor_type] = Monitor.search_count([('monitor_type', '=', monitor_type)])

        # SSL expiring soon (< 30 days)
        ssl_expiring = Monitor.search_count([('ssl_cert_days_left', '<', 30), ('ssl_cert_days_left', '>', 0)])

        # Response time distribution
        all_monitors = Monitor.search([('response_time', '>', 0)])
        fast = len([m for m in all_monitors if m.response_time < 100])
        moderate = len([m for m in all_monitors if 100 <= m.response_time <= 500])
        slow = len([m for m in all_monitors if m.response_time > 500])

        response_distribution = {
            'fast': fast,
            'moderate': moderate,
            'slow': slow
        }

        # Generate uptime trend (dummy data for now - can be enhanced with actual historical data)
        uptime_trend = [
            {'label': 'Mon', 'value': 98.5},
            {'label': 'Tue', 'value': 99.2},
            {'label': 'Wed', 'value': 97.8},
            {'label': 'Thu', 'value': 99.9},
            {'label': 'Fri', 'value': 98.7},
            {'label': 'Sat', 'value': 99.5},
            {'label': 'Sun', 'value': 99.1},
        ]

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
            'response_distribution': response_distribution,
            'uptime_trend': uptime_trend,
        }

    @http.route('/uptime_monitor/sync_all', type='jsonrpc', auth='user')
    def sync_all_monitors(self, **kwargs):
        """Trigger sync of all monitors"""
        try:
            request.env['uptime.monitor'].cron_sync_all_monitors()
            return {'success': True, 'message': 'Monitors synced successfully'}
        except Exception as e:
            return {'success': False, 'message': str(e)}

    @http.route('/uptime_monitor/monitor/<int:monitor_id>/sync', type='jsonrpc', auth='user')
    def sync_monitor(self, monitor_id, **kwargs):
        """Sync a specific monitor"""
        try:
            monitor = request.env['uptime.monitor'].browse(monitor_id)
            if monitor.exists():
                monitor.action_sync_from_uptimerobot()
                return {'success': True, 'message': 'Monitor synced successfully'}
            return {'success': False, 'message': 'Monitor not found'}
        except Exception as e:
            return {'success': False, 'message': str(e)}

    @http.route('/uptime_monitor/monitor/<int:monitor_id>/data', type='jsonrpc', auth='user')
    def get_monitor_data(self, monitor_id, **kwargs):
        """Get detailed monitor data for charts"""
        monitor = request.env['uptime.monitor'].browse(monitor_id)
        if not monitor.exists():
            return {'error': 'Monitor not found'}

        return {
            'name': monitor.name,
            'url': monitor.url,
            'status': monitor.status_label,
            'uptime_ratio': monitor.uptime_ratio,
            'response_time': monitor.response_time,
            'last_check': monitor.last_check_datetime.isoformat() if monitor.last_check_datetime else None,
        }
