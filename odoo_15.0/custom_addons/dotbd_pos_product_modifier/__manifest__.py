# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'POS Product Modifiers, Toppings & Add-ons | Restaurant Extras',
    'version': '15.0.1.0.0',
    'category': 'Point of Sale',
    'summary': "POS Modifiers | Toppings | Extra Options | Add-ons popup for restaurant "
               "POS - extra sauce, cheese, patty as priced receipt sub-lines",
    'description': """
POS Product Modifiers
=====================
Enable per-product modifiers (add-ons). When a product with modifiers is added
in the POS, a popup asks for the extras (each an existing inventory product with
an extra price). Selected add-ons become child order lines, so they appear
indented under the main product on screen and on the receipt, with their price,
and flow into all sales reports.

Not a combo — these are optional priced add-ons on a normal product.
""",
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://www.dotbdsolutions.com',
    'support': 'info@dotbdsolutions.com',
    'license': 'OPL-1',
    'price': 9.99,
    'currency': 'USD',
    'depends': ['point_of_sale'],
    'data': [
        'security/ir.model.access.csv',
        'views/product_template_views.xml',
    ],
    # Odoo 15: JS in point_of_sale.assets, OWL templates in web.assets_qweb
    'assets': {
        'point_of_sale.assets': [
            'dotbd_pos_product_modifier/static/src/js/**/*.js',
        ],
        'web.assets_qweb': [
            'dotbd_pos_product_modifier/static/src/xml/**/*.xml',
        ],
    },
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
}
