# -*- coding: utf-8 -*-
"""Chat and calls over HTTP, as the app uses them."""
import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import HttpCase, tagged

from ..compat import attachment_bytes, set_bool_param

PASSWORD = 'KormiChat#2026'


@tagged('post_install', '-at_install')
class TestChat(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)

        def user(login, group):
            return Users.create({
                'name': login.split('@')[0].replace('.', ' ').title(),
                'login': login, 'email': login, 'password': PASSWORD,
                field: [(6, 0, [cls.env.ref(group).id])]})

        cls.alice = user('kormi.chat.alice@example.com', 'base.group_user')
        cls.bob = user('kormi.chat.bob@example.com', 'base.group_user')
        cls.pat = user('kormi.chat.pat@example.com', 'base.group_portal')
        Emp = cls.env['hr.employee']
        Emp.create({'name': 'Alice Chat', 'user_id': cls.alice.id})
        Emp.create({'name': 'Bob Chat', 'user_id': cls.bob.id})
        pat_emp = Emp.create({'name': 'Pat Chat'})
        cls.grant = cls.env['kormi.access.grant'].create({
            'user_id': cls.pat.id, 'employee_id': pat_emp.id})
        cls.config = cls.env['kormi.config'].sudo().get_singleton()
        cls.config._chat_ensure_ice()

    def _call(self, user, path, **params):
        self.authenticate(user.login, PASSWORD)
        response = self.url_open(
            '/kormi/api/v1/chat' + path,
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': params}),
            headers={'Content-Type': 'application/json'})
        body = response.json()
        return body.get('result') or body

    def _open(self, user, other):
        result = self._call(user, '/open', partner_id=other.partner_id.id)
        self.assertTrue(result.get('success'), result)
        return result['data']['id']

    # ── Messages and ticks ──────────────────────────────────────────────────

    def test_send_delivered_seen(self):
        channel = self._open(self.alice, self.bob)
        sent = self._call(self.alice, '/send', channel_id=channel, text='Hello Bob')
        self.assertTrue(sent['success'], sent)
        msg_id = sent['data']['id']
        self.assertEqual(sent['data']['state'], 'sent')

        def state():
            rows = self._call(self.alice, '/messages', channel_id=channel)['data']['messages']
            return next(m['state'] for m in rows if m['id'] == msg_id)

        self.assertEqual(state(), 'sent')
        self._call(self.bob, '/delivered', channel_id=channel, message_id=msg_id)
        self.assertEqual(state(), 'delivered')
        self._call(self.bob, '/seen', channel_id=channel, message_id=msg_id)
        self.assertEqual(state(), 'seen')

        convs = self._call(self.bob, '/conversations')['data']['conversations']
        row = next(c for c in convs if c['id'] == channel)
        self.assertEqual(row['peer']['partner_id'], self.alice.partner_id.id)
        self.assertEqual(row['last_message']['text'], 'Hello Bob')

    def test_app_events_on_the_bus(self):
        channel = self._open(self.alice, self.bob)
        Bus = self.env['bus.bus'].sudo()
        before = Bus.search([], order='id desc', limit=1).id or 0
        msg = self._call(self.alice, '/send', channel_id=channel, text='ping')['data']
        self._call(self.bob, '/typing', channel_id=channel, is_typing=True)
        rows = Bus.search([('id', '>', before)])
        events = [json.loads(r.message) for r in rows]
        new = [e for e in events if e.get('type') == 'kormi.chat/message']
        self.assertTrue(any(e['payload']['message_id'] == msg['id'] for e in new), events)
        typing = [e for e in events if e.get('type') == 'kormi.chat/typing']
        self.assertTrue(typing and typing[0]['payload']['partner_id'] == self.bob.partner_id.id)
        # Typing goes to the others only. The bus channel is Alice's contact
        # on 18/19 and her user on 20, which routes contact events to users.
        mine = {json.dumps([self.env.cr.dbname, 'res.partner', self.alice.partner_id.id]),
                json.dumps([self.env.cr.dbname, 'res.users', self.alice.id])}
        targets = {json.dumps(json.loads(r.channel)) for r in rows
                   if json.loads(r.message).get('type') == 'kormi.chat/typing'}
        self.assertTrue(targets and targets <= mine, (targets, mine))

    def test_edit_pin_react_delete(self):
        channel = self._open(self.alice, self.bob)
        msg = self._call(self.alice, '/send', channel_id=channel, text='first')['data']
        edited = self._call(self.alice, '/edit', channel_id=channel,
                            message_id=msg['id'], text='first, edited')
        self.assertEqual(edited['data']['text'], 'first, edited')
        # Bob cannot edit Alice's message.
        self.assertEqual(self._call(self.bob, '/edit', channel_id=channel,
                                    message_id=msg['id'], text='x')['error'], 'not_yours')
        self._call(self.bob, '/pin', channel_id=channel, message_id=msg['id'])
        pinned = self._call(self.alice, '/pinned', channel_id=channel)['data']['messages']
        self.assertEqual([m['id'] for m in pinned], [msg['id']])
        reacted = self._call(self.bob, '/react', channel_id=channel,
                             message_id=msg['id'], emoji='👍')['data']
        self.assertEqual(reacted['reactions'][0]['count'], 1)
        gone = self._call(self.alice, '/delete', channel_id=channel, message_id=msg['id'])
        self.assertTrue(gone['success'], gone)

    def test_not_a_member(self):
        channel = self._open(self.alice, self.bob)
        # Pat is not in Alice and Bob's chat.
        self.assertEqual(self._call(self.pat, '/messages', channel_id=channel)['error'],
                         'not_found')

    # ── Rules ───────────────────────────────────────────────────────────────

    def test_block_stops_sending(self):
        channel = self._open(self.alice, self.bob)
        self.env['kormi.chat.block'].create({
            'partner_id': self.bob.partner_id.id, 'scope': 'chat', 'reason': 'Spam'})
        refused = self._call(self.bob, '/send', channel_id=channel, text='hi')
        self.assertEqual(refused['error'], 'blocked')
        self.assertIn('Spam', refused['message'])
        # And Alice can no longer reach Bob either.
        self.assertEqual(self._call(self.alice, '/send', channel_id=channel,
                                    text='hi')['error'], 'recipient_blocked')
        contacts = self._call(self.alice, '/contacts')['data']['contacts']
        self.assertNotIn(self.bob.partner_id.id, [c['partner_id'] for c in contacts])

    def test_portal_switches(self):
        contacts = self._call(self.pat, '/contacts')
        self.assertTrue(contacts['success'], contacts)
        self.assertIn(self.alice.partner_id.id,
                      [c['partner_id'] for c in contacts['data']['contacts']])
        self.grant.can_chat = False
        self.assertEqual(self._call(self.pat, '/contacts')['error'], 'portal_not_allowed')
        self.grant.can_chat = True
        self.config.chat_portal_allowed = False
        self.assertEqual(self._call(self.pat, '/contacts')['error'], 'portal_not_allowed')

    def test_settings_reports_reasons(self):
        self.config.call_video_enabled = False
        data = self._call(self.alice, '/settings')['data']
        self.assertTrue(data['chat'])
        self.assertTrue(data['voice'])
        self.assertFalse(data['video'])
        self.assertEqual(data['video_denied']['code'], 'video_disabled')

    def test_group_creation_rule(self):
        self.config.chat_group_creators = 'internal'
        refused = self._call(self.pat, '/group/create', name='Pat group',
                             partner_ids=[self.alice.partner_id.id])
        self.assertEqual(refused['error'], 'group_not_allowed')
        made = self._call(self.alice, '/group/create', name='Team',
                          partner_ids=[self.bob.partner_id.id, self.pat.partner_id.id])
        self.assertTrue(made['success'], made)
        self.assertEqual(made['data']['type'], 'group')
        self.assertEqual(made['data']['member_count'], 3)

    def test_mute(self):
        channel = self._open(self.alice, self.bob)
        muted = self._call(self.bob, '/mute', channel_id=channel, minutes=480)
        self.assertTrue(muted['data']['muted_until'])
        member = self.env['discuss.channel.member'].sudo().search([
            ('channel_id', '=', channel), ('partner_id', '=', self.bob.partner_id.id)])
        self.assertTrue(member.mute_until_dt)
        unmuted = self._call(self.bob, '/mute', channel_id=channel, minutes=0)
        self.assertFalse(unmuted['data']['muted_until'])

    def test_upload_limits(self):
        channel = self._open(self.alice, self.bob)
        self.authenticate(self.alice.login, PASSWORD)
        self.config.chat_max_file_mb = 1
        big = b'x' * (1024 * 1024 + 10)
        response = self.url_open(
            '/kormi/api/v1/chat/upload',
            data={'channel_id': channel, 'kind': 'document'},
            files={'file': ('big.bin', big, 'application/octet-stream')})
        self.assertEqual(response.json()['error'], 'file_too_large')
        self.config.chat_allow_documents = False
        response = self.url_open(
            '/kormi/api/v1/chat/upload',
            data={'channel_id': channel, 'kind': 'document'},
            files={'file': ('a.txt', b'hi', 'text/plain')})
        self.assertEqual(response.json()['error'], 'file_type_not_allowed')
        self.config.chat_allow_documents = True
        response = self.url_open(
            '/kormi/api/v1/chat/upload',
            data={'channel_id': channel, 'kind': 'document'},
            files={'file': ('a.txt', b'hi', 'text/plain')})
        att = response.json()['data']
        sent = self._call(self.alice, '/send', channel_id=channel, attachment_ids=[att['id']])
        self.assertEqual(sent['data']['attachments'][0]['name'], 'a.txt')
        # The file is only served to members.
        self.authenticate(self.pat.login, PASSWORD)
        self.assertEqual(self.url_open(att['url']).status_code, 404)
        self.authenticate(self.bob.login, PASSWORD)
        self.assertEqual(self.url_open(att['url']).content, b'hi')

    # ── Calls ───────────────────────────────────────────────────────────────

    def _log(self, channel):
        return self.env['kormi.call.log'].sudo().search(
            [('channel_id', '=', channel)], limit=1)

    def test_other_side_hangs_up_ends_call(self):
        channel = self._open(self.alice, self.bob)
        started = self._call(self.alice, '/call/start', channel_id=channel, video=True)
        self.assertTrue(started['success'], started)
        self.assertTrue(started['data']['session_id'])
        self.assertTrue(started['data']['ice_servers'])
        self.assertEqual(self._log(channel).state, 'ringing')
        self.assertTrue(self._log(channel).video)

        answered = self._call(self.bob, '/call/join', channel_id=channel, video=True)
        self.assertEqual(len(answered['data']['sessions']), 2)
        self.assertEqual(self._log(channel).state, 'ongoing')

        self._call(self.bob, '/call/leave', channel_id=channel)
        # Alice is not left alone in the call.
        Channel = self.env['discuss.channel'].sudo().browse(channel)
        self.assertFalse(Channel.rtc_session_ids)
        self.assertEqual(self._log(channel).state, 'ended')
        ping = self._call(self.alice, '/call/ping', session_id=started['data']['session_id'])
        self.assertTrue(ping['data']['ended'])

        calls = self._call(self.bob, '/calls')['data']['calls']
        self.assertEqual(calls[0]['direction'], 'incoming')
        self.assertTrue(calls[0]['video'])

    def test_decline_and_missed(self):
        channel = self._open(self.alice, self.bob)
        self._call(self.alice, '/call/start', channel_id=channel)
        self._call(self.bob, '/call/decline', channel_id=channel)
        self.assertEqual(self._log(channel).state, 'declined')
        self.assertFalse(self.env['discuss.channel'].sudo().browse(channel).rtc_session_ids)

        self._call(self.alice, '/call/start', channel_id=channel)
        self._call(self.alice, '/call/leave', channel_id=channel)
        missed = self.env['kormi.call.log'].sudo().search(
            [('channel_id', '=', channel)], limit=1)
        self.assertEqual(missed.state, 'missed')
        calls = self._call(self.bob, '/calls')['data']['calls']
        self.assertTrue(calls[0]['missed'])

    def test_call_rules(self):
        channel = self._open(self.alice, self.bob)
        self.config.call_video_enabled = False
        self.assertEqual(self._call(self.alice, '/call/start', channel_id=channel,
                                    video=True)['error'], 'video_disabled')
        self.env['kormi.chat.block'].create({
            'partner_id': self.alice.partner_id.id, 'scope': 'calls', 'reason': 'Abuse'})
        self.assertEqual(self._call(self.alice, '/call/start', channel_id=channel)['error'],
                         'blocked')
        # A call block does not stop messages.
        self.assertTrue(self._call(self.alice, '/send', channel_id=channel,
                                   text='still here')['success'])

    def test_no_call_server(self):
        channel = self._open(self.alice, self.bob)
        self.env['mail.ice.server'].sudo().search([]).unlink()
        set_bool_param(self.env, 'mail.use_twilio_rtc_servers', False)
        refused = self._call(self.alice, '/call/start', channel_id=channel)
        self.assertEqual(refused['error'], 'ice_not_configured')

    def test_signal_only_within_call(self):
        channel = self._open(self.alice, self.bob)
        a = self._call(self.alice, '/call/start', channel_id=channel)['data']['session_id']
        b = self._call(self.bob, '/call/join', channel_id=channel)['data']['session_id']
        sent = self._call(self.alice, '/call/signal', session_id=a, targets=[b, 999999],
                          content={'event': 'offer', 'payload': {'sdp': 'v=0'}})
        self.assertEqual(sent['data']['sent'], 1)
        # Bob cannot speak for Alice's session.
        self.assertEqual(self._call(self.bob, '/call/signal', session_id=a, targets=[b],
                                    content='x')['error'], 'call_ended')


    # ── Group calls, channels, screen sharing ──────────────────────────────

    def _sessions(self, channel):
        return self.env['discuss.channel'].sudo().browse(channel).rtc_session_ids

    def test_group_call_carries_on_when_one_leaves(self):
        group = self._call(self.alice, '/group/create', name='Standup',
                           partner_ids=[self.bob.partner_id.id, self.pat.partner_id.id])['data']['id']
        a = self._call(self.alice, '/call/start', channel_id=group)['data']
        self.assertTrue(a['session_id'])
        self._call(self.bob, '/call/join', channel_id=group)
        joined = self._call(self.pat, '/call/join', channel_id=group)['data']
        self.assertEqual(len(joined['sessions']), 3)
        self.assertEqual({s['name'] for s in joined['sessions']},
                         {self.alice.name, self.bob.name, self.pat.name})

        # Bob drops out: Alice and Pat carry on, and everyone is told how
        # many are still in (Bob's app shows "Call in progress · Join").
        Bus = self.env['bus.bus'].sudo()
        before = Bus.search([], order='id desc', limit=1).id or 0
        self._call(self.bob, '/call/leave', channel_id=group)
        states = [json.loads(r.message) for r in Bus.search([('id', '>', before)])]
        states = [e['payload'] for e in states if e.get('type') == 'kormi.call/state']
        self.assertTrue(states and states[-1]['count'] == 2, states)
        self.assertEqual(states[-1]['channel_id'], group)
        self.assertEqual(len(self._sessions(group)), 2)
        ping = self._call(self.alice, '/call/ping', session_id=a['session_id'])['data']
        self.assertFalse(ping['ended'])
        self.assertEqual(len(ping['sessions']), 2)
        convs = self._call(self.bob, '/conversations')['data']['conversations']
        row = next(c for c in convs if c['id'] == group)
        self.assertTrue(row['call_active'], 'Bob can see the call and rejoin')
        self.assertEqual(row['call_count'], 2)
        back = self._call(self.bob, '/call/join', channel_id=group)['data']
        self.assertEqual(len(back['sessions']), 3, 'Bob is back in')

        # Everyone else leaves: Alice stays until she leaves herself.
        self._call(self.bob, '/call/leave', channel_id=group)
        self._call(self.pat, '/call/leave', channel_id=group)
        self.assertEqual(len(self._sessions(group)), 1)
        self.assertEqual(self._log(group).state, 'ongoing')
        self._call(self.alice, '/call/leave', channel_id=group)
        self.assertFalse(self._sessions(group))
        self.assertEqual(self._log(group).state, 'ended')

    def test_ping_drops_a_vanished_participant(self):
        """The other side's browser closed without leaving: once its session
        is past Odoo's inactivity limit, our heartbeat ends the call."""
        channel = self._open(self.alice, self.bob)
        a = self._call(self.alice, '/call/start', channel_id=channel)['data']
        b = self._call(self.bob, '/call/join', channel_id=channel)['data']
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE discuss_channel_rtc_session SET write_date = %s WHERE id = %s",
            [fields.Datetime.now() - timedelta(minutes=10), b['session_id']])
        self.env.invalidate_all()
        ping = self._call(self.alice, '/call/ping', session_id=a['session_id'])['data']
        self.assertTrue(ping['ended'])
        self.assertFalse(self._sessions(channel))
        self.assertEqual(self._log(channel).state, 'ended')

    def test_answer_with_a_stale_session_keeps_the_call(self):
        """The answering side still had a session in this chat from an
        earlier call (app killed, network gone). Answering deletes it first;
        that must not end the call the caller is waiting in."""
        channel = self._open(self.alice, self.bob)
        a = self._call(self.alice, '/call/start', channel_id=channel)['data']
        member = self.env['discuss.channel.member'].sudo().search([
            ('channel_id', '=', channel), ('partner_id', '=', self.bob.partner_id.id)])
        stale = self.env['discuss.channel.rtc.session'].sudo().create({'channel_member_id': member.id})
        # From a call that failed minutes ago: past Odoo's inactivity limit.
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE discuss_channel_rtc_session SET write_date = %s WHERE id = %s",
            [fields.Datetime.now() - timedelta(minutes=10), stale.id])
        self.env.invalidate_all()
        b = self._call(self.bob, '/call/join', channel_id=channel)
        self.assertTrue(b['success'], b)
        self.env.invalidate_all()
        self.assertFalse(stale.exists(), 'Odoo replaced the old session')
        ids = set(self._sessions(channel).ids)
        self.assertIn(a['session_id'], ids, 'the caller is still in the call')
        self.assertIn(b['data']['session_id'], ids)
        self.assertEqual(self._log(channel).state, 'ongoing')

    def test_second_answer_keeps_the_first_session(self):
        """The same ring answered twice (Android delivering "accept" twice):
        the second join returns the session already in the call."""
        channel = self._open(self.alice, self.bob)
        a = self._call(self.alice, '/call/start', channel_id=channel)['data']
        first = self._call(self.bob, '/call/join', channel_id=channel)['data']
        second = self._call(self.bob, '/call/join', channel_id=channel)['data']
        self.assertEqual(first['session_id'], second['session_id'])
        self.env.invalidate_all()
        self.assertEqual(set(self._sessions(channel).ids), {a['session_id'], first['session_id']})

    def test_people_added_to_a_group_hear_of_it(self):
        before = self.env['bus.bus'].sudo().search([], order='id desc', limit=1).id or 0
        group = self._call(self.alice, '/group/create', name='Live list', partner_ids=[self.bob.partner_id.id])['data']
        sent = self.env['bus.bus'].sudo().search([('id', '>', before)])
        joined = [n for n in sent if 'kormi.chat/joined' in (n.message or '')]
        self.assertTrue(joined)
        bob = ('"res.partner",%d]' % self.bob.partner_id.id, '"res.users",%d]' % self.bob.id)
        self.assertTrue(any((n.channel or '').endswith(bob) and str(group['id']) in n.message for n in joined))

    def test_decline_tells_the_caller_first_with_the_call(self):
        chat = self._open(self.alice, self.bob)
        self._call(self.alice, '/call/start', channel_id=chat)
        call_id = self._log(chat).id
        before = self.env['bus.bus'].sudo().search([], order='id desc', limit=1).id or 0
        self._call(self.bob, '/call/decline', channel_id=chat)
        sent = [json.loads(n.message) for n in
                self.env['bus.bus'].sudo().search([('id', '>', before)], order='id')]
        types = [m['type'] for m in sent]
        declined = [i for i, m in enumerate(sent)
                    if m['type'] == 'kormi.call/ended' and m['payload']['reason'] == 'declined']
        self.assertEqual(len(declined), 2, 'once for each of the two, not repeated by the session cleanup')
        self.assertEqual({sent[i]['payload']['call_id'] for i in declined}, {call_id})
        if 'discuss.channel.rtc.session/ended' in types:
            self.assertLess(declined[0], types.index('discuss.channel.rtc.session/ended'))
        self.assertFalse(self._sessions(chat))

    def test_ring_carries_the_call_id(self):
        chat = self._open(self.alice, self.bob)
        before = self.env['bus.bus'].sudo().search([], order='id desc', limit=1).id or 0
        self._call(self.alice, '/call/start', channel_id=chat)
        log = self._log(chat)
        rings = [json.loads(n.message) for n in self.env['bus.bus'].sudo().search([('id', '>', before)])
                 if 'kormi.call/incoming' in (n.message or '')]
        self.assertTrue(rings)
        self.assertEqual(rings[0]['payload']['call_id'], log.id)
        self.assertEqual(self.env['kormi.call.log'].sudo().search_count([('channel_id', '=', chat)]), 1,
                         'one log per call, not one from the ring and one from the join')

    def test_ring_shown_tells_the_caller(self):
        chat = self._open(self.alice, self.bob)
        self._call(self.alice, '/call/start', channel_id=chat)
        before = self.env['bus.bus'].sudo().search([], order='id desc', limit=1).id or 0
        self.assertTrue(self._call(self.bob, '/call/ringing', channel_id=chat)['success'])
        sent = self.env['bus.bus'].sudo().search([('id', '>', before)])
        self.assertTrue(any('kormi.call/ringing' in (n.message or '') for n in sent))
        # Odoo 20 addresses a contact's messages to its user.
        alice = ('"res.partner",%d]' % self.alice.partner_id.id, '"res.users",%d]' % self.alice.id)
        self.assertTrue(any((n.channel or '').endswith(alice) for n in sent
                            if 'kormi.call/ringing' in (n.message or '')))

    def test_call_server_address_typed_with_its_scheme(self):
        ice = self.env['mail.ice.server'].sudo().create(
            {'server_type': 'turn', 'uri': 'turn:turn.example.com:3478'})
        self.assertEqual(ice.uri, 'turn.example.com:3478')
        ice.write({'uri': ' TURNS:turn.example.com:5349'})
        self.assertEqual(ice.uri, 'turn.example.com:5349')
        urls = [s['urls'] for s in self.env['mail.ice.server'].sudo()._get_local_ice_servers()]
        self.assertNotIn('turn:turn:', ' '.join(urls if isinstance(urls[0], str) else sum(urls, [])))

    def test_settings_give_the_bus_position(self):
        # The app starts its websocket here, not at 0: from 0, Odoo 20
        # replays the day's events and old calls ring again.
        self.env['bus.bus']._sendone(self.alice.partner_id, 'kormi.test/ping', {})
        newest = self.env['bus.bus'].sudo()._bus_last_id()
        data = self._call(self.alice, '/settings')['data']
        self.assertGreaterEqual(data['bus_last_id'], newest)
        self.assertGreater(data['bus_last_id'], 0)

    def test_links_behind_cloudflare_use_https(self):
        from ..compat import public_base_url
        class H:  # a request as nginx hands it on from Cloudflare
            host_url = 'http://kormi.example.com/'
            headers = {'CF-Visitor': '{"scheme":"https"}'}
        from unittest.mock import patch
        with patch('odoo.http.request', type('R', (), {'httprequest': H})()):
            self.assertEqual(public_base_url(self.env['res.partner']), 'https://kormi.example.com')
            H.headers = {}
            self.assertEqual(public_base_url(self.env['res.partner']), 'http://kormi.example.com')

    def test_ring_carries_caller_photo_link(self):
        url = self.env['kormi.chat.push']._avatar_url(self.alice.partner_id)
        path = url[url.index('/kormi/call/avatar/'):]
        self.authenticate(None, None)
        # Opens without a session (the phone's call screen has none) ...
        response = self.url_open(path)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers['Content-Type'].startswith('image/'))
        # ... but only with the token for that person.
        self.assertEqual(self.url_open(path[:-4] + 'beef').status_code, 404)
        other = path.replace('/%d/' % self.alice.partner_id.id, '/%d/' % self.bob.partner_id.id)
        self.assertEqual(self.url_open(other).status_code, 404)

    def test_polls_and_favorites(self):
        group = self._call(self.alice, '/group/create', name='Poll room',
                           partner_ids=[self.bob.partner_id.id])['data']['id']
        if 'mail.poll' not in self.env:
            r = self._call(self.alice, '/poll/create', channel_id=group, question='Q', options=['a', 'b'])
            self.assertEqual(r.get('error'), 'not_supported')
            self.assertEqual(self._call(self.alice, '/favorite', channel_id=group, on=True).get('error'),
                             'not_supported')
            return
        made = self._call(self.alice, '/poll/create', channel_id=group, question='Lunch?',
                          options=['Rice', 'Noodles', ' '], minutes=60)
        self.assertTrue(made['success'], made)
        poll = made['data']['poll']
        self.assertFalse(made['data']['deleted'], 'a poll message is not a deleted message')
        self.assertEqual([o['label'] for o in poll['options']], ['Rice', 'Noodles'])
        self.assertTrue(poll['can_end'])
        rice, noodles = [o['id'] for o in poll['options']]
        v = self._call(self.bob, '/poll/vote', poll_id=poll['id'], option_ids=[rice])['data']
        self.assertEqual([o['votes'] for o in v['options']], [1, 0])
        self.assertTrue(v['options'][0]['mine'])
        self.assertFalse(v['can_end'], 'only the creator ends it')
        # Changing the vote moves it; single choice keeps one.
        v = self._call(self.bob, '/poll/vote', poll_id=poll['id'], option_ids=[noodles, rice])['data']
        self.assertEqual(sum(o['votes'] for o in v['options']), 1)
        self.assertEqual(self._call(self.bob, '/poll/end', poll_id=poll['id']).get('error'), 'not_yours')
        ended = self._call(self.alice, '/poll/end', poll_id=poll['id'])['data']
        self.assertTrue(ended['ended'])
        self.assertEqual(self._call(self.bob, '/poll/vote', poll_id=poll['id'], option_ids=[rice]).get('error'),
                         'poll_ended')
        listed = self._call(self.bob, '/messages', channel_id=group)['data']['messages']
        self.assertTrue(any(m['poll_result'] for m in listed), 'the result message carries the poll')
        # Someone outside the conversation cannot vote.
        self.assertFalse(self._call(self.pat, '/poll/vote', poll_id=poll['id'], option_ids=[rice])['success'])
        one = self._call(self.bob, '/message', channel_id=group, message_id=made['data']['id'])['data']
        self.assertTrue(one['poll']['ended'])
        settings = self._call(self.alice, '/settings')['data']
        self.assertTrue(settings['polls'] and settings['poll_create'] and settings['favorites'])
        self.assertFalse(self._call(self.pat, '/settings')['data'].get('poll_create'), 'portal cannot start polls')
        # Favorites.
        self.assertTrue(self._call(self.alice, '/favorite', channel_id=group, on=True)['success'])
        rows = self._call(self.alice, '/conversations')['data']['conversations']
        self.assertTrue([r for r in rows if r['id'] == group][0]['favorite'])

    def test_meeting_reminders(self):
        start = fields.Datetime.now() + timedelta(minutes=30)
        # An account without a timezone (the employee's own stays set).
        self.env.cr.execute('UPDATE res_partner SET tz = NULL WHERE id = %s', [self.alice.partner_id.id])
        self.env.invalidate_all()
        r = self._call(self.alice, '/meeting/schedule', name='Plan', start=fields.Datetime.to_string(start),
                       minutes=30, partner_ids=[self.bob.partner_id.id], utc_offset=360)
        self.assertTrue(r['success'], r)
        meeting = self.env['discuss.channel'].sudo().browse(r['data']['id'])
        posted = meeting.message_ids.filtered(lambda m: m.message_type == 'comment')
        # No Odoo timezone: the phone's offset (+6 h) gives the time.
        local = (start + timedelta(hours=6)).strftime('%H:%M')
        self.assertTrue(posted and 'Meeting on' in str(posted[0].body) and local in str(posted[0].body),
                        posted.body)
        queued = []
        self.patch(type(self.env['kormi.chat.push']), '_queue',
                   lambda self_, users, data, ttl=None: queued.append((users, data)))
        Channel = self.env['discuss.channel']
        Channel._cron_kormi_meeting_reminders()
        self.assertFalse(queued, '30 minutes away: nothing yet')
        meeting.kormi_meeting_at = fields.Datetime.now() + timedelta(minutes=8)
        Channel._cron_kormi_meeting_reminders()
        self.assertEqual(len(queued), 1)
        self.assertEqual(queued[0][0], (self.alice | self.bob))
        self.assertIn('Starts in', queued[0][1]['body'])
        Channel._cron_kormi_meeting_reminders()
        self.assertEqual(len(queued), 1, 'once')
        meeting.kormi_meeting_at = fields.Datetime.now()
        Channel._cron_kormi_meeting_reminders()
        self.assertEqual(len(queued), 2)
        self.assertIn('starting', queued[1][1]['body'])
        Channel._cron_kormi_meeting_reminders()
        self.assertEqual(len(queued), 2)
        # A meeting started at once is never "reminded".
        now = self._call(self.alice, '/meeting/start', name='Now', partner_ids=[self.bob.partner_id.id])
        self.assertEqual(self.env['discuss.channel'].sudo().browse(now['data']['id']).kormi_meeting_reminded, 2)

    def test_add_someone_to_a_one_to_one_call(self):
        chat = self._open(self.alice, self.bob)
        self._call(self.alice, '/call/start', channel_id=chat)
        self._call(self.bob, '/call/join', channel_id=chat)
        field = 'group_ids' if 'group_ids' in self.bob._fields else 'groups_id'
        dave = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Dave Up', 'login': 'kormi.chat.daveup@example.com', 'password': PASSWORD,
            field: [(6, 0, [self.env.ref('base.group_user').id])]})
        before = self.env['bus.bus'].sudo().search([], order='id desc', limit=1).id or 0
        r = self._call(self.alice, '/call/upgrade', channel_id=chat, partner_ids=[dave.partner_id.id])
        self.assertTrue(r['success'], r)
        group = self.env['discuss.channel'].sudo().browse(r['data']['channel_id'])
        self.assertEqual(group.channel_type, 'group')
        self.assertEqual(group.channel_member_ids.partner_id,
                         (self.alice | self.bob | dave).partner_id)
        self.assertEqual(self._sessions(group.id).channel_member_id.partner_id, self.alice.partner_id)
        self.assertTrue(r['data']['session_id'])
        members = {m.partner_id: m for m in group.channel_member_ids}
        self.assertTrue(members[dave.partner_id].rtc_inviting_session_id, 'the new person rings')
        self.assertFalse(members[self.bob.partner_id].rtc_inviting_session_id, 'the other one moves, no ring')
        self.assertFalse(self._sessions(chat), 'the one-to-one call is over')
        sent = [json.loads(n.message) for n in self.env['bus.bus'].sudo().search([('id', '>', before)])]
        moved = [m['payload'] for m in sent if m['type'] == 'kormi.call/moved']
        self.assertEqual(moved and moved[0]['to'], group.id)
        self.assertFalse([m for m in sent if m['type'] == 'kormi.call/ended' and m['payload']['channel_id'] == chat],
                         'no "call ended" for the move')
        # Bob's app follows: joining the group call connects him to Alice.
        joined = self._call(self.bob, '/call/join', channel_id=group.id)
        self.assertTrue(joined['success'], joined)
        self.assertEqual(len(joined['data']['sessions']), 2)

    def test_calling_each_other_connects_and_busy_elsewhere(self):
        chat = self._open(self.alice, self.bob)
        # Both press call at once: the second start joins the first call.
        a = self._call(self.alice, '/call/start', channel_id=chat)['data']
        b = self._call(self.bob, '/call/start', channel_id=chat)['data']
        self.assertEqual(len(b['sessions']), 2, 'connected, not two calls')
        self.assertEqual(self._log(chat).state, 'ongoing')
        # Someone else calls Bob while he is in that call: refused as busy.
        field = 'group_ids' if 'group_ids' in self.bob._fields else 'groups_id'
        dave = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Dave', 'login': 'kormi.chat.dave@example.com', 'password': PASSWORD,
            field: [(6, 0, [self.env.ref('base.group_user').id])]})
        dave_chat = self._open(dave, self.bob)
        busy = self._call(dave, '/call/start', channel_id=dave_chat)
        self.assertEqual(busy.get('error'), 'callee_busy', busy)
        self.assertIn(self.bob.name, busy.get('message', ''))
        self.assertFalse(self._sessions(dave_chat))
        # Bob sees afterwards that Dave tried.
        missed = self.env['kormi.call.log'].sudo().search([('channel_id', '=', dave_chat)])
        self.assertEqual(missed.mapped('state'), ['missed'])
        # Odoo's web Discuss joins directly: the same rule, as a message.
        member = self.env['discuss.channel.member'].sudo().search([
            ('channel_id', '=', dave_chat), ('partner_id', '=', dave.partner_id.id)])
        with self.assertRaisesRegex(UserError, 'on another call'):
            member.with_user(dave)._rtc_join_call()
        self.assertFalse(self._sessions(dave_chat))
        self.assertTrue(a['session_id'])

    def test_join_never_starts_a_call(self):
        """A late accept for a ring whose call is over must not start one."""
        channel = self._open(self.alice, self.bob)
        r = self._call(self.bob, '/call/join', channel_id=channel)
        self.assertEqual(r.get('error'), 'call_ended')
        self.assertFalse(self._sessions(channel))

    def test_signal_batch(self):
        channel = self._open(self.alice, self.bob)
        a = self._call(self.alice, '/call/start', channel_id=channel)['data']
        b = self._call(self.bob, '/call/join', channel_id=channel)['data']
        Bus = self.env['bus.bus'].sudo()
        before = Bus.search([], order='id desc', limit=1).id or 0
        sent = self._call(self.alice, '/call/signal', session_id=a['session_id'], notifications=[
            {'targets': [b['session_id']], 'content': json.dumps({'event': 'ice-candidate', 'n': 1})},
            {'targets': [b['session_id']], 'content': {'event': 'ice-candidate', 'n': 2}},
            {'targets': [999999], 'content': '{}'},  # not in this call: dropped
        ])['data']
        self.assertEqual(sent['sent'], 2)
        rows = [json.loads(r.message) for r in Bus.search([('id', '>', before)])]
        peer = [r for r in rows if r.get('type') == 'discuss.channel.rtc.session/peer_notification']
        # One bus message per target, carrying both notifications.
        self.assertEqual(len(peer), 1, rows)
        self.assertEqual(len(peer[0]['payload']['notifications']), 2)

    def test_screen_share_flag_reaches_odoo(self):
        channel = self._open(self.alice, self.bob)
        a = self._call(self.alice, '/call/start', channel_id=channel, video=True)['data']
        self._call(self.bob, '/call/join', channel_id=channel)
        self._call(self.alice, '/call/ping', session_id=a['session_id'], screen=True)
        session = self.env['discuss.channel.rtc.session'].sudo().browse(a['session_id'])
        self.assertTrue(session.is_screen_sharing_on)

    def test_channel_meeting(self):
        Channel = self.env['discuss.channel'].sudo()
        vals = {'name': 'kormi-all-hands'}
        if 'channel_type' in Channel._fields:
            vals['channel_type'] = 'channel'
        meeting = Channel.create(vals)
        meeting._add_members(users=self.alice | self.bob) if hasattr(meeting, '_add_members') \
            else meeting.add_members(self.alice.partner_id.ids + self.bob.partner_id.ids)
        convs = self._call(self.alice, '/conversations')['data']['conversations']
        row = next(c for c in convs if c['id'] == meeting.id)
        self.assertEqual(row['type'], 'channel')
        started = self._call(self.alice, '/call/start', channel_id=meeting.id, video=True)
        self.assertTrue(started['success'], started)
        joined = self._call(self.bob, '/call/join', channel_id=meeting.id)['data']
        self.assertEqual(len(joined['sessions']), 2)


    # ── Meetings, members, recording ────────────────────────────────────────

    def test_meeting_now_and_later(self):
        now = self._call(self.alice, '/meeting/start', partner_ids=[self.bob.partner_id.id])
        self.assertTrue(now['success'], now)
        row = now['data']
        self.assertTrue(row['is_meeting'])
        self.assertTrue(row['name'].startswith('Meeting, '))
        self.assertIn('/chat/%d/' % row['id'], row['invite_url'])
        later = self._call(self.alice, '/meeting/schedule', name='Weekly sync',
                           start='2099-01-05T09:30:00Z', minutes=45,
                           partner_ids=[self.bob.partner_id.id])['data']
        self.assertEqual(later['meeting_minutes'], 45)
        if 'calendar.event' in self.env:
            event = self.env['calendar.event'].browse(later['event_id'])
            self.assertEqual(event.name, 'Weekly sync')
            self.assertIn(self.bob.partner_id, event.partner_ids)
            self.assertIn(later['invite_url'], event.location)
        listed = self._call(self.bob, '/meetings')['data']
        self.assertIn(later['id'], [r['id'] for r in listed['upcoming']])

    def test_add_people_ring_and_leave(self):
        group = self._call(self.alice, '/group/create', name='Crew',
                           partner_ids=[self.bob.partner_id.id])['data']['id']
        self._call(self.alice, '/call/start', channel_id=group)
        carol = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Carol', 'login': 'kormi.chat.carol@example.com', 'password': PASSWORD})
        added = self._call(self.alice, '/group/add', channel_id=group,
                           partner_ids=[carol.partner_id.id], ring=True)
        self.assertTrue(added['success'], added)
        self.assertEqual(added['data']['member_count'], 3)
        member = self.env['discuss.channel.member'].search([
            ('channel_id', '=', group), ('partner_id', '=', carol.partner_id.id)])
        self.assertTrue(member.rtc_inviting_session_id, 'Carol is being rung')
        left = self._call(self.bob, '/leave', channel_id=group)
        self.assertTrue(left['success'], left)
        gone = self._call(self.bob, '/messages', channel_id=group)
        self.assertEqual(gone.get('error'), 'not_found')

    def test_recording_is_private_until_shared(self):
        group = self._call(self.alice, '/group/create', name='Board',
                           partner_ids=[self.bob.partner_id.id])['data']['id']
        # Not allowed without the right, nor outside the call.
        refused = self._call(self.alice, '/recording/start', channel_id=group)
        self.assertEqual(refused.get('error'), 'access_denied')
        self.alice.write({('group_ids' if 'group_ids' in self.alice._fields else 'groups_id'):
                          [(4, self.env.ref('dotbd_kormi_chat.group_kormi_recorder').id)]})
        refused = self._call(self.alice, '/recording/start', channel_id=group)
        self.assertEqual(refused.get('error'), 'refused')
        self._call(self.alice, '/call/start', channel_id=group)
        self._call(self.bob, '/call/join', channel_id=group)
        Bus = self.env['bus.bus'].sudo()
        before = Bus.search([], order='id desc', limit=1).id or 0
        started = self._call(self.alice, '/recording/start', channel_id=group)
        self.assertTrue(started['success'], started)
        rid = started['data']['recording_id']
        events = [json.loads(r.message) for r in Bus.search([('id', '>', before)])]
        self.assertTrue(any(e.get('type') == 'kormi.call/recording' and e['payload']['on']
                            for e in events))
        status = self._call(self.bob, '/recording/status', channel_id=group)['data']
        self.assertEqual(status['recording']['id'], rid)
        self.assertFalse(status['can_record'])
        # Two chunks, then stop: one file, joined in order.
        self.authenticate(self.alice.login, PASSWORD)
        for seq, part in enumerate((b'WEBM-A', b'WEBM-B')):
            r = self.url_open('/kormi/api/v1/chat/recording/chunk',
                              data={'recording_id': rid, 'seq': seq},
                              files={'file': ('c.webm', part, 'video/webm')})
            self.assertEqual(r.status_code, 200, r.text)
        self.authenticate(self.bob.login, PASSWORD)
        r = self.url_open('/kormi/api/v1/chat/recording/chunk',
                          data={'recording_id': rid, 'seq': 9},
                          files={'file': ('c.webm', b'X', 'video/webm')})
        self.assertEqual(r.status_code, 403, 'only the recorder uploads')
        done = self._call(self.alice, '/recording/stop', recording_id=rid,
                          mimetype='video/webm;codecs=vp8,opus')['data']
        rec = self.env['kormi.call.recording'].browse(rid)
        self.assertEqual(rec.state, 'done')
        self.assertEqual(attachment_bytes(rec.attachment_id), b'WEBM-AWEBM-B')
        self.assertEqual(done['mimetype'], 'video/webm')
        # Private: Bob neither lists nor downloads it until shared.
        self.assertFalse(self._call(self.bob, '/recordings')['data']['recordings'])
        self.authenticate(self.bob.login, PASSWORD)
        self.assertEqual(self.url_open('/kormi/api/v1/chat/recording/file/%d' % rid).status_code, 404)
        not_his = self._call(self.bob, '/recording/share', recording_id=rid,
                             user_ids=[self.bob.id])
        self.assertEqual(not_his.get('error'), 'access_denied')
        shared = self._call(self.alice, '/recording/share', recording_id=rid,
                            user_ids=[self.bob.id])
        self.assertEqual([u['id'] for u in shared['data']['shared_with']], [self.bob.id])
        listed = self._call(self.bob, '/recordings')['data']['recordings']
        self.assertEqual([r['id'] for r in listed], [rid])
        self.assertFalse(listed[0]['mine'])
        self.authenticate(self.bob.login, PASSWORD)
        got = self.url_open('/kormi/api/v1/chat/recording/file/%d' % rid)
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.content, b'WEBM-AWEBM-B')
        # The ORM agrees with the API: Bob reads it now, cannot change it.
        self.assertTrue(rec.with_user(self.bob).read(['name']))
        with self.assertRaises(Exception):
            rec.with_user(self.bob).write({'name': 'mine now'})

    def test_recording_links_download_delete(self):
        Rec = self.env['kormi.call.recording'].sudo()
        group = self._call(self.alice, '/group/create', name='Town hall',
                           partner_ids=[self.bob.partner_id.id])['data']['id']
        rec = Rec.create({'name': 'Town hall', 'channel_id': group,
                          'recorder_id': self.alice.id, 'state': 'done'})
        att = self.env['ir.attachment'].sudo().create({
            'name': 'x.webm', 'raw': b'VIDEO', 'mimetype': 'video/webm',
            'res_model': rec._name, 'res_id': rec.id})
        rec.attachment_id = att
        page = '/kormi/recording/%d' % rec.id
        # "Only the people it is shared with": a stranger gets nothing, even
        # signed in; without signing in, the login page.
        self.authenticate(None, None)
        r = self.url_open(page, allow_redirects=False)
        self.assertIn(r.status_code, (302, 303))
        self.assertEqual(self.url_open(page + '/file').status_code, 404)
        self.authenticate(self.bob.login, PASSWORD)
        self.assertEqual(self.url_open(page).status_code, 404)
        rec.shared_user_ids = [(4, self.bob.id)]
        self.assertEqual(self.url_open(page + '/file').content, b'VIDEO')
        self.assertEqual(self.url_open(page + '/file?download=1').status_code, 404,
                         'viewers watch; the recorder and managers download')
        # Anyone with the link: works signed out, only with the right token.
        link = self._call(self.alice, '/recording/link', recording_id=rec.id,
                          access='public')['data']['share_url']
        token = link.split('token=')[1]
        self.authenticate(None, None)
        self.assertEqual(self.url_open(page + '/file?token=' + token).content, b'VIDEO')
        self.assertEqual(self.url_open(page + '/file?token=wrong').status_code, 404)
        renewed = self._call(self.alice, '/recording/link', recording_id=rec.id,
                             renew=True)['data']['share_url']
        self.authenticate(None, None)
        self.assertEqual(self.url_open(page + '/file?token=' + token).status_code, 404,
                         'a new link retires the old one')
        self.assertIn('token=', renewed)
        # A manager (kormiDotHRM admin) sees every recording, downloads it
        # and deletes it — file included, for disk space.
        field = 'group_ids' if 'group_ids' in self.bob._fields else 'groups_id'
        boss = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Boss', 'login': 'kormi.chat.boss@example.com', 'password': PASSWORD,
            field: [(6, 0, [self.env.ref('base.group_user').id,
                            self.env.ref('dotbd_kormi_hr.group_kormi_admin').id])]})
        self.assertTrue(boss.has_group('dotbd_kormi_chat.group_kormi_recording_manager'))
        listed = self._call(boss, '/recordings')['data']['recordings']
        self.assertIn(rec.id, [r['id'] for r in listed])
        self.authenticate(boss.login, PASSWORD)
        self.assertEqual(self.url_open(page + '/file?download=1').content, b'VIDEO')
        not_bob = self._call(self.bob, '/recording/delete', recording_id=rec.id)
        self.assertEqual(not_bob.get('error'), 'access_denied')
        gone = self._call(boss, '/recording/delete', recording_id=rec.id)
        self.assertTrue(gone['success'], gone)
        self.assertFalse(rec.exists())
        self.assertFalse(att.exists(), 'the file is deleted with it')

