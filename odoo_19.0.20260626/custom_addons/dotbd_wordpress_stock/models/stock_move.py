# -*- coding: utf-8 -*-
"""Real-time stock: a movement that changes what a shop shows queues a push."""
from odoo import _, fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _ecommerce_stock_changed(self):
        self.env['dotbd.ecommerce.backend']._ecommerce_stock_changed(self.product_id)

    def _action_done(self, cancel_backorder=False):
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        moves._ecommerce_stock_changed()
        return moves

    def _action_assign(self, force_qty=False):
        result = super()._action_assign(force_qty=force_qty)
        self._ecommerce_stock_changed()     # reservations change Free to Use
        return result

    def _do_unreserve(self):
        result = super()._do_unreserve()
        self._ecommerce_stock_changed()
        return result

    def _action_cancel(self):
        result = super()._action_cancel()
        self._ecommerce_stock_changed()
        return result


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    ecommerce_tracking_ref = fields.Char(
        string='Tracking Number', copy=False,
        help="Tracking number of the shipment: from the delivery validated in "
             "Odoo, or from the shop (a shipment-tracking plugin).")


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def action_ecommerce_push_stock(self):
        """Push the selected products' stock to every shop they are on, now."""
        Binding = self.env['dotbd.ecommerce.binding']
        backends = Binding.search([('model_name', '=', 'product.template'),
                                   ('res_id', 'in', self.ids)]).backend_id.filtered(
            lambda b: b.state == 'connected')
        pushed = 0
        for backend in backends:
            log = backend.with_company(backend.company_id)._run(
                'stock_export', lambda b=backend: b.with_company(b.company_id)._woo_push_stock(templates=self))
            pushed += log.record_count
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': _('Stock pushed'),
                       'message': _('%(count)s quantities sent to %(shops)s.', count=pushed,
                                    shops=', '.join(backends.mapped('name')) or '-'),
                       'type': 'success' if backends else 'warning', 'sticky': False},
        }
