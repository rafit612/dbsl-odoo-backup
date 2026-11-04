"""AI Access on the user form can only narrow access, and new modules start with no access."""
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from .common import McpFixture


@tagged('post_install', '-at_install')
class TestUserAccess(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.partner_rule.write({'allow_create': True, 'allow_write': True, 'allow_unlink': True})
        cls.user = cls.mcp_user.sudo()
        cls.client = cls.env['dotbd.mcp.oauth.client'].sudo().create({
            'client_id': 'access-test', 'client_name': 'App', 'redirect_uris': 'https://client.example/cb'})

    def _restrict(self, level, default='none'):
        self.user.write({'mcp_access_mode': 'restricted', 'mcp_default_level': default})
        line = self.user.mcp_module_line_ids.filtered(lambda rec: rec.module_name == 'base')
        line.level = level

    def test_default_changes_nothing(self):
        self.assertEqual(self.user.mcp_access_mode, 'allowed')
        self.assertFalse(self.call('create_records', model='res.partner', records=[{'name': 'x'}])[0])

    def test_blocked_refuses_everything(self):
        self.user.mcp_access_mode = 'blocked'
        self.assertFalse(self.env['dotbd.mcp.server']._may_connect(self.user))
        self.assertRefused('search_records', 'AI access', model='res.partner')
        self.assertEqual(self.call('list_models')[1]['models'], [])
        self.assertEqual(self.call('search', query='Acme')[1]['results'], [])

    def test_no_access_level(self):
        self._restrict('none')
        self.assertRefused('search_records', 'AI access', model='res.partner')
        self.assertRefused('fetch', 'AI access', id='res.partner:%s' % self.partner.id)
        self.assertEqual(self.call('list_models')[1]['models'], [])
        self.assertEqual(self.call('search', query='Acme')[1]['results'], [])

    def test_read_level(self):
        self._restrict('read')
        self.assertFalse(self.call('search_records', model='res.partner')[0])
        self.assertRefused('create_records', 'AI access', model='res.partner', records=[{'name': 'x'}])
        self.assertRefused('update_records', 'AI access', model='res.partner', ids=[self.partner.id], values={'name': 'x'})
        self.assertRefused('post_message', 'AI access', model='res.partner', id=self.partner.id, body='x')
        self.assertRefused('upload_attachment', 'AI access', model='res.partner', id=self.partner.id, name='a.txt', data='eA==')
        self.assertEqual(self.call('list_models')[1]['models'][0]['operations'], ['read'])

    def test_write_level_cannot_delete(self):
        self._restrict('write')
        self.assertFalse(self.call('update_records', model='res.partner', ids=[self.partner.id], values={'name': 'New'})[0])
        self.assertRefused('delete_records', 'AI access', model='res.partner', ids=[self.partner.id])
        self.assertTrue(self.partner.exists())

    def test_full_level_still_needs_odoo_rights(self):
        """The table says full, but this person has no Odoo right to change contacts."""
        self.env.ref('base.group_partner_manager').write({'user_ids': [(3, self.user.id)]})
        self._restrict('full')
        self.assertRefused('create_records', None, model='res.partner', records=[{'name': 'x'}])

    def test_full_level_still_needs_the_mcp_rule(self):
        self.partner_rule.allow_unlink = False
        self._restrict('full')
        self.assertRefused('delete_records', 'not allowed', model='res.partner', ids=[self.partner.id])

    def test_level_cannot_open_blocked_models(self):
        self._restrict('full', default='full')
        self.assertRefused('search_records', 'can never', model='ir.config_parameter')

    def test_blocked_model_beats_every_level(self):
        self._restrict('full', default='full')
        self.user.mcp_blocked_model_ids = [(6, 0, self.env['ir.model']._get('res.partner').ids)]
        self.assertRefused('search_records', 'AI access', model='res.partner')

    def test_blocked_model_while_allowed(self):
        self.user.mcp_blocked_model_ids = [(6, 0, self.env['ir.model']._get('res.partner').ids)]
        self.assertRefused('search_records', 'AI access', model='res.partner')

    def test_path_through_a_blocked_model_refused(self):
        self.expose('res.country')
        self.assertFalse(self.call('count_records', model='res.partner', domain=[['country_id.code', '=', 'BD']])[0])
        self.user.mcp_blocked_model_ids = [(6, 0, self.env['ir.model']._get('res.country').ids)]
        self.assertRefused('count_records', 'not accessible', model='res.partner', domain=[['country_id.code', '=', 'BD']])

    def test_child_rows_follow_their_own_level(self):
        self.expose('res.partner.bank', allow_write=True, allow_unlink=True)
        bank = self.env['res.partner.bank'].create({'partner_id': self.partner.id, 'account_number': 'LEVEL-1'})
        self.user.mcp_blocked_model_ids = [(6, 0, self.env['ir.model']._get('res.partner.bank').ids)]
        self.assertRefused('update_records', 'not accessible', model='res.partner', ids=[self.partner.id], values={'bank_ids': []})
        self.assertTrue(bank.exists())

    def test_custom_tool_follows_the_level(self):
        action = self.env['ir.actions.server'].create({
            'name': 'Test', 'model_id': self.env['ir.model']._get_id('res.partner'), 'state': 'code', 'code': "action = {'done': 1}"})
        self.env['dotbd.mcp.custom.tool'].create({
            'name': 'custom_level', 'description': 'd', 'action_id': action.id, 'group_ids': [(6, 0, self.env.ref('dotbd_mcp_server.group_mcp_user').ids)]})
        self.assertIn('custom_level', [tool['name'] for tool in self.server._list_tools()])
        self._restrict('read')
        self.assertNotIn('custom_level', [tool['name'] for tool in self.server._list_tools()])
        self.assertRefused('custom_level', 'Unknown tool')

    def test_block_app_and_api_keys(self):
        self.assertTrue(self.user._mcp_client_allowed(self.client))
        self.assertTrue(self.user._mcp_client_allowed(self.client.browse()))
        self.user.mcp_blocked_client_ids = [(6, 0, self.client.ids)]
        self.assertFalse(self.user._mcp_client_allowed(self.client))
        self.user.mcp_allow_api_keys = False
        self.assertFalse(self.user._mcp_client_allowed(self.client.browse()))

    def test_future_module_starts_with_no_access(self):
        self._restrict('full')
        self.assertEqual(self.user._mcp_level('res.partner'), 'full')
        with patch.object(type(self.env['res.partner']), '_original_module', 'not_installed_yet'):
            self.assertEqual(self.user._mcp_level('res.partner'), 'none')
            self.assertRefused('search_records', 'AI access', model='res.partner')

    def test_future_module_follows_the_default(self):
        self._restrict('none', default='read')
        with patch.object(type(self.env['res.partner']), '_original_module', 'not_installed_yet'):
            self.assertEqual(self.user._mcp_level('res.partner'), 'read')

    def test_table_keeps_choices_and_finds_new_modules(self):
        self._restrict('read')
        line = self.user.mcp_module_line_ids.filtered(lambda rec: rec.module_name == 'mail')
        line.unlink()
        self.user._mcp_sync_modules()
        self.assertEqual(self.user.mcp_module_line_ids.filtered(lambda rec: rec.module_name == 'base').level, 'read')
        self.assertTrue(self.user.mcp_module_line_ids.filtered(lambda rec: rec.module_name == 'mail'))

    def test_table_skips_modules_with_only_blocked_models(self):
        self.user.mcp_access_mode = 'restricted'
        self.assertFalse(self.user.mcp_module_line_ids.filtered(lambda rec: rec.module_name == 'dotbd_mcp_server'))

    def test_set_all_levels(self):
        self.env.ref('dotbd_mcp_server.group_mcp_admin').write({'user_ids': [(4, self.env.user.id)]})
        self.user.mcp_access_mode = 'restricted'
        self.user.with_context(mcp_level='read').action_mcp_set_all_levels()
        self.assertEqual(set(self.user.mcp_module_line_ids.mapped('level')), {'read'})

    def test_user_cannot_lift_their_own_restriction(self):
        self._restrict('none')
        me = self.user.with_user(self.user)
        with self.assertRaises(AccessError):
            me.write({'mcp_access_mode': 'allowed'})
        with self.assertRaises(AccessError):
            self.env['dotbd.mcp.user.module'].with_user(self.user).search([])
        with self.assertRaises(AccessError):
            me.read(['mcp_access_mode'])
        with self.assertRaises(UserError):
            me.with_context(mcp_level='full').action_mcp_set_all_levels()
        self.assertEqual(self.user.mcp_access_mode, 'restricted')

    def test_settings_are_hidden_from_tools(self):
        self.user.write({'mcp_blocked_model_ids': [(6, 0, self.env['ir.model']._get('res.country').ids)]})
        self.expose('res.users')
        _err, data = self.call('describe_model', model='res.users')
        self.assertFalse([row['name'] for row in data['fields'] if row['name'].startswith('mcp_')])
