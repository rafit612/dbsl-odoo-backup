# -*- coding: utf-8 -*-
import socket
import threading
import json
from types import SimpleNamespace
from unittest.mock import call, patch

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.dotbd_voip.models.dotbd_voip_asterisk import AsteriskManager
from odoo.addons.dotbd_voip.controllers import main as voip_controller


class ManagedProviderCommon:

    @classmethod
    def _setup_provider(cls):
        cls.agent = new_test_user(cls.env, login='ast_agent', name='Ast Agent', groups='base.group_user')
        cls.agent2 = new_test_user(cls.env, login='ast_agent2', name='Ast Agent Two', groups='base.group_user')
        cls.manager = new_test_user(cls.env, login='ast_manager', name='Ast Manager',
                                    groups='base.group_user,dotbd_voip.group_voip_manager')
        cls.provider = cls.env['dotbd.voip.provider'].create({
            'name': 'Office Asterisk', 'mode': 'prod', 'ws_server': 'ws://127.0.0.1:8088/ws',
            'pbx_domain': '127.0.0.1', 'pbx_managed': True,
            'trunk_host': '202.40.176.2', 'trunk_domain': 'sip.carrier.test',
            'trunk_username': '09617171533', 'trunk_password': 'Pass;word1',
            'trunk_country_id': cls.env.ref('base.bd').id,
            'ami_password': 'ami-secret',
        })
        for user, extension in ((cls.agent, '1001'), (cls.agent2, '1002')):
            user.write({'dotbd_voip_provider_id': cls.provider.id, 'dotbd_voip_username': extension,
                        'dotbd_voip_secret': f'secret-{extension}'})


