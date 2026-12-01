# -*- coding: utf-8 -*-
{
    'name': 'DotBD Shopify Connector — Stock',
    'version': '19.0.1.0.0',
    'support': 'rafit@dotbdsolutions.com',
    'category': 'Sales/Sales',
    'summary': "Shopify locations ↔ Odoo warehouses: stock in real time, kits, fulfilment and tracking.",
    'description': """
DotBD Shopify Connector — Stock
===============================
* Shopify locations ↔ Odoo warehouses (several warehouses can feed one location).
* Stock → Shopify on every movement, by hand or on a schedule: free, on hand or
  forecasted; this company or all companies; a share of the stock, or a fixed /
  percentage rule per product; kits from their components (with Manufacturing).
* Import Shopify's stock per location into a warehouse.
* A validated delivery fulfils the order on Shopify, with the tracking number;
  a fulfilment made on Shopify brings its tracking number and can validate the
  delivery. Filter: Shopify orders shipped without tracking.
* Warehouse per order by ZIP range / country, or by stock.

Installs itself when the Shopify connector and Inventory are both present.
""",
    'author': 'Dot BD Solutions Limited',
    'company': "Dot BD Solutions Limited",
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'depends': ['dotbd_shopify_connector', 'sale_stock'],
    'data': [
        'security/ir.model.access.csv',
        'security/shopify_stock_security.xml',
        'data/ir_cron_data.xml',
        'views/shopify_stock_views.xml',
    ],
    'installable': True,
    'auto_install': True,
    'post_init_hook': 'post_init_hook',
    'license': 'OPL-1',
}
