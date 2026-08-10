from odoo import models, fields, api

class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.onchange('product_id')
    def _onchange_product_id(self):
        """Set the discount field based on the product's custom discount."""
        for line in self:
            if line.product_id and line.product_id.disc_pct:
                line.discount = line.product_id.disc_pct
            else:
                line.discount = 0.0