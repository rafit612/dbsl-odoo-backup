from odoo import Command, fields, models
from odoo.exceptions import UserError

from ..models.metal_access import require_feature


class MetalLcLinkPurchase(models.TransientModel):
    """Put existing purchase orders under an LC, so the link works from both sides (client 2026-09-21)."""
    _name = 'metal.lc.link.purchase'
    _description = 'Add Purchase Orders to the LC'
    _check_company_auto = True

    lc_id = fields.Many2one('metal.lc', required=True, readonly=True)
    company_id = fields.Many2one(related='lc_id.company_id')
    purchase_ids = fields.Many2many(
        'purchase.order', string='Purchase Orders', required=True, check_company=True,
        domain="[('state', 'not in', ('cancel',)), '|', ('mt_lc_id', '=', False), ('mt_lc_id', '=', lc_id)]")

    def action_link(self):
        self.ensure_one()
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        if not self.purchase_ids:
            raise UserError(self.env._("Choose at least one purchase order."))
        self.purchase_ids.write({'mt_lc_id': self.lc_id.id})
        self.lc_id.message_post(body=self.env._(
            "Purchase orders added to this LC: %s", ', '.join(self.purchase_ids.mapped('name'))))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Purchase orders linked'),
                       'message': self.env._('%s order(s) now belong to %s.', len(self.purchase_ids), self.lc_id.name),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }
