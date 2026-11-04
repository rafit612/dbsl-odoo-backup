"""Second audit, 2026-11-02: holes found by reading how the newer features interact."""
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user

from .common import McpFixture


@tagged('post_install', '-at_install')
class TestAuditRound2(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.partner_rule.write({'allow_create': True, 'allow_write': True})
        cls.user = cls.mcp_user.sudo()
        cls.client = cls.env['dotbd.mcp.oauth.client'].sudo().create({
            'client_id': 'https://app.example/meta.json', 'client_name': 'App', 'kind': 'cimd', 'redirect_uris': 'https://app.example/cb'})
        cls.limited = new_test_user(cls.env, login='r2_limited', groups='base.group_user,dotbd_mcp_server.group_mcp_user')
        cls.limited_server = cls.env['dotbd.mcp.server'].with_user(cls.limited)

    def test_chatter_post_needs_the_odoo_right_too(self):
        """Each model says what access its chatter needs, and a person must not get past that through AI."""
        partner = self.partner.with_user(self.limited)
        Partner = type(self.env['res.partner'])
        for needed in ('write', 'unlink'):
            with patch.object(Partner, '_mail_post_access', needed):
                self.assertFalse(partner.has_access(needed))
                self.assertRefused('post_message', None, server=self.limited_server, model='res.partner', id=self.partner.id, body='x')
        with patch.object(Partner, '_mail_post_access', 'read'):
            self.assertFalse(self.call('post_message', server=self.limited_server, model='res.partner', id=self.partner.id, body='x')[0])

    def test_blocked_model_name_does_not_leak_through_a_link(self):
        country = self.env['res.country'].search([], limit=1)
        self.partner.country_id = country
        self.user.mcp_blocked_model_ids = [(6, 0, self.env['ir.model']._get('res.country').ids)]
        self.assertRefused('read_records', None, model='res.partner', ids=[self.partner.id], fields=['country_id'])
        self.assertRefused('search_records', None, model='res.partner', domain=[['country_id', 'ilike', country.name]])
        self.assertRefused('aggregate_records', None, model='res.partner', group_by=['country_id'])
        self.assertRefused('update_records', None, model='res.partner', ids=[self.partner.id], values={'country_id': False})

    def test_cleanup_keeps_a_blocked_app(self):
        """The nightly cleanup removes apps with no connections, and with them the block on that app."""
        self.user.mcp_blocked_client_ids = [(6, 0, self.client.ids)]
        self.env.cr.execute("UPDATE dotbd_mcp_oauth_client SET create_date = now() - interval '3 days' WHERE id = %s", (self.client.id,))
        self.client.invalidate_recordset()
        self.env['dotbd.mcp.oauth.token']._cleanup()
        self.assertTrue(self.client.exists())
        self.assertIn(self.client, self.user.mcp_blocked_client_ids)

    def test_only_these_apps(self):
        """Anyone can register a new app, so blocking one can be avoided. An allow-list cannot."""
        other = self.client.create({'client_id': 'self-registered', 'client_name': 'Renamed', 'redirect_uris': 'https://x.example/cb'})
        self.user.mcp_allowed_client_ids = [(6, 0, self.client.ids)]
        self.assertTrue(self.user._mcp_client_allowed(self.client))
        self.assertFalse(self.user._mcp_client_allowed(other))

    def test_model_built_on_a_blocked_model_is_blocked(self):
        """website.page inherits ir.ui.view, so writing its arch would change a view."""
        category = type(self.env['res.partner.category'])
        self.expose('res.partner.category')
        with patch.object(category, '_inherits', {'ir.ui.view': 'view_id'}):
            self.assertRefused('search_records', 'can never', model='res.partner.category')
            self.assertRefused('update_records', None, model='res.partner', ids=[self.partner.id], values={'category_id': []})

    def test_website_models_blocked(self):
        from ..core import policy
        for name in ('website', 'website.page', 'website.menu'):
            self.assertTrue(policy.is_model_blocked(name), name)

    def test_mcp_admin_cannot_widen_a_custom_tool(self):
        """A system admin's action may use sudo, so who runs it is the system admin's decision."""
        action = self.env['ir.actions.server'].create({
            'name': 'Admin action', 'model_id': self.env['ir.model']._get_id('res.partner'), 'state': 'code', 'code': 'action = {}'})
        tool = self.env['dotbd.mcp.custom.tool'].create({
            'name': 'admin_only', 'description': 'd', 'action_id': action.id, 'group_ids': [(6, 0, self.env.ref('base.group_system').ids)]})
        mcp_admin = new_test_user(self.env, login='r2_mcp_admin', groups='base.group_user,dotbd_mcp_server.group_mcp_admin')
        everyone = self.env.ref('base.group_user')
        with self.assertRaises(ValidationError):
            tool.with_user(mcp_admin).write({'group_ids': [(6, 0, everyone.ids)]})
        with self.assertRaises(ValidationError):
            tool.with_user(mcp_admin).write({'is_readonly': True})
        with self.assertRaises(ValidationError):
            tool.with_user(mcp_admin).write({'action_id': action.copy().id})
        with self.assertRaises(ValidationError):
            tool.with_user(mcp_admin).create({'name': 'made_by_mcp_admin', 'description': 'd', 'action_id': action.id,
                                              'group_ids': [(6, 0, everyone.ids)]})
        tool.with_user(mcp_admin).write({'description': 'Allowed: this changes no access.'})
        self.assertEqual(tool.group_ids, self.env.ref('base.group_system'))

    def test_row_dumping_aggregates_refused(self):
        """array_agg returns one value per record, so one call could pull a whole table past the record limit."""
        for spec in ('id:array_agg', 'id:array_agg_distinct', 'id:recordset'):
            self.assertRefused('aggregate_records', 'not available', model='res.partner', aggregates=[spec])
        self.assertFalse(self.call('aggregate_records', model='res.partner', aggregates=['id:count', 'id:max'])[0])
