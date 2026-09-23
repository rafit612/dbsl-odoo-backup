{
    'name': 'OdooHub Mobile with AI Assistant',
    'version': '20.0.1.3.0',
    'summary': 'Mobile App Backend — Chat, Calls & Dashboards for Odoo 19',
    'description': """
Odoo Messenger API
==================

Backend companion module for the **Odoo Messenger** Flutter mobile application.

Key Features
------------
- FCM device token registration & lifecycle management
- Firebase Cloud Messaging (FCM) push notification delivery
- Mobile-optimised REST/JSON-RPC API for channels, messages, contacts
- Partner avatar resolution for DM channels & Portal Users
- WebRTC signalling helpers (join/leave call, session management)
- Full support for internal/portal unified contacts & SMS Chat History
- Business dashboards: HR, Attendance, Projects, CRM, Sales, Expenses, Purchase
- Scheduled Activities & To-Do management
- CRM Pipeline, Opportunity & Lead handling
- Sales Quotations, Product selection & PDF generation
- Invoicing flows, Payment registration & Financial insights
- Device token garbage-collection cron (weekly)
- Admin backend views for registered mobile devices

Compatible with Odoo 19 (see also version 18.0.x for Odoo 18).
    """,
    'category': 'Productivity/Discuss',
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'OPL-1',
    'depends': ['base', 'mail', 'web', 'bus', 'hr_attendance', 'fleet'],
    'external_dependencies': {
        'python': ['firebase_admin'],
    },
    'data': [
        'data/ir_cron.xml',
        'data/messenger_config_data.xml',
        'views/device_token_views.xml',
        'views/messenger_config_views.xml',
        'views/attendance_location_views.xml',
        'views/fleet_trip_views.xml',
        'data/fleet_trip_sequence.xml',
        'security/ir.access.csv',
    ],
    'images': [
        'static/description/banner.png',
    ],
    'demo': [],
    'installable': True,
    'application': False,
    'auto_install': False,
    'price': 500.0,
    'currency': 'USD',
}
