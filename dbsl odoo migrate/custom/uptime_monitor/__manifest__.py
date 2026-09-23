{
    'name': 'Website Uptime & Performance Monitor',
    'version': '18.0.1.0.0',
    'category': 'Services/Monitoring',
    'summary': 'Monitor website uptime and performance using UptimeRobot API',
    'description': """
        Website Uptime & Performance Monitor
        =====================================

        This module integrates with UptimeRobot API to provide comprehensive website monitoring:

        Features:
        ---------
        * Monitor Management (HTTP, Ping, Port, Keyword)
        * Public Status Pages (PSPs)
        * Maintenance Windows
        * Alert Contacts & Integrations
        * Real-time Dashboard with KPIs
        * BI Analytics Dashboard
        * Automated sync with UptimeRobot
        * Performance metrics and uptime statistics
        * Custom alerts and notifications
        * Automated uptime calculations with cron jobs
        * Track total up/down days and hours
        * SSL certificate expiry monitoring
    """,
    'author': 'Your Company',
    'website': 'https://www.yourcompany.com',
    'license': 'LGPL-3',
    'price': 0.00,
    'currency': 'USD',
    'depends': [
        'base',
        'web',
        'mail',
    ],
    'data': [
        'security/uptime_monitor_security.xml',
        'security/ir.model.access.csv',
        'data/monitor_type_data.xml',
        'views/uptime_monitor_views.xml',
        'views/uptime_monitor_psp_views.xml',
        'views/uptime_monitor_maintenance_views.xml',
        'views/uptime_monitor_integration_views.xml',
        'views/uptime_monitor_dashboard_views.xml',
        'views/uptime_status_log_views.xml',
        'views/res_config_settings_views.xml',
        'views/uptime_monitor_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'uptime_monitor/static/src/css/uptime_monitor.css',
            'uptime_monitor/static/src/css/uptime_dashboard.css',
            'uptime_monitor/static/src/js/uptime_dashboard_action.js',
            'uptime_monitor/static/src/xml/dashboard.xml',
        ],
    },
    'demo': [],
    'images': ['static/description/icon.svg'],
    'installable': True,
    'application': True,
    'auto_install': False,
    'tags': [
        'uptime',
        'monitoring',
        'website',
        'performance',
        'uptimerobot',
        'downtime',
        'alerts',
        'notifications',
        'availability',
        'status',
        'health',
        'tracking',
        'analytics',
        'dashboard',
        'ssl',
        'certificate',
        'ping',
        'http',
        'https',
        'api',
        'integration',
    ],
}
