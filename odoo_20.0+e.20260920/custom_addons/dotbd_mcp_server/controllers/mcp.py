import json
import logging
import time

from werkzeug.datastructures import WWWAuthenticate
from werkzeug.exceptions import RequestEntityTooLarge

from odoo import http
from odoo.exceptions import AccessError
from odoo.http import request
from odoo.http.session import SessionExpiredException

from ..core import protocol
from ..core.errors import McpDenied, McpToolError
from ..core.protocol import ProtocolError

_logger = logging.getLogger(__name__)

ENDPOINT = '/dotbd/mcp'
MAX_BODY = 10 * 1024 * 1024
FAILED_LOGIN_LIMIT = 20
ALLOW_HEADERS = ('Content-Type, Accept, Authorization, MCP-Protocol-Version, Mcp-Method, Mcp-Name, '
                 'Mcp-Session-Id, X-Odoo-Database')


def client_ip():
    return request.httprequest.remote_addr or ''


def json_response(body, status=200, headers=None):
    return request.make_json_response(body, status=status, headers=(headers or []) + [('Cache-Control', 'no-store')])


class McpController(http.Controller):

    @http.route(ENDPOINT + '/health', type='http', auth='none', methods=['GET'], csrf=False, save_session=False)
    def health(self):
        return request.make_json_response({'status': 'ok', 'server': 'dotbd-mcp-server'})

    @http.route(ENDPOINT, type='http', auth='public', methods=['POST', 'GET', 'DELETE', 'OPTIONS'],
                csrf=False, save_session=False, readonly=False, max_content_length=MAX_BODY)
    def endpoint(self, **_kwargs):
        server = request.env['dotbd.mcp.server'].sudo()  # sudo: reads settings before a user is known
        origin = request.httprequest.headers.get('Origin')
        cors = self._cors_headers(server, origin)
        if cors is None:
            return json_response(protocol.error_body(None, protocol.SERVER_ERROR, 'Origin not allowed.'), status=403)
        method = request.httprequest.method
        if method == 'OPTIONS':
            return request.make_response('', status=204, headers=cors + [
                ('Access-Control-Allow-Methods', 'POST, OPTIONS'),
                ('Access-Control-Allow-Headers', ALLOW_HEADERS),
                ('Access-Control-Max-Age', '600'),
            ])
        if method != 'POST':
            return request.make_response('', status=405, headers=cors + [('Allow', 'POST')])
        if not server._is_enabled():
            return json_response(protocol.error_body(None, protocol.SERVER_ERROR, 'The MCP server is turned off.'), status=503, headers=cors)
        try:
            return self._post(server, cors)
        except RequestEntityTooLarge:
            return json_response(protocol.error_body(None, protocol.INVALID_REQUEST, 'The request is too large.'), status=413, headers=cors)

    def _cors_headers(self, server, origin):
        """Headers for this Origin, or None when it must be refused (DNS rebinding protection)."""
        if not origin:
            return []
        normalized = origin.rstrip('/').lower()
        allowed = {item.strip().rstrip('/').lower() for item in server._param('allowed_origins', '').split(',') if item.strip()}
        allowed.add(server._base_url().lower())
        if normalized not in allowed:
            _logger.info('MCP request refused for Origin %r', origin)
            return None
        return [('Access-Control-Allow-Origin', origin), ('Vary', 'Origin'),
                ('Access-Control-Expose-Headers', 'WWW-Authenticate')]

    def _post(self, server, cors):
        try:
            payload = json.loads(request.httprequest.get_data())
        except (ValueError, RecursionError):
            return json_response(protocol.error_body(None, protocol.PARSE_ERROR, 'Parse error.'), status=400, headers=cors)
        request_id = payload.get('id') if isinstance(payload, dict) else None
        try:
            method, params, request_id, is_notification = protocol.parse_envelope(payload)
            version = protocol.select_era(request.httprequest.headers, method, params)
        except ProtocolError as err:
            return json_response(protocol.error_body(request_id, err.code, err.message, err.data), status=err.status, headers=cors)

        info = self._authenticate(server, cors)
        if isinstance(info, http.Response) or not isinstance(info, dict):
            return info
        request.update_env(user=info['uid'])
        request.update_context(**request.env['res.users'].context_get(), mcp_scope=info['scope'])
        info['ip'] = client_ip()

        limited = self._rate_limited(info, method, request_id, cors)
        if limited is not None:
            return limited
        if is_notification:
            return request.make_response('', status=202, headers=cors)
        return self._dispatch(method, params, request_id, version, info, cors)

    # ------------------------------------------------------------------ login
    def _authenticate(self, server, cors):
        """Return login info for a valid bearer, or the 401, 403 or 429 response."""
        ip = client_ip()
        Rate = request.env['dotbd.mcp.rate'].sudo()  # sudo: internal counters
        bucket = 'failed:%s' % ip
        if Rate._hits(bucket) >= FAILED_LOGIN_LIMIT:
            return self._too_many(None, cors)
        header = request.httprequest.headers.get('Authorization') or ''
        scheme, _sep, token = header.partition(' ')
        token = token.strip()
        if scheme.lower() != 'bearer' or not token:
            return self._unauthorized(server, 'A bearer token is required.', cors)

        # Keys hash slowly, so OAuth tokens are tried first: they arrive on every call.
        oauth = request.env['dotbd.mcp.oauth.token']._resolve_access(token) if server._param_bool('oauth_enabled', True) else None
        if oauth and oauth.resource and oauth.resource.rstrip('/') != server._endpoint_url():
            oauth = None
        if oauth:
            uid, scope, kind, client_name = oauth.user_id.id, oauth.scope, 'oauth', oauth.client_id.client_name
        else:
            # sudo: core restricts API key lookup. A global key also passes; an mcp key works nowhere else.
            uid = request.env['res.users.apikeys'].sudo()._check_credentials(scope='mcp', key=token)
            scope, kind, client_name = None, 'apikey', False
        if not uid:
            Rate._hit(bucket)
            request.env['dotbd.mcp.log']._record_event('auth_failed', 'Invalid or expired credentials', request_info={'ip': ip})
            return self._unauthorized(server, 'Invalid or expired credentials.', cors)

        user = request.env['res.users'].browse(uid)
        if not user._mcp_client_allowed(oauth.client_id if oauth else user.env['dotbd.mcp.oauth.client']):
            request.env['dotbd.mcp.log']._record_event(
                'denied', 'This app or API key is blocked for the user', user_id=uid, request_info={'ip': ip, 'auth_kind': kind})
            return json_response(protocol.error_body(
                None, protocol.SERVER_ERROR, 'Your administrator has blocked this AI app or API key for your user.'),
                status=403, headers=cors)
        if not server._may_connect(user):
            # 403, not 401: a 401 would send the client back into a login loop that keeps succeeding.
            request.env['dotbd.mcp.log']._record_event(
                'denied', 'User is not in the MCP User group', user_id=uid, request_info={'ip': ip, 'auth_kind': kind})
            return json_response(protocol.error_body(
                None, protocol.SERVER_ERROR, "This user is not allowed to use MCP. Ask an administrator for the 'MCP User' group."),
                status=403, headers=cors)
        return {'uid': uid, 'scope': scope, 'auth_kind': kind, 'client_name': client_name}

    def _unauthorized(self, server, message, cors):
        challenge = {}
        if server._param_bool('oauth_enabled', True):
            challenge['resource_metadata'] = server._base_url() + '/.well-known/oauth-protected-resource' + ENDPOINT
        header = WWWAuthenticate('Bearer', challenge).to_header()
        return json_response(protocol.error_body(None, protocol.SERVER_ERROR, message), status=401,
                             headers=cors + [('WWW-Authenticate', header)])

    # ------------------------------------------------------------------ rate limit
    def _rate_limited(self, info, method, request_id, cors):
        if method == 'ping' or method.startswith('notifications/'):
            return None
        server = request.env['dotbd.mcp.server']
        limit = server._param_int('rate_limit', 120)
        if limit <= 0:
            return None
        Rate = request.env['dotbd.mcp.rate'].sudo()  # sudo: internal counters
        hits = Rate._hit('user:%s' % info['uid'])
        if hits <= limit:
            return None
        if hits == limit + 1:  # one log row per flood, not one per request
            request.env['dotbd.mcp.log']._record_event('rate_limited', user_id=info['uid'], request_info=info)
        return self._too_many(request_id, cors)

    def _too_many(self, request_id, cors):
        retry = request.env['dotbd.mcp.rate'].sudo()._retry_after()
        return json_response(protocol.error_body(request_id, protocol.SERVER_ERROR, 'Too many requests. Try again shortly.'),
                             status=429, headers=cors + [('Retry-After', str(retry))])

    # ------------------------------------------------------------------ methods
    def _dispatch(self, method, params, request_id, version, info, cors):
        server = request.env['dotbd.mcp.server']
        modern = version == protocol.MODERN_VERSION
        try:
            if method == 'initialize' and not modern:
                result = {
                    'protocolVersion': version,
                    'capabilities': server._capabilities(),
                    'serverInfo': server._server_info(),
                    'instructions': server._instructions(),
                }
            elif method == 'ping' and not modern:
                result = {}
            elif method == 'server/discover':
                result = {
                    'supportedVersions': list(protocol.SUPPORTED_VERSIONS),
                    'capabilities': server._capabilities(),
                    'instructions': server._instructions(),
                    'ttlMs': 60000,
                    'cacheScope': 'private',
                }
                if not modern:
                    result['serverInfo'] = server._server_info()
            elif method == 'tools/list':
                result = {'tools': server._list_tools()}
            elif method == 'tools/call':
                name = params.get('name')
                if not isinstance(name, str) or not name:
                    raise ProtocolError(protocol.INVALID_PARAMS, "'name' must be a non-empty string.", status=200)
                result = server._call_tool(name, params.get('arguments'), info)
            elif method == 'resources/list':
                result = {'resources': server._list_resources()}
            elif method == 'resources/templates/list':
                result = {'resourceTemplates': server._list_resource_templates()}
            elif method == 'resources/read':
                result = self._read_resource(server, params, modern, info)
            elif method == 'prompts/list':
                result = {'prompts': server._list_prompts()}
            elif method == 'prompts/get':
                result = server._get_prompt(params.get('name'), params.get('arguments'))
            else:
                # Modern revision: 404 with a JSON-RPC body. Legacy: plain JSON-RPC error.
                return json_response(
                    protocol.error_body(request_id, protocol.METHOD_NOT_FOUND, 'Method not found: %s' % method),
                    status=404 if modern else 200, headers=cors)
        except ProtocolError as err:
            return json_response(protocol.error_body(request_id, err.code, err.message, err.data), status=err.status, headers=cors)
        except McpToolError as err:
            return json_response(protocol.error_body(request_id, protocol.INVALID_PARAMS, str(err)), headers=cors)
        if modern:
            result['resultType'] = 'complete'
            meta = result.setdefault('_meta', {})
            meta[protocol.META_SERVER] = server._server_info()
            if method in protocol.CACHEABLE_METHODS:
                result.update(ttlMs=0 if method == 'resources/read' else 60000, cacheScope='private')
        return json_response(protocol.result_body(request_id, result), headers=cors)

    def _read_resource(self, server, params, modern, info):
        code = protocol.INVALID_PARAMS if modern else protocol.LEGACY_RESOURCE_NOT_FOUND
        started = time.monotonic()
        audit, status, error = {}, 'ok', False
        try:
            with request.env.cr.savepoint():
                return server.with_context(mcp_audit=audit)._read_resource(params.get('uri'))
        except Exception as exc:
            if isinstance(exc, SessionExpiredException):
                raise
            _logger.info('MCP resource read refused', exc_info=True)
            status, error = 'denied' if isinstance(exc, (McpDenied, AccessError)) else 'error', server._clean_message(exc)
            raise ProtocolError(code, 'Resource not found or not accessible.', status=200) from exc
        finally:
            # Reading through a resource returns the same data as read_records, so it is logged the same way.
            request.env['dotbd.mcp.log']._record_call(
                tool='resources/read', arguments={}, audit=audit, status=status, error=error,
                duration_ms=int((time.monotonic() - started) * 1000), request_info=info)
