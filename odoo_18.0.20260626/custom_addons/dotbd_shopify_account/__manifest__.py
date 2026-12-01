# -*- coding: utf-8 -*-
{
    'name': 'DotBD Shopify Connector — Accounting',
    'version': '18.0.1.0.0',
    'support': 'rafit@dotbdsolutions.com',
    'category': 'Sales/Sales',
    'summary': "Shopify taxes, fiscal positions, invoice/payment workflow, refunds both ways, payouts, net profit.",
    'description': """
DotBD Shopify Connector — Accounting
====================================
* Shopify tax lines mapped to Odoo taxes (created in your tax group / account
  when missing), fiscal positions.
* Per payment gateway: confirm / + invoice / + invoice + payment.
* Refunds both ways: a Shopify refund becomes a credit note (paid back); an Odoo
  credit note for a Shopify order is sent to Shopify.
* Shopify Payments payouts imported as journal entries (fees separated).
* Net Profit by Store & Channel (analytic account per store).

Installs itself when the Shopify connector and Accounting are both present.
""",
    'author': 'Dot BD Solutions Limited',
    'company': "Dot BD Solutions Limited",
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'depends': ['dotbd_shopify_connector', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'security/shopify_account_security.xml',
        'data/product_data.xml',
        'views/shopify_account_views.xml',
    ],
    'installable': True,
    'auto_install': True,
    'license': 'OPL-1',
}
