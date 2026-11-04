"""Attack a running throwaway server. Each line prints PASS or FAIL. Never point this at a real database.

Env: MCP_BASE, MCP_KEY (mina's MCP key), MCP_PASSWORD (mina), MCP_ADMIN_PASSWORD, MCP_DB.
Needs res.partner exposed for read, create and write, and delete off. Creates test contacts and a bank account.
"""
import base64, hashlib, os, re, secrets
from urllib.parse import parse_qs, urlsplit
import requests

BASE, KEY, PW, APW, DB = (os.environ[k] for k in ('MCP_BASE', 'MCP_KEY', 'MCP_PASSWORD', 'MCP_ADMIN_PASSWORD', 'MCP_DB'))
HEAD = {'Authorization': 'Bearer ' + KEY, 'Accept': 'application/json', 'MCP-Protocol-Version': '2025-06-18'}
TOKEN, AUTH, REG = (BASE + '/dotbd/oauth/' + p for p in ('token', 'authorize', 'register'))
fails = 0


def check(name, ok, detail=''):
    global fails
    fails += not ok
    print('PASS' if ok else 'FAIL', name, '' if ok else str(detail)[:200])


def rpc(method, params=None, head=HEAD):
    return requests.post(BASE + '/dotbd/mcp', headers=head, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}, timeout=60)


def tool(name, head=HEAD, **args):
    body = rpc('tools/call', {'name': name, 'arguments': args}, head).json()
    if 'error' in body:
        return True, body['error']['message']
    return body['result'].get('isError'), body['result']['content'][0]['text']


def external(login, password, model, method, args=(), kw=None):
    call = lambda service, meth, a: requests.post(BASE + '/jsonrpc', json={'jsonrpc': '2.0', 'method': 'call', 'id': 1, 'params': {'service': service, 'method': meth, 'args': a}}).json()
    uid = call('common', 'login', [DB, login, password])['result']
    return call('object', 'execute_kw', [DB, uid, password, model, method, list(args), kw or {}])


def admin(model, method, args=(), kw=None):
    answer = external('admin', APW, model, method, args, kw)
    assert 'result' in answer, answer
    return answer['result']


def refused(name, **args):
    is_error, text = tool(name, **args)
    return is_error, text


# Domains and ordering: SQL must never get through.
for leaf in (['id', 'inselect', ['SELECT id FROM res_users', []]], ['id', 'not inselect', ['SELECT 1', []]], ['id', 'ANY', [['id', '>', 0]]],
             ['country_id', 'any', [['code', '=', 'BD']]], ['user_ids.password', '!=', False], ['user_ids.group_ids', '!=', False], ['image_1920', '!=', False]):
    check('domain refused %s' % leaf[:2], refused('count_records', model='res.partner', domain=[leaf])[0])
for order in ('name; select pg_sleep(3)', 'name desc, (select 1)', 'name collate "C"', 'password'):
    check('order refused %r' % order, refused('search_records', model='res.partner', order=order, limit=1)[0])
check('aggregate injection refused', refused('aggregate_records', model='res.partner', aggregates=['id:sum); select 1'])[0])

# Delete-off cannot be walked around.
holder = admin('res.partner', 'create', [{'name': 'Bank Holder', 'is_company': True}])
bank_number = 'acc_number' if 'acc_number' in admin('res.partner.bank', 'fields_get', [[]], {'attributes': ['type']}) else 'account_number'  # renamed in 20
bank = admin('res.partner.bank', 'create', [{'partner_id': holder, bank_number: 'SEC-' + secrets.token_hex(3)}])
check('delete tool refused', refused('delete_records', model='res.partner', ids=[holder])[0])
check('one2many cannot delete a hidden model', refused('update_records', model='res.partner', ids=[holder], values={'bank_ids': []})[0]
      and admin('res.partner.bank', 'search_count', [[['id', '=', bank]]]) == 1)
check('one2many cannot steal from a hidden model', refused('create_records', model='res.partner', records=[{'name': 'T', 'bank_ids': [bank]}])[0])
check('raw commands refused', refused('update_records', model='res.partner', ids=[holder], values={'child_ids': [[0, 0, {'name': 'x'}]]})[0])

