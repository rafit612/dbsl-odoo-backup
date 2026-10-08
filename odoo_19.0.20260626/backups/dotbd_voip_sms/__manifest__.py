# -*- coding: utf-8 -*-
{
    'name': 'VoIP Phone for Community: SMS',
    'version': '19.0.1.0.0',
    'category': 'Productivity/Phone',
    'summary': 'Send an SMS from the softphone contact card.',
    'description': """
Installed automatically with Dot BD VoIP and SMS. Adds "Send SMS" to the
softphone's contact card: for a known contact the SMS is posted in their
chatter; for an unknown number it is sent to the number. Uses whatever SMS
gateway Odoo is set up with (Odoo IAP or a local gateway module).
""",
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'LGPL-3',
    'depends': ['dotbd_voip', 'sms'],
    'auto_install': True,
    'installable': True,
}
