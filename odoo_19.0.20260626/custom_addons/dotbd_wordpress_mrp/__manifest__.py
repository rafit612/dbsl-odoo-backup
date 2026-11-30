{
    'name': 'DotBD WordPress Connector — Kit Products',
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'sequence': 17,
    'summary': "Kit (BoM) products: the shop shows how many kits the components make.",
    'description': """
DotBD WordPress Connector — Kit Products
========================================
A kit is an Odoo product with a Kit bill of materials (Manufacturing). Its
stock on the shop is the number of complete kits the components in stock can
make — computed by Odoo itself — and it follows every component movement:
selling a component on its own lowers the kit's stock on the shop too.

Capability bridge: installs itself once ``dotbd_wordpress_stock`` and ``mrp``
are present.
""",
    'author': "Rafiur Rahman Rafit",
    'company': "Dot BD Solutions Limited",
    'maintainer': "Dot BD Solutions Limited",
    'website': "https://dotbdsolutions.com",
    'depends': ['dotbd_wordpress_stock', 'mrp'],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': True,
    'license': 'LGPL-3',
}
