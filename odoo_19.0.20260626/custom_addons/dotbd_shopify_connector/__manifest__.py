# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'Shopify Connector: Shopify Odoo Integration',
    'version': '19.0.1.5.0',
    'images': ['static/description/banner.png', 'static/description/banner_screenshot.png'],
    'currency': 'USD',
    'price': 59.99,
    'support': 'rafit@dotbdsolutions.com',
    'category': 'Sales/Sales',
    'sequence': 12,
    'summary': 'Shopify and Odoo both ways in real time: products, stock, orders, customers, fulfilment, returns, refunds, payouts, markets, translations and B2B. One module, everything included.',
    'description': """
DotBD Shopify Connector
=======================
Connects one or more Shopify stores to Odoo through the Shopify GraphQL Admin
API (2026-10):

* **Connection** — a Dev Dashboard app: client ID + secret for a store in
  your organization (Odoo renews the 24-hour token itself), or the OAuth
  install for any merchant's store.
* **Products both ways** — variants (options ↔ attributes), SKU, barcode,
  prices, product type, tags, vendor, SEO, status, image; Export / Update /
  Publish / Unpublish / Delete from the product form; changes sent in seconds.
* **Customers** — matched by e-mail or phone, addresses, company contacts.
* **Orders** — lines at the price really paid (discounts allocated), shipping,
  store or customer currency, payment / fulfilment / test filters, cancel
  both ways, total check.
* **Webhooks** — signed (HMAC-SHA256), queued with retry, pause / activate per
  topic; a scheduled sync as safety net; Run Automatic Setup.
""",
    'author': 'Dot BD Solutions Limited',
    'company': "Dot BD Solutions Limited",
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'depends': ['base', 'mail', 'product', 'sale_management', 'contacts', 'sale_stock', 'account', 'crm', 'mrp'],
    'external_dependencies': {'python': ['requests']},
    'data': [
        'views/shop_relay_settings_views.xml',
        'security/shopify_security.xml',
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'data/product_data.xml',
        'views/shopify_store_views.xml',
        'views/shopify_misc_views.xml',
        'views/product_views.xml',
        'views/sale_order_views.xml',
        'views/shopify_advanced_views.xml',
        'views/shopify_catalog_views.xml',
        'views/shopify_menus.xml',
        'security/stock/ir.model.access.csv',
        'security/stock_shopify_stock_security.xml',
        'data/stock_ir_cron_data.xml',
        'views/stock_shopify_stock_views.xml',
        'security/account/ir.model.access.csv',
        'security/account_shopify_account_security.xml',
        'data/account_product_data.xml',
        'views/account_shopify_account_views.xml',
        'data/crm_ir_cron_data.xml',
        'views/crm_shopify_crm_views.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'OPL-1',
}
