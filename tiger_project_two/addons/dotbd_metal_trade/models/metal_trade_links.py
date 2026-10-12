from odoo import fields, models
from odoo.exceptions import UserError


class MetalTradeLinks(models.AbstractModel):
    """Smart buttons shared by the LC, the shipment and the shipping list.

    Each model says which lots, orders, lists and bills belong to it; the stock, history, valuation, sales and the
    rest follow from its coils (lots), so every document opens the same standard Odoo screens.
    """
    _name = 'metal.trade.links'
    _description = 'Metal Trade Smart Buttons'

    mt_link_product_count = fields.Integer('Linked Products', compute='_compute_mt_links')
    mt_link_move_count = fields.Integer('Linked Stock Moves', compute='_compute_mt_links')
    mt_link_valuation_count = fields.Integer('Linked Valuations', compute='_compute_mt_links')
    mt_link_sale_count = fields.Integer('Linked Sales', compute='_compute_mt_links')
    mt_link_sold_kg = fields.Float('Linked Sold Weight', digits='Product Unit', compute='_compute_mt_links')
    mt_link_purchase_count = fields.Integer('Linked Purchases', compute='_compute_mt_links')
    mt_link_bill_count = fields.Integer('Linked Bills', compute='_compute_mt_links')
    mt_link_landed_count = fields.Integer('Linked Landed Costs', compute='_compute_mt_links')
    mt_link_lc_count = fields.Integer('Linked LCs', compute='_compute_mt_links')
    mt_link_shipment_count = fields.Integer('Linked Shipments', compute='_compute_mt_links')
    mt_link_packing_count = fields.Integer('Linked Shipping Lists', compute='_compute_mt_links')

    # ------------------------------------------------------------ what belongs to the record (per model)

    def _mt_link_lots(self):
        return self.env['stock.lot']

    def _mt_link_purchases(self):
        return self.env['purchase.order']

    def _mt_link_packings(self):
        return self.env['metal.packing.list']

    def _mt_link_shipments(self):
        return self.env['metal.lc.shipment']

    def _mt_link_lcs(self):
        return self.env['metal.lc']

    def _mt_link_pickings(self):
        return self.env['stock.picking']

    def _mt_link_landed(self):
        return self.env['stock.landed.cost']

    def _mt_link_bills(self):
        """The goods bills of the shipping lists and the bills of the charges."""
        packings = self._mt_link_packings()
        charges = self.env['metal.lc.cost.line'].sudo().search([
            '|', ('shipment_id', 'in', self._mt_link_shipments().ids), ('lc_id', 'in', self._mt_link_lcs().ids)])
        return (packings.bill_ids | charges.bill_id).filtered(lambda m: m.state != 'cancel')

    # ------------------------------------------------------------ what follows from the coils

    def _mt_link_move_lines(self):
        lots = self._mt_link_lots()
        if not lots:
            return self.env['stock.move.line']
        return self.env['stock.move.line'].search([('lot_id', 'in', lots.ids), ('state', '=', 'done')])

    def _mt_link_moves(self):
        return self._mt_link_move_lines().move_id | self._mt_link_pickings().move_ids.filtered(
            lambda m: m.state == 'done')

    def _mt_link_products(self):
        return self._mt_link_lots().product_id | self._mt_link_purchases().order_line.product_id | \
            self._mt_link_packings().goods_ids.product_id

    def _mt_link_sales(self):
        return self._mt_link_move_lines().filtered(
            lambda l: l.location_dest_id.usage == 'customer').move_id.sale_line_id.order_id

    def _compute_mt_links(self):
        for record in self:
            moves = record._mt_link_moves()
            record.mt_link_product_count = len(record._mt_link_products())
            record.mt_link_move_count = len(record._mt_link_move_lines() | moves.move_line_ids)
            record.mt_link_valuation_count = len(moves.filtered(lambda m: m.is_in or m.is_out))
            record.mt_link_sale_count = len(record._mt_link_sales())
            [(sold,)] = self.env['metal.lot.sales.report'].sudo()._read_group(
                record._mt_link_sold_domain(), [], ['qty:sum']) if record.id else [(0.0,)]
            record.mt_link_sold_kg = sold or 0.0
            record.mt_link_purchase_count = len(record._mt_link_purchases())
            record.mt_link_bill_count = len(record._mt_link_bills())
            record.mt_link_landed_count = len(record._mt_link_landed())
            record.mt_link_lc_count = len(record._mt_link_lcs())
            record.mt_link_shipment_count = len(record._mt_link_shipments())
            record.mt_link_packing_count = len(record._mt_link_packings())

    # ------------------------------------------------------------ the buttons

    def _mt_link_window(self, xmlid, records, context=None, name=None):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        action.update({'domain': [('id', 'in', records.ids)], 'context': dict(context or {}, create=False)})
        if name:
            action['name'] = name
        if len(records) == 1 and 'form' in (action.get('view_mode') or ''):
            action.update({'view_mode': 'form', 'views': [(False, 'form')], 'res_id': records.id})
        return action

    def action_mt_link_products(self):
        return self._mt_link_window('product.product_normal_action', self._mt_link_products())

    def action_mt_link_stock(self):
        """What is on hand of these coils, per location."""
        self.ensure_one()
        lots = self._mt_link_lots()
        if not lots:
            raise UserError(self.env._("No coil has been received yet."))
        action = self.env['stock.quant'].with_context(search_default_internal_loc=1)._get_quants_action()
        action['domain'] = [('lot_id', 'in', lots.ids)]
        action['name'] = self.env._('Stock')
        return action

    def action_mt_link_moves(self):
        """Every move of these coils: received, moved, cut, sold, returned."""
        lines = self._mt_link_move_lines() | self._mt_link_moves().move_line_ids
        action = self._mt_link_window('stock.stock_move_line_action', lines, name=self.env._('Stock History'))
        action.pop('res_id', None)
        action.update({'view_mode': 'list,form', 'views': [(False, 'list'), (False, 'form')]})
        return action

    def action_mt_link_valuation(self):
        """The value of every move in and out: the costing history of these goods."""
        moves = self._mt_link_moves().filtered(lambda m: m.is_in or m.is_out)
        action = self._mt_link_window('stock_account.stock_move_valuation_action', moves,
                                      name=self.env._('Valuation History'))
        action.pop('res_id', None)
        action.update({'view_mode': 'list', 'views': [(self.env.ref('stock_account.stock_move_view_list_valuation').id,
                                                       'list')]})
        return action

    def action_mt_link_cost_history(self):
        """Odoo's unit cost history (average cost after each move) of the products."""
        self.ensure_one()
        products = self._mt_link_products()
        action = self.env['ir.actions.act_window']._for_xml_id('stock_account.stock_avco_report_action')
        action.update({'domain': [('product_id', 'in', products.ids)], 'context': {'create': False},
                       'name': self.env._('Unit Cost History')})
        return action

    def _mt_link_sold_domain(self):
        """The rows of Sales per Product & Lot that belong to this record (its own lot field on the report)."""
        field = {'metal.lc': 'lc_id', 'metal.lc.shipment': 'shipment_id', 'metal.packing.list': 'packing_id'}[self._name]
        return [(field, 'in', self.ids)]

    def action_mt_link_sold(self):
        """Which products of this record were sold, lot by lot: kg, cost, sales and margin."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_lot_sales_report')
        action.update({'domain': self._mt_link_sold_domain(), 'context': {'search_default_group_product': 1},
                       'name': self.env._('Sold Products of %s', self.display_name)})
        return action

    def action_mt_print_sold(self):
        self.ensure_one()
        rows = self.env['metal.lot.sales.report'].search(self._mt_link_sold_domain())
        if not rows:
            raise UserError(self.env._('Nothing of %s has been sold yet.', self.display_name))
        return self.env.ref('dotbd_metal_trade.action_report_metal_lot_sales').report_action(rows)

    def action_mt_link_sales(self):
        return self._mt_link_window('sale.action_orders', self._mt_link_sales())

    def action_mt_link_purchases(self):
        return self._mt_link_window('purchase.purchase_form_action', self._mt_link_purchases())

    def action_mt_link_bills(self):
        return self._mt_link_window('account.action_move_in_invoice_type', self._mt_link_bills())

    def action_mt_link_landed(self):
        return self._mt_link_window('stock_landed_costs.action_stock_landed_cost', self._mt_link_landed())

    def action_mt_link_lcs(self):
        return self._mt_link_window('dotbd_metal_trade.action_metal_lc', self._mt_link_lcs())

    def action_mt_link_shipments(self):
        return self._mt_link_window('dotbd_metal_trade.action_metal_lc_shipment', self._mt_link_shipments())

    def action_mt_link_packings(self):
        return self._mt_link_window('dotbd_metal_trade.action_metal_packing_list', self._mt_link_packings())


class MetalLcShipment(models.Model):
    _name = 'metal.lc.shipment'
    _inherit = ['metal.lc.shipment', 'metal.trade.links']

    def _mt_link_lots(self):
        return self.lot_ids

    def _mt_link_purchases(self):
        return self.line_ids.purchase_line_id.order_id | self.picking_ids.purchase_id

    def _mt_link_packings(self):
        return self.env['metal.packing.list'].search([('shipment_id', 'in', self.ids)])

    def _mt_link_shipments(self):
        return self

    def _mt_link_lcs(self):
        return self.lc_id

    def _mt_link_pickings(self):
        return self.picking_ids

    def _mt_link_landed(self):
        return self.landed_cost_ids

    def _mt_link_bills(self):
        charges = self.cost_line_ids.bill_id
        return (self._mt_link_packings().bill_ids | charges).filtered(lambda m: m.state != 'cancel')

    def action_mt_bill_costs(self):
        """One vendor bill per supplier for every charge of the shipment not billed yet."""
        self.ensure_one()
        charges = self.cost_line_ids.filtered(
            lambda l: l.state in ('draft', 'confirmed') and not l.bill_id and not l.is_deposit and not l.move_id)
        if not charges:
            raise UserError(self.env._("Every charge of %s is billed already.", self.display_name))
        # one agent usually bills them all: a charge left without Paid To goes to the only one given
        paid_to = charges.partner_id
        if len(paid_to) == 1:
            charges.filtered(lambda l: not l.partner_id).partner_id = paid_to
        return charges.action_create_vendor_bill()


class MetalPackingList(models.Model):
    _name = 'metal.packing.list'
    _inherit = ['metal.packing.list', 'metal.trade.links']

    def _mt_link_lots(self):
        return self.line_ids.lot_id

    def _mt_link_purchases(self):
        return self.goods_ids.purchase_id

    def _mt_link_packings(self):
        return self

    def _mt_link_shipments(self):
        return self.shipment_id

    def _mt_link_lcs(self):
        return self.lc_id

    def _mt_link_pickings(self):
        return self.line_ids.move_line_id.picking_id

    def _mt_link_landed(self):
        return self.shipment_id.landed_cost_ids

    def _mt_link_bills(self):
        return self.bill_ids.filtered(lambda m: m.state != 'cancel')


class MetalLc(models.Model):
    _name = 'metal.lc'
    _inherit = ['metal.lc', 'metal.trade.links']

    def _mt_link_lots(self):
        return self.env['stock.lot'].search([('mt_lc_id', 'in', self.ids)])

    def _mt_link_purchases(self):
        return self.all_purchase_ids

    def _mt_link_packings(self):
        return self.env['metal.packing.list'].search([('lc_id', 'in', self.ids)])

    def _mt_link_shipments(self):
        return self.shipment_ids

    def _mt_link_lcs(self):
        return self

    def _mt_link_pickings(self):
        return self._mt_all_receipts()

    def _mt_link_landed(self):
        return self.env['stock.landed.cost'].search([('mt_lc_id', 'in', self.ids)])
