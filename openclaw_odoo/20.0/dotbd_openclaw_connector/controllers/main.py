import json
import logging
import time
from collections import defaultdict, deque

from odoo import http
from odoo.http import request

from ..services import mcp
from ..services.compat import get_param

_logger = logging.getLogger(__name__)

# Per-worker throttle of failed authentications by IP (the per-connection lockout
# is stored in the database; this one also covers unknown tokens).
_FAILED = defaultdict(deque)
FAILED_WINDOW = 60
FAILED_MAX = 20


def _throttled(ip):
    now = time.monotonic()
    hits = _FAILED[ip]
    while hits and now - hits[0] > FAILED_WINDOW:
        hits.popleft()
    if not hits:
        _FAILED.pop(ip, None)
        return False
    return len(hits) >= FAILED_MAX


def _json(body, status=200, headers=None):
    return request.make_response(json.dumps(body, default=str), status=status,
                                 headers=[('Content-Type', 'application/json')] + list(headers or []))


class OpenclawMcpController(http.Controller):

    @http.route('/openclaw/mcp', type='http', auth='public', csrf=False, save_session=False,
                methods=['GET', 'POST', 'DELETE'])
    def mcp_endpoint(self, **kw):
        httpreq = request.httprequest
        if httpreq.method != 'POST':
            # no server-initiated stream and no sessions: plain request/response only
            return request.make_response('', status=405, headers=[('Allow', 'POST')])
        ip = httpreq.remote_addr or 'unknown'
        if get_param(request.env, 'dotbd_openclaw_connector.disabled'):
            return _json({'error': 'OpenClaw access is switched off in Odoo'}, 503)
        if _throttled(ip):
            return _json({'error': 'too many failed attempts'}, 429, [('Retry-After', str(FAILED_WINDOW))])

        auth = httpreq.headers.get('Authorization', '')
        token = auth[7:].strip() if auth[:7].lower() == 'bearer ' else ''
        conn, err = request.env['openclaw.connection'].sudo()._authenticate(token, ip)
        if not conn:
            _FAILED[ip].append(time.monotonic())
            _logger.info("OpenClaw MCP refused from %s: %s", ip, err)
            return _json({'error': err}, 401, [('WWW-Authenticate', 'Bearer realm="odoo-openclaw"')])

        try:
            payload = json.loads(httpreq.get_data(as_text=True) or 'null')
        except ValueError:
            return _json({'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error'}}, 400)
        if isinstance(payload, list):
            return _json({'jsonrpc': '2.0', 'id': None,
                          'error': {'code': -32600, 'message': 'Batch requests are not supported'}}, 400)
        if isinstance(payload, dict) and payload.get('method') == 'tools/call' and not conn._check_rate():
            return _json({'jsonrpc': '2.0', 'id': payload.get('id'),
                          'error': {'code': -32000, 'message': 'Rate limit reached, slow down'}}, 429)

        response = mcp.handle(conn, payload, ip)
        if response is None:
            return request.make_response('', status=202)
        return _json(response)
