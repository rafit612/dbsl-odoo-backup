"""Each test here is an attack that worked, or nearly did, in the review of 2026-11-01."""
import base64
import hashlib
import json
from unittest.mock import patch

from odoo.exceptions import AccessError, ValidationError
from odoo.service.model import get_public_method
from odoo.tests import HttpCase, TransactionCase, tagged

from ..core.errors import McpDenied
from ..models import mcp_oauth
from .common import McpFixture


@tagged('post_install', '-at_install')
class TestToolAttacks(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.partner_rule.write({'allow_create': True, 'allow_write': True})
        cls.company = cls.env['res.partner'].create({'name': 'Holder', 'is_company': True})
        cls.bank = cls.env['res.partner.bank'].create({'partner_id': cls.company.id, 'account_number': 'REVIEW-1'})

    def test_update_cannot_delete_children_on_hidden_model(self):
        self.assertRefused('update_records', 'not writable', model='res.partner', ids=[self.company.id], values={'bank_ids': []})
        self.assertTrue(self.bank.exists())

    def test_update_cannot_delete_children_when_delete_is_off(self):
        self.expose('res.partner.bank', allow_write=True)
        self.assertRefused('update_records', 'delete is off', model='res.partner', ids=[self.company.id], values={'bank_ids': []})
        self.assertTrue(self.bank.exists())

    def test_create_cannot_steal_children_on_hidden_model(self):
        self.assertRefused('create_records', 'not writable', model='res.partner',
                           records=[{'name': 'Thief', 'bank_ids': self.bank.ids}])
        self.assertEqual(self.bank.partner_id, self.company)

    def test_child_rule_allows_the_write(self):
        child = self.env['res.partner'].create({'name': 'Kid', 'parent_id': self.company.id})
        is_error, _text = self.call('update_records', model='res.partner', ids=[self.company.id], values={'child_ids': []})
        self.assertFalse(is_error)
        self.assertFalse(child.parent_id)

    def test_tools_are_not_on_the_external_api(self):
        server = self.env['dotbd.mcp.server']
        for attr, meta in server._tool_methods().values():
            with self.assertRaises(AccessError, msg=meta['name']):
                get_public_method(server, attr)

    def test_notifying_comment_is_off_by_default(self):
        self.assertRefused('post_message', 'are off', model='res.partner', id=self.partner.id, body='x', kind='comment')
        is_error, _data = self.call('post_message', model='res.partner', id=self.partner.id, body='x')
        self.assertFalse(is_error)

    def test_notifying_comment_when_allowed(self):
        self.env['ir.config_parameter'].sudo().set_str('dotbd_mcp_server.allow_comments', 'True')
        is_error, _data = self.call('post_message', model='res.partner', id=self.partner.id, body='x', kind='comment')
        self.assertFalse(is_error)

    def test_chatter_body_is_escaped(self):
        _is_error, data = self.call('post_message', model='res.partner', id=self.partner.id, body='<img src=x onerror=alert(1)>')
        self.assertNotIn('<img', str(self.env['mail.message'].browse(data['id']).body))

    def test_res_users_can_only_be_read(self):
        rule = self.expose('res.users')
        with self.assertRaises(ValidationError):
            rule.allow_write = True
        with self.assertRaises(McpDenied):
            self.server._gate('res.users', 'write')

    def test_write_tools_say_they_are_destructive(self):
        tools = {meta['name']: meta for _attr, meta in self.env['dotbd.mcp.server']._tool_methods().values()}
        for name in ('update_records', 'delete_records', 'call_method'):
            self.assertTrue(tools[name]['annotations']['destructiveHint'], name)

    def test_long_names_cannot_bloat_the_log(self):
        self.call('A' * 5000)
        self.call('count_records', model='B' * 5000)
        rows = self.env['dotbd.mcp.log'].sudo().search([], limit=2)
        self.assertLessEqual(max(len(rows[0].tool), len(rows[1].tool), len(rows[0].model_name or '')), 128)

    def test_blocked_sql_operators(self):
        for operator in ('inselect', 'not inselect', 'INSELECT'):
            self.assertRefused('count_records', None, model='res.partner', domain=[['id', operator, ['SELECT 1', []]]])


@tagged('post_install', '-at_install')
class TestHttpAttacks(McpFixture, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.key = cls.env['res.users.apikeys'].with_user(cls.mcp_user).sudo()._generate('mcp', 'test', None)

    def post(self, method, params):
        return self.url_open('/dotbd/mcp', data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}),
                             headers={'Content-Type': 'application/json', 'Authorization': 'Bearer %s' % self.key})

    def test_resource_read_is_logged(self):
        Log = self.env['dotbd.mcp.log'].sudo()
        self.assertIn('result', self.post('resources/read', {'uri': 'odoo://res.partner/%s' % self.partner.id}).json())
        row = Log.search([], limit=1)
        self.assertEqual((row.tool, row.model_name, row.status), ('resources/read', 'res.partner', 'ok'))
        self.assertIn(str(self.partner.id), row.record_ids)

    def test_refused_resource_read_is_logged(self):
        self.assertIn('error', self.post('resources/read', {'uri': 'odoo://res.users/1'}).json())
        row = self.env['dotbd.mcp.log'].sudo().search([], limit=1)
        self.assertEqual((row.tool, row.status), ('resources/read', 'denied'))

    def test_anonymous_token_call_cannot_make_the_server_fetch(self):
        with patch.object(mcp_oauth.requests, 'get') as fetch:
            response = self.url_open('/dotbd/oauth/token', data={'grant_type': 'refresh_token', 'refresh_token': 'x',
                                                                 'client_id': 'https://attacker.example/c.json'})
        self.assertNotEqual(response.status_code, 200)
        fetch.assert_not_called()


