from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
from .product import counts_text


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    mt_lc_id = fields.Many2one(
        'metal.lc', string='Letter of Credit', index='btree_not_null', tracking=True, copy=False,
        domain="[('company_id', 'parent_of', company_id), ('state', 'not in', ('closed', 'cancel'))]",
        help="Goods received for this order get a lot named after the LC number.")
    mt_count_summary = fields.Char('Coils / Pieces', compute='_compute_mt_count_summary')
    mt_lc_ids = fields.Many2many('metal.lc', string='Letters of Credit', compute='_compute_mt_lc_ids',
                                 help="Every LC this order's goods came under: each shipment brings its own.")

    def _compute_mt_lc_ids(self):
        Goods = self.env['metal.packing.list.goods'].sudo()
        for order in self:
            packings = Goods.search([('purchase_id', '=', order.id)]).packing_id if order.id else Goods.packing_id
            order.mt_lc_ids = order.mt_lc_id | packings.lc_id
            order.mt_shipment_ids = packings.shipment_id | order.sudo().picking_ids.mt_shipment_id
            order.mt_lc_count = len(order.mt_lc_ids)
            order.mt_shipment_count = len(order.mt_shipment_ids)
    mt_packing_count = fields.Integer('Shipping Lists', compute='_compute_mt_packing_count')
    mt_lc_count = fields.Integer('LC Count', compute='_compute_mt_lc_ids')
    mt_shipment_ids = fields.Many2many('metal.lc.shipment', string='Shipments', compute='_compute_mt_lc_ids')
    mt_shipment_count = fields.Integer('Shipment Count', compute='_compute_mt_lc_ids')

    def action_mt_view_lcs(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_lc')
        action.update({'domain': [('id', 'in', self.mt_lc_ids.ids)], 'context': {'create': False}})
        if len(self.mt_lc_ids) == 1:
            action.update({'view_mode': 'form', 'views': [(False, 'form')], 'res_id': self.mt_lc_ids.id})
        return action

    mt_sold_kg = fields.Float('Sold Weight', digits='Product Unit', compute='_compute_mt_sold_kg')

    def _compute_mt_sold_kg(self):
        Report = self.env['metal.lot.sales.report'].sudo()
        sold = dict(Report._read_group([('purchase_id', 'in', self.ids)], ['purchase_id'], ['qty:sum'])) if self.ids else {}
        for order in self:
            order.mt_sold_kg = sold.get(order, 0.0)

    def action_mt_view_sold(self):
        """Which products bought on this order were sold, lot by lot: kg, cost, sales and margin."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_lot_sales_report')
        action.update({'domain': [('purchase_id', '=', self.id)], 'context': {'search_default_group_product': 1},
                       'name': self.env._('Sold Products of %s', self.name)})
        return action

    def action_mt_view_shipments(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_lc_shipment')
        action.update({'domain': [('id', 'in', self.mt_shipment_ids.ids)], 'context': {'create': False}})
        if len(self.mt_shipment_ids) == 1:
            action.update({'view_mode': 'form', 'views': [(False, 'form')], 'res_id': self.mt_shipment_ids.id})
        return action

    def _mt_packing_domain(self):
        """Shipping lists carrying goods of these orders (older lists: coils on their purchase lines)."""
        return ['|', ('goods_ids.purchase_id', 'in', self.ids), ('line_ids.purchase_order_id', 'in', self.ids)]

    def _compute_mt_packing_count(self):
        Packing = self.env['metal.packing.list'].sudo()  # a buyer may count them without the LC right
        for order in self:
            order.mt_packing_count = Packing.search_count(order._mt_packing_domain()) if order.id else 0

    def action_mt_view_packing_lists(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_packing_list')
        action.update({'domain': self._mt_packing_domain(), 'context': {'create': False}})
        return action

    def action_mt_new_packing_list(self):
        """The supplier made goods ready: choose which lines and how many kg go in this shipment."""
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        if self.filtered(lambda o: o.state not in ('purchase', 'done')):
            raise UserError(self.env._("Confirm the purchase order first; a shipping list is made for confirmed orders."))
        return {
            'type': 'ir.actions.act_window', 'res_model': 'metal.shipping.wizard', 'view_mode': 'form',
            'target': 'new', 'name': self.env._('New Shipping List'),
            'context': {'active_model': 'purchase.order', 'active_ids': self.ids},
        }

    @api.depends('order_line.mt_count_qty', 'order_line.mt_count_uom_id')
    def _compute_mt_count_summary(self):
        for order in self:
            totals = defaultdict(float)
            for line in order.order_line.filtered(lambda l: l.mt_count_qty and l.mt_count_uom_id):
                totals[line.mt_count_uom_id] += line.mt_count_qty
            order.mt_count_summary = counts_text(totals)


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    mt_count_uom_id = fields.Many2one(
        'uom.uom', 'Coil / Crate', compute='_compute_mt_count_uom_id', store=True, readonly=False, precompute=True,
        domain="[('id', 'in', mt_allowed_count_uom_ids)]")
    mt_count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit', help="Coils or pieces ordered.")

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        """The forms of the product, and always Mother Coil / Coil / Crate: the order says which one it buys."""
        single = self.env['metal.product.form']._mt_single_item_uoms()
        for line in self:
            line.mt_allowed_count_uom_ids = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id | single

    @api.depends('product_id')
    def _compute_mt_count_uom_id(self):
        for line in self:
            if not line.product_id:
                continue
            allowed = line.mt_allowed_count_uom_ids
            if line.mt_count_uom_id not in allowed or not line.mt_count_uom_id:
                forms = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id
                line.mt_count_uom_id = forms[:1] or self.env.ref('dotbd_metal_trade.uom_mother_coil', raise_if_not_found=False)

    @api.onchange('mt_count_qty', 'mt_count_uom_id')
    def _onchange_mt_count_qty(self):
        for line in self:
            nominal = line.product_id.product_tmpl_id._mt_nominal_weight(line.mt_count_uom_id) if line.product_id else 0.0
            if line.mt_count_qty and nominal:
                line.product_qty = line.product_id.uom_id._compute_quantity(
                    line.mt_count_qty * nominal, line.product_uom_id or line.product_id.uom_id, round=False)

    def _prepare_stock_move_vals(self, picking, price_unit, product_uom_qty, product_uom):
        values = super()._prepare_stock_move_vals(picking, price_unit, product_uom_qty, product_uom)
        values['mt_count_uom_id'] = self.mt_count_uom_id.id
        if self.mt_count_qty:
            planned = sum(self.move_ids.filtered(
                lambda m: m.state != 'cancel' and m.location_dest_id.usage != 'supplier').mapped('mt_count_qty'))
            values['mt_count_qty'] = max(self.mt_count_qty - planned, 0.0)
        return values
