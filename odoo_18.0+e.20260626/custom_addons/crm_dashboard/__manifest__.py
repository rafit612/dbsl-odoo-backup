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
    'name': 'CRM Dashboard - Advanced Analytics & Maps',
    'version': '18.0.3.0.0',
    'category': 'Customer Relationship Management',
    'summary': 'Advanced CRM Dashboard with Dynamic Maps, Charts, and Data Normalization',
    'description': """
CRM Dashboard - Advanced Analytics & Maps
=========================================

A powerful CRM dashboard designed for deep insights into lead distribution, marketing performance, and operational activities.

Key Features:
-------------

1. **Interactive Map Visualization**
   - **All 64 Districts Included**: Visual representation of leads across every district in Bangladesh.
   - **Dynamic City Normalization**: Automatically merges typos (e.g., "dheka" -> "Dhaka") for accurate mapping.
   - **Map Labels**: Displays real-time lead counts directly on map pins.
   - **User-Defined Mapping**: New configuration menu (`CRM > Configuration > City Mapping`) allows users to fix new typos without coding.

2. **Marketing & Lead Analytics**
   - **Leads by Source**: Pie chart breakdown of where leads are coming from.
   - **Leads by Medium**: Doughnut chart analysis of marketing mediums.
   - **Leads by Campaign**: Bar chart ranking top campaigns.
   - **Top 10 Cities**: Horizontal bar chart of highest performing locations.

3. **Operational Metrics**
   - **Activity Analysis**: Breakdown of Calls, Appointments, and Follow-ups.
   - **Revenue Tracking**: Real-time revenue by salesperson and country.
   - **Hair Transplant Leads**: Specialized tracking for hair transplant tags.

4. **Data Tools**
   - **Custom Date Ranges**: Filter all charts and metrics by specific date ranges.
   - **Data Cleaning**: Built-in logic to standardize city names and improve data quality.

This module transforms the standard CRM view into a strategic command center for sales and marketing teams.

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
    'depends': ['crm', 'sale_management'],
    'data': [
        'security/ir.model.access.csv',
        'views/crm_dashboard_views.xml',
        'views/crm_city_mapping_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'crm_dashboard/static/src/js/crm_dashboard.js',
            'crm_dashboard/static/src/xml/dashboard_templates.xml',
            'crm_dashboard/static/src/css/style.css',
        ],
    },
    'images': ['static/description/icon.png'],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}