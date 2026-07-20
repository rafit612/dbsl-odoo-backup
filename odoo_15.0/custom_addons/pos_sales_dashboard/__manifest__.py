{
    'name': "POS Sales Dashboard",
    'summary': "Advanced POS dashboard with analytics, charts, and insights",

    'description': """
        This module provides a modern POS Sales Dashboard inside the Point of Sale interface.

        Features:
        - Sales analytics
        - Top products
        - Top customers
        - Top POS categories
        - Store performance
        - Active POS sessions
        - Interactive charts (bar & pie)
        - Session-based filtering
        - Today, Week, Month, Year filters
        - Notifications for new orders
        - Store sales comparison (month & year)
        - Top selling product history
        - Payment methods overview
        - Dark and light mode support

        Designed for better business decision-making directly from POS.
    """,
    'version': "16.0.4.0",
    'sequence': 10,
    'author': "Vishnu Sasikumar",
    'category': 'Point of Sale',
    # pos_hr adds the `employee_id` (Cashier) field on pos.order, which the
    # "Top Cashiers" report relies on. In Odoo 18 it is not part of core
    # point_of_sale, so it must be depended on explicitly.
    'depends': ["point_of_sale", "pos_hr"],
    # Odoo 15: OWL templates load via web.assets_qweb (not assets_backend)
    'assets': {
        'web.assets_backend': [
            "https://cdn.jsdelivr.net/npm/chart.js",
            "pos_sales_dashboard/static/src/js/pos_dashboard.js",
            "pos_sales_dashboard/static/src/css/pos_dashboard.css",
        ],
        'web.assets_qweb': [
            "pos_sales_dashboard/static/src/xml/pos_dashboard.xml",
        ],
    },
    'data': [
        "security/ir.model.access.csv",
        "views/dashboard_view.xml",
    ],
    'images': ['static/description/banner.png'],
    'license': "LGPL-3",
    'installable': True,
    'application': True,
    'auto_install': False,
}