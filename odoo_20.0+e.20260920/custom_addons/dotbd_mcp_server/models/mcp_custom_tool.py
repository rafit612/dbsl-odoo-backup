import json
import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

TOOL_NAME = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
SYSTEM_ADMIN_FIELDS = {'action_id', 'group_ids', 'is_readonly'}


class McpCustomTool(models.Model):
    """A curated verb, such as confirm_sale_order, that runs a server action as the calling user."""
    _name = 'dotbd.mcp.custom.tool'
    _description = 'MCP Custom Tool'
    _order = 'name'

    name = fields.Char(required=True, help='The name the AI calls. Letters, digits, underscore and hyphen only.')
    description = fields.Text(required=True, help='Tell the AI what this does, when to call it, and each argument.')
    action_id = fields.Many2one('ir.actions.server', string='Server Action', required=True, ondelete='cascade')
    input_schema = fields.Text(
        default='{"type": "object", "properties": {}, "additionalProperties": false}',
        help='JSON Schema of the arguments. In the action, read them from mcp_args.')
    is_readonly = fields.Boolean(
        string='Read-only',
        help='Tick only if the action truly changes nothing. Read-only connections may then call it.')
    group_ids = fields.Many2many(
        'res.groups', 'dotbd_mcp_custom_tool_group_rel', 'tool_id', 'group_id', string='Allowed Groups', required=True,
        help='Only members of these groups can see and run this tool.')
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint('unique(name)', 'A custom tool with this name already exists.')

    @api.constrains('name')
    def _check_name(self):
        builtin = self.env['dotbd.mcp.server']._tool_methods()
        for tool in self:
            if not TOOL_NAME.fullmatch(tool.name or ''):
                raise ValidationError(_('Use 1 to 64 letters, digits, underscores or hyphens for the tool name.'))
            if tool.name in builtin:
                raise ValidationError(_("'%s' is a built-in tool name.", tool.name))

    @api.constrains('input_schema')
    def _check_schema(self):
        for tool in self:
            try:
                schema = json.loads(tool.input_schema or '')
            except ValueError as exc:
                raise ValidationError(_('The input schema is not valid JSON: %s', exc)) from exc
            if not isinstance(schema, dict) or schema.get('type') != 'object':
                raise ValidationError(_('The input schema must be a JSON object with "type": "object".'))

    def _check_system_admin(self):
        # Not a constraint: Odoo runs those as superuser, so is_system() is always true there.
        # An action's code may use sudo, so wiring it up and choosing who runs it is a system administrator's decision.
        if not self.env.is_system():
            raise ValidationError(_('Only a system administrator can link a server action or change who may run it.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_system_admin()
        return super().create(vals_list)

    def write(self, vals):
        if SYSTEM_ADMIN_FIELDS.intersection(vals):
            self._check_system_admin()
        return super().write(vals)

    def _parsed_schema(self):
        self.ensure_one()
        return json.loads(self.input_schema or '{}')

    def _definition(self):
        self.ensure_one()
        return {
            'name': self.name, 'title': self.name, 'description': self.description,
            'inputSchema': self._parsed_schema(),
            'annotations': {'readOnlyHint': self.is_readonly, 'destructiveHint': not self.is_readonly},
        }

    @api.model
    def _runnable_tools(self):
        # sudo: users cannot read this table; group membership below decides what they see
        tools = self.sudo().search([('active', '=', True)])
        user_groups = self.env.user.all_group_ids
        server = self.env['dotbd.mcp.server']
        return tools.filtered(lambda tool: tool.group_ids & user_groups and server._user_allows(
            tool.action_id.sudo().model_name, 'read' if tool.is_readonly else 'write'))

    def _run(self, arguments):
        self.ensure_one()
        if not (self.group_ids & self.env.user.all_group_ids):
            raise AccessError(_('You are not allowed to run this tool.'))
        # sudo(False): the action's own access check and its code must run as the caller
        action = self.action_id.with_env(self.env(su=False)).with_context(
            mcp_args=arguments, active_model=self.action_id.sudo().model_name)
        result = action.run()
        if isinstance(result, dict) and str(result.get('type', '')).startswith('ir.actions'):
            return {'done': True}
        return result if result else {'done': True}
