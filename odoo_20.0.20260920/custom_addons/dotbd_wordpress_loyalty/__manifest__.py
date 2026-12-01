{
    'name': 'DotBD WordPress Connector — Coupons',
    'version': '20.0.1.0.0',
    'support': 'rafit@dotbdsolutions.com',
    'category': 'Sales/Sales',
    'sequence': 15,
    'summary': "WooCommerce coupons ⇄ Odoo promo codes, both ways.",
    'description': """
DotBD WordPress Connector — Coupons
===================================
* A coupon created or edited on the WooCommerce shop becomes an Odoo promo
  code program (Sales → Discount & Loyalty), in real time through the
  ``coupon.*`` webhooks and the scheduled sync.
* A promo code program created or edited in Odoo is created / updated on the
  shop as a coupon, through the sync queue (waits while the shop is offline).
* Mapping: percent → percentage discount on the order; fixed cart → fixed
  amount per order; fixed product → fixed amount per order (the closest Odoo
  equivalent); minimum spend, usage limit and expiry date both ways.
  Trashed on the shop → archived in Odoo.

Capability bridge: installs itself once both ``dotbd_wordpress_connector`` and
``sale_loyalty`` are present.
""",
    'author': 'Dot BD Solutions Limited',
    'company': "Dot BD Solutions Limited",
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'depends': ['dotbd_wordpress_connector', 'sale_loyalty'],
    'data': ['views/ecommerce_backend_views.xml'],
    'installable': True,
    'application': False,
    'auto_install': True,
    'license': 'OPL-1',
}
