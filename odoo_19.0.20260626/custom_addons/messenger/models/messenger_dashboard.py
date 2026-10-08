# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models


class MessengerDashboard(models.AbstractModel):
    """KPI figures for the Meta Connect dashboard.

    Replies are split by where they were written: a messenger.message created by
    an internal user was sent from Odoo by that agent; one created through the
    webhook (public user) was written in the Meta inbox, the Instagram app or by
    an automated reply, and only reaches Odoo as an echo. Response times use
    replies sent from Odoo only, so instant auto-replies do not flatter them.
    """
    _name = 'messenger.dashboard'
    _description = 'Meta Connect KPI Dashboard'

    @api.model
    def get_kpi_data(self, date_from=None, date_to=None, page_id=None, platform=None):
        self.env['messenger.message'].check_access('read')
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        today = fields.Date.context_today(self)
        date_from = fields.Date.to_date(date_from) or today - timedelta(days=29)
        date_to = fields.Date.to_date(date_to) or today
        if date_from > date_to:
            date_from, date_to = date_to, date_from
        # local day bounds -> naive UTC datetimes, as stored
        utc_from = tz.localize(datetime.combine(date_from, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        utc_to = tz.localize(datetime.combine(date_to + timedelta(days=1), time.min)).astimezone(pytz.utc).replace(tzinfo=None)

        sender_ids = self._scoped_sender_ids(page_id, platform)
        params = {
            'utc_from': utc_from, 'utc_to': utc_to, 'tz': tz.zone,
            'senders': sender_ids, 'superuser': 1,
            'pool': self.env['messenger.page']._messenger_pool_partner().id,
        }
        return {
            'period': {'date_from': fields.Date.to_string(date_from), 'date_to': fields.Date.to_string(date_to)},
            'filters': self._filter_options(),
            'kpis': self._kpis(params),
            'daily': self._daily(params, date_from, date_to),
            'hours': self._hours(params),
            'platforms': self._platforms(params),
            'agents': self._agents(params),
            'pages': self._pages(params, page_id, platform),
            'queue': self._queue(),
            'domains': self._drilldown_domains(utc_from, utc_to, page_id, platform),
        }

    def _drilldown_domains(self, utc_from, utc_to, page_id=None, platform=None):
        """Domains behind each tile, so a click opens exactly the records counted."""
        scope = []
        if page_id:
            page = self.env['messenger.page'].sudo().browse(int(page_id)).exists()
            scope.append(('page_id', 'in', self._page_account_ids(page) if page else []))
        if platform:
            scope.append(('platform', '=', platform))
        period = [('received_at', '>=', fields.Datetime.to_string(utc_from)),
                  ('received_at', '<', fields.Datetime.to_string(utc_to))]
        msg = period + [('sender_id.' + f, op, v) for f, op, v in scope]
        from_odoo = [('is_outgoing', '=', True), ('create_uid.share', '=', False), ('create_uid', '!=', 1)]
        return {
            'incoming': msg + [('is_outgoing', '=', False)],
            'odoo_replies': msg + from_odoo,
            'meta_replies': msg + [('is_outgoing', '=', True), '|', ('create_uid.share', '=', True), ('create_uid', '=', 1)],
            'media': msg + [('attachment_ids', '!=', False)],
            'active': [('message_line_ids', 'any', msg)] + scope,
            'new_contacts': scope + [('create_date', '>=', fields.Datetime.to_string(utc_from)),
                                     ('create_date', '<', fields.Datetime.to_string(utc_to))],
            'agent': msg + from_odoo,
        }

    # ------------------------------------------------------------------ scope

    def _page_account_ids(self, page):
        """The IDs a sender's page_id can hold for this page: the Facebook page ID
        and the IDs of Instagram accounts linked to it."""
        ig = self.env['messenger.instagram.account'].sudo().search([('page_id', '=', page.id)])
        return [page.name] + ig.mapped('instagram_id')

    def _scoped_sender_ids(self, page_id=None, platform=None):
        domain = []
        if page_id:
            page = self.env['messenger.page'].sudo().browse(int(page_id)).exists()
            domain.append(('page_id', 'in', self._page_account_ids(page) if page else []))
        if platform:
            domain.append(('platform', '=', platform))
        return self.env['messenger.sender'].sudo().with_context(active_test=False).search(domain).ids

    def _filter_options(self):
        pages = self.env['messenger.page'].sudo().search([])
        return {
            'pages': [{'id': p.id, 'name': p.page_name} for p in pages],
            'platforms': [{'id': 'facebook', 'name': 'Facebook Messenger'},
                          {'id': 'instagram', 'name': 'Instagram Direct'}],
        }

    # ---------------------------------------------------------------- queries

    # A reply "from Odoo" is an outgoing row created by an internal, non-superuser user.
    _FROM_ODOO = """(m.is_outgoing AND m.create_uid <> %(superuser)s AND EXISTS (
        SELECT 1 FROM res_users u WHERE u.id = m.create_uid AND NOT u.share))"""

    def _kpis(self, p):
        cr = self.env.cr
        cr.execute(f"""
            SELECT count(*) FILTER (WHERE NOT m.is_outgoing),
                   count(*) FILTER (WHERE {self._FROM_ODOO}),
                   count(*) FILTER (WHERE m.is_outgoing AND NOT {self._FROM_ODOO}),
                   count(DISTINCT m.sender_id),
                   count(DISTINCT m.sender_id) FILTER (WHERE NOT m.is_outgoing),
                   count(*) FILTER (WHERE m.id IN (SELECT r.messenger_message_id
                                                  FROM ir_attachment_messenger_message_rel r))
              FROM messenger_message m
             WHERE m.received_at >= %(utc_from)s AND m.received_at < %(utc_to)s
               AND m.sender_id = ANY(%(senders)s)
        """, p)
        incoming, odoo_replies, meta_replies, active, contacted, media = cr.fetchone()

        cr.execute("""
            SELECT count(*) FROM messenger_sender s
             WHERE s.create_date >= %(utc_from)s AND s.create_date < %(utc_to)s
               AND s.id = ANY(%(senders)s)
        """, p)
        new_contacts = cr.fetchone()[0]

        # conversations the customer wrote in during the period that got any reply after it
        cr.execute("""
            SELECT count(DISTINCT i.sender_id)
              FROM messenger_message i
             WHERE NOT i.is_outgoing
               AND i.received_at >= %(utc_from)s AND i.received_at < %(utc_to)s
               AND i.sender_id = ANY(%(senders)s)
               AND EXISTS (SELECT 1 FROM messenger_message o
                            WHERE o.sender_id = i.sender_id AND o.is_outgoing
                              AND o.received_at >= i.received_at)
        """, p)
        answered = cr.fetchone()[0]

        cr.execute("""
            SELECT count(*) FROM discuss_channel c
             WHERE c.messenger_page_id IS NOT NULL AND c.livechat_end_dt IS NULL
               AND (c.livechat_operator_id IS NULL OR c.livechat_operator_id = %(pool)s)
               AND c.id IN (SELECT s.discuss_channel_id FROM messenger_sender s WHERE s.id = ANY(%(senders)s))
        """, p)
        unassigned_now = cr.fetchone()[0]

        response = self._response_times(p)
        unanswered_ids = self._unanswered_sender_ids(p)
        return {
            'new_contacts': new_contacts,
            'active_conversations': active,
            'incoming': incoming,
            'odoo_replies': odoo_replies,
            'meta_replies': meta_replies,
            'media_messages': media,
            'response_rate': round(100.0 * answered / contacted, 1) if contacted else None,
            'avg_response_minutes': response['avg'],
            'median_response_minutes': response['median'],
            'responses_measured': response['count'],
            'unassigned_now': unassigned_now,
            'unanswered': len(unanswered_ids),
            'unanswered_sender_ids': unanswered_ids,
        }

    def _waits_sql(self):
        """One row per customer "turn": the first incoming message after a reply
        (or the first ever), with the time until the next reply sent from Odoo."""
        return f"""
            WITH ordered AS (
                SELECT m.id, m.sender_id, m.is_outgoing, m.received_at, m.create_uid,
                       lag(m.is_outgoing) OVER w AS prev_outgoing,
                       min(m.received_at) FILTER (WHERE {self._FROM_ODOO}) OVER (
                           PARTITION BY m.sender_id ORDER BY m.received_at, m.id
                           ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING) AS next_reply_at
                  FROM messenger_message m
                 WHERE m.sender_id = ANY(%(senders)s)
                WINDOW w AS (PARTITION BY m.sender_id ORDER BY m.received_at, m.id)
            ), turns AS (
                SELECT o.*, EXTRACT(EPOCH FROM (o.next_reply_at - o.received_at)) / 60.0 AS wait_min
                  FROM ordered o
                 WHERE NOT o.is_outgoing AND (o.prev_outgoing IS NULL OR o.prev_outgoing)
                   AND o.received_at >= %(utc_from)s AND o.received_at < %(utc_to)s
            )
        """

    def _response_times(self, p):
        self.env.cr.execute(self._waits_sql() + """
            SELECT round(avg(wait_min)::numeric, 1),
                   round((percentile_cont(0.5) WITHIN GROUP (ORDER BY wait_min))::numeric, 1),
                   count(wait_min)
              FROM turns WHERE next_reply_at IS NOT NULL
        """, p)
        avg, median, count = self.env.cr.fetchone()
        return {'avg': float(avg) if avg is not None else None,
                'median': float(median) if median is not None else None,
                'count': count}

    def _unanswered_sender_ids(self, p):
        """Conversations whose latest message is from the customer (waiting now),
        where that message arrived in the period."""
        self.env.cr.execute("""
            SELECT l.sender_id FROM (
                SELECT DISTINCT ON (m.sender_id) m.sender_id, m.is_outgoing, m.received_at
                  FROM messenger_message m
                 WHERE m.sender_id = ANY(%(senders)s)
                 ORDER BY m.sender_id, m.received_at DESC, m.id DESC) l
             WHERE NOT l.is_outgoing
               AND l.received_at >= %(utc_from)s AND l.received_at < %(utc_to)s
        """, p)
        return [r[0] for r in self.env.cr.fetchall()]

    def _daily(self, p, date_from, date_to):
        self.env.cr.execute(f"""
            SELECT (timezone(%(tz)s, timezone('UTC', m.received_at)))::date AS day,
                   count(*) FILTER (WHERE NOT m.is_outgoing),
                   count(*) FILTER (WHERE {self._FROM_ODOO}),
                   count(*) FILTER (WHERE m.is_outgoing AND NOT {self._FROM_ODOO})
              FROM messenger_message m
             WHERE m.received_at >= %(utc_from)s AND m.received_at < %(utc_to)s
               AND m.sender_id = ANY(%(senders)s)
             GROUP BY 1
        """, p)
        rows = {r[0]: r[1:] for r in self.env.cr.fetchall()}
        days, day = [], date_from
        while day <= date_to:
            incoming, odoo, meta = rows.get(day, (0, 0, 0))
            days.append({'date': fields.Date.to_string(day), 'incoming': incoming,
                         'odoo_replies': odoo, 'meta_replies': meta})
            day += timedelta(days=1)
        return days

    def _hours(self, p):
        self.env.cr.execute("""
            SELECT extract(hour FROM timezone(%(tz)s, timezone('UTC', m.received_at)))::int, count(*)
              FROM messenger_message m
             WHERE NOT m.is_outgoing
               AND m.received_at >= %(utc_from)s AND m.received_at < %(utc_to)s
               AND m.sender_id = ANY(%(senders)s)
             GROUP BY 1
        """, p)
        counts = dict(self.env.cr.fetchall())
        return [counts.get(h, 0) for h in range(24)]

    def _platforms(self, p):
        self.env.cr.execute("""
            SELECT coalesce(s.platform, 'facebook'), count(*)
              FROM messenger_message m JOIN messenger_sender s ON s.id = m.sender_id
             WHERE NOT m.is_outgoing
               AND m.received_at >= %(utc_from)s AND m.received_at < %(utc_to)s
               AND m.sender_id = ANY(%(senders)s)
             GROUP BY 1
        """, p)
        counts = dict(self.env.cr.fetchall())
        return {'facebook': counts.get('facebook', 0), 'instagram': counts.get('instagram', 0)}

    def _agents(self, p):
        self.env.cr.execute(self._waits_sql() + f"""
            , replies AS (
                SELECT m.create_uid AS user_id, count(*) AS replies,
                       count(DISTINCT m.sender_id) AS conversations
                  FROM messenger_message m
                 WHERE {self._FROM_ODOO}
                   AND m.received_at >= %(utc_from)s AND m.received_at < %(utc_to)s
                   AND m.sender_id = ANY(%(senders)s)
                 GROUP BY 1
            ), waits AS (
                SELECT r.create_uid AS user_id, round(avg(t.wait_min)::numeric, 1) AS avg_wait
                  FROM turns t
                  JOIN messenger_message r ON r.sender_id = t.sender_id
                                          AND r.received_at = t.next_reply_at AND r.is_outgoing
                 GROUP BY 1
            )
            SELECT r.user_id, r.replies, r.conversations, w.avg_wait
              FROM replies r LEFT JOIN waits w ON w.user_id = r.user_id
             ORDER BY r.replies DESC
        """, p)
        rows = self.env.cr.fetchall()
        users = {u.id: u.name for u in self.env['res.users'].sudo().browse([r[0] for r in rows])}
        return [{'user_id': uid, 'name': users.get(uid, ''), 'replies': replies,
                 'conversations': convs, 'avg_response_minutes': float(wait) if wait is not None else None}
                for uid, replies, convs, wait in rows]

    def _pages(self, p, page_id=None, platform=None):
        """One row per page and platform: Facebook Messenger always, Instagram Direct
        when an Instagram account is linked to the page (or has written to it)."""
        pages = self.env['messenger.page'].sudo().search([('id', '=', int(page_id))] if page_id else [])
        rows = []
        for page in pages:
            ig_accounts = self.env['messenger.instagram.account'].sudo().search([('page_id', '=', page.id)])
            platforms = ['facebook']
            if ig_accounts or self._scoped_sender_ids(page.id, 'instagram'):
                platforms.append('instagram')
            for plat in platforms:
                if platform and plat != platform:
                    continue
                scope = self._scoped_sender_ids(page.id, plat)
                kpis = self._kpis(dict(p, senders=scope))
                account = (', '.join('@%s' % (a.username or a.instagram_id) for a in ig_accounts)
                           if plat == 'instagram' else '')
                rows.append({
                    'key': '%s-%s' % (page.id, plat),
                    'page_id': page.id,
                    'name': page.page_name,
                    'platform': plat,
                    'account': account,
                    'contacts': kpis['active_conversations'],
                    'new_contacts': kpis['new_contacts'],
                    'incoming': kpis['incoming'],
                    'odoo_replies': kpis['odoo_replies'],
                    'meta_replies': kpis['meta_replies'],
                    'response_rate': kpis['response_rate'],
                    'avg_response_minutes': kpis['avg_response_minutes'],
                    'waiting': kpis['unanswered'],
                    'unassigned_now': kpis['unassigned_now'],
                })
        return rows

    def _queue(self):
        self.env.cr.execute("SELECT state, count(*) FROM messenger_queue GROUP BY state")
        counts = dict(self.env.cr.fetchall())
        return {state: counts.get(state, 0) for state in ('pending', 'processing', 'retry', 'failed', 'done')}
