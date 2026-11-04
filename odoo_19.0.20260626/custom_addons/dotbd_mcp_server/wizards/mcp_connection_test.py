import json
from urllib.parse import urlsplit

from odoo import _, fields, models
from odoo.exceptions import AccessDenied
from odoo.service import db as db_service
from odoo.tools import config, html_escape


class McpConnectionTest(models.TransientModel):
    _name = 'dotbd.mcp.connection.test'
    _description = 'MCP Connection Test'

    display_name = fields.Char(compute='_compute_display_name')
    endpoint = fields.Char(readonly=True, compute='_compute_report')
    report = fields.Html(readonly=True, compute='_compute_report', sanitize=False)
    claude_code = fields.Char(string='Claude Code', readonly=True, compute='_compute_report')
    json_config = fields.Text(string='Cursor / VS Code', readonly=True, compute='_compute_report')

    def _compute_display_name(self):
        for rec in self:
            rec.display_name = _('Connect and Test')

    def _checks(self):
        server = self.env['dotbd.mcp.server']
        parts = urlsplit(server._base_url())
        https = parts.scheme == 'https'
        local = parts.hostname in ('localhost', '127.0.0.1')
        exposed = self.env['dotbd.mcp.model'].search_count([])
        users = len(self.env.ref('dotbd_mcp_server.group_mcp_user').sudo().all_user_ids)  # sudo: only a count is shown
        behind_proxy = bool(config['proxy_mode'])
        return [
            (server._is_enabled(), _('MCP server is turned on'), _('Turn it on in Settings or the setup wizard.')),
            (exposed > 0, _('Models exposed: %s', exposed), _('Add at least one model, or nothing can be read.')),
            (users > 0, _('Users who may connect: %s', users), _("Add users to the 'MCP User' group.")),
            (https, _('web.base.url uses https'),
             _('Claude.ai and ChatGPT connect from the cloud, so they need public https. Claude Code, Cursor and other local clients can still use an API key.')
             if not local else _('This is a local address, so only clients on this machine can connect.')),
            (bool(self.env['ir.config_parameter'].sudo().get_param('web.base.url.freeze')) or not https,  # sudo: only read for this check
             _('web.base.url.freeze is set'),
             _('Without it, an administrator logging in from another address changes web.base.url, and every OAuth connection stops working.')),
            (behind_proxy or not https, _('proxy_mode matches your setup'),
             _('Behind nginx or another proxy, set proxy_mode = True in the Odoo config, or client IPs and rate limits are wrong.')),
            (bool(config['dbfilter']) or len(self._visible_databases()) <= 1, _('Odoo can pick the database without help'),
             _('Several databases are visible. Set dbfilter, or OAuth clients cannot reach the right one.')),
        ]

    def _visible_databases(self):
        try:
            return db_service.list_dbs(force=True)
        except AccessDenied:
            return []

    def _compute_report(self):
        server = self.env['dotbd.mcp.server']
        url = server._endpoint_url()
        for rec in self:
            rows = []
            for passed, label, advice in rec._checks():
                icon = '&#10003;' if passed else '&#9888;'
                css = 'text-success' if passed else 'text-warning'
                line = '<li class="mb-2"><span class="%s fw-bold">%s</span> %s' % (css, icon, html_escape(label))
                if not passed:
                    line += '<div class="text-muted small">%s</div>' % html_escape(advice)
                rows.append(line + '</li>')
            rec.report = '<ul class="list-unstyled">%s</ul>' % ''.join(rows)
            rec.endpoint = url
            rec.claude_code = 'claude mcp add --transport http odoo %s --header "Authorization: Bearer YOUR_MCP_KEY"' % url
            rec.json_config = json.dumps({'mcpServers': {'odoo': {
                'url': url, 'headers': {'Authorization': 'Bearer YOUR_MCP_KEY'}}}}, indent=2)
