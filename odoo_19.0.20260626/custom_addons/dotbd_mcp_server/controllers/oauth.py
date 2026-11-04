import json
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from odoo import http
from odoo.http import request

from ..models.mcp_oauth import CHALLENGE, SCOPES, OAuthError, granted_scope
from .mcp import ENDPOINT

ISSUER_PATH = '/dotbd/oauth'
NO_STORE = [('Cache-Control', 'no-store'), ('Pragma', 'no-cache')]
DCR_LIMIT = 10


def _json(data, status=200):
    return request.make_json_response(data, status=status, headers=NO_STORE)


def _text(value):
    """Multipart bodies can hand a file object for any field. Treat that as absent."""
    return value if isinstance(value, str) else None


def _oauth_error(exc):
    return _json({'error': exc.error, 'error_description': exc.description}, status=exc.status)


def _add_query(uri, **params):
    parts = urlsplit(uri)
    query = parse_qsl(parts.query, keep_blank_values=True) + [(k, v) for k, v in params.items() if v is not None]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ''))


class McpOAuthController(http.Controller):

    def _server(self):
        return request.env['dotbd.mcp.server'].sudo()  # sudo: settings are read before a user is known

    def _ready(self):
        server = self._server()
        if not server._is_enabled() or not server._param_bool('oauth_enabled', True):
            raise OAuthError('temporarily_unavailable', 'OAuth login is turned off.', status=503)
        parts = urlsplit(server._base_url())
        if parts.scheme != 'https' and parts.hostname not in ('localhost', '127.0.0.1'):
            raise OAuthError('temporarily_unavailable', 'OAuth needs web.base.url to use https.', status=503)
        return server

    def _issuer(self):
        return self._server()._base_url() + ISSUER_PATH

    # ------------------------------------------------------------------ discovery
    @http.route('/.well-known/oauth-protected-resource' + ENDPOINT, type='http', auth='public',
                methods=['GET'], csrf=False, save_session=False)
    def protected_resource(self):
        try:
            server = self._ready()
        except OAuthError as exc:
            return _oauth_error(exc)
        return request.make_json_response({
            'resource': server._endpoint_url(),
            'authorization_servers': [self._issuer()],
            'scopes_supported': list(SCOPES),
            'bearer_methods_supported': ['header'],
        })

    @http.route(['/.well-known/oauth-authorization-server' + ISSUER_PATH,
                 ISSUER_PATH + '/.well-known/oauth-authorization-server'],
                type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def authorization_server(self):
        try:
            server = self._ready()
        except OAuthError as exc:
            return _oauth_error(exc)
        issuer = self._issuer()
        metadata = {
            'issuer': issuer,
            'authorization_endpoint': issuer + '/authorize',
            'token_endpoint': issuer + '/token',
            'revocation_endpoint': issuer + '/revoke',
            'response_types_supported': ['code'],
            'grant_types_supported': ['authorization_code', 'refresh_token'],
            'code_challenge_methods_supported': ['S256'],
            'token_endpoint_auth_methods_supported': ['none', 'client_secret_post'],
            'scopes_supported': list(SCOPES),
            'client_id_metadata_document_supported': True,
            'authorization_response_iss_parameter_supported': True,
        }
        if server._param_bool('dcr_enabled', True):
            metadata['registration_endpoint'] = issuer + '/register'
        return request.make_json_response(metadata)

    # ------------------------------------------------------------------ registration
    @http.route(ISSUER_PATH + '/register', type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def register(self):
        try:
            server = self._ready()
            if not server._param_bool('dcr_enabled', True):
                raise OAuthError('access_denied', 'Client registration is turned off.', status=403)
            # sudo: internal counters. Stops anonymous floods of client rows.
            if request.env['dotbd.mcp.rate'].sudo()._hit('register:%s' % request.httprequest.remote_addr) > DCR_LIMIT:
                raise OAuthError('slow_down', 'Too many registrations. Try again shortly.', status=429)
            try:
                payload = json.loads(request.httprequest.get_data())
            except ValueError as err:
                raise OAuthError('invalid_client_metadata', 'The body must be JSON.') from err
            client, secret = request.env['dotbd.mcp.oauth.client']._register_dcr(payload)
        except OAuthError as exc:
            return _oauth_error(exc)
        data = {
            'client_id': client.client_id,
            'client_name': client.client_name,
            'redirect_uris': client.redirect_uris.split('\n'),
            'token_endpoint_auth_method': client.token_auth_method,
            'grant_types': ['authorization_code', 'refresh_token'],
            'response_types': ['code'],
        }
        if secret:
            data.update(client_secret=secret, client_secret_expires_at=0)
        return _json(data, status=201)

    # ------------------------------------------------------------------ authorize
    def _authorize_context(self, params):
        """Validate before redirecting: an untrusted redirect_uri gets an error page, never a redirect."""
        server = self._ready()
        # First, because the client lookup below can fetch from the internet.
        if not server._may_connect(request.env.user):
            raise OAuthError('access_denied', "Your user needs the 'MCP User' group. Ask your administrator.", status=403)
        client = request.env['dotbd.mcp.oauth.client']._get_client(_text(params.get('client_id')))
        if not client:
            raise OAuthError('invalid_client', 'Unknown client.', status=400)
        if not request.env.user._mcp_client_allowed(client):
            raise OAuthError('access_denied', 'Your administrator has blocked this AI app for your user.', status=403)
        redirect_uri = _text(params.get('redirect_uri')) or ''
        if not client._redirect_allowed(redirect_uri):
            raise OAuthError('invalid_request', 'redirect_uri is not registered for this client.', status=400)
        resource = _text(params.get('resource'))
        if resource and resource.rstrip('/') != server._endpoint_url():
            raise OAuthError('invalid_target', 'Unknown resource.', status=400)
        return client, redirect_uri

    def _redirect(self, uri, **params):
        return request.redirect(_add_query(uri, iss=self._issuer(), **params), code=302, local=False)

    def _pkce_ok(self, params):
        challenge = _text(params.get('code_challenge'))
        return params.get('code_challenge_method') == 'S256' and bool(challenge) and bool(CHALLENGE.match(challenge))

    @http.route(ISSUER_PATH + '/authorize', type='http', auth='user', methods=['GET'], sitemap=False)
    def authorize_form(self, **params):
        try:
            client, redirect_uri = self._authorize_context(params)
        except OAuthError as exc:
            return _oauth_error(exc)
        state = _text(params.get('state'))
        if params.get('response_type') != 'code':
            return self._redirect(redirect_uri, error='unsupported_response_type', state=state)
        if not self._pkce_ok(params):
            return self._redirect(redirect_uri, error='invalid_request', error_description='PKCE S256 is required.', state=state)
        scope = _text(params.get('scope')) or ''
        response = request.render('dotbd_mcp_server.oauth_consent', {
            'client': client.sudo(),  # sudo: the user cannot read the client table; only name and id are shown
            'redirect_uri': redirect_uri,
            'redirect_host': urlsplit(redirect_uri).netloc or urlsplit(redirect_uri).scheme,
            'unverified': client.sudo().kind == 'dcr',  # sudo: same as above
            'client_id': params['client_id'],
            'code_challenge': params['code_challenge'],
            'state': state or '',
            'scope': scope,
            'resource': _text(params.get('resource')) or '',
            'can_write': 'mcp:write' in granted_scope(scope),
            'user': request.env.user,
        })
        # The consent page decides real access, so it must never sit inside another site's frame.
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Content-Security-Policy'] = "frame-ancestors 'none'"
        response.headers['Cache-Control'] = 'no-store'
        return response

    @http.route(ISSUER_PATH + '/authorize', type='http', auth='user', methods=['POST'], sitemap=False)
    def authorize_decide(self, **params):
        try:
            client, redirect_uri = self._authorize_context(params)
        except OAuthError as exc:
            return _oauth_error(exc)
        state = _text(params.get('state')) or None
        if params.get('decision') != 'allow':
            return self._redirect(redirect_uri, error='access_denied', state=state)
        if not self._pkce_ok(params):
            return self._redirect(redirect_uri, error='invalid_request', state=state)
        scope = granted_scope(_text(params.get('scope')), read_only=not params.get('allow_write'))
        code = request.env['dotbd.mcp.oauth.code']._issue(
            client, request.env.uid, redirect_uri, params['code_challenge'], scope, _text(params.get('resource')))
        return self._redirect(redirect_uri, code=code, state=state)

    # ------------------------------------------------------------------ token
    def _form_client(self, params):
        client = request.env['dotbd.mcp.oauth.client']._get_client(_text(params.get('client_id')), fetch=False)
        if not client or not client._check_secret(_text(params.get('client_secret'))):
            raise OAuthError('invalid_client', 'Client authentication failed.', status=401)
        return client

    @http.route(ISSUER_PATH + '/token', type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def token(self, **params):
        try:
            server = self._ready()
            client = self._form_client(params)
            grant = _text(params.get('grant_type'))
            Token = request.env['dotbd.mcp.oauth.token']
            if grant == 'authorization_code':
                code = request.env['dotbd.mcp.oauth.code']._consume(
                    _text(params.get('code')), client, _text(params.get('redirect_uri')) or '', _text(params.get('code_verifier')))
                resource = _text(params.get('resource')) or code.resource or server._endpoint_url()
                if resource.rstrip('/') != server._endpoint_url():
                    raise OAuthError('invalid_target', 'Unknown resource.')
                data = Token._issue(client, code.user_id.id, code.scope, resource.rstrip('/'))
            elif grant == 'refresh_token':
                data = Token._refresh(_text(params.get('refresh_token')), client)
            else:
                raise OAuthError('unsupported_grant_type', 'This grant type is not supported.')
        except OAuthError as exc:
            return _oauth_error(exc)
        return _json(data)

    @http.route(ISSUER_PATH + '/revoke', type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def revoke(self, **params):
        try:
            self._ready()
            client = self._form_client(params)
        except OAuthError as exc:
            return _oauth_error(exc)
        request.env['dotbd.mcp.oauth.token']._revoke_value(_text(params.get('token')), client)
        return _json({})
