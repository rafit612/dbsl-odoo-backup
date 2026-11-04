from odoo import api, fields, models

PREFIX = 'dotbd_mcp_server.'


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Fields with truthy defaults are saved by hand: a config_parameter field cannot store False or 0.
    mcp_enabled = fields.Boolean(string='Enable MCP Server')
    mcp_oauth_enabled = fields.Boolean(string='Allow OAuth Login', default=True)
    mcp_dcr_enabled = fields.Boolean(string='Allow Dynamic Client Registration', default=True)
    mcp_allowed_origins = fields.Char(string='Allowed Browser Origins')
    mcp_rate_limit = fields.Integer(string='Requests per Minute, per User', default=120, help='0 turns the limit off.')
    mcp_log_values = fields.Boolean(string='Log Field Values')
    mcp_allow_comments = fields.Boolean(string='Allow Messages That Notify Followers')
    mcp_log_retention_days = fields.Integer(string='Keep Logs (days)', default=90, help='0 keeps logs forever.')
    mcp_limit = fields.Integer(string='Records per Call by Default', default=20)
    mcp_max_batch = fields.Integer(string='Max Records per Write', default=100)
    mcp_instructions = fields.Text(string='Instructions for the AI')
    mcp_endpoint_url = fields.Char(string='Server URL', compute='_compute_mcp_endpoint_url')

    def _compute_mcp_endpoint_url(self):
        url = self.env['dotbd.mcp.server']._endpoint_url()
        for rec in self:
            rec.mcp_endpoint_url = url

    _MCP_FIELDS = {
        'mcp_enabled': ('enabled', False),
        'mcp_oauth_enabled': ('oauth_enabled', True),
        'mcp_dcr_enabled': ('dcr_enabled', True),
        'mcp_allowed_origins': ('allowed_origins', ''),
        'mcp_rate_limit': ('rate_limit', 120),
        'mcp_log_values': ('log_values', False),
        'mcp_allow_comments': ('allow_comments', False),
        'mcp_log_retention_days': ('log_retention_days', 90),
        'mcp_limit': ('default_limit', 20),
        'mcp_max_batch': ('max_batch', 100),
        'mcp_instructions': ('instructions', ''),
    }

    @api.model
    def get_values(self):
        values = super().get_values()
        params = self.env['ir.config_parameter'].sudo()
        for field, (key, default) in self._MCP_FIELDS.items():
            raw = params.get_param(PREFIX + key, '')
            if raw == '':
                values[field] = default
            elif isinstance(default, bool):
                values[field] = raw == 'True'
            elif isinstance(default, int):
                values[field] = int(raw)
            else:
                values[field] = raw
        return values

    def set_values(self):
        super().set_values()
        params = self.env['ir.config_parameter'].sudo()
        for field, (key, default) in self._MCP_FIELDS.items():
            value = self[field]
            # Stored as text: set_param deletes a falsy value, which would bring the default back.
            params.set_param(PREFIX + key, '' if value is False and not isinstance(default, bool) else str(value))
