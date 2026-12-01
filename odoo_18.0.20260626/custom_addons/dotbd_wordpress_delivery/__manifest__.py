{
    'name': 'DotBD WordPress Connector — Shipping Methods',
    'version': '18.0.1.0.0',
    'support': 'rafit@dotbdsolutions.com',
    'category': 'Sales/Sales',
    'sequence': 16,
    'summary': "WooCommerce shipping methods → Odoo delivery carriers.",
    'description': """
DotBD WordPress Connector — Shipping Methods
============================================
* **Load Shipping Methods** reads the shop's shipping zones and their methods
  (flat rate, free shipping, local pickup, …) into a mapping table.
* Each method is mapped to an Odoo delivery carrier. An imported order gets
  that carrier, and its shipping line is the carrier's delivery line, at the
  price the shop charged.

Capability bridge: installs itself once ``dotbd_wordpress_connector`` and
``delivery`` are present.
""",
    'author': 'Dot BD Solutions Limited',
    'company': "Dot BD Solutions Limited",
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'depends': ['dotbd_wordpress_connector', 'delivery'],
    'data': [
        'security/ir.model.access.csv',
        'security/ecommerce_delivery_security.xml',
        'views/ecommerce_backend_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
    'license': 'OPL-1',
}
