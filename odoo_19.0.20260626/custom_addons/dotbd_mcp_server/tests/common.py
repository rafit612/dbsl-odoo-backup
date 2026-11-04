import json

from odoo.tests.common import new_test_user


class McpFixture:
    """A plain MCP user and one exposed model."""

    @classmethod
    def _setup_mcp(cls):
        cls.env['ir.config_parameter'].sudo().set_param('dotbd_mcp_server.enabled', 'True')
        cls.mcp_user = new_test_user(
            cls.env, login='mcp_user', groups='base.group_user,base.group_partner_manager,dotbd_mcp_server.group_mcp_user')
        cls.outsider = new_test_user(cls.env, login='mcp_outsider', groups='base.group_user')
        cls.partner_rule = cls.expose('res.partner')
        cls.partner = cls.env['res.partner'].create({'name': 'Acme MCP', 'email': 'acme@example.com'})
        cls.server = cls.env['dotbd.mcp.server'].with_user(cls.mcp_user)

    @classmethod
    def expose(cls, model_name, **values):
        return cls.env['dotbd.mcp.model'].sudo().create(dict(values, model_id=cls.env['ir.model']._get(model_name).id))

    def call(self, tool, /, server=None, **arguments):
        # An empty recordset is falsy, so 'server or self.server' would drop a restricted server.
        result = (self.server if server is None else server)._call_tool(tool, arguments)
        text = result['content'][0]['text']
        return result['isError'], (text if result['isError'] else json.loads(text))

    def assertRefused(self, tool, needle=None, /, server=None, **arguments):
        is_error, text = self.call(tool, server=server, **arguments)
        self.assertTrue(is_error, 'expected a refusal, got %s' % (text,))
        if needle:
            self.assertIn(needle, text)
        return text
