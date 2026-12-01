# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'WooCommerce Connector: WordPress WooCommerce Odoo Integration',
    'version': '19.0.1.12.0',
    'images': ['static/description/banner.png', 'static/description/banner_screenshot.png'],
    'currency': 'USD',
    'price': 39.99,
    'support': 'rafit@dotbdsolutions.com',
    'category': 'Sales/Sales',
    'sequence': 12,
    'summary': 'WooCommerce and Odoo both ways in real time: products, stock, prices, orders, customers, coupons, shipping, kits, invoices, refunds and net profit. One module, everything included.'
               "customers and orders both ways, real time, with a sync queue and log.",
    'description': """
DotBD WordPress Connector
=========================
One record per WordPress / WooCommerce shop (WooCommerce REST API v3,
consumer key and secret). Shopify has its own, separate module.

What it does
------------
* Test the connection before anything else runs.
* Import products, customers and orders into Odoo.
* Keep an explicit mapping (``dotbd.ecommerce.binding``) between Odoo records and
  the shop's IDs, so nothing is guessed from names or SKUs on the second run.
* Log every call and every failure (``dotbd.ecommerce.log``) instead of failing silently.
* Scheduled action for unattended incremental syncs.

Local development
-----------------
Aimed at the local WordPress/WooCommerce stack in this workspace
(``./wp-bootstrap.sh`` then ``./wp-start.sh``, or just ``./run-odoo.sh``).
The generated shop credentials are written to ``wp-data/woocommerce-api-keys.txt``.
""",
    'author': 'Dot BD Solutions Limited',
    'company': "Dot BD Solutions Limited",
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'depends': ['base', 'mail', 'product', 'sale_management', 'contacts', 'phone_validation', 'sale_stock', 'account', 'delivery', 'sale_loyalty', 'mrp'],
    'external_dependencies': {'python': ['requests']},
    'data': [
        'views/shop_relay_settings_views.xml',
        'security/ecommerce_security.xml',
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'data/product_data.xml',
        'data/order_status_data.xml',
        'views/ecommerce_backend_views.xml',
        'views/ecommerce_binding_views.xml',
        'views/ecommerce_log_views.xml',
        'views/ecommerce_queue_line_views.xml',
        'views/ecommerce_webhook_views.xml',
        'views/product_views.xml',
        'views/sale_order_views.xml',
        'views/res_partner_views.xml',
        'views/ecommerce_menus.xml',
        'wizard/product_export_wizard_views.xml',
        'views/import_wizard_views.xml',
        'security/stock/ir.model.access.csv',
        'security/stock_ecommerce_stock_security.xml',
        'data/stock_ir_cron_data.xml',
        'views/stock_ecommerce_backend_views.xml',
        'views/stock_stock_ops_views.xml',
        'security/account/ir.model.access.csv',
        'security/account_ecommerce_account_security.xml',
        'data/account_product_data.xml',
        'views/account_ecommerce_backend_views.xml',
        'views/account_ecommerce_profit_report_views.xml',
        'security/delivery/ir.model.access.csv',
        'security/delivery_ecommerce_delivery_security.xml',
        'views/delivery_ecommerce_backend_views.xml',
        'views/loyalty_ecommerce_backend_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'OPL-1',
}
