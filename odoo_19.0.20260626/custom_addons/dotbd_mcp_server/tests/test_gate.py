from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from .common import McpFixture


@tagged('post_install', '-at_install')
class TestGate(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()

    def test_unexposed_model_is_refused(self):
        self.assertRefused('search_records', 'not exposed', model='res.currency')

    def test_blocked_model_cannot_be_exposed(self):
        for name in ('ir.config_parameter', 'ir.actions.server', 'res.users.apikeys', 'dotbd.mcp.log'):
            with self.assertRaises(ValidationError, msg=name):
                self.expose(name)

    def test_transient_model_cannot_be_exposed(self):
        with self.assertRaises(ValidationError):
            self.expose('res.config.settings')

    def test_each_operation_needs_its_flag(self):
        self.assertRefused('create_records', "Operation 'create'", model='res.partner', records=[{'name': 'x'}])
        self.assertRefused('update_records', "Operation 'write'", model='res.partner', ids=[self.partner.id], values={'name': 'x'})
        self.assertRefused('delete_records', "Operation 'unlink'", model='res.partner', ids=[self.partner.id])
        self.assertRefused('call_method', "Operation 'method'", model='res.partner', method='address_get', ids=[self.partner.id])
        self.assertTrue(self.partner.exists())
        self.assertEqual(self.partner.name, 'Acme MCP')

    def test_read_flag_is_needed(self):
        self.partner_rule.allow_read = False
        self.assertRefused('search_records', "Operation 'read'", model='res.partner')

    def test_inactive_rule_is_no_rule(self):
        self.partner_rule.active = False
        self.assertRefused('search_records', 'not exposed', model='res.partner')

    def test_odoo_record_rules_still_apply(self):
        """Exposed through MCP is not the same as allowed in Odoo."""
        hidden = self.env['res.partner'].create({'name': 'Hidden'})
        self.env['ir.rule'].create({
            'name': 'hide one', 'model_id': self.env['ir.model']._get('res.partner').id,
            'domain_force': "[('id', '!=', %d)]" % hidden.id, 'groups': [(4, self.env.ref('base.group_user').id)],
        })
        is_error, data = self.call('search_records', model='res.partner', domain=[['id', '=', hidden.id]])
        self.assertFalse(is_error)
        self.assertEqual(data['records'], [])
        self.assertRefused('read_records', model='res.partner', ids=[hidden.id])

    def test_odoo_acl_still_applies(self):
        plain = new_test_user(self.env, login='mcp_plain', groups='base.group_user,dotbd_mcp_server.group_mcp_user')
        self.partner_rule.allow_create = True
        self.assertRefused('create_records', server=self.env['dotbd.mcp.server'].with_user(plain),
                           model='res.partner', records=[{'name': 'Nope'}])
        self.assertFalse(self.env['res.partner'].search([('name', '=', 'Nope')]))

    def test_read_only_scope_hides_and_refuses_writes(self):
        self.partner_rule.allow_create = True
        read_only = self.server.with_context(mcp_scope='mcp:read')
        names = {tool['name'] for tool in read_only._list_tools()}
        self.assertIn('search_records', names)
        for name in ('create_records', 'update_records', 'delete_records', 'call_method', 'post_message', 'upload_attachment'):
            self.assertNotIn(name, names)
        self.assertRefused('create_records', 'read-only', server=read_only, model='res.partner', records=[{'name': 'x'}])

    def test_tool_list_is_sorted(self):
        names = [tool['name'] for tool in self.server._list_tools()]
        self.assertEqual(names, sorted(names))

    def test_foreign_company_is_refused(self):
        other = self.env['res.company'].create({'name': 'Not mine'})
        self.assertRefused('search_records', 'not allowed', model='res.partner', company_id=other.id)


@tagged('post_install', '-at_install')
class TestFieldRules(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.comment = cls.env['ir.model.fields']._get('res.partner', 'comment')

    def test_deny_list_blocks_read_filter_order_group_and_write(self):
        self.partner_rule.write({'field_mode': 'deny', 'field_ids': [(6, 0, self.comment.ids)], 'allow_write': True, 'allow_create': True})
        self.assertRefused('search_records', 'comment', model='res.partner', fields=['comment'])
        self.assertRefused('search_records', 'comment', model='res.partner', domain=[['comment', 'ilike', 'x']])
        self.assertRefused('search_records', 'comment', model='res.partner', order='comment desc')
        self.assertRefused('aggregate_records', 'comment', model='res.partner', group_by=['comment'])
        self.assertRefused('update_records', 'comment', model='res.partner', ids=[self.partner.id], values={'comment': 'x'})
        self.assertRefused('create_records', 'comment', model='res.partner', records=[{'name': 'x', 'comment': 'y'}])

    def test_star_leaves_denied_fields_out(self):
        self.partner_rule.write({'field_mode': 'deny', 'field_ids': [(6, 0, self.comment.ids)]})
        is_error, data = self.call('search_records', model='res.partner', domain=[['id', '=', self.partner.id]], fields=['*'])
        self.assertFalse(is_error, data)
        self.assertNotIn('comment', data['records'][0])
        self.assertIn('email', data['records'][0])

    def test_allow_list(self):
        email = self.env['ir.model.fields']._get('res.partner', 'email')
        self.partner_rule.write({'field_mode': 'allow', 'field_ids': [(6, 0, email.ids)]})
        _err, data = self.call('read_records', model='res.partner', ids=[self.partner.id], fields=['*'])
        self.assertEqual(set(data['records'][0]) - {'url'}, {'id', 'display_name', 'email'})
        self.assertRefused('read_records', 'name', model='res.partner', ids=[self.partner.id], fields=['name'])

    def test_dotted_filter_cannot_leave_exposed_models(self):
        """A filter through a hidden model would leak values one guess at a time."""
        self.assertRefused('search_records', 'not exposed', model='res.partner', domain=[['country_id.code', '=', 'BD']])
        self.expose('res.country')
        is_error, _data = self.call('search_records', model='res.partner', domain=[['country_id.code', '=', 'BD']])
        self.assertFalse(is_error)

    def test_dotted_filter_cannot_reach_hidden_field(self):
        self.expose('res.users')
        self.assertRefused('search_records', 'cannot be used in a path', model='res.partner', domain=[['user_ids.password', '=', 'x']])

    def test_sub_domain_operators_are_refused(self):
        self.assertRefused('search_records', 'any', model='res.partner', domain=[['user_ids', 'any', [['login', '=', 'admin']]]])

    def test_sensitive_field_refused_even_by_name(self):
        self.expose('res.users')
        self.assertRefused('read_records', 'password', model='res.users', ids=[self.mcp_user.id], fields=['password'])
        is_error, data = self.call('read_records', model='res.users', ids=[self.mcp_user.id], fields=['*'])
        self.assertFalse(is_error, data)
        for row in data['records']:
            self.assertNotIn('password', row)

    def test_relation_to_blocked_model_is_hidden(self):
        """With res.users exposed, the AI must not reach groups or API keys from the side."""
        rule = self.expose('res.users')
        admin_server = self.env['dotbd.mcp.server'].with_user(self.env.ref('base.user_admin'))
        self.env.ref('dotbd_mcp_server.group_mcp_user').write({'user_ids': [(4, self.env.ref('base.user_admin').id)]})
        system = self.env.ref('base.group_system')
        self.assertRefused('update_records', 'not allowed', server=admin_server, model='res.users',
                           ids=[self.mcp_user.id], values={'group_ids': system.ids})
        self.assertFalse(self.mcp_user.has_group('base.group_system'))
        self.assertRefused('search_records', 'group_ids', server=admin_server, model='res.users', domain=[['group_ids', '=', system.id]])
        _err, data = self.call('read_records', server=admin_server, model='res.users', ids=[self.mcp_user.id], fields=['*'])
        self.assertNotIn('group_ids', data['records'][0])
        self.assertNotIn('api_key_ids', data['records'][0])
        self.assertTrue(rule)

    def test_binary_fields_not_read(self):
        self.assertRefused('read_records', model='res.partner', ids=[self.partner.id], fields=['image_1920'])
