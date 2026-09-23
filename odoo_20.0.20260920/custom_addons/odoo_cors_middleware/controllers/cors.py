#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit

import logging
import functools
import threading

from werkzeug.wrappers import Response as WerkzeugResponse

from odoo import http
from odoo.http import request
try:  # Odoo 20.1 split odoo/http.py into a package
    from odoo.http.dispatcher import Dispatcher
except ImportError:  # Odoo <= 19.x
    from odoo.http import Dispatcher

try:  # Odoo <= 19.x
    from odoo.http import Root
except ImportError:
    try:
        # Odoo 20.0 split odoo/http.py into a package: the WSGI application is
        # odoo.http.router.Application and the instance lives there too, so
        # odoo.http.root no longer exists.
        from odoo.http.router import Application as Root
    except ImportError:
        # Odoo 18/19: no Root class, but the instance is still on odoo.http
        Root = type(http.root)

_logger = logging.getLogger(__name__)

# ── Default CORS header values ───────────────────────────────────────────────
CORS_ALLOW_METHODS = 'GET, POST, PUT, DELETE, OPTIONS, PATCH, HEAD'
CORS_ALLOW_HEADERS = (
    'Origin, X-Requested-With, Content-Type, Accept, Authorization, '
    'X-Odoo-CSRF-Token, X-Debug'
)
CORS_MAX_AGE = '86400'  # 24 hours

# ── Thread-safe config cache (refreshed every 60 seconds) ───────────────────
_config_cache = {'allow_all': True, 'origins': [], 'ts': 0}
_cache_lock = threading.Lock()
_CACHE_TTL = 60  # seconds


def _get_cors_origin(http_origin=None):
    """Return the Access-Control-Allow-Origin value to send.

    - allow_all=True  → echo the request Origin (not * so credentials work)
    - allow_all=False → echo origin only if it's in the allowed list
    - fallback        → allow all (fail-open during startup)
    """
    import time
    now = time.time()

    with _cache_lock:
        if now - _config_cache['ts'] > _CACHE_TTL:
            try:
                from odoo.modules.registry import Registry
                db_name = getattr(threading.current_thread(), 'dbname', None)
                if db_name:
                    registry = Registry(db_name)
                    with registry.cursor() as cr:
                        from odoo.api import Environment
                        env = Environment(cr, 1, {})
                        if 'cors.config' in env:
                            config = env['cors.config'].search([], limit=1)
                            if config:
                                _config_cache['allow_all'] = config.allow_all
                                _config_cache['origins'] = list(
                                    config.allowed_origin_ids.filtered('active').mapped('name')
                                )
                            else:
                                _config_cache['allow_all'] = True
                                _config_cache['origins'] = []
                _config_cache['ts'] = now
            except Exception:
                _config_cache['allow_all'] = True
                _config_cache['origins'] = []
                _config_cache['ts'] = now

    if _config_cache['allow_all']:
        # Echo the specific origin so Allow-Credentials:true is valid.
        # Browsers reject Allow-Origin:* + Allow-Credentials:true.
        return http_origin or '*'

    if http_origin and http_origin in _config_cache['origins']:
        return http_origin

    return ''


def _make_cors_headers(http_origin=None):
    """Build the list of CORS headers to inject."""
    origin_value = _get_cors_origin(http_origin)
    if not origin_value:
        return []
    return [
        ('Access-Control-Allow-Origin', origin_value),
        ('Access-Control-Allow-Methods', CORS_ALLOW_METHODS),
        ('Access-Control-Allow-Headers', CORS_ALLOW_HEADERS),
        ('Access-Control-Max-Age', CORS_MAX_AGE),
        ('Access-Control-Allow-Credentials', 'true'),
        ('Vary', 'Origin'),
    ]


def _add_cors_headers(response, http_origin=None):
    """Inject CORS headers into a Werkzeug response object."""
    if response is None:
        return response
    try:
        for name, value in _make_cors_headers(http_origin):
            response.headers[name] = value
    except Exception:
        pass
    return response


# ── Patch 1: Dispatcher.post_dispatch ────────────────────────────────────────
# Called for EVERY routed response (GET, POST, OPTIONS abort, errors).
# Directly sets headers on the response object — most reliable injection point.
_original_post_dispatch = Dispatcher.post_dispatch


def _cors_post_dispatch(self, response):
    _original_post_dispatch(self, response)
    try:
        origin = self.request.httprequest.headers.get('Origin', '')
        if origin:
            _add_cors_headers(response, origin)
    except Exception:
        pass


Dispatcher.post_dispatch = _cors_post_dispatch
_logger.info('CORS Middleware: patched Dispatcher.post_dispatch')


# ── Patch 2: WSGI Application.__call__ ───────────────────────────────────────
# Catches OPTIONS preflight BEFORE Odoo routing, and wraps start_response
# for any response that bypasses Dispatcher (e.g. static files, early errors).
_wsgi_method = 'dispatch' if hasattr(Root, 'dispatch') else '__call__'
_original_dispatch = getattr(Root, _wsgi_method)


@functools.wraps(_original_dispatch)
def _cors_dispatch(self, environ, start_response):
    """Wrap the WSGI entry point to add CORS headers on every response."""
    http_origin = environ.get('HTTP_ORIGIN', '')

    # Handle OPTIONS preflight before Odoo routing
    if environ.get('REQUEST_METHOD') == 'OPTIONS':
        _logger.info('CORS Middleware: OPTIONS preflight for %s (Origin: %s)',
                     environ.get('PATH_INFO', ''), http_origin)
        response = WerkzeugResponse(status=200)
        _add_cors_headers(response, http_origin)
        return response(environ, start_response)

    # Wrap start_response to catch any path that bypasses Dispatcher
    def _cors_start_response(status, headers, exc_info=None):
        cors_headers = _make_cors_headers(http_origin)
        existing_names = {h[0].lower() for h in headers}
        for name, value in cors_headers:
            if name.lower() not in existing_names:
                headers.append((name, value))
        return start_response(status, headers, exc_info)

    return _original_dispatch(self, environ, _cors_start_response)


setattr(Root, _wsgi_method, _cors_dispatch)
_logger.info('CORS Middleware: patched Root.%s', _wsgi_method)


# ── Diagnostic endpoint ───────────────────────────────────────────────────────
class CorsPreflightController(http.Controller):

    @http.route(
        '/cors/health',
        type='http',
        auth='none',
        methods=['GET', 'OPTIONS'],
        csrf=False,
    )
    def cors_health(self, **kw):
        """Returns CORS headers — use to verify the module is working."""
        response = request.make_response(
            '{"status":"ok","cors":"enabled"}',
            headers=[('Content-Type', 'application/json')],
        )
        return _add_cors_headers(response, request.httprequest.headers.get('Origin', ''))
