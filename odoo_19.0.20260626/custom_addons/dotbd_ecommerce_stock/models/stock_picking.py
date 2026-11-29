# -*- coding: utf-8 -*-
from odoo import _, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        result = super()._action_done()
        for picking in self.filtered(lambda p: p.state == 'done' and p.picking_type_code == 'outgoing'):
            order = picking.sale_id
            backend = order.ecommerce_backend_id
            if backend and backend.platform == 'woocommerce':
                # A readable trail on the shop's order. Setting the shop's
                # order status to "completed" is dotbd_ecommerce_delivery's job.
                backend._woo_order_note(order, _('Shipped from the warehouse in Odoo (%s).', picking.name))
        return result
