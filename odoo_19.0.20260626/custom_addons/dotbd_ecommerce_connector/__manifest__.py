# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'DotBD E-commerce Connector (WooCommerce & Shopify)',
    'version': '19.0.1.4.0',
    'category': 'Sales/Sales',
    'sequence': 12,
    'summary': "Connect Odoo 19 to WooCommerce and Shopify — products, customers "
               "and orders, with an external-ID mapping table and a sync log.",
    'description': """
DotBD E-commerce Connector
==========================
One backend record per shop. Each backend knows how to talk to its platform:

* **WooCommerce** — REST API v3, consumer key/secret.
* **Shopify** — Admin REST API, custom-app access token.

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
    'author': "Rafiur Rahman Rafit",
    'company': "Dot BD Solutions Limited",
    'maintainer': "Dot BD Solutions Limited",
    'website': "https://dotbdsolutions.com",
    'depends': [
        'base', 'mail', 'product', 'sale_management', 'contacts',
        'phone_validation',
    ],
    'external_dependencies': {'python': ['requests']},
    'data': [
        'security/ecommerce_security.xml',
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'data/product_data.xml',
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
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
