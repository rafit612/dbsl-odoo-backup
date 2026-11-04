from odoo import models


class IrActionsServer(models.Model):
    _inherit = 'ir.actions.server'

    def _get_eval_context(self, action=None):
        context = super()._get_eval_context(action=action)
        context['mcp_args'] = dict(self.env.context.get('mcp_args') or {})
        return context
