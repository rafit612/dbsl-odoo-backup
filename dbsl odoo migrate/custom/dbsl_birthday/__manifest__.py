# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2024-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'DBSL Birthday - Employee & Contact Birthday Notifications',
    'version': '18.0.2.0.0',
    'category': 'Human Resources',
    'sequence': 10,
    'post_init_hook': 'post_init_hook',
    'summary': 'Comprehensive Birthday Management with Email, SMS, OdooBot Chat, '
               'Admin Alerts, Notification Logs & Dashboard',
    'description': """
Birthday Notification Suite for Odoo 18
========================================

A comprehensive birthday management solution featuring automated notifications via multiple channels,
admin alerts, interactive dashboard, and manual controls for employee and contact birthdays.

Key Features:
- Multi-Channel Birthday Notifications (Email, SMS, OdooBot Chat)
- Birthday Admin Management with Email + SMS + OdooBot Alerts
- Yearly Birthday Dashboard with Color-Coded Status (Past/Today/Upcoming)
- Manual Notification Wizard with Custom Message Support
- Notification Logs with Sent/Failed Status Tracking
- Editable Email & SMS Templates from Menu
- OdooBot DM Wishes to Birthday Person via Discuss
- OdooBot DM Alerts to Admin Employees via Discuss
- Smart Self-Exclusion (Admin won't get alert for own birthday)
- 3 Automated Cron Jobs (Midnight Wishes + 10 AM Admin Alerts)
- Multi-Company Support with Per-Company Settings
    """,
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': "https://dotbdsolutions.com",
    'support': 'info@dotbdsolutions.com',

    # Technical Information
    'depends': ['base', 'hr', 'contacts', 'sms', 'mail'],
    'license': 'AGPL-3',

    # Data Files
    'data': [
        # Security
        'security/birthday_security.xml',
        'security/ir.model.access.csv',
        # Data
        'data/dbsl_sequence_data.xml',
        'data/dbsl_mail_data.xml',
        'data/dbsl_sms_templates.xml',
        'data/dbsl_cron_data.xml',
        # Views
        'views/res_partner_views.xml',
        'views/hr_employee_views.xml',
        'views/res_config_settings_views.xml',
        'wizard/birthday_notification_wizard_views.xml',
        'views/upcoming_birthday_views.xml',
        'views/birthday_template_views.xml',
        'views/birthday_notification_log_views.xml',
    ],
    'tags': [
        # Core Purpose
        'birthday', 'notifications', 'birthday wishes', 'anniversary',
        'reminder', 'birthday reminder', 'automated wishes',

        # Communication Channels
        'sms', 'email', 'odoobot', 'chat notification', 'sms integration',
        'automated email', 'discuss integration', 'odoobot chat',

        # Categories & Business Value
        'hr', 'human resources', 'crm', 'employee engagement',
        'customer relations', 'morale booster', 'retention',

        # Technical & UI Features
        'dashboard', 'analytics', 'notification log',
        'automation', 'cron', 'wizard', 'admin alerts',
        'birthday admin', 'multi-channel', 'birthday dashboard',
    ],

    # Assets (CSS, JS)
    'assets': {
        'web.assets_backend': [
            # 'dbsl_birthday/static/src/js/birthday_widget.js',
            # 'dbsl_birthday/static/src/xml/birthday_widget.xml',
        ],
    },

    # Images and Screenshots
    'images': [
        'static/description/banner.jpg',
        'static/description/icon.png',
    ],

    # Classification
    'installable': True,
    'auto_install': False,
    'application': True,
}
