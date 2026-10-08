# -*- coding: utf-8 -*-
from unittest.mock import patch

from odoo import sql_db
from odoo.tests import HttpCase, tagged

from odoo.addons.bus.models.bus import get_notify_payloads
from odoo.addons.bus.websocket import WebsocketConnectionHandler


def _commit_and_notify_bus(original_commit):
    """Odoo 18's test cursor drops post-commit hooks, bus NOTIFY included,
    so the browser would only see notifications by chance. Send it."""
    def commit(cr):
        cr.flush()  # writes the pending bus.bus rows (a precommit hook)
        channels = list(cr.postcommit.data.get('bus.bus.channels') or [])
        original_commit(cr)
        if channels:
            with sql_db.db_connect('postgres').cursor() as notify_cr:
                for payload in get_notify_payloads(channels):
                    notify_cr.execute("SELECT pg_notify('imbus', %s)", (payload,))
    return commit


@tagged('post_install', '-at_install')
class TestSoftphoneUi(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Odoo 18 refuses the bus websocket in tests unless allowed (as
        # bus.tests.common does); desk phone events arrive over the bus.
        cls.startClassPatcher(patch.object(WebsocketConnectionHandler, 'websocket_allowed', return_value=True))
        cls.startClassPatcher(patch.object(
            sql_db.TestCursor, 'commit', _commit_and_notify_bus(sql_db.TestCursor.commit)))

    def setUp(self):
        super().setUp()
        if self.env['ir.module.module']._get('voip').state == 'installed':
            self.skipTest('Enterprise Phone is installed: the bridge replaces this softphone.')
        # Tours run in demo mode, whatever provider the database was left with.
        self.env.ref('base.user_admin').dotbd_voip_provider_id = self.env.ref('dotbd_voip.provider_demo')

    def test_demo_call_tour(self):
        """Softphone in demo mode: dial from the keypad, the call connects,
        hang up, write a note."""
        self.env['res.partner'].create({'name': 'Tour Contact', 'phone': '+15550100200'})
        self.env.ref('base.user_admin').dotbd_voip_call_method = 'softphone'
        self.start_tour('/odoo', 'dotbd_voip_demo_call', login='admin')
        call = self.env['dotbd.voip.call'].search([], limit=1)
        self.assertEqual(call.phone_number, '+15550100200')
        self.assertEqual(call.state, 'terminated')
        self.assertEqual(call.source, 'demo')
        self.assertEqual(call.note, 'Tour note')
        self.assertEqual(call.partner_id.name, 'Tour Contact')

    def test_desk_phone_tour(self):
        """Desk phone mode: phone-field click dials on the GXP, Action URL
        events drive the softphone window, an incoming call is answered."""
        from unittest.mock import patch

        from odoo.addons.dotbd_voip.models.dotbd_voip_desk_phone import DotbdVoipDeskPhone as DeskPhone

        admin = self.env.ref('base.user_admin')
        contact = self.env['res.partner'].create({'name': 'Desk Contact', 'phone': '+15550100300'})
        self.env['res.partner'].create({'name': 'Caller Company Person', 'phone': '+1 555 010 0400'})
        phone = self.env['dotbd.voip.desk.phone'].create({
            'name': 'Tour GXP1620', 'host': '192.0.2.10', 'cti_password': 'pw',
            'token': 'tour-token-0123456789abcdef', 'user_ids': [(6, 0, admin.ids)],
        })
        admin.dotbd_voip_call_method = 'desk_phone'
        sent = []

        def fake_get(self, url, params):
            function = url.rsplit('/', 1)[-1]
            if function == 'api-get_line_status':
                return {'response': 'success', 'body': [
                    {'line': 1, 'state': 'connected', 'acct': '1', 'active': 1},
                ]}
            sent.append((function, dict(params or {})))
            return {'response': 'success', 'body': True}

        with patch.object(DeskPhone, '_gs_http_get', fake_get):
            self.start_tour(f'/odoo/res.partner/{contact.id}', 'dotbd_voip_desk_phone', login='admin')

        commands = [(function, params.get('phonenumber') or params.get('cmd')) for function, params in sent]
        self.assertEqual(commands, [
            ('api-make_call', '+15550100300'),
            ('api-phone_operation', 'endcall'),
            ('api-phone_operation', 'acceptcall'),
            ('api-phone_operation', 'endcall'),
        ])
        calls = self.env['dotbd.voip.call'].search([('desk_phone_id', '=', phone.id)], order='id')
        self.assertEqual(calls.mapped('direction'), ['outgoing', 'incoming'])
        self.assertEqual(calls.mapped('state'), ['terminated', 'terminated'])
        self.assertEqual(calls[0].partner_id, contact)
        self.assertEqual(calls[1].partner_id.name, 'Caller Company Person')

    def test_demo_data_tour(self):
        """Demo database: history, contact card actions and today's call
        activities, with one marked done from the softphone."""
        activity = self.env.ref('dotbd_voip.demo_activity_call_1', raise_if_not_found=False)
        if not activity:
            self.skipTest('The database was created without demo data.')
        self.env.ref('base.user_admin').dotbd_voip_call_method = 'softphone'
        self.start_tour('/odoo', 'dotbd_voip_demo_data', login='admin')
        self.assertFalse(activity.exists() and activity.active, 'marked done from the softphone')
        self.assertTrue(self.env.ref('dotbd_voip.demo_activity_call_2').active)

    def test_softphone_features_tour(self):
        """Do Not Disturb timer, T9 search, ask-first transfer (cancel, then
        complete)."""
        self.env['res.partner'].create({'name': 'Tour Contact', 'phone': '+15550100600'})
        admin = self.env.ref('base.user_admin')
        admin.dotbd_voip_call_method = 'softphone'
        self.start_tour('/odoo', 'dotbd_voip_softphone_features', login='admin')
        self.assertFalse(admin.dotbd_voip_dnd, 'set back to available at the end of the tour')
        call = self.env['dotbd.voip.call'].search([('phone_number', '=', '+15550100600')], limit=1)
        self.assertEqual(call.state, 'terminated')

    def test_call_center_tour(self):
        """Call from a chatter activity, record, outcome, note, log on."""
        admin = self.env.ref('base.user_admin')
        admin.dotbd_voip_call_method = 'softphone'
        self.env.ref('dotbd_voip.provider_demo').recording_policy = 'user'
        customer = self.env['res.partner'].create({'name': 'Care Customer', 'phone': '+15550100700'})
        customer.activity_schedule('mail.mail_activity_data_call', user_id=admin.id, summary='Check the printer')
        self.start_tour(f'/odoo/res.partner/{customer.id}', 'dotbd_voip_call_center', login='admin')
        call = self.env['dotbd.voip.call'].search([('partner_id', '=', customer.id)], limit=1)
        self.assertEqual(call.state, 'terminated')
        self.assertEqual(call.tag_ids, self.env.ref('dotbd_voip.call_tag_resolved'))
        self.assertEqual(call.note, 'Printer fixed')
        bodies = ' '.join(customer.message_ids.mapped('body'))
        self.assertIn('Outgoing call', bodies)
        self.assertIn('Printer fixed', bodies)
        self.assertEqual(call.activity_name, 'Check the printer')

    def test_phone_window_tour(self):
        """Country picker, device menu, mobile call-method dialog."""
        admin = self.env.ref('base.user_admin')
        admin.write({'dotbd_voip_call_method': 'softphone', 'dotbd_voip_mobile_method': 'ask'})
        self.start_tour('/odoo', 'dotbd_voip_phone_window', login='admin')
        call = self.env['dotbd.voip.call'].search([('phone_number', '=', '+8801711000222')], limit=1)
        self.assertEqual(call.state, 'terminated')

    def test_conference_tour(self):
        """Queue log-in, add a person, merge, remove, hang up (demo mode)."""
        admin = self.env.ref('base.user_admin')
        admin.write({'dotbd_voip_call_method': 'softphone', 'dotbd_voip_in_queue': False})
        self.env.ref('dotbd_voip.provider_demo').write({'queue_login_code': '*45', 'queue_logout_code': '*46'})
        self.start_tour('/odoo', 'dotbd_voip_conference', login='admin')
        self.assertTrue(admin.dotbd_voip_in_queue)
        call = self.env['dotbd.voip.call'].search([('phone_number', '=', '+15550100800')], limit=1)
        self.assertEqual(call.state, 'terminated')
