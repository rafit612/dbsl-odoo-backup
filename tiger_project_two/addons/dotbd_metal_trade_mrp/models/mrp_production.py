from collections import defaultdict

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.dotbd_metal_trade.models.product import _fmt, counts_text


class MrpProduction(models.Model):
    """A cutting order is a Manufacturing Order without a bill of materials.

    The user fills one input coil and a table of outputs; Odoo's own moves are built from that table when the
    order is confirmed and shaped again when it is marked done, because the real weights are only known after
    the cut. What standard Manufacturing lacks is added here: several forms of one product out of one order,
    coil / piece counts, the lot (Letter of Credit) of the input on every output, cost shared by weight, the
    leftover of the coil and the three ways to treat wastage."""
    _inherit = 'mrp.production'

    mt_is_cutting = fields.Boolean('Cutting Order', index=True, copy=True)
    mt_cut_kind_id = fields.Many2one('metal.cut.kind', 'Kind of Cut', check_company=True)
    mt_input_product_id = fields.Many2one('product.product', 'Input Coil', check_company=True,
                                          domain="[('is_storable', '=', True)]")
    mt_input_tracking = fields.Selection(related='mt_input_product_id.tracking', string='Input Coil Tracking')
    mt_input_uom_id = fields.Many2one(related='mt_input_product_id.uom_id', string='Input Unit')
    mt_input_lot_id = fields.Many2one('stock.lot', 'Input Lot', check_company=True,
                                      domain="[('product_id', '=', mt_input_product_id)]")
    mt_lc_id = fields.Many2one(related='mt_input_lot_id.mt_lc_id', store=True, string='Letter of Credit')
    mt_input_location_id = fields.Many2one(
        'stock.location', 'Taken From', check_company=True, domain="[('usage', '=', 'internal')]",
        compute='_compute_mt_input_location_id', store=True, readonly=False, precompute=True)
    mt_input_allowed_form_ids = fields.Many2many('uom.uom', compute='_compute_mt_input_allowed_form_ids')
    mt_input_form_id = fields.Many2one('uom.uom', 'Input Form', compute='_compute_mt_input_form_id', store=True,
                                       readonly=False, precompute=True,
                                       help="What is being cut: a Mother Coil, a Coil, Pieces...")
    mt_input_count = fields.Float('Input Items Finished', digits='Product Unit',
                                  help="How many coils / pieces of the input are used up completely.")
    mt_finish_input = fields.Boolean(
        'The whole coil is cut', help="Nothing is left of the input: what the outputs do not weigh is wastage.")
    mt_leftover_form_id = fields.Many2one(
        'uom.uom', 'Leftover Counted As', compute='_compute_mt_leftover_form_id', store=True, readonly=False,
        precompute=True, help="When part of the coil stays, it is no longer a full coil: it is counted in this form.")
    mt_output_ids = fields.One2many('metal.cut.output', 'production_id', 'Outputs', copy=True)
    mt_output_location_id = fields.Many2one(
        'stock.location', 'Put Outputs In', check_company=True, domain="[('usage', '=', 'internal')]",
        help="Where the coils and pieces go after the cut: a store of the factory or of another warehouse. "
             "Empty: the store the coil came from. A line can name its own place.")
    mt_sale_order_id = fields.Many2one(
        'sale.order', 'Cut for Customer Order', check_company=True, copy=False,
        domain="[('state', '=', 'sale')]",
        help="The cut is made for this order: its lines fill the outputs, and when the cut is done the goods are "
             "kept for its delivery — shipped from here even when the order belongs to another warehouse.")
    mt_sale_partner_id = fields.Many2one(related='mt_sale_order_id.partner_id', string='Customer')
    mt_delivery_ids = fields.Many2many('stock.picking', 'metal_cut_delivery_rel', 'production_id', 'picking_id',
                                       'Deliveries Served', readonly=True, copy=False)
    mt_output_qty = fields.Float('Output Weight', compute='_compute_mt_totals', store=True, digits='Product Unit')
    mt_output_summary = fields.Char('Output Items', compute='_compute_mt_totals', store=True)
    mt_wastage_qty = fields.Float('Wastage', digits='Product Unit', help="Weight lost in cutting (edges, scrap).")
    mt_wastage_mode = fields.Selection(
        [('cost', 'Into the cost of the output'), ('scrap', 'Scrap it (written off)'),
         ('product', 'Keep as a scrap product')],
        'Wastage Goes', compute='_compute_mt_wastage_mode', store=True, readonly=False, precompute=True)
    mt_wastage_product_id = fields.Many2one(
        'product.product', 'Scrap Product', check_company=True, compute='_compute_mt_wastage_mode', store=True,
        readonly=False, precompute=True, domain="[('is_storable', '=', True)]")
    mt_consumed_qty = fields.Float('Weight Consumed', compute='_compute_mt_totals', store=True, digits='Product Unit')
    mt_available_qty = fields.Float('Free Weight', compute='_compute_mt_available', digits='Product Unit')
    mt_available_text = fields.Char('Coils / Pieces of this Lot', compute='_compute_mt_available')
    mt_remaining_qty = fields.Float('Left on the Coil', compute='_compute_mt_available', digits='Product Unit')
    mt_input_value = fields.Monetary('Input Cost', readonly=True, copy=False, currency_field='mt_currency_id')
    mt_time_value = fields.Monetary('Running Cost by Time', readonly=True, copy=False, currency_field='mt_currency_id',
                                    help="Labour, machine, electricity, fuel... per hour the work orders ran.")
    mt_weight_value = fields.Monetary('Running Cost by Weight', readonly=True, copy=False,
                                      currency_field='mt_currency_id', help="Costs counted per kg cut.")
    mt_cost_breakdown = fields.Html('Where the Cost Comes From', readonly=True, copy=False)
    mt_weigh_input = fields.Boolean(related='mt_cut_kind_id.weigh_input')
    mt_input_scale_qty = fields.Float('Coil Weight on the Scale', digits='Product Unit', copy=False,
                                      help="What the crane scale showed before the cut.")
    mt_scale_difference = fields.Float('Scale − Stock', compute='_compute_mt_scale_difference', digits='Product Unit',
                                       help="Difference between the scale and what the stock says this lot weighs.")
    mt_scrap_value = fields.Monetary('Wastage Value', readonly=True, copy=False, currency_field='mt_currency_id')
    mt_unit_cost = fields.Float('Output Cost per Unit', digits=0, readonly=True, copy=False)
    mt_currency_id = fields.Many2one(related='company_id.currency_id', string='Company Currency')
    mt_workcenter_id = fields.Many2one(related='mt_cut_kind_id.workcenter_id', string='Work Centre')

    # ------------------------------------------------------------------ computes

    @api.depends('company_id')
    def _compute_mt_input_location_id(self):
        for order in self:
            if order.mt_input_location_id:
                continue
            warehouse = order.picking_type_id.warehouse_id or self.env['stock.warehouse'].search(
                [('company_id', '=', (order.company_id or self.env.company).id)], limit=1)
            order.mt_input_location_id = warehouse.lot_stock_id

    @api.depends('mt_input_product_id')
    def _compute_mt_input_allowed_form_ids(self):
        for order in self:
            order.mt_input_allowed_form_ids = order.mt_input_product_id.product_tmpl_id.mt_form_ids.count_uom_id

    @api.depends('mt_input_product_id', 'mt_cut_kind_id', 'mt_input_lot_id', 'mt_input_location_id')
    def _compute_mt_input_form_id(self):
        """The form the kind of cut works on, if this stock has it; else the form the stock is really in."""
        for order in self:
            forms = order.mt_input_product_id.product_tmpl_id.mt_form_ids.count_uom_id
            in_stock = order._mt_forms_in_stock()
            wanted = order.mt_cut_kind_id.input_form_id
            if wanted and (wanted in in_stock or (not in_stock and (not forms or wanted in forms))):
                order.mt_input_form_id = wanted
            elif order.mt_input_form_id and (order.mt_input_form_id in in_stock or not in_stock):
                continue
            else:
                order.mt_input_form_id = next(iter(in_stock), False) or forms[:1]

    @api.depends('mt_input_product_id', 'mt_input_form_id')
    def _compute_mt_leftover_form_id(self):
        for order in self:
            if order.mt_leftover_form_id:
                continue
            forms = order.mt_input_product_id.product_tmpl_id.mt_form_ids.count_uom_id
            leftover = forms.filtered(lambda u: 'leftover' in (u.name or '').lower())[:1]
            if not leftover and 'coil' in (order.mt_input_form_id.name or '').lower():
                # a coil that is cut into leaves a leftover coil, whether or not the product lists that form
                leftover = self.env['uom.uom'].search([('name', 'ilike', 'leftover')], limit=1)
            order.mt_leftover_form_id = leftover

    @api.depends('company_id')
    def _compute_mt_wastage_mode(self):
        for order in self:
            company = order.company_id or self.env.company
            order.mt_wastage_mode = order.mt_wastage_mode or company.mt_wastage_mode or 'cost'
            order.mt_wastage_product_id = order.mt_wastage_product_id or company.mt_wastage_product_id

    @api.depends('mt_output_ids.weight_qty', 'mt_output_ids.count_qty', 'mt_output_ids.count_uom_id',
                 'mt_wastage_qty', 'mt_wastage_mode')
    def _compute_mt_totals(self):
        for order in self:
            order.mt_output_qty = sum(order.mt_output_ids.mapped('weight_qty'))
            counts = defaultdict(float)
            for output in order.mt_output_ids.filtered('count_uom_id'):
                counts[output.count_uom_id] += output.count_qty
            order.mt_output_summary = counts_text(counts)
            order.mt_consumed_qty = order.mt_output_qty + (
                order.mt_wastage_qty if order.mt_wastage_mode != 'scrap' else 0.0)

    def _mt_forms_in_stock(self):
        """Forms (Mother Coil, Coil...) the chosen lot and store really hold, with their weight."""
        self.ensure_one()
        if not self.mt_input_product_id or not self.mt_input_location_id:
            return {}
        rows = self.env['metal.stock.count.report'].sudo()._read_group(
            [('product_id', '=', self.mt_input_product_id.id),
             ('location_id', 'child_of', self.mt_input_location_id.id),
             ('lot_id', '=', self.mt_input_lot_id.id or False), ('count_uom_id', '!=', False)],
            ['count_uom_id'], ['count_qty:sum', 'weight_qty:sum'])
        return {uom: {'count': count, 'weight': weight} for uom, count, weight in rows if count > 0 or weight > 0}

    def _mt_input_move(self):
        return self.move_raw_ids.filtered(
            lambda m: m.product_id == self.mt_input_product_id and m.state != 'cancel')[:1]

    @api.depends('mt_input_product_id', 'mt_input_lot_id', 'mt_input_location_id', 'mt_consumed_qty',
                 'mt_wastage_qty', 'mt_wastage_mode', 'move_raw_ids.move_line_ids.quantity', 'state')
    def _compute_mt_available(self):
        """Free weight of the input lot in its store. What this order already reserved counts as free for it."""
        quants = self.env['stock.quant'].sudo()
        report = self.env['metal.stock.count.report'].sudo()
        for order in self:
            if not order.mt_input_product_id or not order.mt_input_location_id:
                order.mt_available_qty = order.mt_remaining_qty = 0.0
                order.mt_available_text = False
                continue
            domain = [('product_id', '=', order.mt_input_product_id.id),
                      ('location_id', 'child_of', order.mt_input_location_id.id),
                      ('lot_id', '=', order.mt_input_lot_id.id or False)]
            quantity, reserved = quants._read_group(domain, [], ['quantity:sum', 'reserved_quantity:sum'])[0]
            own = 0.0
            if order.state not in ('done', 'cancel'):
                own = sum(order._mt_input_move().move_line_ids.mapped('quantity_product_uom'))
            order.mt_available_qty = (quantity or 0.0) - (reserved or 0.0) + own
            counts = defaultdict(float)
            for uom, count in report._read_group(domain + [('count_uom_id', '!=', False)], ['count_uom_id'],
                                                 ['count_qty:sum']):
                counts[uom] += count
            order.mt_available_text = counts_text(counts)
            if order.state == 'done':
                order.mt_remaining_qty = order.mt_available_qty
            else:
                used = order.mt_consumed_qty + (order.mt_wastage_qty if order.mt_wastage_mode == 'scrap' else 0.0)
                order.mt_remaining_qty = 0.0 if order.mt_finish_input else order.mt_available_qty - used

    @api.depends('mt_input_scale_qty', 'mt_available_qty')
    def _compute_mt_scale_difference(self):
        for order in self:
            order.mt_scale_difference = order.mt_input_scale_qty - order.mt_available_qty \
                if order.mt_input_scale_qty and order.state not in ('done', 'cancel') else 0.0

    @api.onchange('mt_output_ids', 'mt_cut_kind_id')
    def _onchange_mt_pieces_per_output(self):
        """12 pieces in a crate: 5 crates use up 60 pieces."""
        per_output = self.mt_cut_kind_id.pieces_per_output
        if per_output:
            self.mt_input_count = sum(self.mt_output_ids.mapped('count_qty')) * per_output

    @api.onchange('mt_input_lot_id')
    def _onchange_mt_input_lot_id(self):
        """Scanning or choosing the lot is enough: its product comes with it."""
        if self.mt_input_lot_id and self.mt_input_lot_id.product_id != self.mt_input_product_id:
            self.mt_input_product_id = self.mt_input_lot_id.product_id

    @api.onchange('mt_input_product_id')
    def _onchange_mt_input_product_id(self):
        if self.mt_input_lot_id and self.mt_input_lot_id.product_id != self.mt_input_product_id:
            self.mt_input_lot_id = False
        if self.mt_is_cutting and self.mt_input_product_id and self.state == 'draft':
            self.product_id = self.mt_input_product_id

    @api.onchange('mt_sale_order_id')
    def _onchange_mt_sale_order_id(self):
        """What the customer still waits for becomes the outputs, when none is typed yet."""
        order = self.mt_sale_order_id
        if not order or self.mt_output_ids:
            return
        lines = []
        for line in order.sudo().order_line.filtered(lambda l: not l.display_type and l.product_id.is_storable):
            left = line.product_uom_qty - line.qty_delivered
            if line.product_uom_id.compare(left, 0) <= 0:
                continue
            share = left / line.product_uom_qty if line.product_uom_qty else 1.0
            lines.append(Command.create({
                'product_id': line.product_id.id, 'count_uom_id': line.mt_count_uom_id.id or False,
                'count_qty': round(line.mt_count_qty * share, 2), 'weight_qty': left}))
        self.mt_output_ids = lines

    @api.onchange('mt_finish_input')
    def _onchange_mt_finish_input(self):
        if self.mt_finish_input:
            self.mt_wastage_qty = max(self.mt_available_qty - self.mt_output_qty, 0.0)

    # ------------------------------------------------------------------ create

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('mt_is_cutting') and not vals.get('product_id') and vals.get('mt_input_product_id'):
                # Odoo wants a product to make; the real one is settled from the outputs when the order is confirmed
                product = self.env['product.product'].browse(vals['mt_input_product_id'])
                vals.update(product_id=product.id, product_uom_id=product.uom_id.id)
                vals.setdefault('product_qty', 1.0)
        return super().create(vals_list)

    # ------------------------------------------------------------------ checks

    def _mt_cut_check(self):
        self.ensure_one()
        uom = self.mt_input_product_id.uom_id
        if not self.mt_input_product_id:
            raise UserError(self.env._("Choose the coil to cut."))
        if not self.mt_output_ids:
            raise UserError(self.env._("Add at least one output (coil, piece...)."))
        if self.mt_input_product_id.tracking != 'none' and not self.mt_input_lot_id:
            raise UserError(self.env._("Select the lot of the input coil."))
        for output in self.mt_output_ids:
            if output.weight_qty <= 0:
                raise UserError(self.env._("Every output needs a weight."))
            if output.product_id.uom_id != uom:
                raise UserError(self.env._(
                    "Output %(output)s must use the same unit as the input (%(unit)s).",
                    output=output.product_id.display_name, unit=uom.name))
            if output.product_id.tracking == 'serial':
                raise UserError(self.env._("Outputs tracked by serial number are not supported: %s",
                                           output.product_id.display_name))
        if self.mt_wastage_qty < 0:
            raise UserError(self.env._("Wastage cannot be negative."))
        if self.mt_wastage_mode == 'product' and self.mt_wastage_qty and not self.mt_wastage_product_id:
            raise UserError(self.env._(
                "Choose the scrap product the wastage becomes, or send the wastage to scrap instead."))
        if self.mt_wastage_mode == 'product' and self.mt_wastage_qty and self.mt_wastage_product_id.uom_id != uom:
            raise UserError(self.env._(
                "The scrap product %(product)s must use the same unit as the input (%(unit)s).",
                product=self.mt_wastage_product_id.display_name, unit=uom.name))
        if self.mt_wastage_mode == 'product' and self.mt_wastage_qty and \
                self.mt_wastage_product_id in self.mt_output_ids.product_id:
            raise UserError(self.env._("The scrap product cannot also be an output."))
        in_stock = self._mt_forms_in_stock()
        form = self.mt_input_form_id
        if form and in_stock and form not in in_stock:
            raise UserError(self.env._(
                "%(product)s in %(location)s has no %(form)s to cut. This stock is %(available)s.\n"
                "Pick the form that is really there, otherwise the weight is taken from the wrong form "
                "and that form goes negative.",
                product=self.mt_input_product_id.display_name, location=self.mt_input_location_id.display_name,
                form=form.name, available=counts_text({u: data['count'] for u, data in in_stock.items()})))
        needed = self.mt_available_qty if self.mt_finish_input else self._mt_weight_needed()
        if uom.compare(needed, self.mt_available_qty) > 0:
            raise UserError(self.env._(
                "Not enough free stock: %(need)s %(unit)s needed, %(free)s %(unit)s free in %(location)s.",
                need=_fmt(needed), free=_fmt(self.mt_available_qty), unit=uom.name,
                location=self.mt_input_location_id.display_name))

    def _mt_weight_needed(self):
        """Everything that leaves the input lot: outputs and wastage, whichever way the wastage goes."""
        return self.mt_output_qty + self.mt_wastage_qty

    def _mt_main_product(self):
        """The product Odoo sees as "made": the input product when it is among the outputs, else the first output."""
        self.ensure_one()
        products = self.mt_output_ids.product_id
        return self.mt_input_product_id if self.mt_input_product_id in products else self.mt_output_ids[:1].product_id

    def _mt_output_lot(self, product):
        """Outputs keep the lot name of the input coil, and with it the Letter of Credit, shipment and purchase."""
        if product.tracking != 'lot':
            return self.env['stock.lot']
        source = self.mt_input_lot_id
        name = source.name or self.name
        lot = self.env['stock.lot'].search([
            ('name', '=', name), ('product_id', '=', product.id),
            '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id)], limit=1)
        if not lot:
            return self.env['stock.lot'].create({
                'name': name, 'product_id': product.id, 'company_id': self.company_id.id,
                'mt_lc_id': source.mt_lc_id.id or False, 'mt_shipment_id': source.mt_shipment_id.id or False,
                'mt_packing_id': source.mt_packing_id.id or False, 'mt_purchase_id': source.mt_purchase_id.id or False})
        for fname in ('mt_lc_id', 'mt_shipment_id', 'mt_packing_id', 'mt_purchase_id'):
            if source[fname] and not lot[fname]:
                lot[fname] = source[fname]
        return lot

    # ------------------------------------------------------------------ confirm: build Odoo's moves

    def action_mt_cut_confirm(self):
        """Send to the machine: the order is confirmed, the coil reserved and the work order waits at its work
        centre. The weights can still be corrected until the cut is done."""
        for order in self:
            if not order.mt_is_cutting or order.state != 'draft':
                continue
            order._mt_cut_check()
            order._mt_cut_build()
            order.action_confirm()
            order._mt_reserve_input()
            # known from the start, so Shop Floor does not ask the worker for a lot: it is the coil's own
            order.lot_producing_ids = [Command.set(order._mt_output_lot(order.product_id).ids)]
            order.message_post(body=order.env._(
                'Sent to %(where)s: %(kg)s %(unit)s of %(product)s (%(lot)s) to cut.',
                where=order.mt_workcenter_id.name or order.env._('the floor'), kg=_fmt(order._mt_weight_needed()),
                unit=order.mt_input_product_id.uom_id.name, product=order.mt_input_product_id.display_name,
                lot=order.mt_input_lot_id.name or '-'))
        return True

    def _mt_cut_build(self):
        """Odoo's moves from the outputs table (the order is still draft: its moves are rebuilt freely)."""
        self.ensure_one()
        main = self._mt_main_product()
        main_qty = sum(self.mt_output_ids.filtered(lambda o: o.product_id == main).mapped('weight_qty'))
        warehouse = self.mt_input_location_id.warehouse_id
        values = {'product_id': main.id, 'product_uom_id': main.uom_id.id, 'product_qty': main_qty,
                  'bom_id': False, 'location_src_id': self.mt_input_location_id.id,
                  'location_dest_id': (self.mt_output_ids.filtered(lambda o: o.product_id == main)[:1]
                                       .location_dest_id or self.mt_output_location_id
                                       or self.mt_input_location_id).id}
        if warehouse and warehouse.manu_type_id and self.picking_type_id != warehouse.manu_type_id:
            values['picking_type_id'] = warehouse.manu_type_id.id
        self.write(values)
        self.env.flush_all()
        self.move_raw_ids.unlink()
        self.env['stock.move'].create(self._get_move_raw_values(
            self.mt_input_product_id, self._mt_consume_qty(), self.mt_input_product_id.uom_id))
        self._mt_sync_output_moves()
        kind = self.mt_cut_kind_id
        if not self.workorder_ids:
            # one work order per step of the cut (weigh, cut, weigh again...), else one at the kind's work centre
            steps = [(step.name, step.workcenter_id, step.duration, step.sequence) for step in kind.step_ids] or (
                [(kind.name, kind.workcenter_id, kind.duration, 10)] if kind.workcenter_id else [])
            self.env['mrp.workorder'].create([{
                'name': name, 'workcenter_id': centre.id, 'production_id': self.id, 'sequence': sequence,
                'product_uom_id': self.product_uom_id.id, 'duration_expected': duration or 0.0,
            } for name, centre, duration, sequence in steps])

    def _mt_consume_qty(self):
        """What the consume move takes: scrapped wastage leaves by its own scrap, not by this move."""
        return self.mt_output_qty + (self.mt_wastage_qty if self.mt_wastage_mode != 'scrap' else 0.0)

    def _mt_sync_output_moves(self):
        """One by-product move per other output product (and for the scrap product), demand = its weight."""
        self.ensure_one()
        main = self._mt_main_product()
        wanted = defaultdict(float)
        for output in self.mt_output_ids.filtered(lambda o: o.product_id != main):
            wanted[output.product_id] += output.weight_qty
        if self.mt_wastage_mode == 'product' and self.mt_wastage_qty and self.mt_wastage_product_id:
            wanted[self.mt_wastage_product_id] += self.mt_wastage_qty
        existing = self.move_finished_ids.filtered(lambda m: m.product_id != main and m.state not in ('done', 'cancel'))
        for move in existing:
            if move.product_id in wanted:
                move.product_uom_qty = wanted.pop(move.product_id)
            elif self.state == 'draft':
                move.unlink()
            else:
                move.write({'quantity': 0.0, 'picked': False})
        new = self.env['stock.move'].create([
            self._get_move_finished_values(product.id, qty, product.uom_id.id) for product, qty in wanted.items()])
        if new and self.state != 'draft':
            new._action_confirm()

    def _mt_reserve_input(self):
        """Exactly the chosen lot, from the chosen store."""
        self.ensure_one()
        move = self._mt_input_move()
        if not move:
            return
        if self.mt_input_lot_id:
            move._mt_reserve_lots(self.mt_input_lot_id)
        else:
            move._action_assign()
        count = self.mt_input_count
        move.write({'mt_count_uom_id': self.mt_input_form_id.id or False, 'mt_count_qty': count})

    # ------------------------------------------------------------------ done

    def action_mt_cut_done(self):
        """The cut is finished: stock, lots, counts and cost are posted from what is typed on the order."""
        for order in self.filtered('mt_is_cutting'):
            if order.state == 'draft':
                order.action_mt_cut_confirm()
            if order.state in ('done', 'cancel'):
                raise UserError(order.env._("%s is already finished.", order.name))
            result = order.with_context(skip_backorder=True, skip_consumption=True, skip_redirection=True).button_mark_done()
            if isinstance(result, dict) and result.get('res_model'):
                return result  # Odoo asks something this screen did not foresee: let the user answer it
        return True

    def button_mark_done(self):
        """Also the door Shop Floor uses ("Close Production"): a cutting order is prepared here either way."""
        cutting = self.filtered(lambda p: p.mt_is_cutting and p.state not in ('done', 'cancel'))
        for order in cutting:
            order._mt_cut_prepare_done()
        result = super().button_mark_done()
        for order in cutting.filtered(lambda p: p.state == 'done'):
            order._mt_cut_after_done()
        return result

    def _mt_cut_prepare_done(self):
        self.ensure_one()
        if self.state == 'draft':
            raise UserError(self.env._("Confirm the cutting order first."))
        if self.mt_finish_input:
            self.mt_wastage_qty = max(self.mt_available_qty - self.mt_output_qty, 0.0)
            if not self.mt_input_count:
                in_stock = self._mt_forms_in_stock()
                self.mt_input_count = in_stock.get(self.mt_input_form_id, {}).get('count', 0.0)
        per_output = self.mt_cut_kind_id.pieces_per_output
        if per_output and not self.mt_input_count:
            self.mt_input_count = sum(self.mt_output_ids.mapped('count_qty')) * per_output
        self._mt_cut_check()
        main = self._mt_main_product()
        finished = self.move_finished_ids.filtered(lambda m: m.product_id == self.product_id and m.state != 'cancel')
        if main != self.product_id:
            raise UserError(self.env._(
                "The outputs no longer contain %s, which this order was confirmed for. "
                "Cancel it and make a new cutting order.", self.product_id.display_name))
        main_qty = sum(self.mt_output_ids.filtered(lambda o: o.product_id == main).mapped('weight_qty'))
        # the weights are what was really cut: the order follows them
        if main.uom_id.compare(main_qty, self.product_qty) != 0:
            self.with_context(skip_compute_move_raw_ids=True).sudo().write({'product_qty': main_qty})
            finished.product_uom_qty = main_qty
        self._mt_sync_output_moves()
        # consume exactly what the outputs and the wastage weigh, from the chosen lot
        move = self._mt_input_move()
        consume = self._mt_consume_qty()
        move.product_uom_qty = consume
        self._mt_reserve_input()
        reserved = sum(move.move_line_ids.mapped('quantity_product_uom'))
        if main.uom_id.compare(reserved, consume) < 0:
            raise UserError(self.env._(
                "Only %(free)s %(unit)s of lot %(lot)s is free in %(location)s; the cut needs %(need)s.",
                free=_fmt(reserved), unit=main.uom_id.name, lot=self.mt_input_lot_id.name or '-',
                location=self.mt_input_location_id.display_name, need=_fmt(consume)))
        move.picked = True
        lot = self._mt_output_lot(main)
        self.lot_producing_ids = [Command.set(lot.ids)]
        self.qty_producing = main_qty
        for byproduct in self.move_finished_ids.filtered(
                lambda m: m.product_id != main and m.state not in ('done', 'cancel') and m.product_uom_qty > 0):
            byproduct.quantity = byproduct.product_uom_qty
            byproduct.picked = True

    def _mt_output_line_vals(self, move):
        """The move lines of an output move, one per row of the outputs table (form, count, lot, where it goes)."""
        self.ensure_one()
        product, source = move.product_id, move.location_id
        # the line's own place, else the order's, else where Manufacturing would put it
        default_dest = self.mt_output_location_id or move.location_dest_id
        lot = self._mt_output_lot(product)
        rows = []
        for output in self.mt_output_ids.filtered(lambda o: o.product_id == product):
            output.lot_id = lot
            rows.append({
                'move_id': move.id, 'company_id': self.company_id.id, 'product_id': product.id,
                'product_uom_id': product.uom_id.id, 'quantity': output.weight_qty,
                'location_id': source.id, 'location_dest_id': (output.location_dest_id or default_dest).id,
                'lot_id': lot.id or False, 'mt_count_qty': output.count_qty,
                'mt_count_uom_id': output.count_uom_id.id or False})
        if not rows and product == self.mt_wastage_product_id and self.mt_wastage_mode == 'product':
            rows.append({
                'move_id': move.id, 'company_id': self.company_id.id, 'product_id': product.id,
                'product_uom_id': product.uom_id.id, 'quantity': self.mt_wastage_qty,
                'location_id': source.id, 'location_dest_id': default_dest.id, 'lot_id': lot.id or False})
        return rows

    def _cal_price(self, consumed_moves):
        """Cost by weight: what the coil cost plus the machine time, over the good kilos (not a fixed share per
        by-product). A scrap product keeps its own cost, the rest takes what is left, so nothing is lost."""
        if not self.mt_is_cutting:
            return super()._cal_price(consumed_moves)
        self.ensure_one()
        input_value = sum(abs(move.value) for move in consumed_moves)
        time_cost, weight_cost, rows = self._mt_running_costs()
        total = input_value + time_cost + weight_cost
        outputs = self.move_finished_ids.filtered(lambda m: m.state not in ('done', 'cancel') and m.quantity > 0)
        scrap_move = outputs.filtered(
            lambda m: self.mt_wastage_mode == 'product' and m.product_id == self.mt_wastage_product_id)
        scrap_cost = 0.0
        if scrap_move:
            price = self.mt_wastage_product_id.with_company(self.company_id).standard_price
            scrap_cost = min(scrap_move.quantity * price, total)
            unit = scrap_cost / scrap_move.quantity
            scrap_move.write({'price_unit': unit, 'mt_process_unit_cost': unit})
        good = outputs - scrap_move
        good_qty = sum(good.mapped('quantity'))
        unit = (total - scrap_cost) / good_qty if good_qty else 0.0
        good.write({'price_unit': unit, 'mt_process_unit_cost': unit})
        self.write({'mt_input_value': input_value, 'mt_time_value': time_cost, 'mt_weight_value': weight_cost,
                    'mt_unit_cost': unit, 'mt_scrap_value': scrap_cost,
                    'mt_cost_breakdown': self._mt_breakdown_html(input_value, rows, scrap_cost, total, good_qty, unit)})
        return True

    def _mt_running_costs(self):
        """(cost by time, cost by weight, [(label, amount)]) of the work orders: each work centre's lines per hour
        it ran, its per-kg lines over the kg cut, and what the operators' own time cost on the time clock."""
        self.ensure_one()
        rows = defaultdict(float)
        time_cost = weight_cost = 0.0
        kg = self._mt_consume_qty()
        for workorder in self.workorder_ids.filtered(lambda w: w.state != 'cancel'):
            centre = workorder.workcenter_id
            cost = workorder._cal_cost()
            time_cost += cost
            hours = workorder.duration / 60.0
            lines = centre.mt_cost_ids.filtered(lambda c: c.basis == 'hour')
            machine = hours * centre.costs_hour
            if lines:
                for line in lines:
                    rows[line.name] += hours * line.amount
            elif machine:
                rows[self.env._('%s (time)', centre.name)] += machine
            if cost - machine > 0.005:
                rows[self.env._('Operators (time clock)')] += cost - machine
        for centre in self.workorder_ids.filtered(lambda w: w.state != 'cancel').workcenter_id:
            for line in centre.mt_cost_ids.filtered(lambda c: c.basis == 'kg'):
                amount = kg * line.amount
                weight_cost += amount
                rows[self.env._('%s (per kg)', line.name)] += amount
        return time_cost, weight_cost, [(label, amount) for label, amount in rows.items() if amount]

    def _mt_breakdown_html(self, input_value, rows, scrap_cost, total, good_qty, unit):
        currency = self.mt_currency_id
        uom = self.mt_input_product_id.uom_id.name
        lines = [(self.env._('The coil (%(kg)s %(unit)s consumed)', kg=_fmt(self._mt_consume_qty()), unit=uom), input_value)]
        lines += rows
        if scrap_cost:
            lines.append((self.env._('Kept by the scrap product'), -scrap_cost))
        body = Markup('').join(
            Markup('<tr><td>%s</td><td class="text-end">%s</td></tr>') % (label, currency.format(amount))
            for label, amount in lines)
        return Markup(
            '<table class="table table-sm o_mt_cost_breakdown"><tbody>%s'
            '<tr class="fw-bold"><td>%s</td><td class="text-end">%s</td></tr>'
            '<tr class="fw-bold"><td>%s</td><td class="text-end">%s</td></tr></tbody></table>') % (
            body, self.env._('Cost of %(kg)s %(unit)s of good output', kg=_fmt(good_qty), unit=uom),
            currency.format(total - scrap_cost),
            self.env._('Cost per %s', uom), currency.format(unit))

    def _mt_cut_after_done(self):
        """Scrapped wastage, the leftover of the coil and the note of what happened."""
        self.ensure_one()
        uom = self.mt_input_product_id.uom_id
        if self.mt_wastage_qty and self.mt_wastage_mode == 'scrap':
            company = self.company_id
            location = company.mt_scrap_normal_location_id
            scrap = self.env['stock.scrap'].create({
                'product_id': self.mt_input_product_id.id, 'product_uom_id': uom.id,
                'scrap_qty': self.mt_wastage_qty, 'lot_id': self.mt_input_lot_id.id or False,
                'location_id': self.mt_input_location_id.id, 'company_id': company.id, 'origin': self.name,
                **({'scrap_location_id': location.id} if location else {})})
            scrap.do_scrap()
            self.mt_scrap_value = abs(sum(scrap.move_ids.mapped('value')))
        self._mt_mark_leftover()
        self._mt_serve_sale_order()
        if self.mt_wastage_mode == 'scrap':
            where = self.env._('(scrapped, %s written off)', self.mt_currency_id.format(self.mt_scrap_value))
        elif self.mt_wastage_mode == 'product':
            where = self.env._('(kept as %(product)s, %(value)s)', product=self.mt_wastage_product_id.display_name,
                               value=self.mt_currency_id.format(self.mt_scrap_value))
        else:
            where = self.env._('(raises the cost of the output)')
        self.message_post(body=Markup('<p>%s</p><ul><li>%s</li><li>%s</li><li>%s</li></ul>') % (
            self.env._('Cutting recorded.'),
            self.env._('Consumed: %(qty)s %(unit)s of %(product)s (%(lot)s)', qty=_fmt(self._mt_consume_qty()),
                       unit=uom.name, product=self.mt_input_product_id.display_name,
                       lot=self.mt_input_lot_id.name or '-'),
            self.env._('Outputs: %(summary)s (%(qty)s %(unit)s), wastage %(waste)s %(unit)s %(where)s',
                       summary=self.mt_output_summary or '-', qty=_fmt(self.mt_output_qty),
                       waste=_fmt(self.mt_wastage_qty), unit=uom.name, where=where if self.mt_wastage_qty else ''),
            self.env._('Cost carried: %(value)s coil + %(time)s running costs = %(cost)s per %(unit)s',
                       value=self.mt_currency_id.format(self.mt_input_value),
                       time=self.mt_currency_id.format(self.mt_time_value + self.mt_weight_value),
                       cost=self.mt_currency_id.format(self.mt_unit_cost), unit=uom.name)))
        if self.mt_input_scale_qty:
            self.message_post(body=self.env._('Coil weight on the scale before the cut: %(kg)s %(unit)s.',
                                              kg=_fmt(self.mt_input_scale_qty), unit=uom.name))

    def _mt_serve_sale_order(self):
        """The cut goods are kept for the customer order they were cut for.

        Same warehouse as the order's delivery: that delivery reserves the cut lot. Another warehouse (cut in the
        factory, sold by the store): the line leaves on its own delivery from here — the module's "ship directly
        from the other warehouse" — so it goes from the factory to the customer without a transfer."""
        self.ensure_one()
        order = self.mt_sale_order_id.sudo()
        if not order:
            return
        served = self.env['stock.picking']
        notes = []
        for product in self.mt_output_ids.product_id:
            outputs = self.mt_output_ids.filtered(lambda o: o.product_id == product)
            kg = sum(outputs.mapped('weight_qty'))
            lot = outputs.lot_id[:1]
            place = outputs[:1].location_dest_id or self.mt_output_location_id or self.location_dest_id
            warehouse = place.warehouse_id
            moves = order.picking_ids.filtered(
                lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel')).move_ids.filtered(
                lambda m: m.product_id == product and m.state not in ('done', 'cancel'))
            for move in moves:
                if product.uom_id.compare(kg, 0) <= 0:
                    break
                take = min(kg, move.product_qty)
                delivery = move.picking_id
                if warehouse and delivery.picking_type_id.warehouse_id != warehouse:
                    wizard = self.env['metal.source.wizard'].sudo().with_context(default_picking_id=delivery.id).create({
                        'picking_id': delivery.id, 'mode': 'direct', 'line_ids': [Command.clear(), Command.create({
                            'move_id': move.id, 'source_warehouse_id': warehouse.id, 'qty': take,
                            'count_qty': sum(outputs.mapped('count_qty'))})]})
                    delivery = wizard._create_direct(warehouse, wizard.line_ids)
                    move = delivery.move_ids.filtered(lambda m: m.product_id == product)[:1]
                    move.mt_count_uom_id = outputs[:1].count_uom_id
                if lot:
                    move.sudo()._mt_reserve_lots(lot)
                served |= delivery
                notes.append(self.env._('%(kg)s %(unit)s of %(product)s (lot %(lot)s) kept for %(delivery)s',
                                        kg=_fmt(take), unit=product.uom_id.name, product=product.display_name,
                                        lot=lot.name or '-', delivery=delivery.name))
                kg -= take
        if not served:
            return
        self.mt_delivery_ids = [Command.set(served.ids)]
        links = Markup(', ').join(
            Markup('<a href="#" data-oe-model="stock.picking" data-oe-id="%s">%s</a>') % (p.id, p.name) for p in served)
        body = Markup('<p>%s %s</p><ul>%s</ul>') % (
            self.env._('Cut for this order in %s; ready to deliver:', self.name), links,
            Markup('').join(Markup('<li>%s</li>') % note for note in notes))
        order.message_post(body=body)
        self.message_post(body=Markup('<p>%s %s</p>') % (
            self.env._('Kept for customer order %s:', order.name), links))

    def _mt_mark_leftover(self):
        """The rest of the coil is no longer a full coil: one leaves the input form, one joins the leftover form."""
        self.ensure_one()
        uom = self.mt_input_product_id.uom_id
        leftover, form = self.mt_leftover_form_id, self.mt_input_form_id
        self.invalidate_recordset(['mt_available_qty', 'mt_remaining_qty'])
        if (not leftover or not form or leftover == form or self.mt_finish_input
                or uom.compare(self.mt_remaining_qty, 0) <= 0):
            return

        def adjust(count_form, delta):
            adjustment = self.env['metal.count.adjustment'].sudo().create({
                'name': self.env._('Leftover of %s', self.name), 'company_id': self.company_id.id,
                'product_id': self.mt_input_product_id.id, 'location_id': self.mt_input_location_id.id,
                'lot_id': self.mt_input_lot_id.id or False, 'count_uom_id': count_form.id, 'new_count': 0})
            adjustment.new_count = max(adjustment.current_count + delta, 0)
            adjustment.action_apply()

        adjust(form, -1)
        self.env['metal.stock.count.report'].invalidate_model()
        adjust(leftover, 1)
        self.message_post(body=self.env._(
            '%(qty)s %(unit)s left on the coil is now counted as %(form)s.',
            qty=_fmt(self.mt_remaining_qty), unit=uom.name, form=leftover.name))

    # ------------------------------------------------------------------ doors

    def action_mt_open_manufacturing_order(self):
        """The standard Manufacturing Order form: work orders, time tracking, moves."""
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'mrp.production', 'res_id': self.id,
                'views': [(self.env.ref('mrp.mrp_production_form_view').id, 'form')], 'target': 'current'}

    def action_mt_open_cutting_order(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'mrp.production', 'res_id': self.id,
                'views': [(self.env.ref('dotbd_metal_trade_mrp.view_metal_cutting_order_form').id, 'form')],
                'target': 'current'}
