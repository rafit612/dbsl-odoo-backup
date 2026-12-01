# -*- coding: utf-8 -*-
"""Real-time stock (a movement queues a push), fulfilment when a delivery is
validated, tracking numbers, and the per-product stock rule."""
from odoo import _, fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _shopify_stock_changed(self):
        self.env['dotbd.shopify.store']._shopify_stock_changed(self.product_id)

    def _action_done(self, cancel_backorder=False):
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        moves._shopify_stock_changed()
        return moves

    def _action_assign(self, force_qty=False):
        result = super()._action_assign(force_qty=force_qty)
        self._shopify_stock_changed()          # a reservation changes Free to Use
        return result

    def _do_unreserve(self):
        result = super()._do_unreserve()
        self._shopify_stock_changed()
        return result

    def _action_cancel(self):
        result = super()._action_cancel()
        self._shopify_stock_changed()
        return result


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    shopify_tracking_ref = fields.Char(string='Shopify Tracking', copy=False,
                                       help="Sent to Shopify with the fulfilment, or received from it.")

    def _shopify_tracking_number(self):
        self.ensure_one()
        if 'carrier_tracking_ref' in self._fields and self.carrier_tracking_ref:
            return self.carrier_tracking_ref
        return self.shopify_tracking_ref

    def _shopify_carrier_name(self):
        self.ensure_one()
        return self.carrier_id.name if 'carrier_id' in self._fields and self.carrier_id else None

    def _action_done(self):
        result = super()._action_done()
        if not self.env.context.get('shopify_from_store'):
            for picking in self.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state == 'done'
                                         and p.sale_id.shopify_store_id.export_fulfillment):
                store = picking.sale_id.shopify_store_id
                store._enqueue_outbound('order_fulfill', picking.id, 'fulfillments/create')
        for picking in self.filtered(lambda p: p.sale_id.shopify_store_id and p._shopify_tracking_number()):
            picking.sale_id.shopify_tracking_ref = picking._shopify_tracking_number()
        return result


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    shopify_tracking_ref = fields.Char(string='Shopify Tracking', copy=False)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    shopify_stock_rule = fields.Selection([('stock', 'Real stock'), ('percent', 'Share of the stock'),
                                           ('fixed', 'Fixed quantity')],
                                          string='Stock Sent to Shopify', default='stock', required=True)
    shopify_stock_value = fields.Float(string='Share (%) / Quantity',
                                       help="Share of the stock (e.g. 50) or the fixed quantity Shopify shows.")

    def action_shopify_push_stock(self):
        """Send these products' stock to every Shopify store they are on, now."""
        products = self.product_variant_ids
        stores = self.env['dotbd.shopify.binding'].search([
            ('model_name', '=', 'product.product'), ('res_id', 'in', products.ids)]).store_id.filtered(
            lambda s: s.state == 'connected')
        sent = 0
        for store in stores:
            store = store.with_company(store.company_id)
            log = store._run('stock', store._push_stock, products=products)
            sent += log.updated_count
        return self.env['dotbd.shopify.store']._notify(
            _('Stock sent to Shopify'), _('%(n)s quantities to %(stores)s.', n=sent,
                                          stores=', '.join(stores.mapped('name')) or '-'),
            'success' if stores else 'warning', reload=False)


class ShopifyBinding(models.Model):
    _inherit = 'dotbd.shopify.binding'

    pushed_levels = fields.Json(help="Stock last sent per Shopify location: {location gid: quantity}.")


class ShopifyQueueLine(models.Model):
    _inherit = 'dotbd.shopify.queue.line'

    resource = fields.Selection(selection_add=[('stock_push', 'Stock → Shopify')],
                                ondelete={'stock_push': 'cascade'})
