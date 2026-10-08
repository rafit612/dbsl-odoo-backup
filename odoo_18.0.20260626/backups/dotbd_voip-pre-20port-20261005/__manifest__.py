# -*- coding: utf-8 -*-
{
    'name': 'VoIP Phone for Community (Softphone + Grandstream Desk Phone)',
    'version': '18.0.1.1.0',
    'category': 'Productivity/Phone',
    'sequence': 280,
    'summary': 'Make and receive calls from Odoo Community: a browser softphone '
               'for any SIP/WebSocket PBX (Asterisk, FreePBX, Grandstream UCM) '
               'and click-to-dial on Grandstream GXP desk phones.',
    'description': """
VoIP Phone for Odoo Community
=============================

Two ways to call, per user:

* **Browser softphone**: a WebRTC softphone in the systray (SIP.js) that
  registers to any PBX that accepts SIP over WebSocket.
* **Desk phone**: Odoo tells a Grandstream GXP desk phone to dial (CTI
  ``api-make_call``). The phone's Action URLs report incoming, answered,
  missed and finished calls back to Odoo. Odoo logs the calls and shows the
  caller's contact.

Also included: call history per user and per contact, today's call activities
list, click-to-call on every phone field, do-not-disturb mode, optional call
recording and a demo mode.

When the Enterprise *Phone* (``voip``) app is installed, the bridge module
``dotbd_voip_enterprise`` installs itself automatically. It hands the
softphone to Enterprise and keeps the desk-phone features.
""",
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'LGPL-3',
    'depends': ['base', 'bus', 'mail', 'phone_validation', 'web'],
    'data': [
        'security/dotbd_voip_security.xml',
        'security/ir.model.access.csv',
        'data/dotbd_voip_data.xml',
        'views/dotbd_voip_provider_views.xml',
        'views/dotbd_voip_desk_phone_views.xml',
        'views/dotbd_voip_call_views.xml',
        'views/res_users_views.xml',
        'views/res_partner_views.xml',
        'views/res_config_settings_views.xml',
        'views/dotbd_voip_menus.xml',
    ],
    'demo': [
        'demo/dotbd_voip_demo.xml',
    ],
    'assets': {
        # Loaded on demand the first time the softphone registers, so pages
        # that never call do not pay for the 270 kB SIP stack.
        'dotbd_voip.assets_sip': [
            'dotbd_voip/static/lib/sip/sip.min.js',
        ],
        'web.assets_backend': [
            'dotbd_voip/static/src/**/*',
        ],
        'web.assets_tests': [
            'dotbd_voip/static/tests/tours/**/*',
        ],
    },
    'application': True,
    'installable': True,
}
