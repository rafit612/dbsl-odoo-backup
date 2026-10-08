# -*- coding: utf-8 -*-
"""Backfill routing data on existing conversations.

The platform and assignment time are new columns; without them old
conversations would show no platform and would look freshly assigned to the
reassignment job. Conversations whose last message is the customer's start
out as waiting from that message. Quiet ones are then closed by the routing
job's first run (close_after_hours), so agents' open-chat counts start honest.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    cr.execute("""
        UPDATE discuss_channel c
           SET messenger_platform = COALESCE(s.platform, 'facebook')
          FROM messenger_sender s
         WHERE s.discuss_channel_id = c.id AND c.messenger_page_id IS NOT NULL
    """)
    cr.execute("""
        UPDATE discuss_channel
           SET messenger_assigned_at = create_date
         WHERE messenger_page_id IS NOT NULL AND livechat_operator_id IS NOT NULL
           AND messenger_assigned_at IS NULL
    """)
    # waiting = the latest message in the chat came from the customer (a guest)
    cr.execute("""
        UPDATE discuss_channel c
           SET messenger_waiting_since = last.date
          FROM (SELECT DISTINCT ON (m.res_id) m.res_id, m.date, m.author_guest_id
                  FROM mail_message m
                 WHERE m.model = 'discuss.channel' AND m.message_type = 'comment'
                 ORDER BY m.res_id, m.id DESC) last
         WHERE last.res_id = c.id AND last.author_guest_id IS NOT NULL
           AND c.messenger_page_id IS NOT NULL AND c.livechat_end_dt IS NULL
    """)
    env = api.Environment(cr, SUPERUSER_ID, {})
    channels = env['discuss.channel'].search([('messenger_page_id', '!=', False)])
    env.add_to_compute(env['discuss.channel']._fields['messenger_state'], channels)
    channels.flush_recordset()
