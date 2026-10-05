from odoo import fields, models, tools
from odoo.tools import SQL


class MetalLandedCostReport(models.Model):
    """Every landed charge on every product: LC, shipment, charge, how much went on the goods, cost per kg before and after.

    One row per product line of a validated landed cost, so the cost of each delivery's goods can be followed back to
    the charges that made it (client 2026-10-05).
    """
    _name = 'metal.landed.cost.report'
    _description = 'Landed Cost per Product'
    _auto = False
    _order = 'date desc, id desc'
    _depends = {
        'stock.valuation.adjustment.lines': ['cost_id', 'cost_line_id', 'product_id', 'quantity', 'former_cost',
                                             'additional_landed_cost'],
        'stock.landed.cost': ['state', 'date', 'mt_lc_id', 'mt_shipment_id', 'company_id'],
        'stock.landed.cost.lines': ['name', 'product_id'],
        'metal.lc.cost.type': ['product_id', 'name'],
    }

    date = fields.Date(readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    company_currency_id = fields.Many2one(related='company_id.currency_id')
    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', readonly=True)
    shipment_id = fields.Many2one('metal.lc.shipment', 'Shipment', readonly=True)
    landed_cost_id = fields.Many2one('stock.landed.cost', 'Landed Cost', readonly=True)
    product_id = fields.Many2one('product.product', 'Product', readonly=True)
    cost_type_id = fields.Many2one('metal.lc.cost.type', 'Charge Type', readonly=True)
    charge = fields.Char('Charge', readonly=True)
    quantity = fields.Float('Quantity', digits='Product Unit', readonly=True, aggregator='sum')
    former_cost = fields.Monetary('Cost Before', currency_field='company_currency_id', readonly=True, aggregator='sum')
    additional_cost = fields.Monetary('Charge on the Goods', currency_field='company_currency_id', readonly=True,
                                      aggregator='sum')
    final_cost = fields.Monetary('Cost After', currency_field='company_currency_id', readonly=True, aggregator='sum')
    per_unit = fields.Float('Charge per Unit', digits='Product Price', readonly=True, aggregator='avg')

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(SQL("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT adj.id AS id,
                       cost.date AS date,
                       cost.company_id AS company_id,
                       cost.mt_lc_id AS lc_id,
                       cost.mt_shipment_id AS shipment_id,
                       cost.id AS landed_cost_id,
                       adj.product_id AS product_id,
                       ctype.id AS cost_type_id,
                       COALESCE(line.name, '') AS charge,
                       adj.quantity AS quantity,
                       adj.former_cost AS former_cost,
                       adj.additional_landed_cost AS additional_cost,
                       adj.former_cost + adj.additional_landed_cost AS final_cost,
                       CASE WHEN adj.quantity != 0 THEN adj.additional_landed_cost / adj.quantity ELSE 0 END AS per_unit
                  FROM stock_valuation_adjustment_lines adj
                  JOIN stock_landed_cost cost ON cost.id = adj.cost_id AND cost.state = 'done'
             LEFT JOIN stock_landed_cost_lines line ON line.id = adj.cost_line_id
             LEFT JOIN metal_lc_cost_type ctype ON ctype.product_id = line.product_id
            )
        """, SQL.identifier(self._table)))
