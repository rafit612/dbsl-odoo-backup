{
    'name': 'UptimeNinja - External Website Uptime & Performance Monitor',
    'version': '19.0.1.0.0',
    'category': 'Services/Monitoring',
    'summary': 'Professional external website monitoring with UptimeRobot - Track uptime, SSL, performance & get instant alerts',
    'description': """
        External Website Uptime & Performance Monitor
        ==============================================

        Monitor your external websites, APIs, and servers from Odoo using the industry-leading UptimeRobot service.
        Unlike internal monitoring tools, this provides real external monitoring from multiple global locations.

        Key Features:
        -------------
        * **External Multi-Protocol Monitoring**: HTTP(S), Ping, Port (FTP/SMTP/POP3/IMAP), Keyword detection
        * **Real-Time Beautiful Dashboard**: OWL-powered dashboard with live KPIs, charts, and auto-refresh
        * **Public Status Pages**: Create transparent status pages for your customers
        * **SSL Certificate Monitoring**: Get alerted before certificates expire
        * **Comprehensive Statistics**: Automated uptime %, up/down days/hours calculations
        * **Smart Notifications**: Instant Odoo inbox alerts when websites go down
        * **Maintenance Windows**: Schedule maintenance to prevent false alerts
        * **Multi-Location Monitoring**: Monitor from UptimeRobot's global network
        * **Alert Contacts & Integrations**: Slack, Discord, Telegram, Email, SMS, Webhook support
        * **Professional Analytics**: Response time trends, incident history, performance insights
        * **Automated Sync**: Background cron jobs sync data every 10 minutes
        * **Role-Based Access**: User and Manager roles with granular permissions

        Perfect For:
        -----------
        * DevOps teams monitoring production websites
        * Agencies managing client websites
        * SaaS companies tracking service availability
        * IT departments monitoring infrastructure
        * Anyone needing external uptime monitoring integrated with Odoo

        Why Choose This Over Other Monitoring Apps:
        -------------------------------------------
        ✓ External monitoring (not just internal Odoo health checks)
        ✓ UptimeRobot's proven infrastructure with 50-second check intervals
        ✓ Public status pages for customer transparency
        ✓ SSL certificate expiry tracking
        ✓ Multi-protocol support (HTTP, Ping, Port, Keyword)
        ✓ Beautiful modern UI with real-time dashboard
        ✓ Comprehensive statistics and analytics
        ✓ Free tier available (via UptimeRobot free plan)
    """,
    'author': 'Dot BD Solutions Limited',
    'website': 'https://dotbdsolutions.com',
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
        'views/uptime_monitor_incident_views.xml',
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
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/img.png',
        'static/description/screenshots/one_registration_login.png',
        'static/description/screenshots/two_uptimerobot_dashboard_page.png',
        'static/description/screenshots/three_add_website_ip_server_in_uptime.png',
        'static/description/screenshots/four_click_intregation_and_api_in_uptimerobot.png',
        'static/description/screenshots/five_then_create_main_api_key_and_copy.png',
        'static/description/screenshots/six_install_the_module.png',
        'static/description/screenshots/seven_go_to_settings_select_uptime_monitor_add_api_key.png',
        'static/description/screenshots/go_to_uptimeNinja_module___click_monitors_menu__click_import_from_uptimeRobot_you_are_good_to_go.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'tags': [
        # Core Features
        'uptime',
        'monitoring',
        'website monitoring',
        'uptime monitor',
        'site monitor',
        'server monitoring',
        'external monitoring',
        'remote monitoring',
        'global monitoring',

        # Services & Providers
        'uptimerobot',
        'uptime robot',
        'pingdom alternative',
        'status page',
        'status pages',

        # Technical Terms
        'downtime',
        'uptime tracking',
        'availability',
        'reliability',
        'performance',
        'response time',
        'latency',
        'health check',
        'health monitoring',
        'ping',
        'http',
        'https',
        'port monitoring',
        'keyword monitoring',

        # Alerts & Notifications
        'alerts',
        'notifications',
        'instant alerts',
        'downtime alerts',
        'slack integration',
        'webhook',
        'email alerts',
        'sms alerts',

        # SSL & Security
        'ssl',
        'ssl monitoring',
        'certificate',
        'certificate monitoring',
        'ssl expiry',
        'certificate expiry',
        'https monitoring',

        # Analytics & Reporting
        'analytics',
        'dashboard',
        'statistics',
        'metrics',
        'reporting',
        'incidents',
        'incident tracking',
        'charts',
        'graphs',

        # Use Cases
        'devops',
        'sysadmin',
        'it monitoring',
        'infrastructure',
        'saas monitoring',
        'api monitoring',
        'website health',
        'server health',

        # Integration
        'api',
        'integration',
        'rest api',
        'automation',
        'cron',

        # Business Terms
        'sla',
        'service monitoring',
        'maintenance window',
        'maintenance windows',
        'public status',
        'transparency',
    ],
}
