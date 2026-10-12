from odoo import fields, models, tools
from odoo.tools import SQL


class MetalLotSalesReport(models.Model):
    """Which products were sold from which lot, to whom, at what cost and for how much: one row per lot that left
    for a customer, in whatever form it was sold (mother coil, coil, leftover coil, piece, crate), a return to stock
    counting back. Each row carries the lot's LC, purchase order, shipping list and shipment, so sales and margin can
    be read per import (client 2026-10-12)."""
    _name = 'metal.lot.sales.report'
    _description = 'Sales per Product and Lot'
    _auto = False
    _order = 'date desc, product_id, id desc'
    _rec_name = 'lot_id'
    _depends = {
        'stock.move.line': ['lot_id', 'quantity', 'state', 'location_id', 'location_dest_id', 'date', 'move_id',
                            'mt_count_qty', 'mt_count_uom_id'],
        'stock.move': ['value', 'quantity', 'sale_line_id'],
        'stock.lot': ['mt_lc_id', 'mt_purchase_id', 'mt_packing_id', 'mt_shipment_id'],
        'sale.order.line': ['price_subtotal', 'product_uom_qty', 'order_id'],
        'sale.order': ['currency_rate', 'partner_id', 'user_id'],
    }

    date = fields.Datetime('Date', readonly=True)
    lot_id = fields.Many2one('stock.lot', 'Lot', readonly=True)
    product_id = fields.Many2one('product.product', 'Product', readonly=True)
    product_tmpl_id = fields.Many2one('product.template', 'Product Template', readonly=True)
    categ_id = fields.Many2one('product.category', 'Product Category', readonly=True)
    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', readonly=True)
    purchase_id = fields.Many2one('purchase.order', 'Purchase Order', readonly=True)
    packing_id = fields.Many2one('metal.packing.list', 'Shipping List', readonly=True)
    shipment_id = fields.Many2one('metal.lc.shipment', 'Shipment', readonly=True)
    sale_order_id = fields.Many2one('sale.order', 'Sales Order', readonly=True)
    partner_id = fields.Many2one('res.partner', 'Customer', readonly=True)
    user_id = fields.Many2one('res.users', 'Salesperson', readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', 'Warehouse', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id', string='Currency')
    count_uom_id = fields.Many2one('uom.uom', 'Form', readonly=True)
    count_qty = fields.Float('Count', digits='Product Unit', readonly=True, aggregator='sum',
                             help="How many of the form went out: 2 Piece, 1 Mother Coil, 1 Crate...")
    qty = fields.Float('Sold Weight', digits='Product Unit', readonly=True, aggregator='sum')
    cost = fields.Monetary('Cost', currency_field='currency_id', readonly=True, aggregator='sum')
    revenue = fields.Monetary('Sales', currency_field='currency_id', readonly=True, aggregator='sum',
                              help="The order line's untaxed price for this weight, in the company currency.")
    margin = fields.Monetary('Margin', currency_field='currency_id', readonly=True, aggregator='sum')

    def _mt_report_groups(self):
        """[(label, rows)] per Letter of Credit, lots without an LC last; rows by product: the groups of the PDF."""
        groups = [(lc.name, self.filtered(lambda r, lc=lc: r.lc_id == lc)) for lc in self.lc_id.sorted('name')]
        loose = self.filtered(lambda r: not r.lc_id)
        if loose:
            groups.append((self.env._('No LC'), loose))
        return [(label, rows.sorted(lambda r: (r.product_id.display_name, r.date))) for label, rows in groups]

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(SQL("""
            CREATE OR REPLACE VIEW %s AS (
                WITH rows AS (
                    SELECT ml.id, ml.date, ml.lot_id, ml.product_id, ml.company_id, m.sale_line_id,
                           ml.mt_count_uom_id AS count_uom_id,
                           CASE WHEN dest.usage = 'customer' THEN 1 ELSE -1 END AS sign,
                           ml.quantity, COALESCE(ml.mt_count_qty, 0) AS count_qty,
                           CASE WHEN COALESCE(m.quantity, 0) = 0 THEN 0
                                ELSE COALESCE(m.value, 0) * ml.quantity / m.quantity END AS cost,
                           COALESCE(src_loc.warehouse_id, dest.warehouse_id) AS warehouse_id
                      FROM stock_move_line ml
                      JOIN stock_move m ON m.id = ml.move_id
                      JOIN stock_location src_loc ON src_loc.id = ml.location_id
                      JOIN stock_location dest ON dest.id = ml.location_dest_id
                     WHERE ml.state = 'done' AND ml.lot_id IS NOT NULL
                       AND ((dest.usage = 'customer' AND src_loc.usage = 'internal')
                         OR (src_loc.usage = 'customer' AND dest.usage = 'internal'))
                )
                SELECT r.id, r.date, r.lot_id, r.product_id, pp.product_tmpl_id, pt.categ_id,
                       lot.mt_lc_id AS lc_id, lot.mt_purchase_id AS purchase_id, lot.mt_packing_id AS packing_id,
                       lot.mt_shipment_id AS shipment_id, so.id AS sale_order_id, so.partner_id, so.user_id,
                       r.warehouse_id, r.company_id, r.count_uom_id,
                       r.sign * r.count_qty AS count_qty,
                       r.sign * r.quantity AS qty,
                       r.sign * r.cost AS cost,
                       r.sign * CASE WHEN COALESCE(sol.product_uom_qty, 0) = 0 THEN 0
                                     ELSE sol.price_subtotal / sol.product_uom_qty * r.quantity
                                          / COALESCE(NULLIF(so.currency_rate, 0), 1) END AS revenue,
                       r.sign * (CASE WHEN COALESCE(sol.product_uom_qty, 0) = 0 THEN 0
                                      ELSE sol.price_subtotal / sol.product_uom_qty * r.quantity
                                           / COALESCE(NULLIF(so.currency_rate, 0), 1) END - r.cost) AS margin
                  FROM rows r
                  JOIN product_product pp ON pp.id = r.product_id
                  JOIN product_template pt ON pt.id = pp.product_tmpl_id
                  JOIN stock_lot lot ON lot.id = r.lot_id
             LEFT JOIN sale_order_line sol ON sol.id = r.sale_line_id
             LEFT JOIN sale_order so ON so.id = sol.order_id
            )
        """, SQL.identifier(self._table)))
