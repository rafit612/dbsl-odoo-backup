"""JSON-RPC helper for the Shopify live-test Odoo (:8072) + the test store's credentials."""
import json, os, subprocess, urllib.request, http.cookiejar
ODOO = os.environ.get('ODOO_URL', 'http://localhost:8072')
DB = os.environ.get('ODOO_DB', 'shopify_live_test')
CREDS = dict(l.strip().split('=', 1) for l in open(os.path.expanduser(
    '~/Downloads/odoo/shopify-data/shopify-app-credentials.txt')) if '=' in l)
_jar = http.cookiejar.CookieJar()
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))
_logged = []


def rpc(path, params):
    req = urllib.request.Request(ODOO + path, json.dumps({'jsonrpc': '2.0', 'params': params}).encode(),
                                 {'Content-Type': 'application/json'})
    r = json.load(_op.open(req))
    if r.get('error'):
        raise RuntimeError(json.dumps(r['error'])[:1500])
    return r.get('result')


def kw(model, method, args, **kwargs):
    if not _logged:
        rpc('/web/session/authenticate', {'db': DB, 'login': 'admin', 'password': 'admin'})
        _logged.append(1)
    return rpc('/web/dataset/call_kw', {'model': model, 'method': method, 'args': args, 'kwargs': kwargs})


def sql(query):
    return subprocess.run(['/usr/lib/postgresql/18/bin/psql', '-h', '/tmp', '-p', '5433', '-U', 'odoo', '-d', DB,
                           '-At', '-c', query], capture_output=True, text=True).stdout.strip()


def ngrok_url():
    tunnels = json.load(urllib.request.urlopen('http://localhost:4040/api/tunnels'))['tunnels']
    return [t['public_url'] for t in tunnels if t['public_url'].startswith('https')][0]
