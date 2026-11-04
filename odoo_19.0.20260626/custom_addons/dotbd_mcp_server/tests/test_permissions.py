"""A connected user gets exactly their Odoo rights, never more: admin, normal and limited alike."""
import json
from unittest.mock import patch

from odoo import api
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tests.common import new_test_user

from ..core.tool import mcp_tool
from .common import McpFixture

NO_ARGS = {'type': 'object', 'properties': {}, 'additionalProperties': False}


class Levels(McpFixture):

    @classmethod
    def _setup_levels(cls):
        cls._setup_mcp()
        cls.partner_rule.write({'allow_create': True, 'allow_write': True, 'allow_unlink': True})
        groups = 'dotbd_mcp_server.group_mcp_user'
        cls.admin_user = new_test_user(cls.env, login='lvl_admin', groups='base.group_user,base.group_system,' + groups)
        cls.normal_user = new_test_user(cls.env, login='lvl_normal', groups='base.group_user,base.group_partner_manager,' + groups)
        cls.limited_user = new_test_user(cls.env, login='lvl_limited', groups='base.group_user,' + groups)
        cls.admin_server = cls.env['dotbd.mcp.server'].with_user(cls.admin_user)
        cls.normal_server = cls.env['dotbd.mcp.server'].with_user(cls.normal_user)
        cls.limited_server = cls.env['dotbd.mcp.server'].with_user(cls.limited_user)


