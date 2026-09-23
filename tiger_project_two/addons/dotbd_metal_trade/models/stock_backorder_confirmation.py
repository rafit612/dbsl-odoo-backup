from odoo import models


class StockBackorderConfirmation(models.TransientModel):
    """"No backorder" can also set the sales order to what really left (client 2026-09-21)."""
    _inherit = 'stock.backorder.confirmation'

    def process_cancel_backorder_update_sale(self):
        pickings = self.pick_ids
        orders = pickings.sale_id
        result = self.process_cancel_backorder()
        for order in orders:
            order._mt_sync_to_delivered()
        return result
