from odoo import _, fields, models

PRESETS = {
    'contacts': ['res.partner', 'res.partner.category', 'res.country', 'res.company'],
    'sales': ['res.partner', 'sale.order', 'sale.order.line', 'product.template', 'product.product'],
    'crm': ['res.partner', 'crm.lead', 'crm.stage', 'crm.team'],
    'purchase': ['res.partner', 'purchase.order', 'purchase.order.line', 'product.template', 'product.product'],
    'inventory': ['product.template', 'product.product', 'stock.picking', 'stock.quant', 'stock.warehouse', 'stock.location'],
    'accounting': ['res.partner', 'account.move', 'account.move.line', 'account.journal', 'account.payment'],
    'project': ['project.project', 'project.task', 'res.partner'],
}


class McpSetupWizard(models.TransientModel):
    _name = 'dotbd.mcp.setup.wizard'
    _description = 'MCP Setup Wizard'

    preset = fields.Selection([
        ('contacts', 'Contacts'), ('sales', 'Sales'), ('crm', 'CRM'), ('purchase', 'Purchase'),
        ('inventory', 'Inventory'), ('accounting', 'Accounting'), ('project', 'Project'),
    ], required=True, default='contacts')
    enable_server = fields.Boolean(string='Turn on the MCP server', default=True)
    user_ids = fields.Many2many('res.users', string='Users who may connect', domain=[('share', '=', False)],
                                default=lambda self: self.env.user)

    def action_apply(self):
        self.ensure_one()
        Rule = self.env['dotbd.mcp.model']
        added = []
        for model_name in PRESETS[self.preset]:
            if model_name not in self.env:
                continue
            if Rule.with_context(active_test=False).search_count([('model_name', '=', model_name)]):
                continue
            # Presets are read-only: writes are a separate decision per model.
            Rule.create({'model_id': self.env['ir.model']._get(model_name).id})
            added.append(model_name)
        # sudo: an MCP admin may grant the MCP User group only. It adds no Odoo rights of its own.
        self.env.ref('dotbd_mcp_server.group_mcp_user').sudo().write({'user_ids': [(4, user.id) for user in self.user_ids]})
        if self.enable_server:
            # sudo: an MCP admin may switch MCP on, without gaining access to other parameters
            self.env['ir.config_parameter'].sudo().set_param('dotbd_mcp_server.enabled', 'True')
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('MCP setup applied'),
                'message': _('%(count)s models added, read-only. Now create a key or connect with OAuth.', count=len(added)),
                'type': 'success',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
