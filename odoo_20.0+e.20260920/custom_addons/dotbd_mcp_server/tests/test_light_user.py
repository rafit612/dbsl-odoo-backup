"""Odoo 20 light users: being allowed to connect must not raise them, and they keep light rights only."""
import json

from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user

from .common import McpFixture


@tagged('post_install', '-at_install')
class TestLightUser(McpFixture, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_mcp()
        cls.partner_rule.write({'allow_create': True, 'allow_write': True})
        cls.light = new_test_user(cls.env, login='mcp_light', groups='base.group_user,dotbd_mcp_server.group_mcp_user')
        cls.light_server = cls.env['dotbd.mcp.server'].with_user(cls.light)

    def post(self, key, method='tools/call', params=None):
        return self.url_open('/dotbd/mcp', data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}),
                             headers={'Content-Type': 'application/json', 'Authorization': 'Bearer %s' % key}, allow_redirects=False)

    def test_mcp_user_stays_light(self):
        self.assertEqual(self.light.role, 'light_user')
        self.assertFalse(self.light._is_regular())
        self.assertFalse(self.light.has_group('base.group_user_regular'))

    def test_adding_the_group_later_keeps_them_light(self):
        user = new_test_user(self.env, login='mcp_light_later', groups='base.group_user')
        self.assertEqual(user.role, 'light_user')
        self.env.ref('dotbd_mcp_server.group_mcp_user').write({'user_ids': [(4, user.id)]})
        self.assertEqual(user.role, 'light_user')
        self.assertFalse(user.has_group('base.group_user_regular'))

    def test_mcp_admin_is_not_light(self):
        self.assertFalse(self.env.ref('dotbd_mcp_server.group_mcp_admin')._is_light_groups())

    def test_light_user_may_connect(self):
        self.assertTrue(self.env['dotbd.mcp.server']._may_connect(self.light))
        key = self.env['res.users.apikeys'].with_user(self.light).sudo()._generate('mcp', 'light', None)
        body = self.post(key, params={'name': 'whoami', 'arguments': {}}).json()
        self.assertEqual(json.loads(body['result']['content'][0]['text'])['user_id'], self.light.id)

    def test_light_user_gets_the_same_answer_as_odoo(self):
        """Every operation must match what Odoo allows this person directly."""
        Partner = self.partner.with_user(self.light)
        for operation, tool, args in (
            ('read', 'search_records', {'model': 'res.partner', 'limit': 1}),
            ('create', 'create_records', {'model': 'res.partner', 'records': [{'name': 'x'}]}),
            ('write', 'update_records', {'model': 'res.partner', 'ids': [self.partner.id], 'values': {'name': 'x'}}),
        ):
            is_error, _text = self.call(tool, server=self.light_server, **args)
            self.assertEqual(not is_error, Partner.has_access(operation), operation)

    def test_light_user_cannot_write_without_odoo_rights(self):
        self.assertFalse(self.env['res.partner'].with_user(self.light).has_access('create'))
        self.assertRefused('create_records', None, server=self.light_server, model='res.partner', records=[{'name': 'x'}])

    def test_ai_access_can_lower_a_light_user_further(self):
        self.light.sudo().mcp_access_mode = 'blocked'
        self.assertFalse(self.env['dotbd.mcp.server']._may_connect(self.light))
        self.assertEqual(self.light.role, 'light_user')
