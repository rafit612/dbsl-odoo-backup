#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit

import json
import logging
import requests as _requests

from odoo import http
from odoo.http import Response, request

_logger = logging.getLogger(__name__)

_TIMEOUT = 15  # seconds

# Headers that must not be forwarded upstream
_HOP_BY_HOP = {
    'host', 'connection', 'keep-alive', 'proxy-authenticate',
    'proxy-authorization', 'te', 'trailers', 'transfer-encoding',
    'upgrade', 'content-length',
    # Remove encoding negotiation — we need plain bytes to forward correctly
    'accept-encoding',
}


def _get_servers():
    """Return all active proxy server configs from the database."""
    try:
        return request.env['cors.proxy.server'].sudo().get_all_active()
    except Exception:
        return []


def _resolve_upstream(path):
    """
    Match /proxy/<path> against configured server route prefixes.

    Returns (base_url, upstream_path) or (None, None) if no match.
    """
    servers = _get_servers()
    for server in servers:
        prefix = server['route_prefix']  # e.g. /proxy/destiny
        full_prefix = prefix if prefix.startswith('/proxy/') else '/proxy' + prefix
        # proxy_path (the 'path' arg) does NOT include '/proxy/' — strip it for matching
        match_prefix = full_prefix[len('/proxy'):]  # e.g. /destiny
        if ('/' + path).startswith(match_prefix):
            upstream_path = ('/' + path)[len(match_prefix):]
            return server['base_url'], upstream_path or '/'
    return None, None


def _error(msg, status=503):
    return Response(
        json.dumps({'status': 'error', 'message': msg}),
        status=status,
        headers=[('Content-Type', 'application/json')],
    )


def _forward(method, url, params=None, body=None, headers=None):
    try:
        resp = _requests.request(
            method=method,
            url=url,
            params=params,
            data=body,
            headers=headers or {},
            timeout=_TIMEOUT,
            allow_redirects=True,
        )
        content_type = resp.headers.get('Content-Type', 'application/json')
        return Response(resp.content, status=resp.status_code,
                        headers=[('Content-Type', content_type)])
    except _requests.exceptions.Timeout:
        _logger.warning('Proxy timeout: %s %s', method, url)
        return _error('Upstream timeout', 504)
    except Exception as exc:
        _logger.error('Proxy error %s %s: %s', method, url, exc)
        return _error(str(exc), 502)


class UniversalProxy(http.Controller):
    """
    Universal dynamic proxy controller.

    Route:  /proxy/<path>

    Odoo matches the request prefix against the Route Prefix of each active
    Proxy Upstream Server (configured in CORS Middleware → Proxy Servers).
    The matching server's Base URL is used as the upstream target.

    Example config:
        Label:        Destiny Products API
        Base URL:     https://destiny2000ltd.com
        Route Prefix: /proxy/destiny

    Then:
        GET /proxy/destiny/api/v1/web/products
            → GET https://destiny2000ltd.com/api/v1/web/products

        POST /proxy/destiny/api/auth/login  (with JSON body)
            → POST https://destiny2000ltd.com/api/auth/login

    You can add as many upstream servers as you need.
    """

    @http.route(
        '/proxy/<path:proxy_path>',
        type='http',
        auth='public',
        methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'HEAD'],
        csrf=False,
        cors='*',
        save_session=False,
    )
    def universal_proxy(self, proxy_path, **kw):
        base_url, upstream_path = _resolve_upstream(proxy_path)

        if not base_url:
            servers = _get_servers()
            if not servers:
                return _error(
                    'No proxy servers configured. '
                    'Go to CORS Middleware → Proxy Servers and add an upstream server.'
                )
            prefixes = ', '.join(s['route_prefix'] for s in servers)
            return _error(
                f'No proxy server matched path "/{proxy_path}". '
                f'Configured prefixes: {prefixes}',
                404,
            )

        upstream_url = base_url + upstream_path

        method = request.httprequest.method
        body = request.httprequest.get_data() if method not in ('GET', 'HEAD') else None
        headers = {
            k: v for k, v in request.httprequest.headers.items()
            if k.lower() not in _HOP_BY_HOP
        }
        params = {k: v for k, v in request.params.items() if k != 'proxy_path'}

        _logger.info('Proxy: %s %s → %s', method, proxy_path, upstream_url)
        return _forward(method, upstream_url, params=params, body=body, headers=headers)
