import json

from odoo import _, api, fields, models


class OpenclawTokenWizard(models.TransientModel):
    _name = 'openclaw.token.wizard'
    _description = 'Generate OpenClaw Access Token'
    _transient_max_hours = 0.5

    connection_id = fields.Many2one('openclaw.connection', required=True, ondelete='cascade')
    validity = fields.Selection([
        ('1', '1 day'),
        ('7', '7 days'),
        ('30', '30 days'),
        ('90', '90 days'),
        ('365', '1 year'),
    ], default='30', required=True)
    state = fields.Selection([('choose', 'Choose'), ('show', 'Show')], default='choose')
    token = fields.Char(readonly=True)
    mcp_url = fields.Char(related='connection_id.mcp_url')
    openclaw_config = fields.Text(compute='_compute_snippets')
    openclaw_command = fields.Text(compute='_compute_snippets')
    chat_message = fields.Text(compute='_compute_snippets')

    @api.depends('token', 'mcp_url')
    def _compute_snippets(self):
        for wiz in self:
            if not wiz.token:
                wiz.openclaw_config = wiz.openclaw_command = wiz.chat_message = False
                continue
            server = {
                'url': wiz.mcp_url,
                'transport': 'streamable-http',
                'headers': {'Authorization': f'Bearer {wiz.token}'},
                'connectionTimeoutMs': 10000,
                'requestTimeoutMs': 60000,
            }
            name = wiz.connection_id._server_name()
            wiz.openclaw_config = json.dumps({'mcp': {'servers': {name: server}}}, indent=2)
            wiz.openclaw_command = (f"openclaw mcp set {name} '{json.dumps(server)}'\n"
                                    f"openclaw mcp doctor {name} --probe")
            wiz.chat_message = _(
                "Connect to my Odoo through MCP.\n"
                "Server name: %(name)s\nURL: %(url)s\nTransport: streamable-http\n"
                "Header: Authorization: Bearer %(token)s\n"
                "Save it as an MCP server (store the token as a secret, not in plain text), "
                "probe it, then call odoo_whoami.",
                name=name, url=wiz.mcp_url, token=wiz.token)

    def action_generate(self):
        self.ensure_one()
        token = self.connection_id._issue_token(int(self.validity))
        self.write({'token': token, 'state': 'show'})
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
            'view_mode': 'form', 'target': 'new', 'name': _('Your Access Token'),
        }

    def action_done(self):
        self.write({'token': False})
        return {'type': 'ir.actions.act_window_close'}
