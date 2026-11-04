from odoo.tests import TransactionCase, new_test_user, tagged

from .common import McpFixture


@tagged('post_install', '-at_install')
class TestScreens(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.mcp_admin = new_test_user(cls.env, login='mcp_admin', groups='base.group_user,dotbd_mcp_server.group_mcp_admin')
        cls.plain = new_test_user(cls.env, login='mcp_plain_ui', groups='base.group_user')

    def test_profile_screen_works_with_and_without_group(self):
        view = self.env.ref('base.view_users_form_simple_modif')
        for user, expected in ((self.mcp_user, True), (self.plain, False)):
            arch = self.env['res.users'].with_user(user).get_view(view.id)['arch']
            self.assertEqual('action_mcp_generate_key' in arch, expected, user.login)

    def test_key_wizard_makes_mcp_scoped_key(self):
        wizard = self.env['res.users.apikeys.description'].with_user(self.mcp_user).create({
            'name': 'AI', 'duration': '30', 'mcp_key': True,
        })
        key = wizard._make_mcp_key()
        self.assertEqual(self.env['res.users.apikeys'].sudo()._check_credentials(scope='mcp', key=key), self.mcp_user.id)
        self.assertFalse(self.env['res.users.apikeys'].sudo()._check_credentials(scope='rpc', key=key))

    def test_connection_test_screen(self):
        record = self.env['dotbd.mcp.connection.test'].with_user(self.mcp_admin).create({})
        self.assertIn('/dotbd/mcp', record.endpoint)
        self.assertIn('MCP server is turned on', record.report)
        self.assertIn('Bearer YOUR_MCP_KEY', record.json_config)

    def test_setup_wizard_is_read_only_and_works_for_mcp_admin(self):
        self.env['ir.config_parameter'].sudo().set_param('dotbd_mcp_server.enabled', 'False')
        wizard = self.env['dotbd.mcp.setup.wizard'].with_user(self.mcp_admin).create({
            'preset': 'contacts', 'user_ids': [(6, 0, self.plain.ids)],
        })
        wizard.action_apply()
        rule = self.env['dotbd.mcp.model'].search([('model_name', '=', 'res.country')])
        self.assertEqual((rule.allow_read, rule.allow_create, rule.allow_write, rule.allow_unlink, rule.allow_method),
                         (True, False, False, False, False))
        self.assertTrue(self.plain.has_group('dotbd_mcp_server.group_mcp_user'))
        self.assertTrue(self.env['dotbd.mcp.server']._is_enabled())
        self.assertFalse(self.plain.has_group('base.group_system'))

    def test_tool_tester_goes_through_the_gate(self):
        tester = self.env['dotbd.mcp.tool.tester'].with_user(self.mcp_user).create({
            'tool': 'search_records', 'arguments': '{"model": "res.currency"}'})
        tester.action_run()
        self.assertTrue(tester.is_error)
        self.assertIn('not exposed', tester.result)

    def test_settings_round_trip_keeps_false_and_zero(self):
        settings = self.env['res.config.settings'].create({
            'mcp_enabled': True, 'mcp_oauth_enabled': False, 'mcp_rate_limit': 0, 'mcp_log_values': True, 'mcp_log_retention_days': 0})
        settings.execute()
        values = self.env['res.config.settings'].get_values()
        self.assertTrue(values['mcp_enabled'])
        self.assertFalse(values['mcp_oauth_enabled'])
        self.assertEqual(values['mcp_rate_limit'], 0)
        self.assertEqual(values['mcp_log_retention_days'], 0)
        self.assertFalse(self.env['dotbd.mcp.server']._param_bool('oauth_enabled', True))
        self.assertEqual(self.env['dotbd.mcp.server']._param_int('rate_limit', 120), 0)
