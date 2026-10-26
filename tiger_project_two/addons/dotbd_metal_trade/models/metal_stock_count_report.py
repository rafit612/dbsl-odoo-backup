from odoo import api, fields, models, tools
from odoo.exceptions import UserError
from odoo.tools import SQL

from .metal_access import require_feature


class MetalCountAdjustment(models.Model):
    """Corrects the number of coils / pieces without moving weight (opening counts, miscounts)."""
    _name = 'metal.count.adjustment'
    _description = 'Coil/Piece Count Adjustment'
    _check_company_auto = True
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    name = fields.Char('Reason', required=True, default=lambda self: self.env._('Count correction'))
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    product_id = fields.Many2one('product.product', required=True, check_company=True,
                                 domain="[('is_storable', '=', True)]")
    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    count_uom_id = fields.Many2one('uom.uom', 'Form', required=True, compute='_compute_count_uom_id', store=True,
                                   readonly=False, precompute=True, domain="[('id', 'in', mt_allowed_count_uom_ids)]")
    location_id = fields.Many2one('stock.location', required=True, check_company=True,
                                  domain="[('usage', '=', 'internal'), ('company_id', 'in', (company_id, False))]")
    lot_id = fields.Many2one('stock.lot', check_company=True, domain="[('product_id', '=', product_id)]")
    current_count = fields.Float('Current Count', compute='_compute_current_count', digits='Product Unit')
    new_count = fields.Float('Counted', digits='Product Unit', required=True)
    count_qty = fields.Float('Difference', digits='Product Unit', readonly=True)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Applied')], default='draft', tracking=True)

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for adjustment in self:
            adjustment.mt_allowed_count_uom_ids = adjustment.product_id.product_tmpl_id.mt_form_ids.count_uom_id

    @api.depends('product_id')
    def _compute_count_uom_id(self):
        for adjustment in self:
            forms = adjustment.product_id.product_tmpl_id.mt_form_ids.count_uom_id
            if adjustment.count_uom_id not in forms:
                adjustment.count_uom_id = forms[:1]

    @api.depends('product_id', 'location_id', 'lot_id', 'count_uom_id')
    def _compute_current_count(self):
        report = self.env['metal.stock.count.report'].sudo()
        for adjustment in self:
            if not adjustment.product_id or not adjustment.location_id or not adjustment.count_uom_id:
                adjustment.current_count = 0.0
                continue
            data = report._read_group([
                ('product_id', '=', adjustment.product_id.id),
                ('location_id', '=', adjustment.location_id.id),
                ('lot_id', '=', adjustment.lot_id.id or False),
                ('count_uom_id', '=', adjustment.count_uom_id.id),
            ], [], ['count_qty:sum'])
            adjustment.current_count = data[0][0] or 0.0

    def action_apply(self):
        require_feature(self.env, 'group_count_adjustment', self.env._('Count Adjustments'))
        for adjustment in self:
            if adjustment.state != 'draft':
                raise UserError(self.env._("Only draft adjustments can be applied."))
            adjustment.write({'count_qty': adjustment.new_count - adjustment.current_count, 'state': 'done'})
        return True