@tagged('post_install', '-at_install')
class TestOAuthAttacks(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.client = cls.env['dotbd.mcp.oauth.client'].sudo().create({
            'client_id': 'review', 'client_name': 'Review', 'redirect_uris': 'https://client.example/cb'})
        cls.Token = cls.env['dotbd.mcp.oauth.token'].sudo()

    def test_redirect_with_userinfo_refused(self):
        for uri in ('https://claude.ai@evil.example/cb', 'https://claude.ai:443@evil.example/cb', 'ms-msdt:/x', 'search-ms:x'):
            self.assertFalse(mcp_oauth.redirect_uri_ok(uri), uri)
        for uri in ('https://claude.ai/cb', 'http://127.0.0.1:9/cb', 'cursor://anysphere.cursor-mcp/cb'):
            self.assertTrue(mcp_oauth.redirect_uri_ok(uri), uri)

    def test_password_change_ends_connections(self):
        issued = self.Token._issue(self.client, self.mcp_user.id, 'mcp:read', None)
        self.assertTrue(self.Token._resolve_access(issued['access_token']))
        self.mcp_user.password = 'a-new-password-1'
        self.assertFalse(self.Token._resolve_access(issued['access_token']))

    def test_other_writes_keep_connections(self):
        issued = self.Token._issue(self.client, self.mcp_user.id, 'mcp:read', None)
        self.mcp_user.name = 'Renamed'
        self.assertTrue(self.Token._resolve_access(issued['access_token']))

    def test_code_replay_ends_what_it_gave_out(self):
        Code = self.env['dotbd.mcp.oauth.code']
        verifier = 'v' * 64
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        code = Code._issue(self.client, self.mcp_user.id, 'https://client.example/cb', challenge, 'mcp:read', None)
        Code._consume(code, self.client, 'https://client.example/cb', verifier)
        issued = self.Token._issue(self.client, self.mcp_user.id, 'mcp:read', None)
        # Not assertRaises: it rolls back to a savepoint, while the real controller keeps these writes.
        try:
            Code._consume(code, self.client, 'https://client.example/cb', verifier)
            self.fail('the code worked twice')
        except mcp_oauth.OAuthError:
            pass
        self.assertFalse(self.Token._resolve_access(issued['access_token']))

    def test_slow_metadata_server_is_cut_off(self):
        class Drip:
            status_code = 200

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def iter_content(self, _size):
                yield b'{'
                yield b'"never finishes"'

        clock = iter((0, mcp_oauth.METADATA_DEADLINE + 1, mcp_oauth.METADATA_DEADLINE + 2))
        with patch.object(mcp_oauth, 'is_public_https_url', return_value=True), \
                patch.object(mcp_oauth.requests, 'get', return_value=Drip()), \
                patch.object(mcp_oauth.time, 'monotonic', side_effect=lambda: next(clock)):
            self.assertIsNone(self.env['dotbd.mcp.oauth.client']._fetch_metadata('https://slow.example/c.json'))
