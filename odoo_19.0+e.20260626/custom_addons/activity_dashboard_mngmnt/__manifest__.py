# -*- coding: utf-8 -*-
################################################################################
#
#    Original Work: Cybrosys Technologies Pvt. Ltd.
#    Original Author: Jumana Jabin MP (odoo@cybrosys.com)
#    Original Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#
#    Modified by: Dot BD Solutions (<https://www.dotbdsolutions.com>)
#    Modifications by: Rafiur Rahman Rafit (info@dotbdsolutions.com)
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################
{
    'name': 'Activity Management & Appointment Dashboard',
    'version': '19.0.1.0.0',
    'category': 'Extra Tools',
    'summary': """Dashboard for CRM, Calendar activity, Project, and Appointment activity management.""",
    'description': """
        Activity Management & Appointment Dashboard

        Original Module: Activity Management by Cybrosys Technologies
        Modified by: Dot BD Solutions - Adding appointment features and enhancements

        Comprehensive dashboard for CRM, Calendar activity, Project, and 
        Appointment activity management with centralized control and oversight 
        for seamless organization-wide coordination and tracking.

        Key Features (Original + Modifications):
        • CRM activity management
        • Calendar activity tracking
        • Project activity monitoring
        • Appointment scheduling and tracking (NEW)
        • Today's appointments overview (NEW)
        • Future appointments management (NEW)
        • Planned activities monitoring
        • Overdue activities alerts
        • Completed activities history
        • Activity type management
        • Interactive data visualization
        • Real-time activity updates

        Credits:
        - Original Developer: Cybrosys Technologies Pvt. Ltd.
        - Modified by: Dot BD Solutions - Inventing Better Future

        Modification Contact:
        Phone: +880 9617171533
        Email: info@dotbdsolutions.com
        Website: https://www.dotbdsolutions.com
    """,
    'author': 'Cybrosys Technologies (Original), Dot BD Solutions (Modifications)',
    'company': 'Dot BD Solutions',
    'maintainer': 'Dot BD Solutions',
    'website': "https://www.dotbdsolutions.com",
    'depends': ['mail'],
    'data': [
        'security/ir.model.access.csv',
        'views/activity_tag_views.xml',
        'views/activity_dashbord_views.xml',
        'views/mail_activity_views.xml'
    ],
    'assets': {
        'web.assets_backend': [
            'activity_dashboard_mngmnt/static/src/css/dashboard.css',
            'activity_dashboard_mngmnt/static/src/css/style.scss',
            'activity_dashboard_mngmnt/static/src/css/material-gauge.css',
            'activity_dashboard_mngmnt/static/src/xml/activity_dashboard_template.xml',
            'activity_dashboard_mngmnt/static/src/js/activity_dashboard.js',
        ],
    },
    'images': ['static/description/Banner.jpg'],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}