class MetalStockCountReport(models.Model):
    """On-hand weight and count per product / location / lot / form, from done move lines (03 AD-2)."""
    _name = 'metal.stock.count.report'
    _description = 'Stock by Lot and Form'
    _auto = False
    _order = 'product_id, warehouse_id, location_id, lot_id, count_uom_id'
    # the ORM flushes these fields before reading the view
    _depends = {
        'stock.move.line': ['product_id', 'location_id', 'location_dest_id', 'lot_id', 'quantity_product_uom',
                            'mt_count_qty', 'mt_count_uom_id', 'state', 'company_id'],
        'stock.location': ['usage', 'warehouse_id', 'company_id'],
        'stock.lot': ['mt_lc_id', 'mt_shipment_id', 'mt_packing_id', 'mt_purchase_id'],
        'product.product': ['product_tmpl_id'],
        'product.template': ['categ_id'],
        'metal.count.adjustment': ['product_id', 'location_id', 'lot_id', 'count_qty', 'count_uom_id', 'state'],
    }

    product_id = fields.Many2one('product.product', readonly=True)
    product_tmpl_id = fields.Many2one('product.template', readonly=True)
    categ_id = fields.Many2one('product.category', 'Product Category', readonly=True)
    location_id = fields.Many2one('stock.location', readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', readonly=True)
    lot_id = fields.Many2one('stock.lot', 'Lot', readonly=True)
    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', readonly=True)
    shipment_id = fields.Many2one('metal.lc.shipment', 'Shipment', readonly=True)
    packing_id = fields.Many2one('metal.packing.list', 'Shipping List', readonly=True)
    purchase_id = fields.Many2one('purchase.order', 'Purchase Order', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    count_uom_id = fields.Many2one('uom.uom', 'Form', readonly=True, help="Empty = loose weight")
    weight_qty = fields.Float('Weight', digits='Product Unit', readonly=True, aggregator='sum')
    count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit', readonly=True, aggregator='sum')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(SQL("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT row_number() OVER (ORDER BY x.product_id, x.location_id, x.lot_id, x.count_uom_id) AS id,
                       x.product_id, pp.product_tmpl_id, pt.categ_id, x.location_id, loc.warehouse_id,
                       x.lot_id, lot.mt_lc_id AS lc_id, lot.mt_shipment_id AS shipment_id, lot.mt_packing_id AS packing_id,
                       lot.mt_purchase_id AS purchase_id, loc.company_id, x.count_uom_id,
                       SUM(x.weight) AS weight_qty, SUM(x.cnt) AS count_qty
                  FROM (
                        SELECT ml.product_id, ml.location_dest_id AS location_id, ml.lot_id, ml.mt_count_uom_id AS count_uom_id,
                               ml.quantity_product_uom AS weight, COALESCE(ml.mt_count_qty, 0) AS cnt
                          FROM stock_move_line ml
                          JOIN stock_location l ON l.id = ml.location_dest_id
                         WHERE ml.state = 'done' AND l.usage = 'internal'
                     UNION ALL
                        SELECT ml.product_id, ml.location_id, ml.lot_id, ml.mt_count_uom_id,
                               -ml.quantity_product_uom, -COALESCE(ml.mt_count_qty, 0)
                          FROM stock_move_line ml
                          JOIN stock_location l ON l.id = ml.location_id
                         WHERE ml.state = 'done' AND l.usage = 'internal'
                     UNION ALL
                        SELECT a.product_id, a.location_id, a.lot_id, a.count_uom_id, 0, a.count_qty
                          FROM metal_count_adjustment a
                         WHERE a.state = 'done'
                       ) x
                  JOIN product_product pp ON pp.id = x.product_id
                  JOIN product_template pt ON pt.id = pp.product_tmpl_id
                  JOIN stock_location loc ON loc.id = x.location_id
             LEFT JOIN stock_lot lot ON lot.id = x.lot_id
              GROUP BY x.product_id, pp.product_tmpl_id, pt.categ_id, x.location_id, loc.warehouse_id,
                       x.lot_id, lot.mt_lc_id, lot.mt_shipment_id, lot.mt_packing_id, lot.mt_purchase_id,
                       loc.company_id, x.count_uom_id
                HAVING ROUND(SUM(x.weight)::numeric, 4) <> 0 OR ROUND(SUM(x.cnt)::numeric, 4) <> 0
            )""", SQL.identifier(self._table)))


class MetalStockFormReport(models.Model):
    """Coil & Piece stock per product / warehouse / form: on hand, reserved, free, incoming, outgoing, forecast.

    On hand comes from the lot report; reserved / incoming / outgoing from open stock moves that enter or leave the
    warehouse (moves inside one warehouse do not change its stock). Reserved count = count × reserved share of the move.
    """
    _name = 'metal.stock.form.report'
    _description = 'Coil & Piece Stock'
    _auto = False
    _order = 'product_id, warehouse_id, count_uom_id'
    _depends = {
        **MetalStockCountReport._depends,
        'stock.move': ['product_id', 'location_id', 'location_dest_id', 'state', 'quantity', 'product_qty',
                       'product_uom_qty', 'mt_count_qty', 'mt_count_uom_id', 'company_id'],
    }

    product_id = fields.Many2one('product.product', readonly=True)
    product_tmpl_id = fields.Many2one('product.template', readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    count_uom_id = fields.Many2one('uom.uom', 'Form', readonly=True, help="Empty = loose weight")
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    on_hand_count = fields.Float('On Hand', digits='Product Unit', readonly=True)
    on_hand_weight = fields.Float('On Hand Weight', digits='Product Unit', readonly=True)
    reserved_count = fields.Float('Reserved', digits='Product Unit', readonly=True)
    reserved_weight = fields.Float('Reserved Weight', digits='Product Unit', readonly=True)
    free_count = fields.Float('Free to Use', digits='Product Unit', readonly=True)
    free_weight = fields.Float('Free Weight', digits='Product Unit', readonly=True)
    incoming_count = fields.Float('Incoming', digits='Product Unit', readonly=True)
    incoming_weight = fields.Float('Incoming Weight', digits='Product Unit', readonly=True)
    outgoing_count = fields.Float('Outgoing', digits='Product Unit', readonly=True)
    outgoing_weight = fields.Float('Outgoing Weight', digits='Product Unit', readonly=True)
    forecast_count = fields.Float('Forecasted', digits='Product Unit', readonly=True)
    forecast_weight = fields.Float('Forecasted Weight', digits='Product Unit', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(SQL("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT row_number() OVER (ORDER BY x.product_id, x.warehouse_id, x.count_uom_id) AS id,
                       x.product_id, pp.product_tmpl_id, x.warehouse_id, x.company_id, x.count_uom_id,
                       SUM(x.on_w) AS on_hand_weight, SUM(x.on_c) AS on_hand_count,
                       SUM(x.res_w) AS reserved_weight, SUM(x.res_c) AS reserved_count,
                       SUM(x.on_w - x.res_w) AS free_weight, SUM(x.on_c - x.res_c) AS free_count,
                       SUM(x.in_w) AS incoming_weight, SUM(x.in_c) AS incoming_count,
                       SUM(x.out_w) AS outgoing_weight, SUM(x.out_c) AS outgoing_count,
                       SUM(x.on_w + x.in_w - x.out_w) AS forecast_weight, SUM(x.on_c + x.in_c - x.out_c) AS forecast_count
                  FROM (
                        SELECT r.product_id, r.warehouse_id, r.company_id, r.count_uom_id,
                               r.weight_qty AS on_w, r.count_qty AS on_c,
                               0::numeric AS res_w, 0::numeric AS res_c, 0::numeric AS in_w, 0::numeric AS in_c,
                               0::numeric AS out_w, 0::numeric AS out_c
                          FROM metal_stock_count_report r
                         WHERE r.warehouse_id IS NOT NULL
                     UNION ALL
                        SELECT m.product_id, ls.warehouse_id, ls.company_id, m.mt_count_uom_id, 0, 0,
                               CASE WHEN m.product_uom_qty > 0 THEN m.quantity * m.product_qty / m.product_uom_qty ELSE 0 END,
                               CASE WHEN m.product_uom_qty > 0 THEN COALESCE(m.mt_count_qty, 0) * m.quantity / m.product_uom_qty ELSE 0 END,
                               0, 0, m.product_qty, COALESCE(m.mt_count_qty, 0)
                          FROM stock_move m
                          JOIN stock_location ls ON ls.id = m.location_id
                          JOIN stock_location ld ON ld.id = m.location_dest_id
                         WHERE m.state NOT IN ('draft', 'cancel', 'done')
                           AND ls.usage = 'internal' AND ls.warehouse_id IS NOT NULL
                           AND (ld.usage <> 'internal' OR ld.warehouse_id IS DISTINCT FROM ls.warehouse_id)
                     UNION ALL
                        SELECT m.product_id, ld.warehouse_id, ld.company_id, m.mt_count_uom_id, 0, 0, 0, 0,
                               m.product_qty, COALESCE(m.mt_count_qty, 0), 0, 0
                          FROM stock_move m
                          JOIN stock_location ls ON ls.id = m.location_id
                          JOIN stock_location ld ON ld.id = m.location_dest_id
                         WHERE m.state NOT IN ('draft', 'cancel', 'done')
                           AND ld.usage = 'internal' AND ld.warehouse_id IS NOT NULL
                           AND (ls.usage <> 'internal' OR ls.warehouse_id IS DISTINCT FROM ld.warehouse_id)
                       ) x
                  JOIN product_product pp ON pp.id = x.product_id
              GROUP BY x.product_id, pp.product_tmpl_id, x.warehouse_id, x.company_id, x.count_uom_id
            )""", SQL.identifier(self._table)))


