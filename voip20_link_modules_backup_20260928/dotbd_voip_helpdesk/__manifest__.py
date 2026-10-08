# -*- coding: utf-8 -*-
{
    'name': 'VoIP Phone for Community: Helpdesk',
    'version': '20.0.1.0.0',
    'category': 'Productivity/Phone',
    'summary': 'Call queue for tickets: add them to your list of calls to make today.',
    'description': """
Installed automatically with Dot BD VoIP and Helpdesk.

* "Add to Call Queue" / "Remove from Call Queue" on tickets (Action menu of
  the list and kanban, and buttons on the form). Queued records appear in the
  softphone under Next Activities.
* The softphone's contact card already lists and creates tickets; that part
  lives in dotbd_voip itself.
""",
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'LGPL-3',
    'depends': ['dotbd_voip', 'dotbd_helpdesk_community'],
    'data': ['views/helpdesk_ticket_views.xml'],
    'auto_install': True,
    'installable': True,
}
