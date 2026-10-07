from collections import defaultdict

from markupsafe import Markup, escape

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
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
    bank_id = fields.Many2one('res.bank', 'Issuing Bank', tracking=True)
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

    shipment_ids = fields.One2many('metal.lc.shipment', 'lc_id', 'Shipments')
    cost_line_ids = fields.One2many('metal.lc.cost.line', 'lc_id', 'Costs')
    deposit_total = fields.Monetary('Security Deposit', currency_field='company_currency_id',
                                    compute='_compute_cost_state', help="Margin paid to the bank, refundable.")
    cost_committed = fields.Monetary('Import Costs Entered', currency_field='company_currency_id',
                                     compute='_compute_cost_state')
    cost_capitalized = fields.Monetary('Import Costs in the Goods', currency_field='company_currency_id',
                                       compute='_compute_cost_state')
    cost_pending = fields.Monetary('Import Costs Not Yet in the Goods', currency_field='company_currency_id',
                                   compute='_compute_cost_state')
    # the margin is bank collateral (an asset): the bank releases it back to the main account, shipment by shipment
    # pro rata by value, and the rest at the end; the final refund must be checked
    margin_settled = fields.Monetary('Margin Released', currency_field='company_currency_id', tracking=True,
                                     help="Margin the bank has released back to your main bank account so far. Each "
                                          "shipment's Release Margin adds its share (by invoice value).")
    refund_amount = fields.Monetary('Margin Still Held', currency_field='company_currency_id', compute='_compute_refund',
                                    store=True, help="Margin paid minus margin released: still with the bank, due back.")
    refund_received = fields.Monetary('Refund Received', currency_field='company_currency_id', tracking=True)
    refund_state = fields.Selection([
        ('not_checked', 'Not Checked'),
        ('verified', 'Verified'),
        ('disputed', 'Disputed'),
        ('written_off', 'Written Off'),
    ], 'Refund Check', default='not_checked', required=True, tracking=True)
    refund_checked_by = fields.Many2one('res.users', 'Checked By', readonly=True, copy=False)
    refund_checked_on = fields.Date('Checked On', readonly=True, copy=False)
    # optional journal entries (AD-23): release and refund both move the collateral back to the bank
    mt_post_entries = fields.Boolean(related='company_id.mt_lc_post_entries')
    margin_settled_booked = fields.Monetary('Release Booked', currency_field='company_currency_id', readonly=True,
                                            copy=False)
    refund_booked = fields.Monetary('Refund Booked', currency_field='company_currency_id', readonly=True, copy=False)
    mt_move_ids = fields.Many2many('account.move', 'metal_lc_account_move_rel', 'lc_id', 'move_id',
                                   'Margin Entries', readonly=True, copy=False)
    shipment_count = fields.Integer(compute='_compute_counts')
    purchase_ids = fields.One2many('purchase.order', 'mt_lc_id', 'Purchase Orders')
    all_purchase_ids = fields.Many2many('purchase.order', string='Purchase Orders of this LC', compute='_compute_all_purchase_ids',
                                        help="Every order with goods sent under this LC, and the orders put on it by hand. "
                                             "An order can have goods under several LCs: each shipment brings its own LC.")
    landed_cost_ids = fields.One2many('stock.landed.cost', 'mt_lc_id', 'Landed Costs')
    lot_ids = fields.One2many('stock.lot', 'mt_lc_id', 'Lots')
    process_ids = fields.One2many('metal.process.order', 'lc_id', 'Processing Orders')

    purchase_count = fields.Integer(compute='_compute_counts')
    receipt_count = fields.Integer(compute='_compute_counts')
    delivery_count = fields.Integer(compute='_compute_counts')
    lot_count = fields.Integer(compute='_compute_counts')
    landed_cost_count = fields.Integer(compute='_compute_counts')
    process_count = fields.Integer(compute='_compute_counts')
    packing_count = fields.Integer(compute='_compute_counts')
    payment_count = fields.Integer('LC Payments', compute='_compute_counts')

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

    def _mt_goods(self):
        """The goods sent under this LC (shipping lists whose Letter of Credit is this one)."""
        self.ensure_one()
        return self.env['metal.packing.list.goods'].sudo().search([('packing_id.lc_id', '=', self.id)])

    def _mt_legacy_orders(self):
        """Orders put on this LC by hand that no shipping list has touched: they count whole, as before."""
        self.ensure_one()
        Goods = self.env['metal.packing.list.goods'].sudo().with_context(active_test=False)
        return self.purchase_ids.filtered(lambda o: not Goods.search_count([('purchase_id', '=', o.id)]))

    def _compute_all_purchase_ids(self):
        for lc in self:
            lc.all_purchase_ids = lc.purchase_ids | lc._mt_goods().purchase_id

    def _mt_purchase_parts(self):
        """[(order, untaxed, total, weight)]: what this LC buys. A shipment brings its own LC, so an order whose goods
        come under two LCs counts here only for the goods sent under this one (client 2026-10-06)."""
        self.ensure_one()
        parts = []
        for goods in self._mt_goods().filtered(lambda g: g.purchase_id.state in ('purchase', 'done')):
            line = goods.purchase_line_id
            ratio = goods.sent_qty / line.product_qty if line.product_qty else 0.0
            weight = line.product_uom_id._compute_quantity(goods.sent_qty, line.product_id.uom_id, round=False)
            parts.append((line.order_id, line.price_subtotal * ratio, line.price_total * ratio, weight))
        for order in self._mt_legacy_orders().filtered(lambda o: o.state in ('purchase', 'done')):
            weight = sum(l.product_uom_id._compute_quantity(l.product_qty, l.product_id.uom_id, round=False)
                         for l in order.order_line if l.product_id and not l.display_type)
            parts.append((order, order.amount_untaxed, order.amount_total, weight))
        return parts

    def _mt_receipts(self):
        """The done receipts of this LC: those of its shipments, and of the orders put on it by hand."""
        self.ensure_one()
        pickings = self.shipment_ids.picking_ids | self._mt_legacy_orders().picking_ids
        return pickings.filtered(lambda p: p.picking_type_code == 'incoming' and p.state == 'done')

    def _mt_all_receipts(self):
        self.ensure_one()
        pickings = self.shipment_ids.picking_ids | self._mt_legacy_orders().picking_ids
        return pickings.filtered(lambda p: p.picking_type_code == 'incoming')

    def _mt_done_lines(self):
        return self.env['stock.move.line'].sudo().search([('lot_id', 'in', self.lot_ids.ids), ('state', '=', 'done')])

    def _compute_counts(self):
        for lc in self:
            lines = lc._mt_done_lines()
            lc.purchase_count = len(lc.all_purchase_ids)
            lc.shipment_count = len(lc.shipment_ids)
            lc.receipt_count = len(lc._mt_all_receipts())
            lc.delivery_count = len(lines.filtered(lambda l: l.location_dest_id.usage == 'customer').picking_id)
            lc.lot_count = len(lc.lot_ids)
            lc.landed_cost_count = len(lc.landed_cost_ids)
            lc.process_count = len(lc.process_ids)
            lc.packing_count = self.env['metal.packing.list'].sudo().search_count([('lc_id', '=', lc.id)])
            lc.payment_count = self.env['account.payment'].sudo().search_count([('mt_lc_id', '=', lc.id)])

    def _compute_figures(self):
        today = fields.Date.context_today(self)
        for lc in self:
            company = lc.company_id
            currency = lc.company_currency_id
            per_product = defaultdict(lambda: defaultdict(float))
            per_product_counts = defaultdict(lambda: defaultdict(float))

            parts = lc._mt_purchase_parts()
            lc.purchase_value = sum(
                order.currency_id._convert(untaxed, currency, company, order.date_order or today)
                for order, untaxed, _total, _weight in parts)
            lc.purchased_qty = sum(weight for _order, _untaxed, _total, weight in parts)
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
                    [('lc_id', 'in', lc.ids), ('count_uom_id', '!=', False)], ['product_id', 'count_uom_id'], ['count_qty:sum']):
                remaining_counts[uom] += count
                per_product_counts[product][uom] += count
            lc.remaining_count_text = counts_text(remaining_counts)
            lc.product_summary_html = lc._mt_summary_table(per_product, per_product_counts)

    @api.depends('cost_line_ids.amount', 'cost_line_ids.state', 'cost_line_ids.is_deposit', 'margin_settled')
    def _compute_refund(self):
        for lc in self:
            paid = sum(lc.cost_line_ids.filtered(lambda l: l.is_deposit and l.state != 'cancel').mapped('amount'))
            lc.refund_amount = paid - lc.margin_settled

    def action_mt_verify_refund(self):
        """The accountant checked the bank statement: the refund is what the bank really paid back."""
        for lc in self:
            lc.write({'refund_state': 'verified', 'refund_checked_by': self.env.user.id,
                      'refund_checked_on': fields.Date.context_today(lc)})
            lc.message_post(body=lc.env._('Margin refund checked: %(due)s due, %(received)s received.',
                                          due=lc.company_currency_id.format(lc.refund_amount),
                                          received=lc.company_currency_id.format(lc.refund_received)))

    def _mt_deposit_account(self):
        self.ensure_one()
        types = self.cost_line_ids.filtered(lambda l: l.is_deposit and l.state != 'cancel').cost_type_id
        account = types.account_id[:1]
        if not account:
            raise UserError(self.env._("Set the account of the security deposit cost type first."))
        return account

    def _mt_book(self, amount, debit, credit, label, partner=False):
        self.ensure_one()
        journal = self.company_id.mt_lc_journal_id
        if not journal:
            raise UserError(self.env._("Choose the LC journal in Settings → Metal Trade first."))
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': journal.id, 'company_id': self.company_id.id,
            'date': fields.Date.context_today(self), 'ref': '%s — %s' % (self.name, label),
            'line_ids': [
                Command.create({'name': label, 'account_id': debit.id, 'debit': amount,
                                'partner_id': partner and partner.id}),
                Command.create({'name': label, 'account_id': credit.id, 'credit': amount,
                                'partner_id': partner and partner.id}),
            ],
        })
        move.action_post()
        self.mt_move_ids = [Command.link(move.id)]
        self.message_post(body=self.env._('%(label)s booked: %(amount)s (%(move)s).', label=label,
                                          amount=self.company_currency_id.format(amount), move=move.name))
        return move

    def action_mt_book_settlement(self):
        """The bank released margin back to the main account: debit the bank, credit the deposit. Only the part
        not booked yet (release by shipment books its own share at once)."""
        require_feature(self.env, 'group_lc_manager', self.env._('Letters of Credit: manage'))
        self.ensure_one()
        amount = self.margin_settled - self.margin_settled_booked
        if self.company_currency_id.is_zero(amount):
            raise UserError(self.env._("The released margin is already booked."))
        self._mt_book(amount, self._mt_bank_account(), self._mt_deposit_account(), self.env._('Margin released'))
        self.margin_settled_booked += amount

    def _mt_bank_account(self):
        bank = self.company_id.mt_lc_bank_account_id
        if not bank:
            raise UserError(self.env._("Choose the \"Paid by Bank From\" account in Settings → Metal Trade first."))
        return bank

    def action_mt_book_refund(self):
        require_feature(self.env, 'group_lc_manager', self.env._('Letters of Credit: manage'))
        """The bank paid the margin back: debit the bank, credit the deposit."""
        self.ensure_one()
        amount = self.refund_received - self.refund_booked
        if self.company_currency_id.is_zero(amount):
            raise UserError(self.env._("The refund received is already booked."))
        bank = self.company_id.mt_lc_bank_account_id
        if not bank:
            raise UserError(self.env._("Choose the \"Paid by Bank From\" account in Settings → Metal Trade first."))
        self._mt_book(amount, bank, self._mt_deposit_account(), self.env._('Margin refunded'))
        self.refund_booked += amount

    def action_mt_close_wizard(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_lc_close')
        action['context'] = {'default_lc_id': self.id}
        return action

    @api.depends('cost_line_ids.amount', 'cost_line_ids.state', 'cost_line_ids.capitalize')
    def _compute_cost_state(self):
        for lc in self:
            lines = lc.cost_line_ids.filtered(lambda l: l.state != 'cancel')
            lc.deposit_total = sum(lines.filtered(lambda l: l.is_deposit).mapped('amount'))
            capitalising = lines.filtered('capitalize')
            lc.cost_committed = sum(capitalising.mapped('amount'))
            lc.cost_capitalized = sum(capitalising.filtered(lambda l: l.state == 'capitalized').mapped('amount'))
            lc.cost_pending = lc.cost_committed - lc.cost_capitalized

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
        self._mt_try_auto_landed_lc()

    # ------------------------------------------------------------------ charges of the credit itself

    def _mt_lc_charges_to_land(self):
        """Charges entered on the LC (not on a shipment) that add to the goods and are not in them yet."""
        self.ensure_one()
        return self.cost_line_ids.filtered(
            lambda l: not l.shipment_id and l.capitalize and not l.is_deposit and l.state == 'confirmed'
            and not l.landed_cost_id and (not l.bill_id or l.bill_id.state == 'posted'))

    def _mt_land_lc_charges(self, lines):
        """One landed cost over every received coil of the LC: each delivery takes its share by value, and each
        coil (lot) its own share of that, so the average cost moves per lot, never for the whole product."""
        self.ensure_one()
        receipts = self._mt_all_receipts().filtered(lambda p: p.state == 'done')
        if not receipts:
            raise UserError(self.env._("Receive goods under %s first.", self.display_name))
        products = receipts.move_ids.product_id.filtered(lambda p: not p.lot_valuated)
        if products:
            raise UserError(self.env._(
                'Tick "Valuation by Lot/Serial" on %s (Inventory tab of the product) so the charges stay on the coils '
                'of this LC.', ', '.join(products.mapped('display_name'))))
        landed = self.env['stock.landed.cost'].create({
            'mt_lc_id': self.id,
            'date': fields.Date.context_today(self),
            'picking_ids': [(6, 0, receipts.ids)],
            'cost_lines': [(0, 0, {
                'name': line.name or line.cost_type_id.name,
                'product_id': line.cost_type_id._mt_product().id,
                'price_unit': line.amount,
                # the invoice-value split needs one shipment; over several, Odoo's value split does the same
                'split_method': 'by_current_cost_price' if line.cost_type_id.split_method == 'mt_by_invoice_value'
                else line.cost_type_id.split_method,
                'account_id': (line.move_id and line._mt_debit_account().id) or False,
            }) for line in lines],
        })
        lines.write({'landed_cost_id': landed.id})
        landed.button_validate()
        self.message_post(body=self.env._(
            "LC charges put in the goods (%(name)s): %(amount)s over %(count)s receipt(s).",
            name=landed.name or '', amount=_fmt(sum(lines.mapped('amount'))), count=len(receipts)))
        return landed

    def _mt_try_auto_landed_lc(self):
        """When every shipment is in (Goods Received), billed LC charges go into the goods by themselves."""
        for lc in self.sudo().filtered(lambda l: l.state in ('received', 'closed')):
            lines = lc._mt_lc_charges_to_land()
            if not lines:
                continue
            try:
                with self.env.cr.savepoint():
                    lc._mt_land_lc_charges(lines)
            except UserError as error:
                lc.message_post(body=self.env._(
                    "The LC charges could not go into the goods by themselves: %s", error.args[0]))

    def action_mt_land_lc_charges(self):
        """Put the LC's own charges in the goods now, over what has been received so far."""
        self.ensure_one()
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        lines = self._mt_lc_charges_to_land()
        if not lines:
            raise UserError(self.env._(
                "No LC charge is waiting: confirm the charge (or post its vendor bill) and tick Adds to the Goods."))
        landed = self._mt_land_lc_charges(lines)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('LC charges in the goods'),
                       'message': landed.name or '', 'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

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
        return self._mt_window('purchase.purchase_form_action', [('id', 'in', self.all_purchase_ids.ids)], {
            'default_partner_id': self.partner_id.id})

    def action_view_receipts(self):
        self.ensure_one()
        return self._mt_window('stock.action_picking_tree_all', [('id', 'in', self._mt_all_receipts().ids)], {'create': False})

    def action_view_deliveries(self):
        self.ensure_one()
        pickings = self._mt_done_lines().filtered(lambda l: l.location_dest_id.usage == 'customer').picking_id
        return self._mt_window('stock.action_picking_tree_all', [('id', 'in', pickings.ids)], {'create': False})

    def action_view_lots(self):
        self.ensure_one()
        return self._mt_window('stock.action_production_lot_form', [('mt_lc_id', '=', self.id)], {'default_mt_lc_id': self.id})

    def action_view_shipments(self):
        self.ensure_one()
        return self._mt_window('dotbd_metal_trade.action_metal_lc_shipment', [('lc_id', '=', self.id)],
                               {'default_lc_id': self.id})

    def action_register_lc_payment(self):
        self.ensure_one()
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_lc_payment')
        action['context'] = {'active_id': self.id, 'active_model': 'metal.lc'}
        return action

    def action_view_lc_payments(self):
        self.ensure_one()
        return self._mt_window('account.action_account_payments_payable', [('mt_lc_id', '=', self.id)], {'create': False})

    def action_view_packing_lists(self):
        self.ensure_one()
        return self._mt_window('dotbd_metal_trade.action_metal_packing_list', [('lc_id', '=', self.id)], {
            'default_lc_id': self.id})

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
        return self._mt_window('dotbd_metal_trade.action_metal_stock_count_report', [('lc_id', '=', self.id)],
                               {'search_default_group_product': 1})

    def action_view_process_orders(self):
        self.ensure_one()
        return self._mt_window('dotbd_metal_trade.action_metal_process_order', [('lc_id', '=', self.id)])
