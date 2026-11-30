"""JSON-2 calls to the client's servers; URLs and keys come from ~/.config/gp_rec/keys, never from code.
server: 'testing' (default) or 'prod'."""
import json, os, urllib.request, urllib.error
keys = dict(l.strip().split('=', 1) for l in open(os.path.expanduser('~/.config/gp_rec/keys')) if '=' in l)
URL, KEY = keys['TIGER_TESTING_URL'], keys['TIGER_TESTING_KEY']


def call(model, method, server='testing', **kw):
    url, key = (keys['TIGER_PROD_URL'], keys['TIGER_PROD_KEY']) if server == 'prod' else (URL, KEY)
    req = urllib.request.Request('%s/json/2/%s/%s' % (url, model, method), json.dumps(kw).encode(),
                                 {'Content-Type': 'application/json', 'Authorization': 'bearer ' + key})
    try:
        return json.load(urllib.request.urlopen(req, timeout=300))
    except urllib.error.HTTPError as e:
        raise SystemExit('%s %s %s' % (server, e.code, e.read()[:800]))
