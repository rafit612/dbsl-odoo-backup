import json

from odoo import _, fields, models
from odoo.exceptions import UserError


class OpenclawApproval(models.Model):
    _name = 'openclaw.approval'
    _description = 'OpenClaw Approval Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(compute='_compute_name')
    connection_id = fields.Many2one('openclaw.connection', required=True, ondelete='cascade', readonly=True)
    tool = fields.Char(readonly=True)
    model = fields.Char(readonly=True)
    arguments = fields.Text(readonly=True)
    reason = fields.Char(readonly=True)
    state = fields.Selection([
        ('pending', 'Waiting'),
        ('done', 'Approved and Done'),
        ('failed', 'Approved but Failed'),
        ('rejected', 'Rejected'),
    ], default='pending', readonly=True, tracking=True, index=True)
    decided_by = fields.Many2one('res.users', readonly=True)
    decided_at = fields.Datetime(readonly=True)
    result = fields.Text(readonly=True)
    audit_note = fields.Char(readonly=True)
    arguments_pretty = fields.Text(compute='_compute_arguments_pretty', string='Request')

    def _compute_name(self):
        for req in self:
            req.name = f"#{req.id} {req.tool or ''} {req.model or ''}".strip()

    def _compute_arguments_pretty(self):
        for req in self:
            try:
                req.arguments_pretty = json.dumps(json.loads(req.arguments or '{}'), indent=2, ensure_ascii=False)
            except ValueError:
                req.arguments_pretty = req.arguments

    def _as_dict(self):
        self.ensure_one()
        return {'id': self.id, 'state': self.state, 'tool': self.tool, 'model': self.model,
                'reason': self.reason, 'decided_by': self.decided_by.name or None,
                'result': json.loads(self.result) if self.result and self.result.startswith('{') else self.result}

    def _notify_responsible(self):
        for req in self:
            user = req.connection_id.responsible_id
            if user:
                req.activity_schedule('mail.mail_activity_data_todo', user_id=user.id,
                                      summary=_("OpenClaw asks: %s", req.name),
                                      note=req.reason)

    def action_approve(self):
        from ..services.mcp import call_tool
        for req in self:
            if req.state != 'pending':
                raise UserError(_("Request %s was already decided.", req.name))
            conn = req.connection_id
            if not conn.active:
                raise UserError(_("The connection is archived."))
            args = json.loads(req.arguments or '{}')
            res = call_tool(conn, req.tool, args, ip='approval', approved=True, approval=req)
            status = res.pop('_status', 'ok')
            text = res['content'][0]['text'] if res.get('content') else ''
            req.write({
                'state': 'done' if status == 'ok' else 'failed',
                'decided_by': self.env.user.id,
                'decided_at': fields.Datetime.now(),
                'result': text[:8000],
            })
            req.activity_feedback(['mail.mail_activity_data_todo'])

    def action_reject(self):
        for req in self.filtered(lambda r: r.state == 'pending'):
            req.write({'state': 'rejected', 'decided_by': self.env.user.id, 'decided_at': fields.Datetime.now()})
            req.activity_unlink(['mail.mail_activity_data_todo'])
