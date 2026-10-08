# -*- coding: utf-8 -*-
{
    'name': 'PBX & Asterisk VoIP Phone for Odoo Community',
    'version': '19.0.2.18.1',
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

The contact card links to CRM leads and offers SMS when those Odoo apps are
installed. Sales, Project, Recruitment, Employees and any Helpdesk that
provides ``helpdesk.ticket`` also show up when installed; none of these apps
is required by this module.

When the Enterprise *Phone* (``voip``) app is installed, the bridge module
``dotbd_voip_enterprise`` installs itself automatically. It hands the
softphone to Enterprise and keeps the desk-phone features.
""",
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'images': ['static/description/banner.png'],
    'license': 'OPL-1',
    'price': 149.00,
    'currency': 'USD',
    'depends': ['mail', 'phone_validation', 'sms', 'crm', 'sale'],
    'data': [
        'security/dotbd_voip_security.xml',
        'data/dotbd_voip_data.xml',
        'data/dotbd_voip_request_sequence.xml',
        'data/dotbd_voip_cron.xml',
        'data/dotbd_voip_voice_campaign_cron.xml',
        'data/dotbd_voip_languages.xml',
        'data/dotbd_voip_support_seed.xml',
        'views/dotbd_voip_provider_views.xml',
        'views/dotbd_voip_desk_phone_views.xml',
        'views/dotbd_voip_call_views.xml',
        'views/dotbd_voip_recording_views.xml',
        'views/dotbd_voip_speech_profile_views.xml',
        'views/dotbd_voip_ai_usage_views.xml',
        'views/dotbd_voip_support_views.xml',
        'views/dotbd_voip_ai_vocabulary_views.xml',
        'views/dotbd_voip_voice_campaign_views.xml',
        'views/dotbd_voip_costing_views.xml',
        'views/res_users_views.xml',
        'views/res_partner_views.xml',
        'views/crm_lead_views.xml',
        'views/res_config_settings_views.xml',
        'views/dotbd_voip_menus.xml',
        'data/dotbd_voip_ai_job_data.xml',
        'security/ir.model.access.csv',
        'security/ir_rule_19.xml',
    ],
    'demo': [
        'demo/dotbd_voip_demo.xml',
        'demo/dotbd_voip_language_demo.xml',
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