class MetalDeliveryReport(models.Model):
    """Goods delivered to customers per warehouse, per store (location) or both, in kg and coils/pieces.

    One row per done move line leaving an internal location for a customer; customer returns come back negative so
    the totals are what the customer kept.
    """
    _name = 'metal.delivery.report'
    _description = 'Delivery Report'
    _auto = False
    _order = 'date desc, id desc'
    _depends = {
        'stock.move.line': ['product_id', 'location_id', 'location_dest_id', 'lot_id', 'quantity_product_uom',
                            'mt_count_qty', 'mt_count_uom_id', 'state', 'company_id', 'date', 'picking_id', 'move_id'],
        'stock.move': ['sale_line_id'],
        'stock.picking': ['partner_id'],
        'stock.location': ['usage', 'warehouse_id', 'company_id'],
        'sale.order.line': ['order_id'],
        'sale.order': ['user_id', 'team_id'],
        'product.product': ['product_tmpl_id'],
        'product.template': ['categ_id'],
    }

    date = fields.Datetime(readonly=True)
    product_id = fields.Many2one('product.product', readonly=True)
    product_tmpl_id = fields.Many2one('product.template', readonly=True)
    categ_id = fields.Many2one('product.category', 'Product Category', readonly=True)
    warehouse_id = fields.Many2one('stock.warehouse', readonly=True)
    location_id = fields.Many2one('stock.location', 'Store', readonly=True, help="The location the goods left from.")
    lot_id = fields.Many2one('stock.lot', 'Lot', readonly=True)
    partner_id = fields.Many2one('res.partner', 'Customer', readonly=True)
    picking_id = fields.Many2one('stock.picking', 'Transfer', readonly=True)
    order_id = fields.Many2one('sale.order', 'Sales Order', readonly=True)
    sale_line_id = fields.Many2one('sale.order.line', 'Order Line', readonly=True)
    invoice_names = fields.Char('Invoice No.', compute='_compute_invoice_names',
                                help="The customer invoices (posted or draft) of the order line these goods were delivered for.")
    user_id = fields.Many2one('res.users', 'Salesperson', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    count_uom_id = fields.Many2one('uom.uom', 'Form', readonly=True, help="Empty = loose weight")
    kind = fields.Selection([('delivery', 'Delivery'), ('return', 'Return')], readonly=True)
    weight_qty = fields.Float('Weight', digits='Product Unit', readonly=True, aggregator='sum')
    count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit', readonly=True, aggregator='sum')

    def _compute_invoice_names(self):
        for row in self:
            invoices = row.sale_line_id.sudo().invoice_lines.move_id.filtered(
                lambda m: m.state in ('draft', 'posted') and m.move_type in ('out_invoice', 'out_refund'))
            row.invoice_names = ', '.join(
                m.name if m.state == 'posted' and m.name and m.name != '/' else self.env._('Draft invoice')
                for m in invoices.sorted('id')) or False

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(SQL("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT ml.id, ml.date, ml.product_id, pp.product_tmpl_id, pt.categ_id,
                       store.warehouse_id, store.id AS location_id, ml.lot_id,
                       COALESCE(p.partner_id, so.partner_id) AS partner_id, ml.picking_id,
                       so.id AS order_id, sol.id AS sale_line_id, so.user_id, ml.company_id, ml.mt_count_uom_id AS count_uom_id,
                       CASE WHEN src.usage = 'internal' THEN 'delivery' ELSE 'return' END AS kind,
                       CASE WHEN src.usage = 'internal' THEN 1 ELSE -1 END * ml.quantity_product_uom AS weight_qty,
                       CASE WHEN src.usage = 'internal' THEN 1 ELSE -1 END * COALESCE(ml.mt_count_qty, 0) AS count_qty
                  FROM stock_move_line ml
                  JOIN stock_location src ON src.id = ml.location_id
                  JOIN stock_location dst ON dst.id = ml.location_dest_id
                  JOIN stock_location store ON store.id = CASE WHEN src.usage = 'internal' THEN src.id ELSE dst.id END
                  JOIN product_product pp ON pp.id = ml.product_id
                  JOIN product_template pt ON pt.id = pp.product_tmpl_id
             LEFT JOIN stock_move m ON m.id = ml.move_id
             LEFT JOIN sale_order_line sol ON sol.id = m.sale_line_id
             LEFT JOIN sale_order so ON so.id = sol.order_id
             LEFT JOIN stock_picking p ON p.id = ml.picking_id
                 WHERE ml.state = 'done'
                   AND ((src.usage = 'internal' AND dst.usage = 'customer')
                     OR (src.usage = 'customer' AND dst.usage = 'internal'))
            )""", SQL.identifier(self._table)))
