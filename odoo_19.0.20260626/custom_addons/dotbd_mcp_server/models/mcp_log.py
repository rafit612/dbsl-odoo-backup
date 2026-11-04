import datetime
import json

from odoo import api, fields, models
from odoo.tools import json_default

MAX_TEXT = 20000
MAX_NAME = 128  # both names come from the client, so one call must not be able to bloat the log


class McpLog(models.Model):
    """Who did what through MCP. Writes share the request's transaction: each tool
    runs in a savepoint, so a failed tool's row still commits after its changes roll back."""
    _name = 'dotbd.mcp.log'
    _description = 'MCP Audit Log'
    _order = 'id desc'

    create_date = fields.Datetime(string='When', index=True, readonly=True)
    user_id = fields.Many2one('res.users', string='User', ondelete='set null', index=True, readonly=True)
    auth_kind = fields.Selection([('apikey', 'API key'), ('oauth', 'OAuth'), ('none', 'None')], default='none', readonly=True)
    client_name = fields.Char(string='Client', readonly=True)
    ip_address = fields.Char(string='IP Address', readonly=True)
    tool = fields.Char(readonly=True, index=True)
    model_name = fields.Char(string='Model', readonly=True, index=True)
    method_name = fields.Char(string='Method', readonly=True)
    argument_names = fields.Char(readonly=True)
    record_ids = fields.Text(string='Record IDs', readonly=True)
    result_count = fields.Integer(string='Records', readonly=True)
    status = fields.Selection([
        ('ok', 'OK'), ('error', 'Error'), ('denied', 'Denied'),
        ('rate_limited', 'Rate limited'), ('auth_failed', 'Login failed'),
    ], required=True, default='ok', index=True, readonly=True)
    error = fields.Text(readonly=True)
    duration_ms = fields.Integer(string='Duration (ms)', readonly=True)
    old_values = fields.Text(readonly=True, help="Only filled when 'Log field values' is on.")
    new_values = fields.Text(readonly=True, help="Only filled when 'Log field values' is on.")

    @api.model
    def _json(self, value):
        if not value:
            return False
        return json.dumps(value, default=json_default, ensure_ascii=False)[:MAX_TEXT]

    @api.model
    def _record_call(self, tool, arguments, audit, status, error, duration_ms, request_info):
        server = self.env['dotbd.mcp.server']
        vals = {
            'user_id': self.env.uid,
            'auth_kind': request_info.get('auth_kind', 'none'),
            'client_name': request_info.get('client_name'),
            'ip_address': request_info.get('ip'),
            'tool': str(tool)[:MAX_NAME],
            'model_name': audit.get('model')[:MAX_NAME] if isinstance(audit.get('model'), str) else False,
            'method_name': audit.get('method'),
            'argument_names': ', '.join(sorted(str(key) for key in arguments))[:500] if isinstance(arguments, dict) else False,
            'record_ids': self._json(audit.get('record_ids')),
            'result_count': audit.get('count') or 0,
            'status': status,
            'error': error,
            'duration_ms': duration_ms,
        }
        if server._param_bool('log_values'):
            vals['old_values'] = self._json(audit.get('old_values'))
            vals['new_values'] = self._json(audit.get('new_values'))
        # sudo: users cannot write the log, and the log must record every user
        return self.sudo().create(vals)

    @api.model
    def _record_event(self, status, error=False, user_id=False, request_info=None):
        request_info = request_info or {}
        # sudo: this runs before a user is known, or for a refused user
        return self.sudo().create({
            'user_id': user_id, 'status': status, 'error': error,
            'ip_address': request_info.get('ip'), 'auth_kind': request_info.get('auth_kind', 'none'),
        })

    @api.model
    def _cron_cleanup(self):
        days = self.env['dotbd.mcp.server']._param_int('log_retention_days', 90)
        if days > 0:
            cutoff = fields.Datetime.now() - datetime.timedelta(days=days)
            self.sudo().search([('create_date', '<', cutoff)]).unlink()
        self.env['dotbd.mcp.rate']._cleanup()
        self.env['dotbd.mcp.oauth.token']._cleanup()
