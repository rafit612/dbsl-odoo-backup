from collections import defaultdict

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError

from .product import _fmt, counts_text


class MetalLc(models.Model):
    _name = 'metal.lc'
    _description = 'Letter of Credit'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'open_date desc, id desc'
    # an LC opened by the parent company can be used by its branches (account.journal pattern)
    _check_company_domain = models.check_company_domain_parent_of
    _check_company_auto = True

    name = fields.Char('LC Number', required=True, tracking=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    company_currency_id = fields.Many2one(related='company_id.currency_id', string='Company Currency')
    currency_id = fields.Many2one('res.currency', 'LC Currency', required=True,
                                  default=lambda self: self.env.company.currency_id)
    partner_id = fields.Many2one('res.partner', 'Beneficiary (Vendor)', required=True, tracking=True,
                                 check_company=True)
    # 20.0 removed res.bank; a bank is identified by name/BIC now
    bank_name = fields.Char('Issuing Bank', tracking=True)
    bank_reference = fields.Char('Bank Reference')
    amount = fields.Monetary('LC Amount', currency_field='currency_id', tracking=True)
    margin_percent = fields.Float('Margin %', help="Cash margin kept by the bank.")
    open_date = fields.Date('Opening Date', default=fields.Date.context_today, tracking=True)
    shipment_date = fields.Date('Last Shipment Date', tracking=True)
    expiry_date = fields.Date('Expiry Date', tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('open', 'Opened'),
        ('shipped', 'Shipped'),
        ('received', 'Goods Received'),
        ('closed', 'Closed'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True)
    note = fields.Html('Notes')

    purchase_ids = fields.One2many('purchase.order', 'mt_lc_id', 'Purchase Orders')
    landed_cost_ids = fields.One2many('stock.landed.cost', 'mt_lc_id', 'Landed Costs')
    lot_ids = fields.One2many('stock.lot', 'mt_lc_id', 'Lots')
    process_ids = fields.One2many('metal.process.order', 'lc_id', 'Processing Orders')

    purchase_count = fields.Integer(compute='_compute_counts')
    receipt_count = fields.Integer(compute='_compute_counts')
    delivery_count = fields.Integer(compute='_compute_counts')
    lot_count = fields.Integer(compute='_compute_counts')
    landed_cost_count = fields.Integer(compute='_compute_counts')
    process_count = fields.Integer(compute='_compute_counts')

    purchase_value = fields.Monetary('Purchase Value', compute='_compute_figures', currency_field='company_currency_id')
    landed_cost_value = fields.Monetary('Landed Cost Amount', compute='_compute_figures', currency_field='company_currency_id')
    purchased_qty = fields.Float('Ordered Weight', compute='_compute_figures', digits='Product Unit')
    received_qty = fields.Float('Received Weight', compute='_compute_figures', digits='Product Unit')
    received_count_text = fields.Char('Received Coils / Pieces', compute='_compute_figures')
    processed_qty = fields.Float('Weight Cut', compute='_compute_figures', digits='Product Unit')
    wastage_qty = fields.Float('Cutting Wastage', compute='_compute_figures', digits='Product Unit')
    sold_qty = fields.Float('Sold Weight', compute='_compute_figures', digits='Product Unit',
                            help="Delivered to customers minus customer returns.")
    sold_count_text = fields.Char('Sold Coils / Pieces', compute='_compute_figures')
    returned_qty = fields.Float('Returned Weight', compute='_compute_figures', digits='Product Unit')
    revenue = fields.Monetary('Sales Revenue', compute='_compute_figures', currency_field='company_currency_id',
                              help="Delivered weight × untaxed sales price of the order line, minus returns.")
    cogs = fields.Monetary('Cost of Goods Sold', compute='_compute_figures', currency_field='company_currency_id')
    gross_profit = fields.Monetary('Gross Profit', compute='_compute_figures', currency_field='company_currency_id')
    margin_pct = fields.Float('Margin (%)', compute='_compute_figures', digits=(16, 2))
    remaining_qty = fields.Float('Weight in Stock', compute='_compute_figures', digits='Product Unit')
    remaining_count_text = fields.Char('Coils / Pieces in Stock', compute='_compute_figures')
    remaining_value = fields.Monetary('Stock Value', compute='_compute_figures', currency_field='company_currency_id')
    product_summary_html = fields.Html('By Product', compute='_compute_figures', sanitize=False)

    _name_company_uniq = models.Constraint('unique(name, company_id)', 'An LC number must be unique per company.')

    # ------------------------------------------------------------------ computes

    def _mt_receipts(self):
        return self.purchase_ids.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming' and p.state == 'done')

    def _mt_done_lines(self):
        return self.env['stock.move.line'].sudo().search([('lot_id', 'in', self.lot_ids.ids), ('state', '=', 'done')])

    def _compute_counts(self):
        for lc in self:
            lines = lc._mt_done_lines()
            lc.purchase_count = len(lc.purchase_ids)
            lc.receipt_count = len(lc.purchase_ids.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming'))
            lc.delivery_count = len(lines.filtered(lambda l: l.location_dest_id.usage == 'customer').picking_id)
            lc.lot_count = len(lc.lot_ids)
            lc.landed_cost_count = len(lc.landed_cost_ids)
            lc.process_count = len(lc.process_ids)

    def _compute_figures(self):
        today = fields.Date.context_today(self)
        for lc in self:
            company = lc.company_id
            currency = lc.company_currency_id
            per_product = defaultdict(lambda: defaultdict(float))
            per_product_counts = defaultdict(lambda: defaultdict(float))

            orders = lc.purchase_ids.filtered(lambda p: p.state in ('purchase', 'done'))
            lc.purchase_value = sum(
                po.currency_id._convert(po.amount_untaxed, currency, company, po.date_order or today) for po in orders)
            lc.purchased_qty = sum(
                line.uom_id._compute_quantity(line.product_qty, line.product_id.uom_id, round=False)
                for line in orders.order_line.filtered(lambda l: l.product_id and not l.display_type))
            lc.landed_cost_value = sum(lc.landed_cost_ids.filtered(lambda c: c.state == 'done').mapped('amount_total'))

            received = sold = returned = revenue = cogs = 0.0
            received_counts, sold_counts = defaultdict(float), defaultdict(float)
            for ml in lc._mt_done_lines():
                src, dest = ml.location_id.usage, ml.location_dest_id.usage
                qty, count, form = ml.quantity_product_uom, ml.mt_count_qty, ml.mt_count_uom_id
                row = per_product[ml.product_id]
                if src == 'supplier' and dest == 'internal':
                    received += qty
                    received_counts[form] += count
                    row['received'] += qty
                elif src == 'internal' and dest == 'supplier':
                    received -= qty
                    received_counts[form] -= count
                    row['received'] -= qty
                elif src == 'internal' and dest == 'customer':
                    sold += qty
                    sold_counts[form] += count
                    row['sold'] += qty
                    revenue += qty * lc._mt_unit_price(ml.move_id.sale_line_id)
                    cogs += lc._mt_line_value(ml)
                elif src == 'customer' and dest == 'internal':
                    sold -= qty
                    sold_counts[form] -= count
                    returned += qty
                    row['sold'] -= qty
                    revenue -= qty * lc._mt_unit_price(ml.move_id.sale_line_id)
                    cogs -= lc._mt_line_value(ml)
            lc.received_qty = received
            lc.received_count_text = counts_text(received_counts)
            lc.sold_qty = sold
            lc.sold_count_text = counts_text(sold_counts)
            lc.returned_qty = returned
            lc.revenue = revenue
            lc.cogs = cogs
            lc.gross_profit = revenue - cogs
            lc.margin_pct = (revenue - cogs) / revenue * 100 if revenue else 0.0

            done_orders = lc.process_ids.filtered(lambda o: o.state == 'done')
            lc.processed_qty = sum(done_orders.mapped('consumed_qty'))
            lc.wastage_qty = sum(done_orders.mapped('wastage_qty'))

            quants = self.env['stock.quant'].sudo().search(
                [('lot_id', 'in', lc.lot_ids.ids), ('location_id.usage', '=', 'internal')])
            lc.remaining_qty = sum(quants.mapped('quantity'))
            lc.remaining_value = sum(quants.mapped('value'))
            for quant in quants:
                per_product[quant.product_id]['stock'] += quant.quantity
            remaining_counts = defaultdict(float)
            for product, uom, count in self.env['metal.stock.count.report'].sudo()._read_group(
                    [('lc_id', '=', lc.id), ('count_uom_id', '!=', False)], ['product_id', 'count_uom_id'], ['count_qty:sum']):
                remaining_counts[uom] += count
                per_product_counts[product][uom] += count
            lc.remaining_count_text = counts_text(remaining_counts)
            lc.product_summary_html = lc._mt_summary_table(per_product, per_product_counts)

    def _mt_unit_price(self, sale_line):
        """Untaxed sales price per product unit in company currency."""
        if not sale_line:
            return 0.0
        qty = sale_line.product_uom_id._compute_quantity(sale_line.product_uom_qty, sale_line.product_id.uom_id, round=False)
        if not qty:
            return 0.0
        order = sale_line.order_id
        return order.currency_id._convert(sale_line.price_subtotal / qty, self.company_currency_id, self.company_id,
                                          order.date_order or fields.Date.context_today(self), round=False)

    def _mt_line_value(self, move_line):
        move = move_line.move_id
        total = sum(move.move_line_ids.mapped('quantity_product_uom'))
        return move.value * move_line.quantity_product_uom / total if total else 0.0

    def _mt_summary_table(self, per_product, per_product_counts):
        if not per_product:
            return False
        head = Markup('<table class="table table-sm o_main_table"><thead><tr><th>%s</th><th class="text-end">%s</th>'
                      '<th class="text-end">%s</th><th class="text-end">%s</th><th class="text-end">%s</th></tr></thead><tbody>') % (
            self.env._('Product'), self.env._('Received'), self.env._('Sold'), self.env._('In Stock'),
            self.env._('Coils / Pieces in Stock'))
        rows = Markup('')
        for product, vals in sorted(per_product.items(), key=lambda kv: kv[0].display_name):
            rows += Markup('<tr><td>%s</td><td class="text-end">%s</td><td class="text-end">%s</td>'
                           '<td class="text-end">%s</td><td class="text-end">%s</td></tr>') % (
                escape(product.display_name), _fmt(vals['received']), _fmt(vals['sold']),
                '%s %s' % (_fmt(vals['stock']), product.uom_id.name), counts_text(per_product_counts[product]))
        return head + rows + Markup('</tbody></table>')

    # ------------------------------------------------------------------ state buttons

    def action_open(self):
        for lc in self:
            untracked = lc.purchase_ids.order_line.product_id.filtered(lambda p: p.is_storable and p.tracking != 'lot')
            if untracked:
                lc.message_post(body=self.env._(
                    "These products are not tracked by lot, so their stock cannot be linked to this LC: %s",
                    ', '.join(untracked.mapped('display_name'))))
        self.write({'state': 'open'})

    def action_shipped(self):
        self.write({'state': 'shipped'})

    def action_received(self):
        self.write({'state': 'received'})

    def action_close(self):
        self.write({'state': 'closed'})

    def action_cancel(self):
        if self.purchase_ids.filtered(lambda p: p.state in ('purchase', 'done')):
            raise UserError(self.env._("Cancel or unlink the confirmed purchase orders before cancelling the LC."))
        self.write({'state': 'cancel'})

    def action_draft(self):
        self.write({'state': 'draft'})

    # ------------------------------------------------------------------ smart buttons

    def _mt_window(self, xmlid, domain, context=None):
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        action.update({'domain': domain, 'context': dict(context or {})})
        return action

    def action_view_purchases(self):
        self.ensure_one()
        return self._mt_window('purchase.purchase_form_action', [('mt_lc_id', '=', self.id)], {
            'default_mt_lc_id': self.id, 'default_partner_id': self.partner_id.id})

    def action_view_receipts(self):
        self.ensure_one()
        pickings = self.purchase_ids.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming')
        return self._mt_window('stock.action_picking_tree_all', [('id', 'in', pickings.ids)], {'create': False})

    def action_view_deliveries(self):
        self.ensure_one()
        pickings = self._mt_done_lines().filtered(lambda l: l.location_dest_id.usage == 'customer').picking_id
        return self._mt_window('stock.action_picking_tree_all', [('id', 'in', pickings.ids)], {'create': False})

    def action_view_lots(self):
        self.ensure_one()
        return self._mt_window('stock.action_production_lot_form', [('mt_lc_id', '=', self.id)], {'default_mt_lc_id': self.id})

    def action_view_landed_costs(self):
        self.ensure_one()
        return self._mt_window('stock_landed_costs.action_stock_landed_cost', [('mt_lc_id', '=', self.id)], {'default_mt_lc_id': self.id})

    def action_create_landed_cost(self):
        self.ensure_one()
        receipts = self._mt_receipts()
        if not receipts:
            raise UserError(self.env._("Receive the goods of this LC first; landed costs are spread over validated receipts."))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Landed Cost for %s', self.name),
            'res_model': 'stock.landed.cost',
            'view_mode': 'form',
            'context': {'default_mt_lc_id': self.id, 'default_picking_ids': receipts.ids},
        }

    def action_view_stock(self):
        self.ensure_one()
        return self._mt_window('dotbd_metal_coil_trade.action_metal_stock_count_report', [('lc_id', '=', self.id)],
                               {'search_default_group_product': 1})

    def action_view_process_orders(self):
        self.ensure_one()
        return self._mt_window('dotbd_metal_coil_trade.action_metal_process_order', [('lc_id', '=', self.id)])