# Messages.
check('notifying comment off by default', refused('post_message', model='res.partner', id=holder, body='x', kind='comment')[0])
_err, posted = tool('post_message', model='res.partner', id=holder, body='<img src=x onerror=alert(1)>')
stored = admin('mail.message', 'search_read', [[['model', '=', 'res.partner'], ['res_id', '=', holder], ['body', 'ilike', 'onerror']]], {'fields': ['body']})
check('chatter body escaped', stored and '<img' not in stored[0]['body'], stored)

# Audit log.
count = lambda: admin('dotbd.mcp.log', 'search_count', [[]])
before = count()
rpc('resources/read', {'uri': 'odoo://res.partner/%s' % holder})
rpc('resources/read', {'uri': 'odoo://res.users/1'})
check('resource reads are logged, also refused ones', count() == before + 2, count() - before)
tool('Z' * 200000)
tool('count_records', model='Y' * 200000)
rows = admin('dotbd.mcp.log', 'search_read', [[]], {'fields': ['tool', 'model_name'], 'limit': 2})
check('client names capped in the log', all(len(r['tool'] or '') <= 128 and len(r['model_name'] or '') <= 128 for r in rows))

# External API.
login, password = 'nomcp' + secrets.token_hex(2), secrets.token_hex(16)
group = admin('ir.model.data', 'check_object_reference', ['base', 'group_user'])[1]
admin('res.users', 'create', [{'name': 'No MCP', 'login': login, 'password': password, 'group_ids': [(6, 0, [group])]}])
for method, kw in (('tool_whoami', {}), ('tool_list_models', {}), ('tool_search_records', {'model': 'res.partner', 'limit': 1})):
    check('%s not callable over the external API' % method, 'error' in external(login, password, 'dotbd.mcp.server', method, [[]], kw))

# Transport.
check('foreign Origin refused', rpc('tools/list', head=dict(HEAD, Origin='https://evil.example')).status_code == 403)
check('null Origin refused', rpc('tools/list', head=dict(HEAD, Origin='null')).status_code == 403)
plain = {'MCP-Protocol-Version': '2025-06-18'}
check('key in URL refused', requests.post(BASE + '/dotbd/mcp?access_token=' + KEY, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}, headers=plain).status_code == 401)
check('deep JSON handled', requests.post(BASE + '/dotbd/mcp', data='[' * 200000, headers=HEAD).status_code == 400)
try:
    check('large body refused', requests.post(BASE + '/dotbd/mcp', data=b' ' * (11 * 1024 * 1024), headers=HEAD).status_code == 413)
except requests.exceptions.ConnectionError:
    check('large body refused', True)  # Odoo 20 can close the connection first

# Registration.
for uri in ('https://claude.ai@evil.example/cb', 'https://claude.ai:443@evil.example/cb', 'javascript:alert(1)', 'http://evil.example/cb', 'ms-msdt:/x'):
    check('registration refuses %s' % uri, requests.post(REG, json={'client_name': 'T', 'redirect_uris': [uri]}).status_code == 400)

# OAuth.
client = requests.post(REG, json={'client_name': '<script>alert(1)</script> Claude', 'redirect_uris': ['https://good.example/cb']}).json()['client_id']
web = requests.Session()
csrf = re.search(r'csrf_token: "([^"]+)"', web.get(BASE + '/web/login').text).group(1)
web.post(BASE + '/web/login', data={'login': 'mina', 'password': PW, 'csrf_token': csrf, 'redirect': '/odoo'})
verifier = secrets.token_urlsafe(48)
challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
start = dict(client_id=client, redirect_uri='https://good.example/cb', response_type='code', code_challenge=challenge, code_challenge_method='S256', state='st', scope='mcp:read mcp:write')
for bad in ('https://good.example/cb/', 'https://good.example/cb?x=1', 'https://good.example/CB', 'http://good.example/cb', 'https://good.example.evil.com/cb', 'https://good.example@evil.com/cb', 'https://evil.com'):
    check('redirect refused %s' % bad, web.get(AUTH, params=dict(start, redirect_uri=bad), allow_redirects=False).status_code == 400)
for label, change in (('implicit', {'response_type': 'token'}), ('no PKCE', {'code_challenge': '', 'code_challenge_method': ''}), ('plain PKCE', {'code_challenge_method': 'plain', 'code_challenge': verifier})):
    location = web.get(AUTH, params=dict(start, **change), allow_redirects=False).headers.get('Location', '')
    check('%s refused' % label, 'error=' in location, location)
