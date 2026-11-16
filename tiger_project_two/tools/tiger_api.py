"""JSON-2 calls to the client's test server; URL and key come from ~/.config/gp_rec/keys, never from code."""
import json, os, urllib.request, urllib.error
keys = dict(l.strip().split('=', 1) for l in open(os.path.expanduser('~/.config/gp_rec/keys')) if '=' in l)
URL, KEY = keys['TIGER_TESTING_URL'], keys['TIGER_TESTING_KEY']


def call(model, method, **kw):
    req = urllib.request.Request('%s/json/2/%s/%s' % (URL, model, method), json.dumps(kw).encode(),
                                 {'Content-Type': 'application/json', 'Authorization': 'bearer ' + KEY})
    try:
        return json.load(urllib.request.urlopen(req, timeout=300))
    except urllib.error.HTTPError as e:
        raise SystemExit('%s %s' % (e.code, e.read()[:800]))