@tagged('post_install', '-at_install')
class TestAsteriskManaged(ManagedProviderCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_provider()

    def test_pjsip_has_trunk_and_extensions(self):
        conf = self.provider._asterisk_pjsip_conf()
        self.assertIn('; DOTBD-SYNC-MINUTES|5', conf)
        self.assertIn('server_uri = sip:sip.carrier.test', conf)
        self.assertIn('client_uri = sip:09617171533@sip.carrier.test', conf)
        self.assertIn('match = 202.40.176.2', conf)
        # ";" starts a comment in Asterisk files, so it is escaped.
        self.assertIn(r'password = Pass\;word1', conf)
        for extension in ('1001', '1002'):
            self.assertIn(f'[{extension}]\ntype = endpoint', conf)
            self.assertIn(f'password = secret-{extension}', conf)

    def test_provider_ip_uses_proxy_header_only_for_loopback_proxy(self):
        with patch.object(voip_controller, 'request', SimpleNamespace(httprequest=SimpleNamespace(
                remote_addr='127.0.0.1', headers={'X-Real-IP': '161.248.188.68'}))):
            self.assertEqual(voip_controller._provider_request_ip(), '161.248.188.68')
        with patch.object(voip_controller, 'request', SimpleNamespace(httprequest=SimpleNamespace(
                remote_addr='203.0.113.44', headers={'X-Real-IP': '161.248.188.68'}))):
            self.assertEqual(voip_controller._provider_request_ip(), '203.0.113.44')

    def test_no_password_no_registration(self):
        self.provider.trunk_password = False
        conf = self.provider._asterisk_pjsip_conf()
        self.assertNotIn('type = registration', conf)
        self.assertNotIn('carrier-auth', conf)
        self.assertIn('[carrier]\ntype = endpoint', conf)

    def test_dialplan(self):
        conf = self.provider._asterisk_extensions_conf()
        self.assertIn('exten => _+880X.,1,Goto(0${EXTEN:4},1)', conf)
        self.assertIn('Set(CALLERID(num)=09617171533)', conf)
        self.assertIn('exten => 1001,1,Dial(PJSIP/1001,30)', conf)
        # Everyone rings until the admin picks who takes incoming calls.
        self.assertIn('Dial(PJSIP/1001&PJSIP/1002,45,m(default))', conf)
        self.provider.inbound_user_ids = self.agent2
        conf = self.provider._asterisk_extensions_conf()
        self.assertIn('Dial(PJSIP/1002,45,m(default))', conf)
        self.assertNotIn('PJSIP/1001&', conf)

    def test_values_cannot_inject_config_lines(self):
        with self.assertRaises(ValidationError):
            self.provider.trunk_password = 'abc\n[evil]'
        with self.assertRaises(ValidationError):
            self.provider.trunk_username = '0961 717'
        with self.assertRaises(ValidationError):
            self.provider.trunk_host = 'host;evil'
        with self.assertRaises(ValidationError):
            self.provider.trunk_codecs = 'alaw,mp3'

    def test_only_voip_admins_see_the_carrier_password(self):
        with self.assertRaises(AccessError):
            self.provider.with_user(self.agent).read(['trunk_password'])
        with self.assertRaises(AccessError):
            self.provider.with_user(self.agent).write({'trunk_host': '10.0.0.1'})
        self.assertEqual(self.provider.with_user(self.manager).trunk_password, 'Pass;word1')
        self.provider.with_user(self.manager).trunk_password = 'NewPass'
        self.assertEqual(self.provider.trunk_password, 'NewPass')

    def test_apply_creates_missing_extension_passwords(self):
        self.agent2.sudo().dotbd_voip_secret = False
        self.agent2.invalidate_recordset()
        self.assertFalse(self.agent2.dotbd_voip_secret)
        with patch.object(AsteriskManager, 'run', return_value=({'Response': 'Success'}, [])) as run:
            self.provider.with_user(self.manager).action_apply_asterisk()
        self.assertEqual(run.call_args_list[0], call('Reload'))
        self.agent2.invalidate_recordset()
        self.assertTrue(self.agent2.dotbd_voip_secret)
        self.assertIn(f'password = {self.agent2.dotbd_voip_secret}', self.provider._asterisk_pjsip_conf())

    def test_check_status(self):
        events = [{'Event': 'OutboundRegistrationDetail', 'Status': 'Registered'}]
        with patch.object(AsteriskManager, 'run', return_value=({'Response': 'Success'}, events)):
            self.provider.action_check_asterisk()
        self.assertEqual(self.provider.trunk_status, 'Registered')

    def test_ami_client_against_a_fake_asterisk(self):
        """Real Asterisk sends a FullyBooted event right after login; the
        client must skip it and read the replies by ActionID."""
        server = socket.socket()
        server.bind(('127.0.0.1', 0))
        server.listen(1)
        seen = []

        def serve():
            conn, _addr = server.accept()
            with conn:
                conn.sendall(b'Asterisk Call Manager/11.0.0\r\n')
                buffer = b''
                while True:
                    data = conn.recv(4096)
                    if not data:
                        return
                    buffer += data
                    while b'\r\n\r\n' in buffer:
                        block, buffer = buffer.split(b'\r\n\r\n', 1)
                        headers = dict(line.split(': ', 1) for line in block.decode().split('\r\n'))
                        seen.append(headers)
                        action, action_id = headers['Action'], headers.get('ActionID', '')
                        if action == 'Login':
                            conn.sendall(b'Event: FullyBooted\r\nStatus: Fully Booted\r\n\r\n'
                                         b'Response: Success\r\nActionID: login\r\n\r\n')
                        elif action == 'PJSIPShowRegistrationsOutbound':
                            conn.sendall(
                                f'Response: Success\r\nActionID: {action_id}\r\nEventList: start\r\n\r\n'
                                f'Event: OutboundRegistrationDetail\r\nActionID: {action_id}\r\n'
                                f'Status: Registered\r\n\r\n'
                                f'Event: OutboundRegistrationDetailComplete\r\nActionID: {action_id}\r\n'
                                f'EventList: Complete\r\n\r\n'.encode())
                        elif action == 'Logoff':
                            return

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        self.provider.write({'ami_port': server.getsockname()[1], 'ami_username': 'odoo'})
        self.provider.action_check_asterisk()
        thread.join(5)
        server.close()
        self.assertEqual(self.provider.trunk_status, 'Registered')
        self.assertEqual(seen[0]['Events'], 'off')
        self.assertEqual(seen[0]['Secret'], 'ami-secret')

    def test_config_token_only_for_managed_providers(self):
        plain = self.env['dotbd.voip.provider'].create({'name': 'Hosted PBX', 'mode': 'demo'})
        self.assertFalse(plain.config_token)
        plain.write({'mode': 'prod', 'ws_server': 'wss://pbx.test/ws', 'pbx_domain': 'pbx.test',
                     'pbx_managed': True})
        self.assertTrue(plain.config_token)
        self.assertNotEqual(plain.config_token, self.provider.config_token)

    def test_middleware_sync_interval_is_bounded(self):
        self.assertEqual(self.provider.middleware_sync_minutes, 5)
        self.provider.middleware_sync_minutes = 60
        self.assertEqual(self.provider.middleware_sync_minutes, 60)
        with self.assertRaises(ValidationError):
            self.provider.middleware_sync_minutes = 0

    def test_middleware_sync_refreshes_https_odoo_configuration_link(self):
        self.env['ir.config_parameter'].sudo().set_param(
            'web.base.url', 'https://admin.dotbdsolutions.com')
        self.provider.write({
            'middleware_url': 'https://pbx.dotbdsolutions.com',
            'middleware_tenant_slug': 'dot-bd-solutions-limited-aaab59',
            'middleware_sync_token': 'x' * 48,
        })

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            @staticmethod
            def read(_size=-1):
                return b'{"ok":true}'

        with patch('urllib.request.urlopen', return_value=Response()) as request:
            self.provider.with_user(self.manager).action_sync_middleware()
        payload = json.loads(request.call_args.args[0].data)
        self.assertIn('/dotbd_voip/asterisk/', payload['config_url'])
        self.assertTrue(payload['config_url'].startswith('https://admin.dotbdsolutions.com/'))
        self.assertTrue(payload['config_url'].endswith('?db=' + self.env.cr.dbname))

    def test_unreachable_asterisk_is_a_clear_error(self):
        self.provider.ami_port = 1  # nothing listens there
        with self.assertRaises(UserError):
            self.provider.action_check_asterisk()

    def test_setup_active_internal_users_from_provider(self):
        third_agent = new_test_user(self.env, login='ast_agent3', name='Ast Agent Three',
                                    groups='base.group_user')
        self.provider.with_user(self.manager).action_provision_active_users()
        self.assertEqual(third_agent.dotbd_voip_provider_id, self.provider)
        self.assertTrue(third_agent.dotbd_voip_username)
        self.assertTrue(third_agent.dotbd_voip_secret)
        self.assertEqual(len(self.provider._asterisk_users()), len(self.provider.user_ids))

    def test_sale_lifecycle_toggle_suppresses_per_stage_calls(self):
        company = self.env.company
        company.write({
            'dotbd_voip_enable_outbound_automation': True,
            'dotbd_voip_outbound_quote_followup': True,
            'dotbd_voip_outbound_order_confirmation': True,
            'dotbd_voip_outbound_delivery_update': True,
        })
        outbound = self.env['dotbd.voip.outbound.call']
        self.assertTrue(outbound._automation_enabled(company, 'sale_lifecycle'))
        self.assertFalse(outbound._automation_enabled(company, 'order_confirmation'))
        self.assertFalse(outbound._automation_enabled(company, 'delivery_update'))


@tagged('post_install', '-at_install')
class TestAsteriskConfigRoute(ManagedProviderCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_provider()

    def _get(self, token, name='pjsip'):
        return self.url_open(f'/dotbd_voip/asterisk/{token}/{name}')

    def test_serves_config_to_asterisk(self):
        response = self._get(self.provider.config_token)
        self.assertEqual(response.status_code, 200)
        self.assertIn('client_uri = sip:09617171533@sip.carrier.test', response.text)
        response = self._get(self.provider.config_token, 'extensions')
        self.assertIn('[from-carrier]', response.text)

    def test_refuses_wrong_token_ip_or_unmanaged(self):
        self.assertEqual(self._get('x' * 32).status_code, 404)
        self.assertEqual(self._get(self.provider.config_token, 'manager').status_code, 404)
        self.provider.config_allowed_ips = '10.9.9.9'
        self.assertEqual(self._get(self.provider.config_token).status_code, 403)
        self.provider.write({'config_allowed_ips': '127.0.0.1', 'pbx_managed': False})
        self.assertEqual(self._get(self.provider.config_token).status_code, 404)
