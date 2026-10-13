from odoo import models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    def action_mt_shop_floor_outputs(self):
        """The short form the worker fills at the machine: what really came out of the coil."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('What came out — %s', self.name),
            'res_model': 'mrp.production', 'res_id': self.id, 'target': 'new',
            'views': [(self.env.ref('dotbd_metal_trade_shop_floor.view_metal_cutting_shop_floor_form').id, 'form')],
        }
