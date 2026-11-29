{
    'name': 'DotBD E-commerce Connector — Coupons',
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'sequence': 15,
    'summary': "WooCommerce coupons ⇄ Odoo promo codes, both ways.",
    'description': """
DotBD E-commerce Connector — Coupons
====================================
* A coupon created or edited on the WooCommerce shop becomes an Odoo promo
  code program (Sales → Discount & Loyalty), in real time through the
  ``coupon.*`` webhooks and the scheduled sync.
* A promo code program created or edited in Odoo is created / updated on the
  shop as a coupon, through the sync queue (waits while the shop is offline).
* Mapping: percent → percentage discount on the order; fixed cart → fixed
  amount per order; fixed product → fixed amount per order (the closest Odoo
  equivalent); minimum spend, usage limit and expiry date both ways.
  Trashed on the shop → archived in Odoo.

Capability bridge: installs itself once both ``dotbd_ecommerce_connector`` and
``sale_loyalty`` are present.
""",
    'author': "Rafiur Rahman Rafit",
    'company': "Dot BD Solutions Limited",
    'maintainer': "Dot BD Solutions Limited",
    'website': "https://dotbdsolutions.com",
    'depends': ['dotbd_ecommerce_connector', 'sale_loyalty'],
    'data': ['views/ecommerce_backend_views.xml'],
    'installable': True,
    'application': False,
    'auto_install': True,
    'license': 'LGPL-3',
}
