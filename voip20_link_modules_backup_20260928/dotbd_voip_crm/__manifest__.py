# -*- coding: utf-8 -*-
{
    'name': 'VoIP Phone for Community: CRM',
    'version': '20.0.1.0.0',
    'category': 'Productivity/Phone',
    'summary': 'Call queue for leads and opportunities: add them to your list of calls to make today.',
    'description': """
Installed automatically with Dot BD VoIP and CRM.

* "Add to Call Queue" / "Remove from Call Queue" on leads and opportunities (Action menu of
  the list and kanban, and buttons on the form). Queued records appear in the
  softphone under Next Activities.
* The softphone's contact card already lists and creates leads and opportunities; that part
  lives in dotbd_voip itself.
""",
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'LGPL-3',
    'depends': ['dotbd_voip', 'crm'],
    'data': ['views/crm_lead_views.xml'],
    'assets': {
        'web.assets_tests': ['dotbd_voip_crm/static/tests/**/*'],
    },
    'auto_install': True,
    'installable': True,
}
