"""Drive the running server with the official MCP SDK: API key in all modes, then the SDK's full OAuth flow."""
import asyncio, json, os, re, sys
from urllib.parse import parse_qs, urlsplit
import httpx2
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.client.auth import AuthorizationCodeResult, OAuthClientProvider, TokenStorage
from mcp.shared.auth import OAuthClientMetadata

BASE = os.environ.get('MCP_BASE', 'http://localhost:8182')
PASSWORD = os.environ.get('MCP_PASSWORD', 'mina_pw_12345')
URL = BASE + '/dotbd/mcp'
KEY = open(sys.argv[1]).read().strip()
ok = True

def report(label, passed, detail=''):
    global ok
    ok = ok and passed
    print(('PASS ' if passed else 'FAIL ') + label + (' :: ' + str(detail)[:300] if detail else ''))

async def run_key(mode):
    async with httpx2.AsyncClient(headers={'Authorization': 'Bearer ' + KEY}, timeout=30) as http:
        async with Client(streamable_http_client(URL, http_client=http), mode=mode) as client:
            tools = await client.list_tools()
            names = [t.name for t in tools.tools]
            report(f'{mode}: tools/list', 'search_records' in names and names == sorted(names), f'{len(names)} tools')
            who = await client.call_tool('whoami', {})
            report(f'{mode}: whoami runs as key owner', not who.is_error and 'mina' in who.content[0].text)
            created = await client.call_tool('create_records', {'model': 'res.partner', 'records': [{'name': f'SDK {mode}'}]})
            report(f'{mode}: create_records', not created.is_error)
            found = await client.call_tool('search_records', {'model': 'res.partner', 'domain': [['name', '=', f'SDK {mode}']]})
            report(f'{mode}: search finds it', not found.is_error and json.loads(found.content[0].text)['total'] >= 1)
            denied = await client.call_tool('search_records', {'model': 'ir.config_parameter'})
            report(f'{mode}: blocked model refused', denied.is_error, denied.content[0].text)
            bad = await client.call_tool('delete_records', {'model': 'res.partner', 'ids': [1]})
            report(f'{mode}: delete off by default', bad.is_error, bad.content[0].text)
            res = await client.list_resources(); tmpl = await client.list_resource_templates(); prm = await client.list_prompts()
            report(f'{mode}: resources and prompts', len(res.resources) == 1 and len(tmpl.resource_templates) == 2 and len(prm.prompts) == 2)
            read = await client.read_resource('odoo://models')
            report(f'{mode}: read resource', 'res.partner' in read.contents[0].text)
            prompt = await client.get_prompt('find-records', {'model': 'res.partner', 'question': 'who?'})
            report(f'{mode}: get prompt', bool(prompt.messages))

class Memory(TokenStorage):
    tokens = None; info = None
    async def get_tokens(self): return self.tokens
    async def set_tokens(self, tokens): self.tokens = tokens
    async def get_client_info(self): return self.info
    async def set_client_info(self, client_info): self.info = client_info

async def run_oauth(allow_write):
    captured = {}
    async def on_redirect(url):
        async with httpx2.AsyncClient(follow_redirects=False, timeout=30) as web:
            page = await web.get(BASE + '/web/login')
            csrf = re.search(r'csrf_token: "([^"]+)"', page.text).group(1)
            await web.post(BASE + '/web/login', data={'login': 'mina', 'password': PASSWORD, 'csrf_token': csrf, 'redirect': '/odoo'})
            consent = await web.get(url)
            assert consent.status_code == 200, (consent.status_code, consent.text[:300])
            fields = dict(re.findall(r'name="(\w+)"[^>]*?value="([^"]*)"', consent.text))
            import html
            fields = {k: html.unescape(v) for k, v in fields.items()}
            fields['decision'] = 'allow'
            fields.pop('allow_write', None)
            if allow_write:
                fields['allow_write'] = '1'
            answer = await web.post(urlsplit(url).scheme + '://' + urlsplit(url).netloc + urlsplit(url).path, data=fields)
            assert answer.status_code in (302, 303), (answer.status_code, answer.text[:300])
            captured.update({k: v[0] for k, v in parse_qs(urlsplit(answer.headers['location']).query).items()})
    async def on_callback():
        return AuthorizationCodeResult(code=captured['code'], state=captured.get('state'), iss=captured.get('iss'))
    provider = OAuthClientProvider(
        URL, OAuthClientMetadata(client_name='SDK check', redirect_uris=['http://localhost:9/cb'],
                                 grant_types=['authorization_code', 'refresh_token'], response_types=['code'], token_endpoint_auth_method='none'),
        Memory(), redirect_handler=on_redirect, callback_handler=on_callback)
    async with httpx2.AsyncClient(auth=provider, timeout=30, follow_redirects=True) as http:
        async with Client(streamable_http_client(URL, http_client=http), mode='auto') as client:
            names = [t.name for t in (await client.list_tools()).tools]
            label = 'write' if allow_write else 'read-only'
            report(f'oauth {label}: SDK discovered, registered and logged in', 'search_records' in names, f'{len(names)} tools')
            report(f'oauth {label}: write tools match the consent', ('create_records' in names) == allow_write)
            who = await client.call_tool('whoami', {})
            report(f'oauth {label}: acts as the consenting user', 'mina' in who.content[0].text)

async def main():
    for mode in ('legacy', 'auto', '2026-07-28'):
        try:
            await run_key(mode)
        except Exception as exc:
            report(f'{mode}: session', False, repr(exc))
    for allow in (False, True):
        try:
            await run_oauth(allow)
        except Exception as exc:
            report(f'oauth allow_write={allow}', False, repr(exc)[:500])
asyncio.run(main())
print('ALL PASS' if ok else 'SOME FAILED')
