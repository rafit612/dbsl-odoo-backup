import json

from odoo.tests import TransactionCase, tagged

from .common import McpFixture


@tagged('post_install', '-at_install')
class TestAudit(McpFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.partner_rule.write({'allow_create': True, 'allow_write': True})
        cls.Log = cls.env['dotbd.mcp.log'].sudo()

    def last(self):
        return self.Log.search([], limit=1)

    def test_success_logged_without_values(self):
        self.call('update_records', model='res.partner', ids=[self.partner.id], values={'city': 'SECRET-CITY'})
        row = self.last()
        self.assertEqual((row.status, row.tool, row.model_name, row.user_id), ('ok', 'update_records', 'res.partner', self.mcp_user))
        self.assertEqual(json.loads(row.record_ids), [self.partner.id])
        self.assertIn('values', row.argument_names)
        self.assertFalse(row.old_values or row.new_values)
        self.assertNotIn('SECRET-CITY', ''.join(str(row[f] or '') for f in ('argument_names', 'record_ids', 'error')))

    def test_denied_and_error_logged(self):
        self.call('search_records', model='res.currency')
        self.assertEqual(self.last().status, 'denied')
        self.call('create_records', model='res.partner', records=[{'email': 'no name'}])
        self.assertEqual(self.last().status, 'error')

    def test_failed_write_rolls_back_but_log_remains(self):
        city = self.partner.city
        self.call('update_records', model='res.partner', ids=[self.partner.id], values={'city': 'X', 'parent_id': 99999999})
        self.env.invalidate_all()
        self.assertEqual(self.partner.city, city)
        self.assertEqual(self.last().status, 'error')

    def test_log_values_setting(self):
        self.env['ir.config_parameter'].sudo().set_param('dotbd_mcp_server.log_values', 'True')
        self.partner.city = 'Old'
        self.call('update_records', model='res.partner', ids=[self.partner.id], values={'city': 'New'})
        row = self.last()
        self.assertEqual(json.loads(row.old_values)[0]['city'], 'Old')
        self.assertEqual(json.loads(row.new_values)['city'], 'New')

    def test_log_values_masks_sensitive(self):
        self.assertEqual(self.env['dotbd.mcp.server']._masked_values({'user_password': 'hunter2', 'name': 'x'}),
                         {'user_password': '***', 'name': 'x'})

    def test_user_cannot_read_or_write_log(self):
        self.call('whoami')
        self.assertFalse(self.env['dotbd.mcp.log'].with_user(self.mcp_user).has_access('read'))
        self.assertFalse(self.env['dotbd.mcp.log'].with_user(self.mcp_user).has_access('write'))

    def test_admin_cannot_edit_log(self):
        admin = self.env.ref('base.user_admin')
        self.assertTrue(self.env['dotbd.mcp.log'].with_user(admin).has_access('read'))
        self.assertFalse(self.env['dotbd.mcp.log'].with_user(admin).has_access('write'))

    def test_cleanup_respects_retention(self):
        row = self.Log.create({'tool': 'old', 'status': 'ok'})
        self.env.cr.execute("UPDATE dotbd_mcp_log SET create_date = now() - interval '200 days' WHERE id = %s", (row.id,))
        self.Log.invalidate_model()
        self.Log._cron_cleanup()
        self.assertFalse(row.exists())
