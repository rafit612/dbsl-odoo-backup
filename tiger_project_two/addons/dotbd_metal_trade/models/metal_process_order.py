from collections import defaultdict

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
from .product import _fmt, counts_text

WASTAGE_MODES = [
    ('cost', 'Cost of the output (no record)'),
    ('scrap', 'Scrap (written off)'),
    ('product', 'Scrap product kept in stock'),
]


class MetalProcessOrder(models.Model):
    _name = 'metal.process.order'
    _description = 'Coil Processing Order'
    _check_company_auto = True
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char('Reference', default=lambda self: self.env._('New'), readonly=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, compute='_compute_company_id', store=True,
                                 readonly=False, precompute=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done'), ('cancel', 'Cancelled')],
                             default='draft', required=True, tracking=True)
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    user_id = fields.Many2one('res.users', 'Responsible', default=lambda self: self.env.user)
    warehouse_id = fields.Many2one(
        'stock.warehouse', required=True, check_company=True,
        default=lambda self: self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1))
    location_id = fields.Many2one(
        'stock.location', 'Take From', required=True, check_company=True,
        compute='_compute_location_id', store=True, readonly=False, precompute=True,
        domain="[('usage', '=', 'internal'), ('company_id', '=', company_id)]")
    product_id = fields.Many2one('product.product', 'Input Product', required=True, check_company=True,
                                 domain="[('is_storable', '=', True)]", help="The big (mother) coil being cut.")
    tracking = fields.Selection(related='product_id.tracking')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    count_uom_id = fields.Many2one(
        'uom.uom', 'Input Form', compute='_compute_count_uom_id', store=True, readonly=False, precompute=True,
        domain="[('id', 'in', mt_allowed_count_uom_ids)]",
        help="Form of the input being cut, e.g. Mother Coil. Empty = loose weight.")
    lot_id = fields.Many2one('stock.lot', 'Lot', check_company=True, domain="[('product_id', '=', product_id)]")
    lc_id = fields.Many2one(related='lot_id.mt_lc_id', store=True, string='Letter of Credit')
    available_qty = fields.Float('Available Weight', compute='_compute_available', digits='Product Unit')
    available_count = fields.Float('Available Items', compute='_compute_available', digits='Product Unit')
    available_text = fields.Char('Coils / Pieces of this Lot', compute='_compute_available')

    output_ids = fields.One2many('metal.process.output', 'order_id', 'Outputs', copy=True)
    output_qty = fields.Float('Output Weight', compute='_compute_totals', digits='Product Unit', store=True)
    output_summary = fields.Char('Output Items', compute='_compute_totals', store=True)
    finish_input = fields.Boolean(
        'Input Fully Used', help="Tick when nothing usable is left of the input: whatever is left after the outputs "
                                 "is recorded as wastage.")
    wastage_qty = fields.Float('Wastage', digits='Product Unit', help="Weight lost in cutting (edges, scrap).")
    wastage_mode = fields.Selection(
        WASTAGE_MODES, 'Wastage Goes To', required=True, compute='_compute_wastage_mode', store=True, readonly=False,
        precompute=True, help="Scrap: written off as a loss.\n"
                              "Scrap product: kept in stock in kg and can be sold later.\n"
                              "Cost of the output: no record, the lost weight raises the cost of the good output.")
    wastage_kind = fields.Selection([
        ('normal', 'Normal (cost of sales)'), ('abnormal', 'Abnormal (operating loss)'),
    ], 'Kind of Wastage', default='normal', required=True,
        help="Normal: the usual edges and trimmings of a cut, booked as a direct cost. Abnormal: unexpected waste "
             "(damage, a wrong cut), booked as an operating expense. Only used when the wastage is scrapped.")
    wastage_product_id = fields.Many2one(
        'product.product', 'Scrap Product', check_company=True, compute='_compute_wastage_mode', store=True,
        readonly=False, precompute=True, domain="[('is_storable', '=', True)]",
        help="Product the cutting waste becomes, for example \"Steel Scrap\".")
    leftover_count_uom_id = fields.Many2one(
        'uom.uom', 'Leftover Becomes', compute='_compute_leftover_form', store=True, readonly=False,
        precompute=True, domain="[('id', 'in', mt_allowed_count_uom_ids)]",
        help="Form given to what is left on the input after cutting, e.g. Leftover Coil. "
             "Empty = it stays the form it had (Mother Coil).")
    scrap_ids = fields.One2many('stock.scrap', 'mt_process_id', 'Scraps', readonly=True)
    scrap_value = fields.Monetary('Wastage Value', readonly=True, copy=False,
                                  help="Written off, or put in stock as scrap product.")
    input_count = fields.Float('Input Items Finished', digits='Product Unit',
                               help="How many input coils are finished by this cutting (0 when the coil is only partly cut).")
    consumed_qty = fields.Float('Weight Consumed', compute='_compute_totals', digits='Product Unit', store=True)
    remaining_qty = fields.Float('Left on Input', compute='_compute_remaining', digits='Product Unit')
    input_value = fields.Monetary('Input Cost', readonly=True, copy=False)
    unit_cost = fields.Float('Output Cost per Unit', digits=0, readonly=True, copy=False)
    move_ids = fields.One2many('stock.move', 'mt_process_id', 'Stock Moves')
    note = fields.Html('Notes')

    @api.depends('warehouse_id')
    def _compute_location_id(self):
        for order in self:
            order.location_id = order.warehouse_id.lot_stock_id

    @api.depends('product_id', 'count_uom_id')
    def _compute_leftover_form(self):
        """Default the leftover form to one named like a leftover, if the product has one."""
        for order in self:
            if order.leftover_count_uom_id:
                continue
            forms = order.product_id.product_tmpl_id.mt_form_ids.count_uom_id
            order.leftover_count_uom_id = forms.filtered(lambda u: 'leftover' in (u.name or '').lower())[:1]

    @api.depends('company_id')
    def _compute_wastage_mode(self):
        for order in self:
            company = order.company_id or self.env.company
            order.wastage_mode = order.wastage_mode or company.mt_wastage_mode
            order.wastage_product_id = order.wastage_product_id or company.mt_wastage_product_id

    @api.depends('warehouse_id')
    def _compute_company_id(self):
        """Stock belongs to the company that owns the warehouse (branches keep their own warehouses)."""
        for order in self:
            order.company_id = order.warehouse_id.company_id or order.company_id or self.env.company

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for order in self:
            order.mt_allowed_count_uom_ids = order.product_id.product_tmpl_id.mt_form_ids.count_uom_id

    @api.depends('product_id')
    def _compute_count_uom_id(self):
        for order in self:
            forms = order.product_id.product_tmpl_id.mt_form_ids.count_uom_id
            if order.count_uom_id in forms and order.count_uom_id in order._mt_forms_in_stock():
                continue
            # prefer a form this lot/location really holds, so the weight is taken from the right bucket
            in_stock = [uom for uom in forms if uom in order._mt_forms_in_stock()]
            order.count_uom_id = in_stock[0] if in_stock else forms[:1]

    def _mt_forms_in_stock(self):
        """Forms (Mother Coil, Coil...) the chosen lot and location really hold, with their weight."""
        self.ensure_one()
        if not self.product_id or not self.location_id:
            return {}
        rows = self.env['metal.stock.count.report'].sudo()._read_group(
            [('product_id', '=', self.product_id.id), ('location_id', 'child_of', self.location_id.id),
             ('lot_id', '=', self.lot_id.id or False), ('count_uom_id', '!=', False)],
            ['count_uom_id'], ['count_qty:sum', 'weight_qty:sum'])
        return {uom: {'count': count, 'weight': weight} for uom, count, weight in rows if count > 0 or weight > 0}

    @api.depends('product_id', 'lot_id', 'location_id', 'count_uom_id')
    def _compute_available(self):
        quants = self.env['stock.quant'].sudo()
        report = self.env['metal.stock.count.report'].sudo()
        for order in self:
            if not order.product_id or not order.location_id:
                order.available_qty = order.available_count = 0.0
                order.available_text = False
                continue
            domain = [('product_id', '=', order.product_id.id), ('location_id', 'child_of', order.location_id.id),
                      ('lot_id', '=', order.lot_id.id or False)]
            data = quants._read_group(domain, [], ['quantity:sum', 'reserved_quantity:sum'])[0]
            order.available_qty = (data[0] or 0.0) - (data[1] or 0.0)
            counts = defaultdict(float)
            for uom, qty in report._read_group(domain + [('count_uom_id', '!=', False)], ['count_uom_id'], ['count_qty:sum']):
                counts[uom] += qty
            order.available_count = counts.get(order.count_uom_id, 0.0) if order.count_uom_id else 0.0
            order.available_text = counts_text(counts)

    @api.depends('output_ids.weight_qty', 'output_ids.count_qty', 'output_ids.count_uom_id', 'wastage_qty')
    def _compute_totals(self):
        for order in self:
            order.output_qty = sum(order.output_ids.mapped('weight_qty'))
            order.consumed_qty = order.output_qty + order.wastage_qty
            totals = defaultdict(float)
            for output in order.output_ids.filtered(lambda o: o.count_qty and o.count_uom_id):
                totals[output.count_uom_id] += output.count_qty
            order.output_summary = counts_text(totals)

    @api.depends('available_qty', 'consumed_qty', 'finish_input', 'state')
    def _compute_remaining(self):
        for order in self:
            if order.state == 'done':
                order.remaining_qty = order.available_qty
            elif order.finish_input:
                order.remaining_qty = 0.0
            else:
                order.remaining_qty = order.available_qty - order.consumed_qty

    @api.onchange('finish_input')
    def _onchange_finish_input(self):
        if self.finish_input:
            self.wastage_qty = max(self.available_qty - self.output_qty, 0.0)
            self.input_count = self.available_count

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', self.env._('New')) == self.env._('New'):
                company = self.env['res.company'].browse(vals['company_id']) if vals.get('company_id') else self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('metal.process.order') \
                    or self.env._('New')
        return super().create(vals_list)

    # ------------------------------------------------------------------ processing

    def _mt_check(self):
        self.ensure_one()
        uom = self.product_id.uom_id
        if self.state != 'draft':
            raise UserError(self.env._("Only draft processing orders can be processed."))
        if not self.output_ids:
            raise UserError(self.env._("Add at least one output (coil, piece...)."))
        if self.product_id.tracking != 'none' and not self.lot_id:
            raise UserError(self.env._("Select the lot of the input coil."))
        for output in self.output_ids:
            if output.weight_qty <= 0:
                raise UserError(self.env._("Every output needs a weight."))
            if output.product_id.uom_id != uom:
                raise UserError(self.env._(
                    "Output %(output)s must use the same unit as the input (%(unit)s).",
                    output=output.product_id.display_name, unit=uom.name))
            if output.product_id.tracking == 'serial':
                raise UserError(self.env._("Outputs tracked by serial number are not supported: %s", output.product_id.display_name))
        if self.wastage_qty < 0:
            raise UserError(self.env._("Wastage cannot be negative."))
        in_stock = self._mt_forms_in_stock()
        if self.count_uom_id and self.count_uom_id not in in_stock and in_stock:
            raise UserError(self.env._(
                "%(product)s in %(location)s has no %(form)s to cut. This stock is %(available)s.\n"
                "Pick the form that is really there, otherwise the weight is taken from the wrong form "
                "and that form goes negative.",
                product=self.product_id.display_name, location=self.location_id.display_name,
                form=self.count_uom_id.name, available=counts_text({uom: data['count'] for uom, data in in_stock.items()})))
        if self.wastage_mode == 'product' and self.wastage_qty and not self.wastage_product_id:
            raise UserError(self.env._(
                "Choose the scrap product the wastage becomes, or send the wastage to scrap instead."))
        if self.wastage_mode == 'product' and self.wastage_product_id.uom_id != uom:
            raise UserError(self.env._(
                "The scrap product %(product)s must use the same unit as the input (%(unit)s).",
                product=self.wastage_product_id.display_name, unit=uom.name))
        consumed = self.available_qty if self.finish_input else self.consumed_qty
        if self.count_uom_id in in_stock:
            available_weight = in_stock[self.count_uom_id]['weight']
            if uom.compare(consumed, available_weight) > 0:
                raise UserError(self.env._(
                    "Only %(weight)s %(unit)s of %(product)s is in stock as %(form)s; the cutting needs %(needed)s.",
                    weight=_fmt(available_weight), unit=uom.name, product=self.product_id.display_name,
                    form=self.count_uom_id.name, needed=_fmt(consumed)))
        if uom.compare(consumed, self.available_qty) > 0:
            raise UserError(self.env._(
                "Not enough free stock: %(need)s %(unit)s needed, %(free)s %(unit)s free in %(location)s.",
                need=_fmt(consumed), free=_fmt(self.available_qty), unit=uom.name, location=self.location_id.display_name))

    def _mt_output_lot(self, product):
        if product.tracking != 'lot':
            return self.env['stock.lot']
        name = self.lot_id.name or self.name
        lot = self.env['stock.lot'].search([
            ('name', '=', name), ('product_id', '=', product.id),
            '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id)], limit=1)
        shipment = self.lot_id.mt_shipment_id
        if not lot:
            lot = self.env['stock.lot'].create({
                'name': name, 'product_id': product.id, 'company_id': self.company_id.id, 'mt_lc_id': self.lc_id.id,
                'mt_shipment_id': shipment.id or False, 'mt_packing_id': self.lot_id.mt_packing_id.id or False,
                'mt_purchase_id': self.lot_id.mt_purchase_id.id or False})
        else:
            # cut coils keep where the mother coil came from
            for fname in ('mt_packing_id', 'mt_purchase_id'):
                if self.lot_id[fname] and not lot[fname]:
                    lot[fname] = self.lot_id[fname]
            if self.lc_id and not lot.mt_lc_id:
                lot.mt_lc_id = self.lc_id
            # coils cut from a shipment's mother coil stay in that shipment's profit
            if shipment and not lot.mt_shipment_id:
                lot.mt_shipment_id = shipment
        return lot

    def action_process(self):
        require_feature(self.env, 'group_process_user', self.env._('Processing Orders'))
        for order in self:
            order._mt_check()
            order._mt_process()
        if len(self) == 1:
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {
                    'type': 'success', 'sticky': False, 'title': self.env._('Cutting recorded'),
                    'message': self.env._('%(outputs)s added to stock; %(left)s %(unit)s left on the input.',
                                          outputs=self.output_summary or _fmt(self.output_qty), left=_fmt(self.remaining_qty),
                                          unit=self.uom_id.name),
                    'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
                },
            }
        return True

    def _mt_process(self):
        self.ensure_one()
        Move = self.env['stock.move']
        uom = self.product_id.uom_id
        production = self.product_id.with_company(self.company_id).property_stock_production
        if self.finish_input:
            self.wastage_qty = max(self.available_qty - self.output_qty, 0.0)
            if not self.input_count:
                self.input_count = self.available_count
        wastage = self.wastage_qty
        self.scrap_value = 0.0
        if wastage and self.wastage_mode == 'scrap':
            scrap = self.env['stock.scrap'].create({
                'product_id': self.product_id.id, 'product_uom_id': uom.id, 'scrap_qty': wastage,
                'lot_id': self.lot_id.id or False, 'location_id': self.location_id.id,
                'company_id': self.company_id.id, 'origin': self.name, 'mt_process_id': self.id,
                **self._mt_scrap_location_vals(),
            })
            scrap.do_scrap()
            self.scrap_value = abs(sum(scrap.move_ids.mapped('value')))  # written off, sign depends on the move
        # the scrapped weight already left the stock; the rest is consumed for the outputs
        to_consume = self.output_qty + (wastage if self.wastage_mode != 'scrap' else 0.0)

        # 1. consume the input from its quants (sub-locations included), largest first
        quants = self.env['stock.quant'].sudo().search([
            ('product_id', '=', self.product_id.id), ('location_id', 'child_of', self.location_id.id),
            ('lot_id', '=', self.lot_id.id or False), ('quantity', '>', 0)], order='quantity desc')
        line_vals, left, count_left = [], to_consume, self.input_count
        for quant in quants:
            if uom.compare(left, 0) <= 0:
                break
            take = min(quant.quantity - quant.reserved_quantity, left)
            if uom.compare(take, 0) <= 0:
                continue
            line_vals.append(Command.create({
                'product_id': self.product_id.id, 'product_uom_id': uom.id, 'quantity': take,
                'location_id': quant.location_id.id, 'location_dest_id': production.id,
                'lot_id': self.lot_id.id or False, 'mt_count_qty': count_left, 'mt_count_uom_id': self.count_uom_id.id,
            }))
            count_left = 0.0
            left -= take
        if uom.compare(left, 0) > 0:
            raise UserError(self.env._("Not enough free stock of %s to process.", self.product_id.display_name))
        consume = Move.create({
            'origin': self.name, 'company_id': self.company_id.id, 'product_id': self.product_id.id,
            'product_uom': uom.id, 'product_uom_qty': to_consume, 'mt_count_qty': self.input_count,
            'mt_count_uom_id': self.count_uom_id.id,
            'location_id': self.location_id.id, 'location_dest_id': production.id,
            'mt_process_id': self.id, 'picked': True, 'move_line_ids': line_vals,
        })
        consume._action_done()

        # 2. outputs valued at the consumed cost, minus what the scrap product keeps (03 AD-3)
        self.input_value = consume.value
        good_value = consume.value
        scrap_cost = 0.0
        if wastage and self.wastage_mode == 'product':
            scrap_price = self.wastage_product_id.with_company(self.company_id).standard_price
            scrap_cost = min(wastage * scrap_price, consume.value)
            good_value -= scrap_cost
            self.scrap_value = scrap_cost
        self.unit_cost = good_value / self.output_qty if self.output_qty else 0.0
        outputs = Move
        for output in self.output_ids:
            destination = output.location_dest_id or self.location_id
            lot = self._mt_output_lot(output.product_id)
            move = Move.create({
                'origin': self.name, 'company_id': self.company_id.id, 'product_id': output.product_id.id,
                'product_uom': uom.id, 'product_uom_qty': output.weight_qty, 'mt_count_qty': output.count_qty,
                'mt_count_uom_id': output.count_uom_id.id,
                'location_id': production.id, 'location_dest_id': destination.id,
                'mt_process_id': self.id, 'mt_process_unit_cost': self.unit_cost, 'picked': True,
                'move_line_ids': [Command.create({
                    'product_id': output.product_id.id, 'product_uom_id': uom.id, 'quantity': output.weight_qty,
                    'location_id': production.id, 'location_dest_id': destination.id,
                    'lot_id': lot.id or False, 'mt_count_qty': output.count_qty, 'mt_count_uom_id': output.count_uom_id.id,
                })],
            })
            output.write({'move_id': move.id, 'lot_id': lot.id})
            outputs |= move
        if wastage and self.wastage_mode == 'product':
            outputs |= self._mt_scrap_product_move(production, wastage, scrap_cost / wastage if wastage else 0.0)
        outputs._action_done()
        self._mt_mark_leftover()
        self.state = 'done'
        self.message_post(body=Markup('<p>%s</p><ul><li>%s</li><li>%s</li><li>%s</li></ul>') % (
            self.env._('Cutting recorded.'),
            self.env._('Consumed: %(qty)s %(unit)s of %(product)s', qty=_fmt(to_consume), unit=uom.name, product=self.product_id.display_name),
            self.env._('Outputs: %(summary)s (%(qty)s %(unit)s), wastage %(waste)s %(unit)s %(where)s',
                       summary=self.output_summary or '-', qty=_fmt(self.output_qty), waste=_fmt(self.wastage_qty),
                       unit=uom.name, where=self._mt_wastage_text()),
            self.env._('Cost carried: %(value)s, %(cost)s per %(unit)s',
                       value=self.currency_id.format(self.input_value), cost=self.currency_id.format(self.unit_cost), unit=uom.name)))

    def _mt_mark_leftover(self):
        """The rest of the coil is no longer a full mother coil: move the count to the leftover form.

        One physical item, so the input form loses one and the leftover form gains one (client 2026-09-21).
        """
        self.ensure_one()
        uom = self.product_id.uom_id
        leftover = self.leftover_count_uom_id
        if (not leftover or leftover == self.count_uom_id or self.finish_input
                or uom.compare(self.remaining_qty, 0) <= 0):
            return

        def adjust(form, delta):
            adjustment = self.env['metal.count.adjustment'].sudo().create({
                'name': self.env._('Leftover of %s', self.name),
                'company_id': self.company_id.id, 'product_id': self.product_id.id,
                'location_id': self.location_id.id, 'lot_id': self.lot_id.id or False,
                'count_uom_id': form.id, 'new_count': 0,
            })
            adjustment.new_count = max(adjustment.current_count + delta, 0)
            adjustment.action_apply()

        adjust(self.count_uom_id, -1)
        self.env['metal.stock.count.report'].invalidate_model()
        adjust(leftover, 1)
        self.message_post(body=self.env._(
            '%(qty)s %(unit)s left on the input is now counted as %(form)s.',
            qty=_fmt(self.remaining_qty), unit=uom.name, form=leftover.name))

    def _mt_scrap_location_vals(self):
        company = self.company_id
        location = company.mt_scrap_abnormal_location_id if self.wastage_kind == 'abnormal' else \
            company.mt_scrap_normal_location_id
        location = location or company.mt_scrap_normal_location_id
        return {'scrap_location_id': location.id} if location else {}

    def _mt_wastage_text(self):
        self.ensure_one()
        if not self.wastage_qty:
            return ''
        if self.wastage_mode == 'scrap':
            return self.env._('(scrapped, %s written off)', self.currency_id.format(self.scrap_value))
        if self.wastage_mode == 'product':
            return self.env._('(kept as %(product)s, %(value)s)', product=self.wastage_product_id.display_name,
                              value=self.currency_id.format(self.scrap_value))
        return self.env._('(raises the cost of the output)')

    def _mt_scrap_product_move(self, production, wastage, unit_cost):
        """Cutting waste kept as a sellable scrap product (loose weight, no coil/piece count)."""
        self.ensure_one()
        product = self.wastage_product_id
        destination = self.output_ids[:1].location_dest_id or self.location_id
        lot = self._mt_output_lot(product)
        return self.env['stock.move'].create({
            'origin': self.name, 'company_id': self.company_id.id, 'product_id': product.id,
            'product_uom': product.uom_id.id, 'product_uom_qty': wastage,
            'location_id': production.id, 'location_dest_id': destination.id,
            'mt_process_id': self.id, 'mt_process_unit_cost': unit_cost, 'picked': True,
            'move_line_ids': [Command.create({
                'product_id': product.id, 'product_uom_id': product.uom_id.id, 'quantity': wastage,
                'location_id': production.id, 'location_dest_id': destination.id, 'lot_id': lot.id or False,
            })],
        })

    def action_cancel(self):
        if self.filtered(lambda o: o.state == 'done'):
            raise UserError(self.env._("A processed order cannot be cancelled; cut the stock back with a new processing order."))
        self.write({'state': 'cancel'})

    def action_draft(self):
        self.filtered(lambda o: o.state == 'cancel').write({'state': 'draft'})

    def action_view_scraps(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('stock.action_stock_scrap')
        action.update({'domain': [('mt_process_id', '=', self.id)], 'context': {'create': False}})
        return action

    def action_view_moves(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('stock.stock_move_action')
        action.update({'domain': [('mt_process_id', '=', self.id)], 'context': {'create': False}})
        return action


class MetalProcessOutput(models.Model):
    _name = 'metal.process.output'
    _description = 'Processing Output'
    _check_company_auto = True

    order_id = fields.Many2one('metal.process.order', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='order_id.company_id', store=True)
    product_id = fields.Many2one('product.product', 'Output Product', required=True, check_company=True,
                                 domain="[('is_storable', '=', True)]")
    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    count_uom_id = fields.Many2one('uom.uom', 'Form', compute='_compute_count_uom_id', store=True, readonly=False,
                                   precompute=True, domain="[('id', 'in', mt_allowed_count_uom_ids)]")
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit')
    weight_qty = fields.Float('Weight', digits='Product Unit', required=True)
    location_dest_id = fields.Many2one('stock.location', 'Put In', check_company=True,
                                       domain="[('usage', '=', 'internal')]",
                                       help="Leave empty to keep the output where the input was taken from.")
    lot_id = fields.Many2one('stock.lot', 'Lot', readonly=True)
    move_id = fields.Many2one('stock.move', readonly=True)
    value = fields.Monetary(related='move_id.value', string='Value', currency_field='currency_id')
    currency_id = fields.Many2one(related='order_id.currency_id')

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for output in self:
            output.mt_allowed_count_uom_ids = output.product_id.product_tmpl_id.mt_form_ids.count_uom_id

    @api.depends('product_id')
    def _compute_count_uom_id(self):
        for output in self:
            forms = output.product_id.product_tmpl_id.mt_form_ids.count_uom_id
            if output.count_uom_id not in forms:
                output.count_uom_id = forms[:1]

    @api.onchange('count_qty', 'count_uom_id')
    def _onchange_count_qty(self):
        for output in self:
            nominal = output.product_id.product_tmpl_id._mt_nominal_weight(output.count_uom_id) if output.product_id else 0.0
            if output.count_qty and nominal:
                output.weight_qty = output.count_qty * nominal