@tagged('post_install', '-at_install')
class TestLevels(Levels, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_levels()

    def test_limited_user_cannot_do_what_odoo_refuses(self):
        """The MCP rule allows all of it. Odoo refuses this user, so MCP must refuse too."""
        self.assertFalse(self.env['res.partner'].with_user(self.limited_user).has_access('create'))
        server = self.limited_server
        self.assertRefused('create_records', None, server=server, model='res.partner', records=[{'name': 'x'}])
        self.assertRefused('update_records', None, server=server, model='res.partner', ids=[self.partner.id], values={'name': 'x'})
        self.assertRefused('delete_records', None, server=server, model='res.partner', ids=[self.partner.id])
        self.assertEqual(self.partner.name, 'Acme MCP')
        self.assertTrue(self.partner.exists())
        is_error, _data = self.call('read_records', server=server, model='res.partner', ids=[self.partner.id])
        self.assertFalse(is_error)

    def test_normal_user_can_do_what_odoo_allows(self):
        is_error, data = self.call('create_records', server=self.normal_server, model='res.partner', records=[{'name': 'Made'}])
        self.assertFalse(is_error, data)
        self.assertEqual(self.env['res.partner'].browse(data['created'][0]['id']).create_uid, self.normal_user)

    def test_admin_level_still_stops_at_the_mcp_rules(self):
        self.partner_rule.allow_unlink = False
        server = self.admin_server
        self.assertRefused('delete_records', 'not allowed', server=server, model='res.partner', ids=[self.partner.id])
        for model in ('ir.config_parameter', 'res.groups', 'ir.module.module', 'res.users.apikeys', 'ir.cron', 'ir.ui.view', 'dotbd.mcp.model'):
            self.assertRefused('search_records', 'can never', server=server, model=model)
        self.assertRefused('search_records', 'not exposed', server=server, model='res.company')

    def test_admin_level_cannot_change_users_or_groups(self):
        self.expose('res.users')
        for values in ({'name': 'x'}, {'group_ids': [self.env.ref('base.group_system').id]}, {'role': 'group_system'}, {'password': 'x'}):
            self.assertRefused('update_records', None, server=self.admin_server, model='res.users', ids=[self.limited_user.id], values=values)
        self.assertFalse(self.limited_user.has_group('base.group_system'))

    def test_tools_never_run_as_superuser(self):
        for server in (self.admin_server, self.normal_server, self.limited_server):
            self.assertFalse(server.env.su)
            _is_error, data = self.call('whoami', server=server)
            self.assertEqual(data['user_id'], server.env.uid)

    def test_who_may_connect(self):
        server = self.env['dotbd.mcp.server']
        for user in (self.admin_user, self.normal_user, self.limited_user):
            self.assertTrue(server._may_connect(user), user.login)
        portal = new_test_user(self.env, login='lvl_portal', groups='base.group_portal')
        public = new_test_user(self.env, login='lvl_public', groups='base.group_public')
        outsider = new_test_user(self.env, login='lvl_outside', groups='base.group_user')
        for user in (portal, public, outsider, self.env.ref('base.user_root')):
            self.assertFalse(server._may_connect(user), user.login)

    def test_mcp_group_adds_no_other_rights(self):
        group = self.env.ref('dotbd_mcp_server.group_mcp_user')
        self.assertFalse(group.implied_ids, 'being allowed to connect must grant nothing else')

    def test_private_method_refused(self):
        """Odoo closes @api.private methods to its API, and call_method must follow that."""
        Partner = type(self.env['res.partner'])
        with patch.object(Partner, 'closed_action', api.private(lambda self: True), create=True):
            self.assertFalse(self.env['dotbd.mcp.model']._is_business_method('res.partner', 'closed_action'))
        with patch.object(Partner, 'open_action', lambda self: True, create=True):
            self.assertTrue(self.env['dotbd.mcp.model']._is_business_method('res.partner', 'open_action'))


@tagged('post_install', '-at_install')
class TestRecordRules(Levels, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_levels()
        cls.mine = cls.env['res.partner'].create({'name': 'RuleVisible', 'function': 'mine'})
        cls.hidden = cls.env['res.partner'].create({'name': 'RuleHidden', 'function': 'secret'})
        group = cls.env['res.groups'].create({'name': 'Rule test', 'user_ids': [(4, cls.normal_user.id)]})
        cls.env['ir.rule'].create({
            'name': 'mcp test: hide one partner', 'model_id': cls.env['ir.model']._get_id('res.partner'),
            'domain_force': str([('id', '!=', cls.hidden.id)]), 'groups': [(4, group.id)]})

    def test_hidden_record_stays_hidden(self):
        server = self.normal_server
        _err, data = self.call('search_records', server=server, model='res.partner', domain=[['name', 'like', 'Rule']])
        self.assertEqual([row['id'] for row in data['records']], [self.mine.id])
        self.assertEqual(data['total'], 1)
        _err, data = self.call('count_records', server=server, model='res.partner', domain=[['name', '=', 'RuleHidden']])
        self.assertEqual(data['count'], 0)
        _err, data = self.call('name_search', server=server, model='res.partner', name='RuleHidden')
        self.assertEqual(data['results'], [])
        _err, data = self.call('search', server=server, query='RuleHidden')
        self.assertEqual(data['results'], [])
        _err, data = self.call('aggregate_records', server=server, model='res.partner', domain=[['id', '=', self.hidden.id]])
        self.assertEqual(data['groups'][0]['__count'], 0)

    def test_hidden_record_cannot_be_touched(self):
        server = self.normal_server
        ids = [self.hidden.id]
        self.assertRefused('read_records', None, server=server, model='res.partner', ids=ids, fields=['name'])
        self.assertRefused('fetch', None, server=server, id='res.partner:%s' % self.hidden.id)
        self.assertRefused('update_records', None, server=server, model='res.partner', ids=ids, values={'name': 'x'})
        self.assertRefused('delete_records', None, server=server, model='res.partner', ids=ids)
        self.assertRefused('list_messages', None, server=server, model='res.partner', id=self.hidden.id)
        self.assertRefused('list_attachments', None, server=server, model='res.partner', id=self.hidden.id)
        self.assertRefused('post_message', None, server=server, model='res.partner', id=self.hidden.id, body='x')
        self.assertRefused('upload_attachment', None, server=server, model='res.partner', id=self.hidden.id, name='a.txt', data='eA==')
        self.assertEqual(self.hidden.name, 'RuleHidden')

    def test_hidden_record_attachment_stays_hidden(self):
        attachment = self.env['ir.attachment'].create({'name': 'hidden.txt', 'raw': b'secret', 'res_model': 'res.partner', 'res_id': self.hidden.id})
        self.assertRefused('read_attachment', None, server=self.normal_server, id=attachment.id)

    def test_rule_does_not_limit_other_users(self):
        _err, data = self.call('read_records', server=self.limited_server, model='res.partner', ids=[self.hidden.id], fields=['name'])
        self.assertEqual(data['records'][0]['name'], 'RuleHidden')


@tagged('post_install', '-at_install')
class TestCompanies(Levels, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_levels()
        cls.other = cls.env['res.company'].create({'name': 'Other Company MCP'})
        cls.foreign = cls.env['res.partner'].create({'name': 'Foreign Partner', 'company_id': cls.other.id})

    def test_other_company_refused(self):
        self.assertRefused('search_records', 'not allowed', server=self.normal_server, model='res.partner', company_id=self.other.id)
        self.assertRefused('read_records', None, server=self.normal_server, model='res.partner', ids=[self.foreign.id], fields=['name'])
        _err, data = self.call('count_records', server=self.normal_server, model='res.partner', domain=[['id', '=', self.foreign.id]])
        self.assertEqual(data['count'], 0)
        _err, data = self.call('list_companies', server=self.normal_server)
        self.assertNotIn(self.other.id, [row['id'] for row in data['companies']])

    def test_member_of_both_companies_can_choose(self):
        self.normal_user.write({'company_ids': [(4, self.other.id)]})
        _err, data = self.call('count_records', server=self.normal_server, model='res.partner',
                               domain=[['id', '=', self.foreign.id]], company_id=self.other.id)
        self.assertEqual(data['count'], 1)


@tagged('post_install', '-at_install')
class TestFieldLimits(Levels, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_levels()
        cls.user_rule = cls.expose('res.users')

    def _group_field(self):
        """A readable-looking res.users field that Odoo keeps for system administrators."""
        for name, field in self.env['res.users']._fields.items():
            if field.groups == 'base.group_system' and field.type in ('char', 'text', 'integer', 'datetime', 'boolean') and field.store \
                    and not self.env['dotbd.mcp.server']._rule('res.users').field_visible(name) is False:
                return name
        return None

    def test_field_limited_by_group(self):
        name = self._group_field()
        if not name:
            self.skipTest('no suitable field on res.users')
        server = self.normal_server
        self.assertRefused('search_records', 'not accessible', server=server, model='res.users', domain=[[name, '!=', False]])
        self.assertRefused('search_records', 'not accessible', server=server, model='res.users', fields=[name])
        self.assertRefused('search_records', 'not accessible', server=server, model='res.users', order=name)
        self.assertRefused('aggregate_records', 'not accessible', server=server, model='res.users', group_by=[name])
        _err, data = self.call('describe_model', server=server, model='res.users')
        self.assertNotIn(name, [row['name'] for row in data['fields']])
        is_error, text = self.call('count_records', server=self.admin_server, model='res.users', domain=[[name, '!=', False]])
        self.assertFalse(is_error, text)

    def test_path_that_skips_record_rules_refused(self):
        """res.users.partner_id skips res.partner's rules, so this filter could test hidden contacts."""
        self.assertTrue(self.env['res.users']._fields['partner_id'].bypass_search_access)
        self.assertRefused('count_records', 'cannot be used in a path', server=self.normal_server, model='res.users',
                           domain=[['partner_id.function', '=', 'secret']])
        self.assertRefused('count_records', 'record ids', server=self.normal_server, model='res.users',
                           domain=[['partner_id', 'ilike', 'secret']])
        is_error, text = self.call('count_records', server=self.normal_server, model='res.users', domain=[['partner_id', '=', self.partner.id]])
        self.assertFalse(is_error, text)


@tagged('post_install', '-at_install')
class TestLevelsOverHttp(Levels, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_levels()

    def _key(self, user):
        return self.env['res.users.apikeys'].with_user(user).sudo()._generate('mcp', 'level test', None)

    def post(self, key, method='tools/list', params=None):
        return self.url_open('/dotbd/mcp', data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}),
                             headers={'Content-Type': 'application/json', 'Authorization': 'Bearer %s' % key}, allow_redirects=False)

    def test_each_level_runs_as_itself_without_superuser(self):
        Server = type(self.env['dotbd.mcp.server'])

        @mcp_tool('probe_env', 'test only', NO_ARGS, read_only=True)
        def tool_probe_env(self):
            return {'uid': self.env.uid, 'su': self.env.su}

        with patch.object(Server, 'tool_probe_env', tool_probe_env, create=True):
            for user in (self.admin_user, self.normal_user, self.limited_user):
                body = self.post(self._key(user), 'tools/call', {'name': 'probe_env', 'arguments': {}}).json()
                self.assertEqual(json.loads(body['result']['content'][0]['text']), {'uid': user.id, 'su': False}, user.login)

    def test_user_outside_the_group_refused(self):
        outsider = new_test_user(self.env, login='lvl_out_http', groups='base.group_user')
        self.assertEqual(self.post(self._key(outsider)).status_code, 403)

    def test_portal_user_refused(self):
        portal = new_test_user(self.env, login='lvl_portal_http', groups='base.group_portal')
        self.assertEqual(self.post(self._key(portal)).status_code, 403)

    def test_superuser_key_refused(self):
        # OdooBot is archived, so Odoo refuses its key first. _may_connect would refuse it even if it were active.
        self.assertIn(self.post(self._key(self.env.ref('base.user_root'))).status_code, (401, 403))

    def test_removing_the_group_works_at_once(self):
        key = self._key(self.limited_user)
        self.assertEqual(self.post(key).status_code, 200)
        self.env.ref('dotbd_mcp_server.group_mcp_user').write({'user_ids': [(3, self.limited_user.id)]})
        self.assertEqual(self.post(key).status_code, 403)

    def test_removing_odoo_rights_works_at_once(self):
        key = self._key(self.normal_user)
        call = {'name': 'create_records', 'arguments': {'model': 'res.partner', 'records': [{'name': 'Allowed'}]}}
        self.assertFalse(self.post(key, 'tools/call', call).json()['result']['isError'])
        self.env.ref('base.group_partner_manager').write({'user_ids': [(3, self.normal_user.id)]})
        self.assertTrue(self.post(key, 'tools/call', call).json()['result']['isError'])
