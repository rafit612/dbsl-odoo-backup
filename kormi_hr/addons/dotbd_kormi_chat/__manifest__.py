# -*- coding: utf-8 -*-
{
    'name': 'kormiDotHRM Chat & Calls',
    'version': '1.1.13',
    'summary': 'Colleague chat, voice and video calls for the kormiDotHRM app',
    'description': """
Chat, voice and video calls between colleagues — internal and portal users —
in the kormiDotHRM mobile app, built on Odoo Discuss so conversations and calls
are shared with Odoo's web client.

* One-to-one and group chats, files, voice notes, reactions, pins, replies.
* Sent, delivered and seen ticks; online presence; typing; mute per chat.
* Voice and video calls on Odoo's own WebRTC sessions; a call ends for both
  sides when one hangs up; call log with missed and declined calls.
* Admin settings: who may chat and call (per portal user too), file size and
  kinds, STUN/TURN servers, and blocking people from chat or calls.
* Pushes for messages and calls through the company's own Firebase project.
* Meetings (start now or schedule with a Calendar invite and a join link),
  adding people to a call, leaving groups.
* Meeting recording from Odoo web for people with the "Record meetings"
  right: private to the recorder until shared; everyone in the call sees it
  is being recorded.
""",
    'category': 'Human Resources',
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'OPL-1',
    'depends': ['dotbd_kormi_hr', 'mail'],
    'data': [
        'security/chat_security.xml',
        'views/chat_views.xml',
        'views/recording_views.xml',
        'data/chat_cron.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dotbd_kormi_chat/static/src/recording/*.js',
            'dotbd_kormi_chat/static/src/recording/*.scss',
            'dotbd_kormi_chat/static/src/call/*.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': True,
}