@tagged('post_install', '-at_install')
class TestChatPush(HttpCase):

    def test_muted_member_gets_no_push(self):
        Users = self.env['res.users'].with_context(no_reset_password=True)
        field = 'group_ids' if 'group_ids' in Users._fields else 'groups_id'
        group = [(6, 0, [self.env.ref('base.group_user').id])]
        a = Users.create({'name': 'Push A', 'login': 'kormi.push.a', field: group})
        b = Users.create({'name': 'Push B', 'login': 'kormi.push.b', field: group})
        from ..compat import get_or_create_chat
        channel = get_or_create_chat(self.env['discuss.channel'].with_user(a).sudo().env,
                                     [b.partner_id.id])
        queued = []
        self.patch(type(self.env['kormi.chat.push']), '_queue',
                   lambda self_, users, data, ttl=None: queued.append((users, data)))
        msg = channel.message_post(body='hi', message_type='comment',
                                   subtype_xmlid='mail.mt_comment',
                                   author_id=a.partner_id.id)
        self.assertEqual(queued[-1][0], b)
        self.assertEqual(queued[-1][1]['kind'], 'chat_message')
        self.assertEqual(queued[-1][1]['message_id'], msg.id)
        member = channel.channel_member_ids.filtered(lambda m: m.partner_id == b.partner_id)
        member.mute_until_dt = '2999-01-01 00:00:00'
        queued.clear()
        channel.message_post(body='again', message_type='comment',
                             subtype_xmlid='mail.mt_comment', author_id=a.partner_id.id)
        self.assertFalse(queued)

    def test_mentions(self):
        Users = self.env['res.users'].with_context(no_reset_password=True)
        field = 'group_ids' if 'group_ids' in Users._fields else 'groups_id'
        group = [(6, 0, [self.env.ref('base.group_user').id])]
        a, b, c = (Users.create({'name': n, 'login': 'kormi.men.%s' % n[-1].lower(),
                                 'password': PASSWORD, field: group})
                   for n in ('Men A', 'Men B', 'Men C'))
        from ..compat import create_group
        channel = create_group(self.env(user=a, su=True), (b | c).partner_id, 'Mention test')
        queued = []
        self.patch(type(self.env['kormi.chat.push']), '_queue',
                   lambda self_, users, data, ttl=None: queued.append((users, data)))
        # C muted the group: a personal mention still reaches them.
        channel.channel_member_ids.filtered(lambda m: m.partner_id == c.partner_id).mute_until_dt = '2999-01-01'
        self.authenticate(a.login, PASSWORD)

        def send(**params):
            r = self.url_open('/kormi/api/v1/chat/send', data=json.dumps(
                {'jsonrpc': '2.0', 'method': 'call', 'params': dict(channel_id=channel.id, **params)}),
                headers={'Content-Type': 'application/json'}).json()['result']
            self.assertTrue(r['success'], r)
            return r['data']

        sent = send(text='hi @Men C, look <b>', mention_ids=[c.partner_id.id, 999999])
        self.assertEqual(sent['text'], 'hi @Men C, look <b>', 'no "[1]" link footnotes, text escaped')
        self.assertEqual(sent['mentions'], [c.partner_id.id])
        self.assertEqual(sent['mention_names'], ['Men C'])
        msg = self.env['mail.message'].browse(sent['id'])
        self.assertIn('data-oe-model="res.partner"', str(msg.body))
        self.assertIn(c.partner_id, msg.partner_ids)
        by_user = {users: data for users, data in queued}
        self.assertEqual(by_user[c]['title'], 'Men A mentioned you · Mention test')
        self.assertEqual(by_user[b]['title'], 'Men A · Mention test')
        # @everyone: the muted one stays quiet; everyone else is told.
        queued.clear()
        sent = send(text='@everyone meeting now', mention_all=True)
        self.assertTrue(sent['mention_all'])
        told = self.env['res.users'].union(*[u for u, _ in queued])
        self.assertEqual(told, b)
        self.assertIn('mentioned you', queued[0][1]['title'])

    def test_channel_pushes_only_mentions(self):
        Users = self.env['res.users'].with_context(no_reset_password=True)
        field = 'group_ids' if 'group_ids' in Users._fields else 'groups_id'
        group = [(6, 0, [self.env.ref('base.group_user').id])]
        a = Users.create({'name': 'Chan A', 'login': 'kormi.chan.a', field: group})
        b = Users.create({'name': 'Chan B', 'login': 'kormi.chan.b', field: group})
        c = Users.create({'name': 'Chan C', 'login': 'kormi.chan.c', field: group})
        Channel = self.env['discuss.channel'].sudo()
        channel = Channel.create({'name': 'kormi-busy', 'channel_type': 'channel'})
        if hasattr(channel, '_add_members'):
            channel._add_members(users=a | b | c)
        else:
            channel.add_members((a | b | c).partner_id.ids)
        queued = []
        self.patch(type(self.env['kormi.chat.push']), '_queue',
                   lambda self_, users, data, ttl=None: queued.append(users))
        channel.message_post(body='hello all', message_type='comment',
                             subtype_xmlid='mail.mt_comment', author_id=a.partner_id.id)
        self.assertFalse(queued, 'no mention, no push')
        channel.message_post(body='@Chan B look', message_type='comment',
                             subtype_xmlid='mail.mt_comment', author_id=a.partner_id.id,
                             partner_ids=[b.partner_id.id])
        self.assertEqual(queued[-1], b)
