# -*- coding: utf-8 -*-
from odoo import _, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        result = super()._action_done()
        for picking in self.filtered(lambda p: p.state == 'done' and p.picking_type_code == 'outgoing'):
            order = picking.sale_id
            backend = order.ecommerce_backend_id
            if not backend or backend.platform != 'woocommerce':
                continue
            tracking = getattr(picking, 'carrier_tracking_ref', False)
            if tracking and order.ecommerce_tracking_ref != tracking:
                order.ecommerce_tracking_ref = tracking
            if self.env.context.get('ecommerce_from_shop'):
                continue    # completed on the shop: nothing to tell it
            carrier = picking.carrier_id.name if 'carrier_id' in picking._fields and picking.carrier_id else False
            details = ', '.join(filter(None, [
                carrier and _('carrier %s', carrier), tracking and _('tracking %s', tracking), picking.name]))
            outgoing = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
            all_shipped = all(p.state in ('done', 'cancel') for p in outgoing)
            if all_shipped and backend.shipped_status == 'completed':
                # Mark as Shipped: the shop order becomes Completed, and the
                # customer is told how it ships.
                backend._woo_set_order_status(order, 'completed', customer_note=True,
                                              note=_('Your order has been shipped (%s).', details))
            else:
                backend._woo_order_note(order, _('Shipped from the warehouse in Odoo (%s).', details))
        return result
