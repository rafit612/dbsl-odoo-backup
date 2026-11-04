"""Run a real client's public metadata document through the whole OAuth exchange on a running server."""
import base64, hashlib, html, json, os, re, secrets, sys
from urllib.parse import parse_qs, urlencode, urlsplit
import httpx2
BASE, PASSWORD = os.environ['MCP_BASE'], os.environ['MCP_PASSWORD']
CLIENT, REDIRECT = sys.argv[1], sys.argv[2]
verifier = secrets.token_urlsafe(48)
challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
meta = httpx2.get(BASE + '/.well-known/oauth-authorization-server/dotbd/oauth').json()
print('advertises CIMD:', meta['client_id_metadata_document_supported'])
with httpx2.Client(follow_redirects=False, timeout=60) as web:
    csrf = re.search(r'csrf_token: "([^"]+)"', web.get(BASE + '/web/login').text).group(1)
    web.post(BASE + '/web/login', data={'login': 'mina', 'password': PASSWORD, 'csrf_token': csrf, 'redirect': '/odoo'})
    query = {'client_id': CLIENT, 'redirect_uri': REDIRECT, 'response_type': 'code', 'code_challenge': challenge,
             'code_challenge_method': 'S256', 'state': 'abc', 'scope': 'mcp:read mcp:write', 'resource': BASE + '/dotbd/mcp'}
    page = web.get(meta['authorization_endpoint'] + '?' + urlencode(query))
    print('consent page:', page.status_code, '| shows client name:', re.search(r'Connect (.*?) to Odoo', page.text).group(1) if page.status_code == 200 else page.text[:200])
    bad = web.get(meta['authorization_endpoint'] + '?' + urlencode(dict(query, redirect_uri='https://evil.example/cb')))
    print('unlisted redirect refused:', bad.status_code, 'Location' in bad.headers)
    form = {k: html.unescape(v) for k, v in re.findall(r'name="(\w+)"[^>]*?value="([^"]*)"', page.text)}
    form.update(decision='allow')
    form.pop('allow_write', None)
    answer = web.post(meta['authorization_endpoint'], data=form)
    got = {k: v[0] for k, v in parse_qs(urlsplit(answer.headers['location']).query).items()}
    print('redirect iss matches issuer:', got.get('iss') == meta['issuer'], '| state kept:', got.get('state') == 'abc')
    tokens = web.post(meta['token_endpoint'], data={'grant_type': 'authorization_code', 'code': got['code'], 'client_id': CLIENT,
                                                    'redirect_uri': REDIRECT, 'code_verifier': verifier}).json()
    print('token scope:', tokens.get('scope'), '| refresh issued:', bool(tokens.get('refresh_token')))
    who = web.post(BASE + '/dotbd/mcp', headers={'Authorization': 'Bearer ' + tokens['access_token']},
                   json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'whoami', 'arguments': {}}}).json()
    print('whoami:', json.loads(who['result']['content'][0]['text'])['login'])
