"""Side-effect-free helpers for the dry runs: Odoo JSON-RPC as admin, plus the
psql / wp-cli / wait helpers from live_common."""
import http.cookiejar, json, sys, urllib.request
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec')
from live_common import sql, wp_eval as wp, wait_until  # noqa: E402,F401

ODOO = 'http://localhost:8080'
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
_logged = []


def rpc(url, params):
    req = urllib.request.Request(ODOO + url, json.dumps({'jsonrpc': '2.0', 'params': params}).encode(),
                                 {'Content-Type': 'application/json'})
    r = json.load(_op.open(req, timeout=120))
    if r.get('error'):
        raise RuntimeError(json.dumps(r['error'])[:1500])
    return r.get('result')


def kw(model, method, args, **kwargs):
    if not _logged:
        rpc('/web/session/authenticate', {'db': __import__('os').environ.get('ODOO_DB', 'woo_live_test'), 'login': 'admin', 'password': 'admin'})
        _logged.append(1)
    return rpc('/web/dataset/call_kw', {'model': model, 'method': method, 'args': args, 'kwargs': kwargs})
