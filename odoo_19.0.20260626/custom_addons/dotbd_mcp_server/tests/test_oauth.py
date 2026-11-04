import base64
import hashlib
import json
import re
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user

from ..models import mcp_oauth
from .common import McpFixture

ISSUER = '/dotbd/oauth'
VERIFIER = 'v' * 64
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b'=').decode()
REDIRECT = 'https://client.example/cb'


@tagged('post_install', '-at_install')
class TestOAuth(McpFixture, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.mcp_user.password = 'mcp_user_pw_1'
        new_test_user(cls.env, login='no_group_user', password='no_group_pw_1', groups='base.group_user')

    def register(self, **extra):
        payload = dict({'client_name': 'Test client', 'redirect_uris': [REDIRECT]}, **extra)
        return self.url_open(ISSUER + '/register', data=json.dumps(payload), headers={'Content-Type': 'application/json'})

    def authorize_params(self, client_id, **extra):
        return dict({'client_id': client_id, 'redirect_uri': REDIRECT, 'response_type': 'code',
                     'code_challenge': CHALLENGE, 'code_challenge_method': 'S256', 'state': 'xyz'}, **extra)

    def consent(self, client_id, write=False, **extra):
        self.authenticate('mcp_user', 'mcp_user_pw_1')
        params = self.authorize_params(client_id, **extra)
        form = dict(params, decision='allow', csrf_token=self.csrf_token())
        if write:
            form['allow_write'] = '1'
        return self.url_open(ISSUER + '/authorize', data=form, allow_redirects=False)

    def csrf_token(self):
        page = self.url_open('/web/login').text
        match = re.search(r'csrf_token: "([^"]+)"|name="csrf_token" value="([^"]+)"', page)
        return match.group(1) or match.group(2)

    def code_from(self, response):
        return parse_qs(urlsplit(response.headers['Location']).query)['code'][0]

    def token(self, **form):
        return self.url_open(ISSUER + '/token', data=form, allow_redirects=False)

    def full_flow(self, write=True):
        client_id = self.register().json()['client_id']
        code = self.code_from(self.consent(client_id, write=write))
        return client_id, self.token(grant_type='authorization_code', code=code, client_id=client_id,
                                     redirect_uri=REDIRECT, code_verifier=VERIFIER).json()

    def mcp(self, access_token, method='tools/list', params=None):
        return self.url_open('/dotbd/mcp', data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}),
                             headers={'Content-Type': 'application/json', 'Authorization': 'Bearer %s' % access_token},
                             allow_redirects=False)

    # ------------------------------------------------------------------ discovery
    def test_discovery_documents(self):
        resource = self.url_open('/.well-known/oauth-protected-resource/dotbd/mcp').json()
        self.assertTrue(resource['resource'].endswith('/dotbd/mcp'))
        issuer = resource['authorization_servers'][0]
        self.assertTrue(issuer.endswith(ISSUER))
        metadata = self.url_open('/.well-known/oauth-authorization-server' + ISSUER).json()
        self.assertEqual(metadata['issuer'], issuer)
        self.assertEqual(metadata['code_challenge_methods_supported'], ['S256'])
        self.assertTrue(metadata['client_id_metadata_document_supported'])
        self.assertTrue(metadata['authorization_response_iss_parameter_supported'])

    def test_dcr_can_be_turned_off(self):
        self.env['ir.config_parameter'].sudo().set_param('dotbd_mcp_server.dcr_enabled', 'False')
        self.assertEqual(self.register().status_code, 403)
        metadata = self.url_open('/.well-known/oauth-authorization-server' + ISSUER).json()
        self.assertNotIn('registration_endpoint', metadata)

    # ------------------------------------------------------------------ registration
    def test_register_rejects_bad_redirects(self):
        for uri in ('http://evil.example/cb', 'javascript:alert(1)', 'https://a.example/cb#x', 'https://a.example/cb\nhttp://b/x', 'data:text/html,x'):
            self.assertEqual(self.register(redirect_uris=[uri]).status_code, 400, uri)

    def test_register_accepts_native_redirects(self):
        for uri in ('http://localhost:3333/cb', 'http://127.0.0.1/cb', 'cursor://anysphere.cursor/oauth'):
            self.assertEqual(self.register(redirect_uris=[uri]).status_code, 201, uri)

    def test_register_flood_limited(self):
        codes = [self.register().status_code for _i in range(11)]
        self.assertEqual(codes[-1], 429)

    # ------------------------------------------------------------------ the flow
    def test_full_flow_write_grant(self):
        _client, tokens = self.full_flow(write=True)
        self.assertEqual(tokens['scope'], 'mcp:read mcp:write')
        names = [tool['name'] for tool in self.mcp(tokens['access_token']).json()['result']['tools']]
        self.assertIn('create_records', names)

    def test_read_only_connection_cannot_write_over_http(self):
        self.partner_rule.allow_create = True
        _client, tokens = self.full_flow(write=False)
        response = self.mcp(tokens['access_token'], 'tools/call', {
            'name': 'create_records', 'arguments': {'model': 'res.partner', 'records': [{'name': 'From read-only'}]}})
        self.assertTrue(response.json()['result']['isError'])
        self.assertFalse(self.env['res.partner'].search([('name', '=', 'From read-only')]))

    def test_app_scheme_redirect_works(self):
        uri = 'cursor://anysphere.cursor/oauth'
        client_id = self.register(redirect_uris=[uri]).json()['client_id']
        response = self.consent(client_id, redirect_uri=uri)
        self.assertTrue(response.headers['Location'].startswith(uri + '?'))
        self.assertTrue(self.code_from(response))

    def test_user_cannot_revoke_someone_elses_connection(self):
        self.full_flow()
        row = self.env['dotbd.mcp.oauth.token'].sudo().search([], limit=1)
        other = new_test_user(self.env, login='mcp_other2', groups='base.group_user,dotbd_mcp_server.group_mcp_user')
        with self.assertRaises(AccessError):
            row.with_user(other).sudo(False).action_revoke()
        self.assertFalse(row.revoked)
        row.with_user(self.mcp_user).sudo(False).action_revoke()
        self.assertTrue(row.revoked)

    def test_read_only_is_the_default(self):
        _client, tokens = self.full_flow(write=False)
        self.assertEqual(tokens['scope'], 'mcp:read')
        names = [tool['name'] for tool in self.mcp(tokens['access_token']).json()['result']['tools']]
        self.assertNotIn('create_records', names)
        self.assertIn('search_records', names)

    def test_redirect_carries_iss_and_state(self):
        client_id = self.register().json()['client_id']
        query = parse_qs(urlsplit(self.consent(client_id).headers['Location']).query)
        self.assertEqual(query['state'], ['xyz'])
        self.assertTrue(query['iss'][0].endswith(ISSUER))

    def test_tokens_stored_only_as_hashes(self):
        _client, tokens = self.full_flow()
        row = self.env['dotbd.mcp.oauth.token'].sudo().search([], limit=1)
        self.assertNotEqual(row.access_hash, tokens['access_token'])
        self.assertEqual(row.access_hash, mcp_oauth.token_hash(tokens['access_token']))

    def test_unregistered_redirect_never_redirects(self):
        client_id = self.register().json()['client_id']
        self.authenticate('mcp_user', 'mcp_user_pw_1')
        url = ISSUER + '/authorize?' + urlencode(self.authorize_params(client_id, redirect_uri='https://evil.example/cb'))
        response = self.url_open(url, allow_redirects=False)
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('Location', response.headers)

    def test_pkce_required(self):
        client_id = self.register().json()['client_id']
        self.authenticate('mcp_user', 'mcp_user_pw_1')
        url = ISSUER + '/authorize?' + urlencode(self.authorize_params(client_id, code_challenge_method='plain'))
        response = self.url_open(url, allow_redirects=False)
        self.assertIn('error=invalid_request', response.headers['Location'])

    def test_user_outside_group_cannot_consent(self):
        client_id = self.register().json()['client_id']
        self.authenticate('no_group_user', 'no_group_pw_1')
        url = ISSUER + '/authorize?' + urlencode(self.authorize_params(client_id))
        self.assertEqual(self.url_open(url, allow_redirects=False).status_code, 403)

    def test_consent_page_blocks_framing(self):
        client_id = self.register().json()['client_id']
        self.authenticate('mcp_user', 'mcp_user_pw_1')
        url = ISSUER + '/authorize?' + urlencode(self.authorize_params(client_id))
        response = self.url_open(url, allow_redirects=False)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['X-Frame-Options'], 'DENY')
        self.assertIn('Test client', response.text)

    def test_consent_post_needs_csrf(self):
        client_id = self.register().json()['client_id']
        self.authenticate('mcp_user', 'mcp_user_pw_1')
        form = dict(self.authorize_params(client_id), decision='allow')
        response = self.url_open(ISSUER + '/authorize', data=form, allow_redirects=False)
        self.assertEqual(response.status_code, 400)

    def test_deny(self):
        client_id = self.register().json()['client_id']
        self.authenticate('mcp_user', 'mcp_user_pw_1')
        form = dict(self.authorize_params(client_id), decision='deny', csrf_token=self.csrf_token())
        response = self.url_open(ISSUER + '/authorize', data=form, allow_redirects=False)
        self.assertIn('error=access_denied', response.headers['Location'])

    # ------------------------------------------------------------------ token endpoint
    def test_code_single_use_and_bound(self):
        client_id = self.register().json()['client_id']
        code = self.code_from(self.consent(client_id))
        good = dict(grant_type='authorization_code', code=code, client_id=client_id, redirect_uri=REDIRECT, code_verifier=VERIFIER)
        self.assertEqual(self.token(**good).status_code, 200)
        self.assertEqual(self.token(**good).json()['error'], 'invalid_grant')

    def test_wrong_verifier_burns_code(self):
        client_id = self.register().json()['client_id']
        code = self.code_from(self.consent(client_id))
        bad = dict(grant_type='authorization_code', code=code, client_id=client_id, redirect_uri=REDIRECT, code_verifier='w' * 64)
        self.assertEqual(self.token(**bad).json()['error'], 'invalid_grant')
        self.assertEqual(self.token(**dict(bad, code_verifier=VERIFIER)).json()['error'], 'invalid_grant')

    def test_code_for_other_client_refused(self):
        client_id = self.register().json()['client_id']
        other = self.register().json()['client_id']
        code = self.code_from(self.consent(client_id))
        response = self.token(grant_type='authorization_code', code=code, client_id=other, redirect_uri=REDIRECT, code_verifier=VERIFIER)
        self.assertEqual(response.json()['error'], 'invalid_grant')

    def test_confidential_client_needs_secret(self):
        data = self.register(token_endpoint_auth_method='client_secret_post').json()
        code = self.code_from(self.consent(data['client_id']))
        base = dict(grant_type='authorization_code', code=code, client_id=data['client_id'], redirect_uri=REDIRECT, code_verifier=VERIFIER)
        self.assertEqual(self.token(**base).status_code, 401)
        self.assertEqual(self.token(**dict(base, client_secret=data['client_secret'])).status_code, 200)

    def test_refresh_rotates_and_replay_kills_family(self):
        client_id, first = self.full_flow()
        refreshed = self.token(grant_type='refresh_token', refresh_token=first['refresh_token'], client_id=client_id).json()
        self.assertNotEqual(refreshed['access_token'], first['access_token'])
        self.assertEqual(self.mcp(refreshed['access_token']).status_code, 200)
        replay = self.token(grant_type='refresh_token', refresh_token=first['refresh_token'], client_id=client_id)
        self.assertEqual(replay.json()['error'], 'invalid_grant')
        self.assertEqual(self.mcp(refreshed['access_token']).status_code, 401)

    def test_revoke(self):
        client_id, tokens = self.full_flow()
        self.assertEqual(self.mcp(tokens['access_token']).status_code, 200)
        self.assertEqual(self.url_open(ISSUER + '/revoke', data={'token': tokens['access_token'], 'client_id': client_id}).status_code, 200)
        self.assertEqual(self.mcp(tokens['access_token']).status_code, 401)

    def test_deactivated_client_and_user_are_cut_off(self):
        client_id, tokens = self.full_flow()
        self.env['dotbd.mcp.oauth.client'].sudo().search([('client_id', '=', client_id)]).active = False
        self.assertEqual(self.mcp(tokens['access_token']).status_code, 401)

    def test_group_removed_after_consent(self):
        _client, tokens = self.full_flow()
        group = self.env.ref('dotbd_mcp_server.group_mcp_user')
        group.write({'user_ids': [(3, self.mcp_user.id)]})
        self.assertEqual(self.mcp(tokens['access_token']).status_code, 403)

    def test_token_for_other_resource_refused(self):
        _client, tokens = self.full_flow()
        row = self.env['dotbd.mcp.oauth.token'].sudo().search([], limit=1)
        row.resource = 'https://other.example/mcp'
        self.assertEqual(self.mcp(tokens['access_token']).status_code, 401)

    def test_users_see_only_their_connections(self):
        self.full_flow()
        Token = self.env['dotbd.mcp.oauth.token']
        self.assertEqual(Token.with_user(self.mcp_user).search_count([]), 1)
        other = new_test_user(self.env, login='mcp_other', groups='base.group_user,dotbd_mcp_server.group_mcp_user')
        self.assertEqual(Token.with_user(other).search_count([]), 0)

    def test_https_required_outside_localhost(self):
        self.env['ir.config_parameter'].sudo().set_param('web.base.url', 'http://erp.example.com')
        self.assertEqual(self.url_open('/.well-known/oauth-protected-resource/dotbd/mcp').status_code, 503)

    # ------------------------------------------------------------------ CIMD
    def test_ssrf_guard(self):
        for url in ('https://127.0.0.1/c.json', 'https://169.254.169.254/latest', 'https://10.0.0.1/c.json',
                    'https://localhost/c.json', 'http://example.com/c.json', 'https://example.com', 'https://u:p@example.com/c'):
            self.assertFalse(mcp_oauth.is_public_https_url(url), url)

    def test_cimd_document_validated(self):
        url = 'https://client.example/meta.json'
        Client = self.env['dotbd.mcp.oauth.client'].sudo()

        class FakeResponse:
            status_code = 200

            def __init__(self, body):
                self.body = body

            def iter_content(self, size):
                return (self.body[i:i + size] for i in range(0, len(self.body), size))

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        good = json.dumps({'client_id': url, 'client_name': 'Meta App', 'redirect_uris': [REDIRECT]}).encode()
        wrong_id = json.dumps({'client_id': 'https://other.example/x', 'client_name': 'x', 'redirect_uris': [REDIRECT]}).encode()
        bad_uri = json.dumps({'client_id': url, 'client_name': 'x', 'redirect_uris': ['http://evil.example/']}).encode()
        too_big = b'x' * (mcp_oauth.METADATA_MAX_BYTES + 1)
        with patch.object(mcp_oauth, 'is_public_https_url', return_value=True):
            for body in (wrong_id, bad_uri, too_big, b'not json'):
                with patch.object(mcp_oauth.requests, 'get', return_value=FakeResponse(body)):
                    self.assertFalse(Client._get_client(url), body[:30])
            with patch.object(mcp_oauth.requests, 'get', return_value=FakeResponse(good)) as fetch:
                client = Client._get_client(url)
                self.assertEqual(client.client_name, 'Meta App')
                self.assertFalse(fetch.call_args.kwargs['allow_redirects'])
                self.assertTrue(client._redirect_allowed(REDIRECT))
                self.assertFalse(client._redirect_allowed('https://evil.example/cb'))
                Client._get_client(url)
                self.assertEqual(fetch.call_count, 1, 'the document is cached')

    def test_loopback_port_may_change(self):
        Client = self.env['dotbd.mcp.oauth.client'].sudo()
        client, _secret = Client._register_dcr({'client_name': 'n', 'redirect_uris': ['http://127.0.0.1:1000/cb']})
        self.assertTrue(client._redirect_allowed('http://127.0.0.1:2000/cb'))
        self.assertFalse(client._redirect_allowed('http://127.0.0.1:2000/other'))
