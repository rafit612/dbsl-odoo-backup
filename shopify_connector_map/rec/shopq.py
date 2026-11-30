"""Tiny Shopify GraphQL helper for exploring the test store: shopq.py '<query>' [json-vars]"""
import json, sys, time, urllib.request, urllib.parse, os
C = dict(l.strip().split('=', 1) for l in open(os.path.expanduser('~/Downloads/odoo/shopify-data/shopify-app-credentials.txt')) if '=' in l)
CACHE = os.path.expanduser('~/Downloads/odoo/shopify-data/.token.json')
def token():
    try:
        t = json.load(open(CACHE))
        if t['exp'] > time.time() + 300: return t['tok']
    except Exception: pass
    body = urllib.parse.urlencode({'grant_type': 'client_credentials', 'client_id': C['client_id'], 'client_secret': C['client_secret']}).encode()
    d = json.load(urllib.request.urlopen('https://%s.myshopify.com/admin/oauth/access_token' % C['shop'], body))
    fd = os.open(CACHE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, json.dumps({'tok': d['access_token'], 'exp': time.time() + d['expires_in']}).encode()); os.close(fd)
    return d['access_token']
def q(query, variables=None):
    req = urllib.request.Request('https://%s.myshopify.com/admin/api/%s/graphql.json' % (C['shop'], C['api_version']),
        json.dumps({'query': query, 'variables': variables or {}}).encode(),
        {'X-Shopify-Access-Token': token(), 'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(req))
if __name__ == '__main__':
    print(json.dumps(q(sys.argv[1], json.loads(sys.argv[2]) if len(sys.argv) > 2 else None), indent=1))
