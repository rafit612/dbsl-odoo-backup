from datetime import timedelta

from odoo import api, fields, models

from ..services.compat import get_param


class OpenclawAudit(models.Model):
    _name = 'openclaw.audit'
    _description = 'OpenClaw Audit Log'
    _order = 'id desc'
    _rec_name = 'tool'

    connection_id = fields.Many2one('openclaw.connection', ondelete='set null', index=True, readonly=True)
    user_id = fields.Many2one('res.users', string='Run as', readonly=True)
    tool = fields.Char(readonly=True)
    model = fields.Char(readonly=True, index=True)
    res_ids = fields.Char(string='Records', readonly=True)
    arguments = fields.Text(readonly=True)
    changes = fields.Text(readonly=True, help="Old and new values of the fields that were changed.")
    status = fields.Selection([
        ('ok', 'Done'),
        ('denied', 'Denied'),
        ('pending', 'Waiting Approval'),
        ('error', 'Error'),
    ], readonly=True, index=True)
    message = fields.Text(readonly=True)
    ip = fields.Char(string='IP', readonly=True)
    duration_ms = fields.Integer(string='Duration (ms)', readonly=True)

    @api.model
    def _log(self, **vals):
        return self.sudo().create(vals)

    @api.model
    def _cron_cleanup(self):
        days = int(get_param(self.env, 'dotbd_openclaw_connector.audit_days') or 90)
        limit = fields.Datetime.now() - timedelta(days=days)
        self.sudo().search([('create_date', '<', limit)], limit=10000).unlink()
