from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .product import _fmt, counts_text


class MetalLcShipment(models.Model):
    """One partial shipment of an LC: its own BL, its own goods, its own costs (client 2026-09-21).

    An LC is opened once but the goods arrive in three or four lots. Costs must stay with the shipment that
    caused them, otherwise the duty of a heavy container lands on a light one.
    """
    _name = 'metal.lc.shipment'
    _description = 'LC Shipment'
    _inherit = ['mail.thread']
    _order = 'bl_date, id'
    _check_company_domain = models.check_company_domain_parent_of
    _check_company_auto = True

    name = fields.Char('Reference', required=True, default=lambda self: self.env._('New'), readonly=True, copy=False)
    code = fields.Char('Shipment', compute='_compute_code', help="Position of this shipment inside its LC: S1, S2...")
    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', required=True, ondelete='cascade', index=True,
                            tracking=True)
    company_id = fields.Many2one(related='lc_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='lc_id.currency_id', string='LC Currency')
    company_currency_id = fields.Many2one(related='company_id.currency_id')
    partner_id = fields.Many2one(related='lc_id.partner_id', string='Supplier', store=True)

    packing_ids = fields.One2many('metal.packing.list', 'shipment_id', 'Shipping Lists')
    # filled from the shipping lists of this shipment; typed by hand only when it has none
    supplier_invoice_ref = fields.Char('Supplier Invoice', tracking=True, compute='_compute_from_packing_lists',
                                       store=True, readonly=False)
    bl_number = fields.Char('B/L Number', tracking=True, compute='_compute_from_packing_lists', store=True,
                            readonly=False, help="Bill of lading of this shipment.")
    bl_date = fields.Date('B/L Date', tracking=True)
    etd = fields.Date('Shipped On')
    eta = fields.Date('Expected Arrival')
    arrival_date = fields.Date('Arrived On', tracking=True)
    vessel = fields.Char('Vessel / Flight')
    container_ref = fields.Char('Containers', compute='_compute_from_packing_lists', store=True, readonly=False,
                                help="Container numbers of this shipment, as on the packing list.")
    be_number = fields.Char('Customs Reference')
    be_date = fields.Date('Customs Date')

    amount = fields.Monetary('Invoice Amount', currency_field='currency_id', tracking=True,
                             compute='_compute_from_packing_lists', store=True, readonly=False,
                             help="Value of this shipment in the LC currency: the invoices of its shipping lists.")
    exchange_rate = fields.Float('Exchange Rate', digits=(12, 6), default=1.0,
                                 help="Rate used for this shipment, as on the costing sheet.")
    amount_company = fields.Monetary('Invoice Amount (Company)', currency_field='company_currency_id',
                                     compute='_compute_amount_company', store=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('in_transit', 'In Transit'),
        ('arrived', 'Arrived'),
        ('received', 'Goods Received'),
        ('costed', 'Costed'),
        ('closed', 'Closed'),
    ], default='draft', required=True, tracking=True)

    line_ids = fields.One2many('metal.lc.shipment.line', 'shipment_id', 'Products', copy=True)
    picking_ids = fields.One2many('stock.picking', 'mt_shipment_id', 'Receipts')
    lot_ids = fields.One2many('stock.lot', 'mt_shipment_id', 'Lots')
    landed_cost_ids = fields.One2many('stock.landed.cost', 'mt_shipment_id', 'Landed Costs')
    cost_line_ids = fields.One2many('metal.lc.cost.line', 'shipment_id', 'Costs')
    cost_committed = fields.Monetary('Costs Entered', currency_field='company_currency_id',
                                     compute='_compute_cost_state')
    cost_capitalized = fields.Monetary('Costs in the Goods', currency_field='company_currency_id',
                                       compute='_compute_cost_state')
    cost_pending = fields.Monetary('Costs Not Yet in the Goods', currency_field='company_currency_id',
                                   compute='_compute_cost_state')

    invoice_value = fields.Monetary('Goods Value', currency_field='company_currency_id',
                                    compute='_compute_figures', help="Total of the product lines (the sheet's K).")
    direct_cost_total = fields.Monetary('Direct Cost', currency_field='company_currency_id',
                                        compute='_compute_figures', help="Costs to spread over these goods.")
    received_qty = fields.Float('Received Weight', digits='Product Unit', compute='_compute_figures')
    received_count_text = fields.Char('Received Coils / Pieces', compute='_compute_figures')
    receipt_value = fields.Monetary('Receipt Value', currency_field='company_currency_id', compute='_compute_figures',
                                    help="What Odoo valued the received goods at, before the LC costs.")
    value_variance = fields.Monetary('Variance', currency_field='company_currency_id', compute='_compute_figures',
                                     help="Goods value on the invoice minus the value Odoo recorded at receipt.")
    cost_per_kg = fields.Float('Cost per Unit', digits='Product Price', compute='_compute_figures')
    picking_count = fields.Integer(compute='_compute_counts')
    sold_qty = fields.Float('Sold Weight', digits='Product Unit', compute='_compute_profit')
    revenue = fields.Monetary('Revenue', currency_field='company_currency_id', compute='_compute_profit')
    cogs = fields.Monetary('Cost of Goods Sold', currency_field='company_currency_id', compute='_compute_profit')
    gross_profit = fields.Monetary('Gross Profit', currency_field='company_currency_id', compute='_compute_profit')
    margin_pct = fields.Float('Margin (%)', digits=(16, 2), compute='_compute_profit')
    remaining_qty = fields.Float('In Stock', digits='Product Unit', compute='_compute_profit')
    remaining_value = fields.Monetary('Stock Value', currency_field='company_currency_id',
                                      compute='_compute_profit')
    note = fields.Html('Notes')

    _name_uniq = models.Constraint('unique(name, company_id)', 'A shipment reference must be unique per company.')

    @api.depends('lc_id.shipment_ids')
    def _compute_code(self):
        for shipment in self:
            others = shipment.lc_id.shipment_ids.sorted(lambda s: (s.bl_date or fields.Date.today(), s.id))
            shipment.code = 'S%d' % (list(others).index(shipment) + 1) if shipment in others else 'S1'

    @api.depends('amount', 'exchange_rate')
    def _compute_amount_company(self):
        for shipment in self:
            shipment.amount_company = shipment.amount * (shipment.exchange_rate or 1.0)

    @api.depends('picking_ids.state', 'line_ids.amount_company', 'landed_cost_ids.state', 'lot_ids')
    def _compute_figures(self):
        for shipment in self:
            shipment.invoice_value = sum(shipment.line_ids.mapped('amount_company')) or shipment.amount_company
            shipment.direct_cost_total = sum(
                shipment.landed_cost_ids.filtered(lambda c: c.state == 'done').mapped('amount_total'))
            lines = shipment.env['stock.move.line'].sudo().search([
                ('picking_id', 'in', shipment.picking_ids.ids), ('state', '=', 'done'),
                ('location_dest_id.usage', '=', 'internal')])
            shipment.received_qty = sum(lines.mapped('quantity_product_uom'))
            counts = {}
            for line in lines.filtered('mt_count_uom_id'):
                counts[line.mt_count_uom_id] = counts.get(line.mt_count_uom_id, 0.0) + line.mt_count_qty
            shipment.received_count_text = counts_text(counts)
            moves = lines.move_id
            # Odoo 19 adds a validated landed cost into the receipt move's own value: take it out again, this
            # figure is the value at receipt, before the LC costs (they are added once, below)
            landed = shipment.env['stock.valuation.adjustment.lines'].sudo().search([
                ('move_id', 'in', moves.ids), ('cost_id.state', '=', 'done')])
            shipment.receipt_value = sum(moves.mapped('value')) - sum(landed.mapped('additional_landed_cost'))
            shipment.value_variance = shipment.invoice_value - shipment.receipt_value
            total = shipment.receipt_value + shipment.direct_cost_total
            shipment.cost_per_kg = total / shipment.received_qty if shipment.received_qty else 0.0

    @api.depends('lot_ids')
    def _compute_profit(self):
        """Running profit of this arrival, even while the LC is still open (client testing guide, step 3)."""
        for shipment in self:
            lc = shipment.lc_id
            sold = revenue = cogs = 0.0
            lines = self.env['stock.move.line'].sudo().search([
                ('lot_id', 'in', shipment.lot_ids.ids), ('state', '=', 'done')])
            for line in lines:
                src, dest = line.location_id.usage, line.location_dest_id.usage
                if src == 'internal' and dest == 'customer':
                    sold += line.quantity_product_uom
                    revenue += line.quantity_product_uom * lc._mt_unit_price(line.move_id.sale_line_id)
                    cogs += lc._mt_line_value(line)
                elif src == 'customer' and dest == 'internal':
                    sold -= line.quantity_product_uom
                    revenue -= line.quantity_product_uom * lc._mt_unit_price(line.move_id.sale_line_id)
                    cogs -= lc._mt_line_value(line)
            quants = self.env['stock.quant'].sudo().search([
                ('lot_id', 'in', shipment.lot_ids.ids), ('location_id.usage', '=', 'internal')])
            shipment.sold_qty = sold
            shipment.revenue = revenue
            shipment.cogs = cogs
            shipment.gross_profit = revenue - cogs
            shipment.margin_pct = (revenue - cogs) / revenue * 100 if revenue else 0.0
            shipment.remaining_qty = sum(quants.mapped('quantity'))
            shipment.remaining_value = sum(quants.mapped('value'))

    @api.depends('cost_line_ids.amount', 'cost_line_ids.state', 'cost_line_ids.capitalize')
    def _compute_cost_state(self):
        for shipment in self:
            lines = shipment.cost_line_ids.filtered(lambda l: l.capitalize and l.state != 'cancel')
            shipment.cost_committed = sum(lines.mapped('amount'))
            in_goods = lines.filtered(lambda l: l.state == 'capitalized')
            shipment.cost_capitalized = sum(in_goods.mapped('amount'))
            shipment.cost_pending = shipment.cost_committed - shipment.cost_capitalized

    def _mt_value_shares(self):
        """{product id: share of the shipment value} — the sheet's column M."""
        self.ensure_one()
        total = sum(self.line_ids.mapped('amount_company'))
        if not total:
            return {}
        shares = defaultdict(float)
        for line in self.line_ids:
            shares[line.product_id.id] += line.amount_company / total
        return dict(shares)

    def _mt_try_auto_landed(self):
        """Billed charges go into the cost of the received coils by themselves: never stops a bill or a delivery."""
        for shipment in self.sudo():
            lines = shipment.cost_line_ids.filtered(
                lambda l: l.capitalize and l.state == 'confirmed' and l.bill_id.state == 'posted')
            receipts = shipment.picking_ids.filtered(lambda p: p.state == 'done' and p.picking_type_code == 'incoming')
            if not lines or not receipts:
                continue  # the goods are not received yet: the delivery will land them
            products = receipts.move_ids.product_id.filtered(lambda p: not p.lot_valuated)
            if products:
                warned = self.env.cr.precommit.data.setdefault('mt_auto_landed_warned', set())
                if shipment.id not in warned:
                    warned.add(shipment.id)
                    shipment.message_post(body=self.env._(
                        'The charges could not go into the goods cost by themselves: tick "Valuation by Lot/Serial" on %s '
                        '(Inventory tab of the product), then press Put Costs in the Goods.',
                        ', '.join(products.mapped('display_name'))))
                continue
            try:
                with self.env.cr.savepoint():
                    shipment._mt_landed_cost(lines).button_validate()
            except UserError as error:
                shipment.message_post(body=self.env._(
                    "The charges could not go into the goods cost by themselves: %s", error.args[0]))

    def action_generate_landed_cost(self):
        """Turn the confirmed costs of this shipment into one landed cost on its own receipts."""
        self.ensure_one()
        lines = self.cost_line_ids.filtered(lambda l: l.capitalize and l.state == 'confirmed')
        if not lines:
            raise UserError(self.env._(
                "No confirmed cost is waiting to go into the goods. Enter the charges and confirm them first."))
        landed = self._mt_landed_cost(lines)
        return {
            'type': 'ir.actions.act_window', 'res_model': 'stock.landed.cost', 'res_id': landed.id,
            'view_mode': 'form', 'name': self.env._('Landed Cost'),
        }

    def _mt_landed_cost(self, lines):
        """One landed cost on this shipment's receipts for the given confirmed charges."""
        self.ensure_one()
        receipts = self.picking_ids.filtered(lambda p: p.state == 'done' and p.picking_type_code == 'incoming')
        if not receipts:
            raise UserError(self.env._("Receive the goods of this shipment first."))
        unbilled = self.line_ids.purchase_line_id.filtered(lambda l: not l.invoice_lines)
        cost_lines = []
        for cost_line in lines:
            product = cost_line.cost_type_id._mt_product()
            cost_lines.append((0, 0, {
                'name': cost_line.name or cost_line.cost_type_id.name,
                'product_id': product.id,
                'price_unit': cost_line.amount,
                'split_method': cost_line.cost_type_id.split_method,
                # booked charges sit on the clearing account; the landed cost moves them into stock (AD-23)
                'account_id': (cost_line.move_id and cost_line._mt_debit_account().id)
                              or cost_line._mt_exchange_account().id or False,
            }))
        landed = self.env['stock.landed.cost'].create({
            'mt_lc_id': self.lc_id.id,
            'mt_shipment_id': self.id,
            'date': fields.Date.context_today(self),
            'picking_ids': [(6, 0, receipts.ids)],
            'cost_lines': cost_lines,
        })
        lines.write({'landed_cost_id': landed.id})
        message = self.env._('Landed cost %(name)s created from %(count)s charge(s).',
                             name=landed.name or '', count=len(lines))
        if unbilled:
            message += ' ' + self.env._(
                'Careful: %s purchase line(s) of this shipment have no vendor bill yet. Posting the bill later '
                'changes the value the cost was spread on — bill first when you can.', len(unbilled))
        self.message_post(body=message)
        return landed

    @api.depends('picking_ids')
    def _compute_counts(self):
        for shipment in self:
            shipment.picking_count = len(shipment.picking_ids)

    @api.depends('packing_ids.invoice_no', 'packing_ids.invoice_amount', 'packing_ids.invoice_date',
                 'packing_ids.bl_number', 'packing_ids.line_ids.container', 'packing_ids.line_ids.bl_number',
                 'packing_ids.active')
    def _compute_from_packing_lists(self):
        for shipment in self:
            packings = shipment.packing_ids
            if not packings:  # a shipment entered by hand keeps what was typed
                shipment.supplier_invoice_ref = shipment.supplier_invoice_ref
                shipment.bl_number = shipment.bl_number
                shipment.container_ref = shipment.container_ref
                shipment.amount = shipment.amount
                continue

            def joined(values):
                return ', '.join(dict.fromkeys(v.strip() for v in values if v and v.strip())) or False

            # a value the lists do not have stays as typed on the shipment
            shipment.supplier_invoice_ref = joined(packings.mapped('invoice_no')) or shipment.supplier_invoice_ref
            shipment.bl_number = joined(packings.mapped('bl_number') + packings.line_ids.mapped('bl_number')) \
                or shipment.bl_number
            shipment.container_ref = joined(packings.line_ids.mapped('container')) or shipment.container_ref
            today = fields.Date.context_today(shipment)
            amount = sum(
                packing.currency_id._convert(packing.invoice_amount, shipment.currency_id, shipment.company_id,
                                             packing.invoice_date or packing.date or today)
                if packing.currency_id and shipment.currency_id else packing.invoice_amount
                for packing in packings)
            shipment.amount = amount or shipment.amount

    def _mt_sync_lines_from_packing_lists(self):
        """One product line per purchase line, with the kg of every coil of the shipment's shipping lists."""
        for shipment in self:
            weights = defaultdict(float)
            for row in shipment.packing_ids.line_ids.filtered('purchase_line_id'):
                weights[row.purchase_line_id] += row.net_weight
            commands = []
            for pline, qty in weights.items():
                line = shipment.line_ids.filtered(lambda l: l.purchase_line_id == pline)[:1] or \
                    shipment.line_ids.filtered(lambda l: not l.purchase_line_id and l.product_id == pline.product_id)[:1]
                if line:  # a line typed by hand for the same product is the same goods
                    if line.qty != qty or line.purchase_line_id != pline:
                        commands.append(Command.update(line.id, {'qty': qty, 'purchase_line_id': pline.id}))
                    continue
                price = pline.order_id.currency_id._convert(
                    pline.price_unit, shipment.currency_id, shipment.company_id,
                    pline.order_id.date_order or fields.Date.context_today(shipment))
                commands.append(Command.create({
                    'product_id': pline.product_id.id, 'purchase_line_id': pline.id, 'qty': qty, 'price_unit': price}))
            if commands:
                shipment.write({'line_ids': commands})

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'exchange_rate' not in vals and vals.get('lc_id'):
                # the LC's rate, not 1.0, when the LC is in a foreign currency
                vals['exchange_rate'] = self.env['metal.lc'].browse(vals['lc_id']).exchange_rate or 1.0
            if vals.get('name', self.env._('New')) == self.env._('New'):
                lc = self.env['metal.lc'].browse(vals['lc_id']) if vals.get('lc_id') else False
                company = lc.company_id if lc else self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('metal.lc.shipment') \
                    or self.env._('New')
        return super().create(vals_list)

    # ------------------------------------------------------------------ the sheet's allocation

    def action_compute_shares(self):
        """Fill the share, allocated cost and landed cost per kg exactly like the costing sheet."""
        for shipment in self:
            total = sum(shipment.line_ids.mapped('amount_company'))
            direct = shipment.direct_cost_total
            for line in shipment.line_ids:
                share = line.amount_company / total if total else 0.0
                line.value_share = share
                line.allocated_cost = share * direct
                line.total_cost = line.amount_company + line.allocated_cost
                line.landed_unit_cost = line.total_cost / line.qty if line.qty else 0.0
        return True

    # ------------------------------------------------------------------ states

    def _mt_follow_packing_lists(self):
        """Validating a shipping list moves its shipment on: Arrived while partly received, Goods Received when all is in."""
        for shipment in self:
            if shipment.state not in ('draft', 'in_transit', 'arrived'):
                continue
            packings = self.env['metal.packing.list'].search([('shipment_id', '=', shipment.id)])
            if not packings.filtered(lambda p: p.state != 'draft'):
                continue
            vals = {'state': 'received' if all(p.state == 'done' for p in packings) else 'arrived'}
            if not shipment.arrival_date:
                vals['arrival_date'] = fields.Date.context_today(shipment)
            if not shipment.bl_number and packings.filtered('bl_number'):
                vals['bl_number'] = packings.filtered('bl_number')[0].bl_number
            if vals['state'] != shipment.state or len(vals) > 1:
                shipment.write(vals)

    def action_in_transit(self):
        self.write({'state': 'in_transit'})

    def action_arrived(self):
        self.write({'state': 'arrived', 'arrival_date': fields.Date.context_today(self)})

    def action_received(self):
        self.write({'state': 'received'})

    def action_costed(self):
        for shipment in self:
            if not shipment.landed_cost_ids.filtered(lambda c: c.state == 'done'):
                raise UserError(shipment.env._(
                    "Add and validate the costs of %s first; otherwise the goods keep the bare invoice value.",
                    shipment.display_name))
        self.action_compute_shares()
        self.write({'state': 'costed'})

    def action_close(self):
        self.write({'state': 'closed'})

    def action_draft(self):
        self.write({'state': 'draft'})

    # ------------------------------------------------------------------ actions

    def action_create_landed_cost(self):
        """A landed cost limited to THIS shipment's receipts — never the whole LC."""
        self.ensure_one()
        receipts = self.picking_ids.filtered(lambda p: p.state == 'done' and p.picking_type_code == 'incoming')
        if not receipts:
            raise UserError(self.env._("Receive the goods of this shipment first."))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Costs of %s', self.display_name),
            'res_model': 'stock.landed.cost',
            'view_mode': 'form',
            'context': {'default_mt_lc_id': self.lc_id.id, 'default_mt_shipment_id': self.id,
                        'default_picking_ids': receipts.ids},
        }

    def action_view_pickings(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('stock.action_picking_tree_all')
        action.update({'domain': [('id', 'in', self.picking_ids.ids)], 'context': {'create': False}})
        return action

    def _mt_lot_base(self):
        """Lot name for goods of this shipment: the LC alone while it has one shipment, then LC/S2, LC/S3..."""
        self.ensure_one()
        if len(self.lc_id.shipment_ids) <= 1:
            return self.lc_id.name
        return '%s/%s' % (self.lc_id.name, self.code)


class MetalLcShipmentLine(models.Model):
    """One product of a shipment — the row of the client's costing sheet."""
    _name = 'metal.lc.shipment.line'
    _description = 'LC Shipment Line'
    _check_company_auto = True

    shipment_id = fields.Many2one('metal.lc.shipment', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='shipment_id.company_id', store=True)
    currency_id = fields.Many2one(related='shipment_id.currency_id')
    company_currency_id = fields.Many2one(related='shipment_id.company_currency_id')
    product_id = fields.Many2one('product.product', 'Product', required=True, check_company=True)
    product_code = fields.Char('Short Code', related='product_id.default_code')
    purchase_line_id = fields.Many2one('purchase.order.line', 'Purchase Line', check_company=True)
    qty = fields.Float('Quantity', digits='Product Unit', required=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    count_uom_id = fields.Many2one('uom.uom', 'Form')
    count_qty = fields.Float('Coils / Pieces', digits='Product Unit')
    price_unit = fields.Monetary('Unit Price', currency_field='currency_id')
    amount_fc = fields.Monetary('Amount', currency_field='currency_id', compute='_compute_amounts', store=True)
    amount_company = fields.Monetary('Amount (Company)', currency_field='company_currency_id',
                                     compute='_compute_amounts', store=True)
    unit_value = fields.Float('Value per Unit', digits='Product Price', compute='_compute_amounts', store=True)
    value_share = fields.Float('Share', digits=(16, 6), readonly=True,
                               help="This product's part of the shipment value; the costs follow this share.")
    allocated_cost = fields.Monetary('Allocated Cost', currency_field='company_currency_id', readonly=True)
    total_cost = fields.Monetary('Total Cost', currency_field='company_currency_id', readonly=True)
    landed_unit_cost = fields.Float('Landed Cost per Unit', digits='Product Price', readonly=True)

    @api.depends('qty', 'price_unit', 'shipment_id.exchange_rate')
    def _compute_amounts(self):
        for line in self:
            line.amount_fc = line.qty * line.price_unit
            line.amount_company = line.amount_fc * (line.shipment_id.exchange_rate or 1.0)
            line.unit_value = line.amount_company / line.qty if line.qty else 0.0
