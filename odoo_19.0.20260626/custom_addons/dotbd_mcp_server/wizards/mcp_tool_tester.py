import json

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class McpToolTester(models.TransientModel):
    """Run a tool as yourself, through the same checks an AI client passes."""
    _name = 'dotbd.mcp.tool.tester'
    _description = 'MCP Tool Tester'

    tool = fields.Selection(selection='_selection_tools', required=True, default='list_models')
    arguments = fields.Text(default='{}', help='Arguments as a JSON object.')
    result = fields.Text(readonly=True)
    is_error = fields.Boolean(readonly=True)

    @api.model
    def _selection_tools(self):
        return [(tool['name'], tool['name']) for tool in self.env['dotbd.mcp.server']._list_tools()]

    def action_run(self):
        self.ensure_one()
        try:
            arguments = json.loads(self.arguments or '{}')
        except ValueError as exc:
            raise UserError(_('The arguments are not valid JSON: %s', exc)) from exc
        outcome = self.env['dotbd.mcp.server']._call_tool(self.tool, arguments, {'client_name': 'Tool tester', 'auth_kind': 'none'})
        text = outcome['content'][0]['text']
        try:
            text = json.dumps(json.loads(text), indent=2, ensure_ascii=False)
        except ValueError:
            pass
        self.write({'result': text, 'is_error': outcome['isError']})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'new'}
