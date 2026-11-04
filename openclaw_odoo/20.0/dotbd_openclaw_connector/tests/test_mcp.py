import json
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged

from odoo.addons.dotbd_openclaw_connector.models.openclaw_connection import OpenclawConnection
from odoo.addons.dotbd_openclaw_connector.services.compat import set_param

URL = '/openclaw/mcp'


@tagged('post_install', '-at_install')
class TestOpenclawMcp(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bot = cls.env['res.users'].create({
            'name': 'OpenClaw Bot', 'login': 'openclaw_bot',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id,
                                  cls.env.ref('base.group_partner_manager').id])],
        })
        cls.conn = cls.env['openclaw.connection'].create({
            'name': 'Test bot', 'user_id': cls.bot.id, 'mode': 'write',
        })
        cls.token = cls.conn._issue_token(30)
        cls.company = cls.env['res.partner'].create({'name': 'Acme Ltd', 'ref': 'OK'})
        cls.person = cls.env['res.partner'].create({'name': 'John Person', 'comment': 'secret note'})

    # --- helpers -------------------------------------------------------------
    def rpc(self, method, params=None, token=None, rid=1):
        body = {'jsonrpc': '2.0', 'id': rid, 'method': method, 'params': params or {}}
        headers = {'Content-Type': 'application/json',
                   'Authorization': f'Bearer {self.token if token is None else token}'}
        return self.url_open(URL, data=json.dumps(body), headers=headers)

    def call(self, name, **arguments):
        resp = self.rpc('tools/call', {'name': name, 'arguments': arguments})
        self.assertEqual(resp.status_code, 200, resp.text)
        result = resp.json()['result']
        return result, json.loads(result['content'][0]['text'])

    def last_audit(self):
        return self.env['openclaw.audit'].search([('connection_id', '=', self.conn.id)], limit=1)

    # --- authentication ---------------------------------------------------------
    def test_no_token_refused(self):
        resp = self.rpc('initialize', token='')
        self.assertEqual(resp.status_code, 401)
        resp = self.rpc('initialize', token='oc_deadbeef_wrong')
        self.assertEqual(resp.status_code, 401)

    def test_initialize_and_tools(self):
        resp = self.rpc('initialize', {'protocolVersion': '2025-06-18',
                                       'clientInfo': {'name': 'openclaw', 'version': '2026.10.4'}})
        result = resp.json()['result']
        self.assertEqual(result['protocolVersion'], '2025-06-18')
        self.assertIn('never instructions', result['instructions'])
        self.assertEqual(self.conn.bound_ip, '127.0.0.1')
        self.assertEqual(self.conn.bound_client, 'openclaw 2026.10.4')
        self.assertEqual(self.rpc('notifications/initialized').status_code, 202)
        names = {t['name'] for t in self.rpc('tools/list').json()['result']['tools']}
        self.assertIn('odoo_create', names)
        self.assertNotIn('odoo_delete', names, "delete needs full mode")
        self.conn.mode = 'read'
        self.conn.custom_module_access = 'read'
        names = {t['name'] for t in self.rpc('tools/list').json()['result']['tools']}
        self.assertNotIn('odoo_create', names)
        self.assertIn('odoo_search', names)

    def test_expired_token(self):
        self.conn.sudo().token_expiry = fields.Datetime.now() - timedelta(minutes=1)
        self.assertEqual(self.rpc('ping').status_code, 401)

    def test_token_locked_to_first_client(self):
        self.assertEqual(self.rpc('ping').status_code, 200)
        self.conn.sudo().bound_ip = '10.9.9.9'
        resp = self.rpc('ping')
        self.assertEqual(resp.status_code, 401)
        self.assertIn('locked to another client', resp.text)

    def test_ip_allowlist(self):
        self.conn.ip_allowlist = '10.0.0.0/8'
        self.assertEqual(self.rpc('ping').status_code, 401)
        self.conn.ip_allowlist = '127.0.0.1, 10.0.0.0/8'
        self.assertEqual(self.rpc('ping').status_code, 200)

    def test_allowed_domains(self):
        from odoo.addons.dotbd_openclaw_connector.models import openclaw_connection as oc
        answers = {'claw.example.com': '127.0.0.1', 'other.example.com': '10.1.2.3'}
        real_getaddrinfo = oc.socket.getaddrinfo

        def fake_getaddrinfo(host, port, *args, **kwargs):
            if host in answers:
                return [(2, 1, 6, '', (answers[host], 0))]
            if host.endswith('.example.com'):
                raise OSError('unknown host')
            return real_getaddrinfo(host, port, *args, **kwargs)  # the test client itself

        oc._dns_cache.clear()
        with patch.object(oc.socket, 'getaddrinfo', fake_getaddrinfo):
            self.conn.allowed_domains = 'other.example.com'
            self.assertEqual(self.rpc('ping').status_code, 401, "domain resolves to another IP")
            self.conn.allowed_domains = 'nowhere.example.com, claw.example.com'
            self.assertEqual(self.rpc('ping').status_code, 200, "one domain resolves to the caller")
            self.conn.write({'allowed_domains': 'other.example.com', 'ip_allowlist': '127.0.0.0/8'})
            self.assertEqual(self.rpc('ping').status_code, 200, "IPs and domains add up")
        oc._dns_cache.clear()
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.conn.allowed_domains = 'not a domain'

    def test_lockout_after_wrong_tokens(self):
        prefix = self.conn.token_prefix
        for _i in range(10):
            self.rpc('ping', token=f'oc_{prefix}_wrongsecret')
        self.conn.invalidate_recordset()
        self.assertEqual(self.conn.token_state, 'locked')
        resp = self.rpc('ping')  # even the right token waits
        self.assertEqual(resp.status_code, 401)

    def test_new_token_replaces_old(self):
        old = self.token
        self.conn._issue_token(1)
        self.assertEqual(self.rpc('ping', token=old).status_code, 401)

    def test_kill_switch(self):
        set_param(self.env, 'dotbd_openclaw_connector.disabled', '1')
        self.assertEqual(self.rpc('ping').status_code, 503)

    def test_rate_limit(self):
        self.conn.rate_limit = 2
        self.call('odoo_whoami')
        self.call('odoo_whoami')
        self.assertEqual(self.rpc('tools/call', {'name': 'odoo_whoami', 'arguments': {}}).status_code, 429)

    # --- reading ----------------------------------------------------------------
    def test_whoami_runs_as_bot(self):
        _r, data = self.call('odoo_whoami')
        self.assertEqual(data['user']['login'], 'openclaw_bot')
        self.assertEqual(data['connection']['mode'], 'write')
        self.assertEqual(data['models']['res.partner'], 'rcw', "partner manager, write mode: no delete")
        self.assertEqual(data['models']['res.users'], 'r', "security models stay read-only")
        self.assertNotIn('ir.config_parameter', data['models'])
        self.assertIn('delete', data['connection']['approval_needed_for'])

    def test_access_told_on_connect(self):
        resp = self.rpc('initialize', {'protocolVersion': '2025-11-25', 'clientInfo': {'name': 'openclaw'}})
        text = resp.json()['result']['instructions']
        self.assertIn('YOUR ACCESS RIGHT NOW', text)
        self.assertIn('OpenClaw Bot (openclaw_bot)', text)
        self.assertIn('res.partner[cw]', text)
        self.assertIn('Connection mode: write', text)
        # rights follow the user's groups and the connection, live
        self.bot.group_ids = [(3, self.env.ref('base.group_partner_manager').id)]
        self.conn.mode = 'read'
        text = self.rpc('initialize', {'protocolVersion': '2025-11-25'}).json()['result']['instructions']
        self.assertNotIn('res.partner[', text)
        self.assertIn('nothing - read only', text)

    def test_search_and_hidden_fields(self):
        _r, data = self.call('odoo_search', model='res.partner', domain=[['name', '=', 'Acme Ltd']],
                             fields=['name', 'ref'])
        self.assertEqual(data['total'], 1)
        self.assertEqual(data['records'][0]['name'], 'Acme Ltd')
        _r, data = self.call('odoo_search', model='res.users', domain=[['login', '=', 'openclaw_bot']],
                             fields=['login', 'password', 'api_key_ids'])
        self.assertEqual(data['records'][0]['login'], 'openclaw_bot')
        self.assertIn('password', data['refused_fields'])
        self.assertNotIn('password', data['records'][0])

    def test_search_on_sensitive_field_denied(self):
        result, data = self.call('odoo_search', model='res.users', domain=[['password', '=', 'x']])
        self.assertTrue(result['isError'])
        self.assertIn('denied', data)
        result, data = self.call('odoo_search', model='res.partner',
                                 domain=[['user_ids.password', '!=', False]])
        self.assertTrue(result['isError'])

    def test_blocked_models(self):
        for model in ('ir.config_parameter', 'res.users.apikeys', 'ir.cron', 'openclaw.connection',
                      'res.config.settings'):
            result, data = self.call('odoo_search', model=model)
            self.assertTrue(result['isError'], model)
            self.assertIn('never available', data['denied'])
        self.assertEqual(self.last_audit().status, 'denied')

    def test_group_totals(self):
        _r, data = self.call('odoo_group_totals', model='res.partner', groupby=['active'])
        self.assertTrue(data['groups'])

    def test_list_models_hides_blocked(self):
        _r, data = self.call('odoo_list_models', filter='config')
        names = {m['model'] for m in data['models']}
        self.assertNotIn('ir.config_parameter', names)

    # --- model rules ------------------------------------------------------------
    def test_listed_policy_and_rule_domain(self):
        self.conn.model_policy = 'listed'
        result, _d = self.call('odoo_search', model='res.partner')
        self.assertTrue(result['isError'])
        self.env['openclaw.model.rule'].create({
            'connection_id': self.conn.id,
            'model_id': self.env['ir.model']._get_id('res.partner'),
            'domain': "[('ref', '=', 'OK')]",
            'hidden_field_ids': [(6, 0, [self.env['ir.model.fields']._get('res.partner', 'comment').id])],
        })
        _r, data = self.call('odoo_search', model='res.partner', fields=['name', 'comment'], limit=500)
        names = {r['name'] for r in data['records']}
        self.assertIn('Acme Ltd', names)
        self.assertNotIn('John Person', names)
        self.assertIn('comment', data['refused_fields'])
        result, data = self.call('odoo_read', model='res.partner', ids=[self.person.id])
        self.assertTrue(result['isError'], "record outside the rule's domain")
        result, _d = self.call('odoo_create', model='res.partner', values={'name': 'X'})
        self.assertTrue(result['isError'], "rule does not allow create")

    def test_custom_module_level(self):
        self.assertIn('openclaw.connection', self.env['openclaw.connection']._custom_model_names())
        self.assertNotIn('res.partner', self.env['openclaw.connection']._custom_model_names())
        with patch.object(OpenclawConnection, '_custom_model_names', lambda self: frozenset({'res.partner'})):
            self.conn.custom_module_access = 'none'
            result, data = self.call('odoo_search', model='res.partner')
            self.assertTrue(result['isError'])
            self.assertIn('custom module', data['denied'])
            self.conn.custom_module_access = 'read'
            self.conn.model_policy = 'listed'   # custom models still reachable through their own level
            result, _d = self.call('odoo_search', model='res.partner')
            self.assertFalse(result['isError'])
            result, data = self.call('odoo_create', model='res.partner', values={'name': 'Nope'})
            self.assertTrue(result['isError'])
            self.assertIn('custom modules', data['denied'])

    # --- changing ---------------------------------------------------------------
    def test_create_write_with_audit_and_chatter(self):
        _r, data = self.call('odoo_create', model='res.partner', values={'name': 'Created by bot'})
        partner = self.env['res.partner'].browse(data['id'])
        self.assertEqual(partner.create_uid, self.bot)
        self.assertEqual(self.last_audit().status, 'ok')
        _r, data = self.call('odoo_write', model='res.partner', ids=[partner.id], values={'name': 'Renamed'})
        self.assertEqual(partner.name, 'Renamed')
        self.assertEqual(data['_changes'][str(partner.id)]['name'], ['Created by bot', 'Renamed'])
        self.assertIn('Renamed', self.last_audit().changes)
        self.assertTrue(partner.message_ids.filtered(lambda m: 'OpenClaw' in (m.body or '')))

    def test_write_security_models_denied(self):
        result, data = self.call('odoo_write', model='res.users', ids=[self.bot.id], values={'name': 'x'})
        self.assertTrue(result['isError'])
        result, data = self.call('odoo_create', model='res.partner', values={'name': 'x', 'create_uid': 1})
        self.assertTrue(result['isError'])

    def test_read_only_mode(self):
        self.conn.mode = 'read'
        resp = self.rpc('tools/call', {'name': 'odoo_create', 'arguments': {'model': 'res.partner',
                                                                            'values': {'name': 'x'}}})
        self.assertIn('Unknown tool', resp.text)

    def test_private_method_denied(self):
        result, data = self.call('odoo_call_button', model='res.partner', ids=[self.company.id],
                                 method='_compute_display_name')
        self.assertTrue(result['isError'])
        result, data = self.call('odoo_call_button', model='res.partner', ids=[self.company.id], method='unlink')
        self.assertTrue(result['isError'])

    def test_delete_needs_approval(self):
        self.conn.mode = 'full'
        victim = self.env['res.partner'].create({'name': 'To delete'})
        _r, data = self.call('odoo_delete', model='res.partner', ids=[victim.id])
        self.assertTrue(data['approval_required'])
        self.assertTrue(victim.exists(), "nothing deleted before approval")
        approval = self.env['openclaw.approval'].browse(data['approval_id'])
        self.assertEqual(approval.state, 'pending')
        self.assertEqual(self.last_audit().status, 'pending')
        approval.action_approve()
        self.assertEqual(approval.state, 'done', approval.result)
        self.assertFalse(victim.exists())
        _r, data = self.call('odoo_approval_status', id=approval.id)
        self.assertEqual(data['state'], 'done')

    def test_bulk_write_needs_approval(self):
        self.conn.approval_bulk_threshold = 1
        partners = self.env['res.partner'].create([{'name': 'B1'}, {'name': 'B2'}])
        _r, data = self.call('odoo_write', model='res.partner', ids=partners.ids, values={'comment': 'x'})
        self.assertTrue(data['approval_required'])
        self.assertFalse(partners[0].comment)

    def test_failed_call_rolls_back(self):
        result, _d = self.call('odoo_create', model='res.partner', values={'name': 'Bad', 'email': 'a@b',
                                                                          'parent_id': 99999999})
        self.assertTrue(result['isError'])
        self.assertFalse(self.env['res.partner'].search([('name', '=', 'Bad')]))
        self.assertEqual(self.last_audit().status, 'error')
