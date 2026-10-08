# -*- coding: utf-8 -*-
"""Push notifications: what the phone is told, what it may store, and what
never leaves the server."""
import json

from odoo.tests.common import HttpCase, tagged

PASSWORD = 'KormiPush#2026'

# Shape-only: the tests below never reach Google. A real key would be a
# credential in the repository, and a test that needed the network would fail
# on every machine without one.
FAKE_ACCOUNT = json.dumps({
    'type': 'service_account',
    'project_id': 'demo-project',
    'client_email': 'sender@demo-project.iam.gserviceaccount.com',
    'private_key': '-----BEGIN PRIVATE KEY-----\nnot-a-real-key\n-----END PRIVATE KEY-----\n',
})


@tagged('post_install', '-at_install')
class TestPush(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        cls.internal = Users.create({
            'name': 'kormi.push.internal@example.com',
            'login': 'kormi.push.internal@example.com',
            'password': PASSWORD,
            'email': 'kormi.push.internal@example.com',
            field: [(6, 0, [cls.env.ref('base.group_user').id])],
        })
        cls.config = cls.env['kormi.config'].sudo().get_singleton()

    def setUp(self):
        super().setUp()
        self.config.sudo().write({
            'push_enabled': False,
            'push_project_id': False,
            'push_app_id': False,
            'push_api_key': False,
            'push_sender_id': False,
            'push_service_account': False,
        })

    # ── helpers ─────────────────────────────────────────────────────────────

    def _call(self, route, **params):
        self.authenticate(self.internal.login, PASSWORD)
        response = self.url_open(
            '/kormi/api/v1%s' % route,
            data=json.dumps({'params': params}),
            headers={'Content-Type': 'application/json'},
        )
        return response.json().get('result') or {}

    def _configure(self):
        self.config.sudo().write({
            'push_enabled': True,
            'push_project_id': 'demo-project',
            'push_app_id': '1:1234567890:android:abcdef',
            'push_api_key': 'AIzaSyFake',
            'push_sender_id': '1234567890',
            'push_service_account': FAKE_ACCOUNT,
        })

    # ── config route ────────────────────────────────────────────────────────

    def test_config_says_disabled_until_a_company_sets_it_up(self):
        result = self._call('/push/config')
        self.assertTrue(result.get('success'), result)
        self.assertFalse(result['data']['enabled'])
        self.assertNotIn('firebase', result['data'])

    def test_config_returns_the_client_values_once_set(self):
        self._configure()
        result = self._call('/push/config')
        self.assertTrue(result.get('success'), result)
        firebase = result['data']['firebase']
        self.assertEqual(firebase['projectId'], 'demo-project')
        self.assertEqual(firebase['appId'], '1:1234567890:android:abcdef')
        self.assertEqual(firebase['messagingSenderId'], '1234567890')

    def test_the_service_account_never_reaches_the_phone(self):
        self._configure()
        result = self._call('/push/config')
        body = json.dumps(result)
        self.assertNotIn('private_key', body)
        self.assertNotIn('iam.gserviceaccount.com', body)
        self.assertNotIn('serviceAccount', body)

    def test_a_half_filled_configuration_counts_as_off(self):
        # Better a phone that knows push is off than one that starts Firebase
        # with values that cannot work.
        self.config.sudo().write({
            'push_enabled': True,
            'push_project_id': 'demo-project',
            'push_app_id': False,
            'push_api_key': 'AIzaSyFake',
            'push_sender_id': '1234567890',
        })
        result = self._call('/push/config')
        self.assertFalse(result['data']['enabled'])

    # ── register route ──────────────────────────────────────────────────────

    def test_registering_a_token_creates_a_device_and_stores_it(self):
        result = self._call('/push/register', token='tok-abc', label='Pixel 7',
                            platform='android', app_version='1.0.0')
        self.assertTrue(result.get('success'), result)
        self.assertTrue(result['data']['stored'])
        device = self.env['kormi.device'].sudo().browse(result['data']['device_id'])
        self.assertEqual(device.fcm_token, 'tok-abc')
        self.assertEqual(device.user_id, self.internal)
        self.assertEqual(device.platform, 'android')

    def test_a_refreshed_token_replaces_the_old_one_on_the_same_device(self):
        first = self._call('/push/register', token='tok-old')
        second = self._call('/push/register', token='tok-new')
        self.assertEqual(first['data']['device_id'], second['data']['device_id'])
        device = self.env['kormi.device'].sudo().browse(second['data']['device_id'])
        self.assertEqual(device.fcm_token, 'tok-new')

    def test_logging_out_clears_the_token(self):
        created = self._call('/push/register', token='tok-abc')
        self._call('/push/register', token='')
        device = self.env['kormi.device'].sudo().browse(created['data']['device_id'])
        self.assertFalse(device.fcm_token)

    def test_a_token_that_is_not_text_is_refused(self):
        result = self._call('/push/register', token={'not': 'text'})
        self.assertFalse(result.get('success'))
        self.assertEqual(result.get('error'), 'bad_request')

    # ── queueing ────────────────────────────────────────────────────────────

    def test_notifications_are_not_queued_while_push_is_off(self):
        notes = self.env['kormi.notification'].sudo()._push(
            self.internal, 'leave_request', 'Title', 'Body')
        self.assertTrue(notes)
        self.assertEqual(set(notes.mapped('push_state')), {'none'})

    def test_notifications_queue_once_a_company_has_configured_push(self):
        self._configure()
        notes = self.env['kormi.notification'].sudo()._push(
            self.internal, 'leave_request', 'Title', 'Body')
        self.assertEqual(set(notes.mapped('push_state')), {'pending'})

    def test_the_cron_drops_the_queue_when_push_is_switched_off(self):
        self._configure()
        notes = self.env['kormi.notification'].sudo()._push(
            self.internal, 'leave_request', 'Title', 'Body')
        self.config.sudo().push_enabled = False
        self.env['kormi.notification'].sudo()._cron_send_push()
        self.assertEqual(set(notes.mapped('push_state')), {'none'})

    def test_the_cron_skips_a_user_with_no_registered_device(self):
        self._configure()
        notes = self.env['kormi.notification'].sudo()._push(
            self.internal, 'leave_request', 'Title', 'Body')
        # No device row, so there is nowhere to send: the row is retired
        # rather than retried forever.
        self.env['kormi.notification'].sudo()._cron_send_push()
        self.assertEqual(set(notes.mapped('push_state')), {'none'})

    def test_the_cron_does_nothing_on_a_server_with_no_firebase(self):
        self.env['kormi.notification'].sudo()._push(
            self.internal, 'leave_request', 'Title', 'Body')
        self.assertEqual(self.env['kormi.notification'].sudo()._cron_send_push(), 0)

    # ── credentials ─────────────────────────────────────────────────────────

    def test_a_broken_service_account_is_reported_not_raised(self):
        # A company pastes half a file, or the wrong file. Sending must fail
        # quietly: a notification is never a reason a leave cannot be saved.
        self.config.sudo().write({
            'push_enabled': True,
            'push_project_id': 'demo-project',
            'push_app_id': '1:1234567890:android:abcdef',
            'push_api_key': 'AIzaSyFake',
            'push_sender_id': '1234567890',
            'push_service_account': 'this is not json',
        })
        sent, dead = self.env['kormi.push'].sudo().send(
            ['tok-abc'], 'Title', 'Body')
        self.assertEqual(sent, 0)
        self.assertEqual(dead, [])

    def test_send_is_a_no_op_while_push_is_off(self):
        sent, dead = self.env['kormi.push'].sudo().send(
            ['tok-abc'], 'Title', 'Body')
        self.assertEqual((sent, dead), (0, []))
