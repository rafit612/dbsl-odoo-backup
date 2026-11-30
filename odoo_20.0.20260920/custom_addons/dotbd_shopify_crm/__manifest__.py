# -*- coding: utf-8 -*-
{
    'name': 'DotBD Shopify Connector — CRM',
    'version': '20.0.1.0.0',
    'category': 'Sales/CRM',
    'summary': "Shopify abandoned checkouts become CRM leads, won when the customer orders.",
    'author': "Rafiur Rahman Rafit",
    'company': "Dot BD Solutions Limited",
    'maintainer': "Dot BD Solutions Limited",
    'website': "https://dotbdsolutions.com",
    'depends': ['dotbd_shopify_connector', 'crm'],
    'data': ['data/ir_cron_data.xml', 'views/shopify_crm_views.xml'],
    'installable': True,
    'auto_install': True,
    'license': 'LGPL-3',
}
