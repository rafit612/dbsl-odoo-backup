# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'DotBD WordPress Connector — Stock & Price Push',
    'version': '18.0.1.5.0',
    'support': 'rafit@dotbdsolutions.com',
    'category': 'Sales/Sales',
    'sequence': 13,
    'summary': "Push Odoo stock levels and prices to WooCommerce.",
    'description': """
DotBD WordPress Connector — Stock & Price Push
==============================================
Adds a **Stock & Prices** page to each WooCommerce shop:

* Choose which quantity to publish (Free to Use / On Hand / Forecasted) and,
  optionally, which warehouses count towards it.
* **Push Stock Now** sends every bound product's quantity to WooCommerce in
  batches of up to 100 (WooCommerce's own limit on ``products/batch``), one
  call per parent product for its variations.
* **Scheduled push** (*E-commerce: push stock to connected shops*, off by
  default): the same stock push on a timer, so a stock change in Odoo reaches
  the shop without anyone pressing a button.
* Choose a pricelist (and, optionally, a second one for the sale price) and
  **Push Prices Now** sends regular/sale prices the same way.

This is a capability bridge: it installs itself automatically once both
``dotbd_wordpress_connector`` and Odoo's Inventory (``stock``, via
``sale_stock``) are present, and does nothing shop- or country-specific.
""",
    'author': 'Dot BD Solutions Limited',
    'company': "Dot BD Solutions Limited",
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'depends': ['dotbd_wordpress_connector', 'sale_stock'],
    'data': [
        'security/ir.model.access.csv',
        'security/ecommerce_stock_security.xml',
        'data/ir_cron_data.xml',
        'views/ecommerce_backend_views.xml',
        'views/stock_ops_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
    'license': 'OPL-1',
}
