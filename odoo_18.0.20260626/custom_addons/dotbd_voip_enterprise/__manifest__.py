# -*- coding: utf-8 -*-
{
    'name': 'VoIP Phone for Community: Enterprise Bridge',
    'version': '18.0.1.1.0',
    'category': 'Productivity/Phone',
    'summary': 'Installs itself when both Dot BD VoIP and the Enterprise Phone app '
               'are present: Enterprise keeps its softphone, Grandstream desk '
               'phones keep working through it.',
    'description': """
Enterprise bridge for Dot BD VoIP
=================================

Installed automatically when the Enterprise *Phone* app (``voip``) and
``dotbd_voip`` are both installed. It avoids two softphones on the same
screen:

* the Enterprise softphone stays the only softphone, systray icon and
  phone-number click handler;
* users whose call method is *My desk phone* still dial on their Grandstream
  phone, from every place Enterprise offers a call button;
* desk-phone calls (dialed from Odoo or on the handset) are copied into the
  Enterprise call history;
* desk phones are configured under Phone > Configuration.
""",
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'LGPL-3',
    'depends': ['dotbd_voip', 'voip'],
    'data': [
        'views/dotbd_voip_enterprise_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            # Enterprise provides the softphone, systray icon and phone-field
            # handler; ours would duplicate them.
            ('remove', 'dotbd_voip/static/src/softphone/**/*'),
            ('remove', 'dotbd_voip/static/src/web/**/*'),
            'dotbd_voip_enterprise/static/src/**/*',
        ],
        'web.assets_tests': [
            ('remove', 'dotbd_voip/static/tests/tours/**/*'),
            'dotbd_voip_enterprise/static/tests/**/*',
        ],
    },
    'auto_install': True,
    'installable': True,
}
