# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'DotBD E-commerce Connector — Accounting',
    'version': '19.0.1.1.0',
    'category': 'Sales/Sales',
    'sequence': 14,
    'summary': "Tax mapping, automatic invoicing/payment and payment-method "
               "mapping for the WooCommerce connector.",
    'description': """
DotBD E-commerce Connector — Accounting
========================================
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

This is a capability bridge: it installs itself automatically once both
``dotbd_ecommerce_connector`` and Accounting (``account``) are present.
""",
    'author': "Rafiur Rahman Rafit",
    'company': "Dot BD Solutions Limited",
    'maintainer': "Dot BD Solutions Limited",
    'website': "https://dotbdsolutions.com",
    'depends': ['dotbd_ecommerce_connector', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'security/ecommerce_account_security.xml',
        'data/product_data.xml',
        'views/ecommerce_backend_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
    'license': 'LGPL-3',
}
