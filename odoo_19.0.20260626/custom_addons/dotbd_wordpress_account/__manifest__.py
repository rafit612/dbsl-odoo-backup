# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'DotBD WordPress Connector — Accounting',
    'version': '19.0.1.6.0',
    'support': 'rafit@dotbdsolutions.com',
    'category': 'Sales/Sales',
    'sequence': 14,
    'summary': "Tax mapping, automatic invoicing/payment and payment-method "
               "mapping for the WooCommerce connector.",
    'description': """
DotBD WordPress Connector — Accounting
======================================
Adds, per WooCommerce shop:

* **Tax mapping** — each order line's WooCommerce tax rate mapped to an
  Odoo ``account.tax``, instead of importing every order as tax-exempt.
* **Payment-method mapping** — each WooCommerce payment gateway mapped to a
  journal and a policy (confirm only / + invoice / + invoice + payment).
* **Automatic workflow** — a paid order gets its invoice created and posted,
  and the payment registered, without manual work.
* **Refunds** — a WooCommerce refund becomes a posted Odoo credit note (a
  full refund mirrors the invoice; a partial one is a single amount-only
  line); a credit note created in Odoo for a shop order is sent to
  WooCommerce as a refund record (never re-triggers the payment gateway).

An order line whose WooCommerce tax rate has no mapping imports without tax
rather than aborting the whole order — the existing total-mismatch guard
then flags it, the same way a missing shipping/fee product does.

* **Net profit by shop** — the shop's analytic account on every order and
  invoice line; each line keeps the product's cost when the order came in
  (cost of goods); costs per order (gateway fee, courier,
  packaging — % / fixed / the actual amount from the shop) posted once the
  order is paid; Add Shop Expense for advertising and other bills; and the
  Net Profit by Shop report.

This is a capability bridge: it installs itself automatically once both
``dotbd_wordpress_connector`` and Accounting (``account``) are present.
""",
    'author': 'Dot BD Solutions Limited',
    'company': "Dot BD Solutions Limited",
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'depends': ['dotbd_wordpress_connector', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'security/ecommerce_account_security.xml',
        'data/product_data.xml',
        'views/ecommerce_backend_views.xml',
        'views/ecommerce_profit_report_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
    'license': 'OPL-1',
}
