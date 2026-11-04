from odoo.tests.common import BaseCase

from ..core import policy, protocol
from ..core.errors import McpToolError
from ..core.protocol import ProtocolError
from ..core.tool import validate_arguments


class Headers(dict):
    def get(self, key, default=None):
        return {k.lower(): v for k, v in self.items()}.get(key.lower(), default)


def modern_params(**extra):
    meta = {protocol.META_VERSION: protocol.MODERN_VERSION, protocol.META_CAPABILITIES: {}}
    return dict(extra, _meta=meta)


class TestEra(BaseCase):

    def test_initialize_picks_legacy(self):
        self.assertEqual(protocol.select_era(Headers(), 'initialize', {'protocolVersion': '2025-06-18'}), '2025-06-18')
        self.assertEqual(protocol.select_era(Headers(), 'initialize', {'protocolVersion': '2099-01-01'}), protocol.LEGACY_VERSIONS[0])

    def test_unknown_header_version_is_refused_with_list(self):
        with self.assertRaises(ProtocolError) as caught:
            protocol.select_era(Headers({'MCP-Protocol-Version': '1900-01-01'}), 'tools/list', {})
        self.assertEqual(caught.exception.code, protocol.UNSUPPORTED_VERSION)
        self.assertIn(protocol.MODERN_VERSION, caught.exception.data['supported'])

    def test_modern_happy_path(self):
        headers = Headers({'MCP-Protocol-Version': protocol.MODERN_VERSION, 'Mcp-Method': 'tools/call', 'Mcp-Name': 'whoami'})
        self.assertEqual(protocol.select_era(headers, 'tools/call', modern_params(name='whoami')), protocol.MODERN_VERSION)

    def test_modern_needs_every_header(self):
        params = modern_params(name='whoami')
        for headers in (
            {'Mcp-Method': 'tools/call', 'Mcp-Name': 'whoami'},
            {'MCP-Protocol-Version': protocol.MODERN_VERSION, 'Mcp-Name': 'whoami'},
            {'MCP-Protocol-Version': protocol.MODERN_VERSION, 'Mcp-Method': 'tools/call'},
            {'MCP-Protocol-Version': protocol.MODERN_VERSION, 'Mcp-Method': 'tools/list', 'Mcp-Name': 'whoami'},
            {'MCP-Protocol-Version': protocol.MODERN_VERSION, 'Mcp-Method': 'tools/call', 'Mcp-Name': 'other'},
        ):
            with self.assertRaises(ProtocolError) as caught:
                protocol.select_era(Headers(headers), 'tools/call', params)
            self.assertEqual(caught.exception.code, protocol.HEADER_MISMATCH, headers)

    def test_modern_body_header_version_mismatch(self):
        params = {'_meta': {protocol.META_VERSION: protocol.MODERN_VERSION, protocol.META_CAPABILITIES: {}}}
        with self.assertRaises(ProtocolError) as caught:
            protocol.select_era(Headers({'MCP-Protocol-Version': '2025-11-25', 'Mcp-Method': 'tools/list'}), 'tools/list', params)
        self.assertEqual(caught.exception.code, protocol.HEADER_MISMATCH)

    def test_base64_name_header(self):
        headers = Headers({'MCP-Protocol-Version': protocol.MODERN_VERSION, 'Mcp-Method': 'tools/call', 'Mcp-Name': '=?base64?d2hvYW1p?='})
        self.assertEqual(protocol.select_era(headers, 'tools/call', modern_params(name='whoami')), protocol.MODERN_VERSION)
        self.assertIsNone(protocol.decode_header_value('=?base64?***?='))

    def test_envelope(self):
        for bad in ([], {'jsonrpc': '1.0', 'method': 'x'}, {'jsonrpc': '2.0'}, {'jsonrpc': '2.0', 'method': 'x', 'id': None},
                    {'jsonrpc': '2.0', 'method': 'x', 'id': True}, {'jsonrpc': '2.0', 'method': 'x', 'id': 1, 'params': []}):
            with self.assertRaises(ProtocolError):
                protocol.parse_envelope(bad)
        self.assertTrue(protocol.parse_envelope({'jsonrpc': '2.0', 'method': 'notifications/x'})[3])


class TestPolicy(BaseCase):

    def test_blocked_models(self):
        for name in ('ir.config_parameter', 'ir.actions.server', 'ir.cron', 'res.users.apikeys', 'dotbd.mcp.log', 'dotbd.mcp.oauth.token', 'ir.attachment'):
            self.assertTrue(policy.is_model_blocked(name), name)
        for name in ('ir.logging', 'ir.asset', 'mail.mail', 'payment.provider', 'auth_totp.device', 'auth.passkey.key',
                     'iap.account', 'mail.ice.server', 'sms.sms'):
            self.assertTrue(policy.is_model_blocked(name), name)
        for name in ('res.partner', 'sale.order', 'irx.model'):
            self.assertFalse(policy.is_model_blocked(name), name)

    def test_sensitive_names(self):
        for name in ('password', 'new_password', 'totp_secret', 'openai_api_key', 'access_token', 'webhook_secret', 'signup_token',
                     'smtp_pass', 'password_crypt', 'adyen_hmac_key', 'authorize_transaction_key'):
            self.assertTrue(policy.is_sensitive_field(name), name)
        for name in ('secretary_id', 'token_ids', 'password_expiry', 'is_secret', 'sort_key', 'name'):
            self.assertFalse(policy.is_sensitive_field(name), name)

    def test_smart_fields_skip_noise_and_big_types(self):
        info = {
            'name': {'type': 'char'}, 'id': {'type': 'integer'}, 'state': {'type': 'selection'},
            'message_ids': {'type': 'one2many'}, 'image_1920': {'type': 'binary'}, 'note': {'type': 'html'},
            'write_date': {'type': 'datetime'}, 'api_key': {'type': 'char'}, 'line_ids': {'type': 'one2many'},
        }
        chosen = policy.smart_fields(info)
        self.assertEqual(set(chosen), {'name', 'id', 'state'})


class TestArguments(BaseCase):
    SCHEMA = {'type': 'object', 'required': ['model'], 'additionalProperties': False,
              'properties': {'model': {'type': 'string'}, 'limit': {'type': 'integer'}, 'kind': {'type': 'string', 'enum': ['a', 'b']}}}

    def test_good(self):
        validate_arguments(self.SCHEMA, {'model': 'x', 'limit': 3, 'kind': 'a'})
        validate_arguments(self.SCHEMA, {'model': 'x', 'limit': None})

    def test_bad(self):
        for bad in ({}, {'model': 1}, {'model': 'x', 'limit': 'a'}, {'model': 'x', 'limit': True},
                    {'model': 'x', 'kind': 'c'}, {'model': 'x', 'other': 1}, 'nope'):
            with self.assertRaises(McpToolError, msg=bad):
                validate_arguments(self.SCHEMA, bad)
