import json

import requests

from odoo.tests import HttpCase, tagged

from ..core import protocol
from .common import McpFixture

URL = '/dotbd/mcp'


@tagged('post_install', '-at_install')
class TestHttp(McpFixture, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.key = cls.env['res.users.apikeys'].with_user(cls.mcp_user).sudo()._generate('mcp', 'test', None)

    def post(self, method='tools/list', params=None, headers=None, key=None, request_id=1, raw=None):
        send = {'Content-Type': 'application/json', 'Authorization': 'Bearer %s' % (key or self.key)}
        send.update(headers or {})
        body = {'jsonrpc': '2.0', 'method': method, 'params': params or {}}
        if request_id is not None:
            body['id'] = request_id
        return self.url_open(URL, data=raw if raw is not None else json.dumps(body), headers=send, allow_redirects=False)

    def test_legacy_handshake(self):
        response = self.post('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 't', 'version': '1'}})
        result = response.json()['result']
        self.assertEqual(result['protocolVersion'], '2025-06-18')
        self.assertIn('tools', result['capabilities'])
        self.assertIn('mcp_user', result['instructions'].lower().replace(' ', '_'))
        self.assertNotIn('Mcp-Session-Id', response.headers)

    def test_tools_call_runs_as_key_owner(self):
        response = self.post('tools/call', {'name': 'whoami', 'arguments': {}})
        self.assertEqual(json.loads(response.json()['result']['content'][0]['text'])['login'], 'mcp_user')

    def test_archived_user_key_stops_working(self):
        self.mcp_user.active = False
        self.assertEqual(self.post().status_code, 401)

    def test_notification_gets_202(self):
        response = self.post('notifications/initialized', request_id=None)
        self.assertEqual(response.status_code, 202)
        self.assertFalse(response.content)

    def test_batch_parse_and_method_errors(self):
        self.assertEqual(self.post(raw='[]').status_code, 400)
        response = self.post(raw='{nope')
        self.assertEqual((response.status_code, response.json()['error']['code']), (400, protocol.PARSE_ERROR))
        self.assertEqual(self.post('no/such').json()['error']['code'], protocol.METHOD_NOT_FOUND)

    def test_modern_request(self):
        meta = {protocol.META_VERSION: protocol.MODERN_VERSION, protocol.META_CAPABILITIES: {}}
        headers = {'MCP-Protocol-Version': protocol.MODERN_VERSION, 'Mcp-Method': 'tools/list'}
        result = self.post('tools/list', {'_meta': meta}, headers).json()['result']
        self.assertEqual(result['resultType'], 'complete')
        self.assertIn('ttlMs', result)
        self.assertEqual(result['cacheScope'], 'private')
        self.assertIn(protocol.META_SERVER, result['_meta'])

    def test_server_discover(self):
        meta = {protocol.META_VERSION: protocol.MODERN_VERSION, protocol.META_CAPABILITIES: {}}
        headers = {'MCP-Protocol-Version': protocol.MODERN_VERSION, 'Mcp-Method': 'server/discover'}
        result = self.post('server/discover', {'_meta': meta}, headers).json()['result']
        self.assertEqual(result['supportedVersions'][0], protocol.MODERN_VERSION)

    def test_modern_errors(self):
        meta = {protocol.META_VERSION: protocol.MODERN_VERSION, protocol.META_CAPABILITIES: {}}
        response = self.post('tools/list', {'_meta': meta}, {'MCP-Protocol-Version': protocol.MODERN_VERSION})
        self.assertEqual((response.status_code, response.json()['error']['code']), (400, protocol.HEADER_MISMATCH))
        response = self.post('no/such', {'_meta': meta}, {'MCP-Protocol-Version': protocol.MODERN_VERSION, 'Mcp-Method': 'no/such'})
        self.assertEqual((response.status_code, response.json()['error']['code']), (404, protocol.METHOD_NOT_FOUND))
        response = self.post('tools/list', {}, {'MCP-Protocol-Version': '1900-01-01'})
        self.assertEqual((response.status_code, response.json()['error']['code']), (400, protocol.UNSUPPORTED_VERSION))

    def test_get_and_delete_are_405(self):
        self.assertEqual(self.url_open(URL).status_code, 405)
        self.assertEqual(self.opener.delete(self.base_url() + URL).status_code, 405)

    def test_health_is_public_and_quiet(self):
        response = self.url_open(URL + '/health')
        self.assertEqual(response.json(), {'status': 'ok', 'server': 'dotbd-mcp-server'})

    def test_no_token_gives_401_with_discovery(self):
        response = self.url_open(URL, data='{}', headers={'Content-Type': 'application/json'}, allow_redirects=False)
        self.assertEqual(response.status_code, 400)
        response = self.url_open(URL, data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}),
                                 headers={'Content-Type': 'application/json'}, allow_redirects=False)
        self.assertEqual(response.status_code, 401)
        self.assertIn('resource_metadata', response.headers['WWW-Authenticate'])
        self.assertIn('/.well-known/oauth-protected-resource/dotbd/mcp', response.headers['WWW-Authenticate'])

    def test_bad_token_gives_401_and_is_logged(self):
        self.assertEqual(self.post(key='wrong').status_code, 401)
        self.assertEqual(self.env['dotbd.mcp.log'].sudo().search([], limit=1).status, 'auth_failed')

    def test_key_in_url_is_ignored(self):
        response = self.url_open('%s?api_key=%s' % (URL, self.key), data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}),
                                 headers={'Content-Type': 'application/json'}, allow_redirects=False)
        self.assertEqual(response.status_code, 401)

    def test_session_cookie_does_not_authenticate(self):
        self.authenticate('admin', 'admin')
        response = self.url_open(URL, data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}),
                                 headers={'Content-Type': 'application/json'}, allow_redirects=False)
        self.assertEqual(response.status_code, 401)

    def test_user_outside_group_gets_403(self):
        key = self.env['res.users.apikeys'].with_user(self.outsider).sudo()._generate('mcp', 'test', None)
        response = self.post(key=key)
        self.assertEqual(response.status_code, 403)

    def test_mcp_key_refused_on_external_api(self):
        uid = self.env['res.users.apikeys'].sudo()._check_credentials(scope='rpc', key=self.key)
        self.assertFalse(uid)

    def test_server_off_gives_503(self):
        self.env['ir.config_parameter'].sudo().set_str('dotbd_mcp_server.enabled', 'False')
        self.assertEqual(self.post().status_code, 503)

    def test_foreign_origin_refused_before_login(self):
        self.assertEqual(self.post(headers={'Origin': 'https://evil.example'}).status_code, 403)

    def test_allowed_origin_gets_cors(self):
        self.env['ir.config_parameter'].sudo().set_str('dotbd_mcp_server.allowed_origins', 'https://app.example')
        response = self.post(headers={'Origin': 'https://app.example'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Access-Control-Allow-Origin'], 'https://app.example')
        preflight = self.opener.options(self.base_url() + URL, headers={'Origin': 'https://app.example'})
        self.assertEqual(preflight.status_code, 204)
        self.assertIn('Mcp-Method', preflight.headers['Access-Control-Allow-Headers'])

    def test_rate_limit(self):
        self.env['ir.config_parameter'].sudo().set_str('dotbd_mcp_server.rate_limit', '2')
        codes = [self.post().status_code for _i in range(3)]
        self.assertEqual(codes[:2], [200, 200])
        self.assertEqual(codes[2], 429)
        self.assertEqual(self.env['dotbd.mcp.log'].sudo().search([], limit=1).status, 'rate_limited')

    def test_failed_logins_throttled(self):
        for _i in range(20):
            self.post(key='wrong')
        self.assertEqual(self.post(key='wrong').status_code, 429)

    def test_body_cap(self):
        # Odoo 20 can close the connection before the client finishes sending. Refused either way.
        try:
            response = self.post(raw='x' * (10 * 1024 * 1024 + 10))
        except requests.exceptions.ConnectionError:
            return
        self.assertEqual(response.status_code, 413)

    def test_error_hides_internals(self):
        response = self.post('tools/call', {'name': 'search_records', 'arguments': {'model': 'res.partner', 'domain': [['id', 'badop', 1]]}})
        text = response.json()['result']['content'][0]['text']
        self.assertTrue(response.json()['result']['isError'])
        self.assertNotIn('Traceback', text)
        self.assertNotIn('/odoo/', text)
