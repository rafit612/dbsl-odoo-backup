# -*- coding: utf-8 -*-
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from odoo.addons.dotbd_voip.models.dotbd_voip_desk_phone import DotbdVoipDeskPhone as DeskPhone

from .common import DotbdVoipCommon

PHONE_MAC = '000b82aabbcc'


@tagged('post_install', '-at_install')
class TestDeskPhoneEvents(DotbdVoipCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_voip()
        cls.token = cls.phone.sudo().token

    def _event(self, event, remote='01711000111', mac=PHONE_MAC, token=None):
        url = (f'/dotbd_voip/gs/{token or self.token}/{event}'
               f'?mac={mac}&ip=192.168.0.132&local=1001&remote={remote}&line=0&name=Caller')
        return self.url_open(url)

    def _calls(self):
        return self.env['dotbd.voip.call'].search([('desk_phone_id', '=', self.phone.id)])

    def test_incoming_answered_call(self):
        start = fields.Datetime.now()
        with freeze_time(start):
            self.assertEqual(self._event('incoming').status_code, 200)
        call = self._calls()
        self.assertEqual(len(call), 1)
        self.assertEqual((call.direction, call.state, call.source), ('incoming', 'ringing', 'desk_phone'))
        self.assertEqual(call.user_id, self.user, 'the phone owner owns the call')
        self.assertEqual(call.partner_id, self.partner, 'local 01711… matches +880 1711…')
        self.assertEqual(self.phone.mac, PHONE_MAC, 'the MAC is learned from the first event')
        with freeze_time(start + timedelta(seconds=5)):
            self._event('answered')
        self.assertEqual(call.state, 'ongoing')
        with freeze_time(start + timedelta(seconds=125)):
            self._event('terminated')
        self.assertEqual(call.state, 'terminated')
        self.assertAlmostEqual(call.duration, 2.0, places=2)

    def test_incoming_missed_call(self):
        self._event('incoming', remote='029999999')
        call = self._calls()
        self.assertFalse(call.partner_id)
        self._event('missed', remote='029999999')
        self.assertEqual(call.state, 'missed')
        # The "Terminated Call" that follows finds no open call and changes nothing.
        self._event('terminated', remote='029999999')
        self.assertEqual(call.state, 'missed')
        self.assertEqual(len(self._calls()), 1)

    def test_unanswered_incoming_terminated_is_missed(self):
        self._event('incoming')
        self._event('terminated')
        self.assertEqual(self._calls().state, 'missed')

    def test_outgoing_from_handset(self):
        self._event('outgoing', remote='01711000111')
        call = self._calls()
        self.assertEqual((call.direction, call.state), ('outgoing', 'calling'))
        self._event('established')
        self._event('terminated')
        self.assertEqual(call.state, 'terminated')

    def test_placeholder_variables_ignored(self):
        """Phones send the literal "$remote" when a variable has no value."""
        self._event('incoming', remote='$remote')
        self.assertFalse(self._calls())

    def test_unknown_token_is_refused(self):
        self.assertEqual(self._event('incoming', token='x' * 32).status_code, 404)
        self.assertFalse(self._calls())

    def test_wrong_mac_is_refused(self):
        self.phone.mac = PHONE_MAC
        self.assertEqual(self._event('incoming', mac='001122334455').status_code, 403)
        self.assertFalse(self._calls())

    def test_allowed_ips(self):
        self.phone.allowed_ips = '10.9.9.9'
        self.assertEqual(self._event('incoming').status_code, 403)
        self.phone.allowed_ips = '10.9.9.9, 127.0.0.1'
        self.assertEqual(self._event('incoming').status_code, 200)

    def test_registration_events_update_state(self):
        self._event('unregistered')
        self.assertEqual(self.phone.state, 'unregistered')
        self._event('registered')
        self.assertEqual(self.phone.state, 'online')

    def test_click_to_dial_then_phone_event_is_one_call(self):
        requests_made = []

        def fake_get(self, url, params):
            requests_made.append((url, params))
            return {'response': 'success', 'body': True}

        with patch.object(DeskPhone, '_gs_http_get', fake_get):
            result = self.env['dotbd.voip.call'].with_user(self.user).desk_dial(
                '+880 1711-000111', partner_id=self.partner.id)
        self.assertFalse(result['browser_url'])
        url, params = requests_made[0]
        self.assertEqual(url, 'http://192.168.0.132/cgi-bin/api-make_call')
        self.assertEqual(params['phonenumber'], '+8801711000111')
        self.assertEqual(params['passcode'], 'secret-pw')
        self.assertEqual(params['account'], '0')
        # The phone then reports the same call; it must not be logged twice.
        self._event('outgoing', remote='+8801711000111')
        self._event('established', remote='+8801711000111')
        calls = self._calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls.id, result['call']['id'])
        self.assertEqual(calls.state, 'ongoing')

    def test_click_to_dial_wrong_password(self):
        def fake_get(self, url, params):
            return {'response': 'success', 'body': 'unauthorized', 'misc': '0'}

        with patch.object(DeskPhone, '_gs_http_get', fake_get), \
                self.assertRaisesRegex(UserError, 'refused the password'):
            self.env['dotbd.voip.call'].with_user(self.user).desk_dial('01711000111')

    def test_click_to_dial_from_browser(self):
        self.phone.dial_from = 'browser'
        with patch.object(DeskPhone, '_gs_http_get') as get:
            result = self.env['dotbd.voip.call'].with_user(self.user).desk_dial('01711000111')
        get.assert_not_called()
        self.assertTrue(result['browser_url'].startswith('http://192.168.0.132/cgi-bin/api-make_call?'))
        self.assertIn('phonenumber=01711000111', result['browser_url'])

    def test_plus_replacement_for_gxp_dial_plan(self):
        self.assertEqual(self.phone._dial_string('+880 1711-000111'), '+8801711000111')
        self.phone.plus_replacement = '00'
        self.assertEqual(self.phone._dial_string('+880 1711-000111'), '008801711000111')
        self.phone.plus_replacement = 'strip'
        self.assertEqual(self.phone._dial_string('+880 1711-000111'), '8801711000111')
        self.assertEqual(self.phone._dial_string('01711-000111'), '01711000111')

    def test_dial_without_desk_phone(self):
        with self.assertRaisesRegex(UserError, 'No desk phone'):
            self.env['dotbd.voip.call'].with_user(self.other_user).desk_dial('01711000111')

    def test_action_urls_listed(self):
        setup = self.phone.with_user(self.manager).action_url_setup
        self.assertIn(f'/dotbd_voip/gs/{self.token}/incoming?', setup)
        self.assertIn('remote=$remote', setup)
        self.assertIn('Terminated Call:', setup)