page = web.get(AUTH, params=start)
check('client name escaped', '<script>alert' not in page.text)
check('consent cannot be framed', page.headers.get('X-Frame-Options') == 'DENY')
check('self-registered app flagged', 'nothing about it is verified' in page.text)
token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page.text).group(1)
check('consent needs CSRF token', web.post(AUTH, data=dict(start, decision='allow'), allow_redirects=False).status_code == 400)


def code(**extra):
    answer = web.post(AUTH, data=dict(start, csrf_token=token, decision='allow', **extra), allow_redirects=False)
    return parse_qs(urlsplit(answer.headers['Location']).query)['code'][0]


def exchange(value, who=client, proof=verifier):
    return requests.post(TOKEN, data=dict(grant_type='authorization_code', code=value, client_id=who, redirect_uri=start['redirect_uri'], code_verifier=proof)).json()


bearer = lambda value: dict(HEAD, Authorization='Bearer ' + value)
live = lambda value: not tool('whoami', head=bearer(value))[0]
first = code()
check('wrong verifier refused', 'error' in exchange(first, proof='x' * 60))
check('wrong verifier burns the code', 'error' in exchange(first))
other = requests.post(REG, json={'client_name': 'O', 'redirect_uris': ['https://good.example/cb']}).json()['client_id']
check('code bound to its client', 'error' in exchange(code(), who=other))
value = code()
got = exchange(value)
check('no tick means read-only', got.get('scope') == 'mcp:read', got)
check('read-only cannot write', refused('create_records', head=bearer(got['access_token']), model='res.partner', records=[{'name': 'x'}])[0])
check('read-only sees 15 tools', len(rpc('tools/list', head=bearer(got['access_token'])).json()['result']['tools']) == 15)
check('code replay refused', 'error' in exchange(value))
check('code replay ends the token it gave', not live(got['access_token']))
got = exchange(code())
turned = requests.post(TOKEN, data=dict(grant_type='refresh_token', refresh_token=got['refresh_token'], client_id=client)).json()
check('rotation keeps the scope', turned.get('scope') == 'mcp:read')
check('rotation ends the old access token', not live(got['access_token']))
check('refresh bound to its client', 'error' in requests.post(TOKEN, data=dict(grant_type='refresh_token', refresh_token=turned['refresh_token'], client_id=other)).json())
requests.post(TOKEN, data=dict(grant_type='refresh_token', refresh_token=got['refresh_token'], client_id=client))
check('refresh replay ends the whole chain', not live(turned['access_token']))
got = exchange(code(allow_write='1'))
check('tick gives write', 'mcp:write' in got.get('scope', ''))
mina = admin('res.users', 'search', [[['login', '=', 'mina']]])
admin('res.users', 'write', [mina, {'password': secrets.token_hex(16)}])
check('password change ends connections', not live(got['access_token']))
admin('res.users', 'write', [mina, {'password': PW}])

# Outbound fetches.
for url in ('https://127.0.0.1/x', 'https://169.254.169.254/latest', 'https://[::1]/x', 'https://[::ffff:127.0.0.1]/x', 'https://2130706433/x', 'https://0x7f.1/x', 'https://localhost/x', 'http://example.com/x'):
    check('private client id refused %s' % url, requests.post(TOKEN, data=dict(grant_type='refresh_token', refresh_token='x', client_id=url)).json().get('error') == 'invalid_client')
public = os.environ.get('MCP_PUBLIC')
if public:
    probe = 'probe' + secrets.token_hex(3)
    requests.post(TOKEN, data=dict(grant_type='refresh_token', refresh_token='x', client_id=public + '/dotbd/mcp/health?' + probe))
    seen = [r for r in requests.get('http://127.0.0.1:4040/api/requests/http?limit=20').json()['requests'] if probe in r['request']['uri']]
    check('anonymous call cannot make the server fetch', not seen, seen)
    codes = {}
    for i in range(26):
        status = requests.post(public + '/dotbd/mcp', headers={'Authorization': 'Bearer bad%d' % i, 'X-Forwarded-For': '9.9.9.%d' % i, 'ngrok-skip-browser-warning': '1', **plain}, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}).status_code
        codes[status] = codes.get(status, 0) + 1
    check('login limit survives a forged X-Forwarded-For', codes.get(429), codes)
print('FAILED: %d' % fails if fails else 'ALL PASSED')
