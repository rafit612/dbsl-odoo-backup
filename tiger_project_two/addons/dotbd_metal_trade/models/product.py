from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import ValidationError


def _fmt(value):
    """Compact number: 330 instead of 330.00, 82.5 instead of 82.50."""
    return ('%.2f' % value).rstrip('0').rstrip('.') if value else '0'


def counts_text(counts):
    """{uom: qty} -> '8 Coil · 50 Piece' (empty forms and zero quantities skipped)."""
    return ' · '.join('%s %s' % (_fmt(qty), uom.name)
                      for uom, qty in sorted(counts.items(), key=lambda kv: kv[0].name or '')
                      if uom and round(qty or 0.0, 4))


class MetalProductForm(models.Model):
    """How a product is handled physically: Mother Coil 1000 kg, Coil 82.5 kg, Piece 5 kg... (03 AD-2)."""
    _name = 'metal.product.form'
    _description = 'Product Form (Coil, Piece...)'
    _order = 'sequence, id'

    product_tmpl_id = fields.Many2one('product.template', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    count_uom_id = fields.Many2one('uom.uom', 'Form', required=True, help="Coil, Piece, Mother Coil...")
    weight = fields.Float(
        'Nominal Weight', digits='Product Unit',
        help="Typical weight of one item of this form in the product unit. It only pre-fills the weight when a "
             "quantity of this form is typed; the real weight is always entered on the document.")
    mt_track_single = fields.Boolean(
        'Own Lot per Item', default=False,
        help="Tick for forms where every item is weighed on its own, like a mother coil or a coil: each one gets "
             "its own lot with its real weight, so a seller can pick a particular coil. Leave empty for pieces, "
             "which stay together in one lot.")

    piece_count = fields.Integer(
        'Pieces in One', help="How many pieces one item of this form holds, e.g. 12 pieces in one Crate. "
                              "Shown on the packing list.")

    min_weight = fields.Float(
        'Min per Item', digits='Product Unit',
        help="Lightest one item of this form may weigh. Fill it for pieces: a weight typed outside "
             "count x min ... count x max is refused on the quotation and at delivery (client 2026-09-21).")
    max_weight = fields.Float('Max per Item', digits='Product Unit', help="Heaviest one item of this form may weigh.")

    _form_uniq = models.Constraint('unique(product_tmpl_id, count_uom_id)', 'Each form can be used only once per product.')

    @api.onchange('count_uom_id')
    def _onchange_count_uom_id(self):
        """A coil or a crate is weighed one by one: own lot per item; a crate holds 12 pieces unless said otherwise."""
        uom = self.count_uom_id
        if uom and uom in self._mt_single_item_uoms():
            self.mt_track_single = True
        if uom and uom == self.env.ref('dotbd_metal_trade.uom_crate', raise_if_not_found=False) and not self.piece_count:
            self.piece_count = 12

    @api.model
    def _mt_single_item_uoms(self):
        """Forms where one purchase line is one coil or one crate."""
        return self.env['uom.uom'].concat(*[
            self.env.ref('dotbd_metal_trade.%s' % xmlid, raise_if_not_found=False) or self.env['uom.uom']
            for xmlid in ('uom_mother_coil', 'uom_coil', 'uom_crate')])

    @api.constrains('min_weight', 'max_weight', 'weight')
    def _check_mt_weight_range(self):
        for form in self:
            if form.min_weight < 0 or form.max_weight < 0:
                raise ValidationError(self.env._("Weights cannot be negative."))
            if form.min_weight and form.max_weight and form.min_weight > form.max_weight:
                raise ValidationError(self.env._(
                    "%(form)s: the minimum (%(min)s) is above the maximum (%(max)s).",
                    form=form.count_uom_id.name, min=_fmt(form.min_weight), max=_fmt(form.max_weight)))

    def _mt_range_error(self, weight, count):
        """Message when a weight does not fit count x [min, max]; False when it fits or no range is set."""
        self.ensure_one()
        if not count or not (self.min_weight or self.max_weight):
            return False
        low = self.min_weight * count
        high = self.max_weight * count if self.max_weight else 0.0
        uom = self.product_tmpl_id.uom_id
        too_light = self.min_weight and uom.compare(weight, low) < 0
        too_heavy = self.max_weight and uom.compare(weight, high) > 0
        if not (too_light or too_heavy):
            return False
        return self.env._(
            '%(count)s %(form)s of %(product)s cannot weigh %(weight)s %(unit)s. One %(form)s weighs '
            '%(min)s to %(max)s %(unit)s, so %(count)s must weigh %(low)s to %(high)s %(unit)s.',
            count=_fmt(count), form=self.count_uom_id.name, product=self.product_tmpl_id.display_name,
            weight=_fmt(weight), unit=uom.name, min=_fmt(self.min_weight), max=_fmt(self.max_weight) or '-',
            low=_fmt(low), high=_fmt(high) or '-')


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def action_mt_generate_short_code(self):
        # the button sits on the template form; the code lives on each variant (CLAUDE.md rule 10)
        return self.product_variant_ids.action_mt_generate_short_code()

    mt_form_ids = fields.One2many(
        'metal.product.form', 'product_tmpl_id', 'Coil / Piece Forms', copy=True,
        help="Forms in which this product is stocked and sold. The first one is the default on new lines. "
             "Weight not recorded in any form is shown as loose weight.")
    mt_stock_forms_text = fields.Char('Coils & Pieces', compute='_compute_mt_stock_forms_text')

    def _compute_mt_stock_forms_text(self):
        for template in self:
            template.mt_stock_forms_text = template.product_variant_ids._mt_counts_on_hand_text() or '0'

    def _mt_nominal_weight(self, uom):
        self.ensure_one()
        return self.mt_form_ids.filtered(lambda f: f.count_uom_id == uom)[:1].weight

    def _mt_form(self, uom):
        self.ensure_one()
        return self.mt_form_ids.filtered(lambda f: f.count_uom_id == uom)[:1]

    def action_mt_cost_history(self):
        """What this product cost on a chosen day, coil by coil."""
        self.ensure_one()
        template = self.product_tmpl_id if self._name == 'product.product' else self
        history = self.env['metal.cost.history'].create({
            'product_tmpl_id': template.id,
            'product_id': self.id if self._name == 'product.product' else False})
        return history._reopen()

    def action_mt_view_form_stock(self):
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_stock_form_report')
        action['domain'] = [('product_tmpl_id', 'in', self.ids)]
        return action


class ProductCategory(models.Model):
    _inherit = 'product.category'

    mt_code_prefix = fields.Char(
        'Short Code Prefix', help="Start of the short code generated for products of this category, e.g. SS or ALU. "
                                  "Empty = the first letters of the category name.")


class ProductProduct(models.Model):
    _inherit = 'product.product'

    # ------------------------------------------------------------------ variant selling price

    mt_variant_price = fields.Float(
        'Variant Selling Price', min_display_digits='Product Price', copy=False,
        help="The price of this variant itself. Leave it empty to price the variant the usual way "
             "(base price plus the extra price of its attribute values). When filled, it replaces the "
             "Sales Price of this variant only, and the variant's extra price is worked out from it.")

    @api.constrains('mt_variant_price')
    def _check_mt_variant_price(self):
        for product in self:
            if product.mt_variant_price < 0:
                raise ValidationError(self.env._('The variant selling price of %s cannot be negative.',
                                                 product.display_name))

    @api.depends('mt_variant_price', 'list_price', 'product_template_attribute_value_ids.price_extra')
    def _compute_product_price_extra(self):
        """A variant selling price wins: its extra price is whatever brings the base price up to it.

        Odoo prices a variant as base price + extra price (the sale price, pricelists and quotation lines
        all read price_extra), so replacing this one value covers every place the price is used.
        """
        super()._compute_product_price_extra()
        for product in self.filtered('mt_variant_price'):
            product.price_extra = product.mt_variant_price - product.list_price

    @api.onchange('lst_price')
    def _set_product_lst_price(self):
        """Typing a Sales Price on a variant that has its own price edits that price, not the template's.

        Without this Odoo would write the difference into the base price shared by every variant.
        """
        own = self.filtered('mt_variant_price')
        for product in own:
            value = product.lst_price
            if self.env.context.get('uom'):
                value = self.env['uom.uom'].browse(self.env.context['uom'])._compute_price(value, product.uom_id)
            product.mt_variant_price = max(value, 0.0)
        return super(ProductProduct, self - own)._set_product_lst_price()

    # ------------------------------------------------------------------ short code

    @api.constrains('default_code')
    def _check_mt_short_code_unique(self):
        """The short code identifies one product on every report, so it may not repeat (client 2026-09-21)."""
        for product in self.filtered('default_code'):
            twin = self.with_context(active_test=False).sudo().search([
                ('id', '!=', product.id), ('default_code', '=', product.default_code),
                ('company_id', 'in', (False, product.company_id.id) if product.company_id else (False,)),
            ], limit=1)
            if twin:
                raise ValidationError(self.env._(
                    'The short code "%(code)s" is already used by %(product)s. Every product needs its own code.',
                    code=product.default_code, product=twin.display_name))

    def action_mt_generate_short_code(self):
        """Fill an empty short code with <category prefix><number>; existing codes are left alone."""
        for product in self:
            if not product.default_code:
                product.default_code = product._mt_next_short_code()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Short codes ready'),
                       'message': self.env._('%s product(s) now have a short code.', len(self)),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def _mt_next_short_code(self):
        """<prefix><4 digits>, continuing the highest number already used with that prefix."""
        self.ensure_one()
        category = self.categ_id
        prefix = (category.mt_code_prefix or ''.join(c for c in (category.name or 'P') if c.isalnum())[:3]).upper()
        used = self.with_context(active_test=False).sudo().search([('default_code', '=like', '%s%%' % prefix)])
        numbers = [int(code[len(prefix):]) for code in used.mapped('default_code')
                   if code and code[len(prefix):].isdigit()]
        return '%s%04d' % (prefix, max(numbers, default=0) + 1)

    mt_stock_on_hand_text = fields.Char('Coils / Pieces', compute='_compute_mt_stock_texts')
    mt_stock_free_text = fields.Char('Free (Count)', compute='_compute_mt_stock_texts')
    mt_stock_incoming_text = fields.Char('Incoming (Count)', compute='_compute_mt_stock_texts')
    mt_stock_outgoing_text = fields.Char('Outgoing (Count)', compute='_compute_mt_stock_texts')
    mt_stock_forecast_text = fields.Char('Forecasted (Count)', compute='_compute_mt_stock_texts')
    mt_loose_weight = fields.Float('Loose Weight', compute='_compute_mt_stock_texts', digits='Product Unit',
                                   help="On-hand weight not recorded as any coil or piece.")

    # ------------------------------------------------------------------ stock per form

    def _mt_context_warehouses(self):
        value = self.env.context.get('warehouse_id')
        Warehouse = self.env['stock.warehouse']
        if isinstance(value, int):
            return Warehouse.browse(value)
        if isinstance(value, (list, tuple)) and value:
            return Warehouse.browse(value)
        if isinstance(value, str) and value:
            return Warehouse.search([('name', 'ilike', value)])
        return None

    def action_mt_cost_history(self):
        """What this product cost on a chosen day, coil by coil."""
        self.ensure_one()
        template = self.product_tmpl_id if self._name == 'product.product' else self
        history = self.env['metal.cost.history'].create({
            'product_tmpl_id': template.id,
            'product_id': self.id if self._name == 'product.product' else False})
        return history._reopen()

    def action_mt_view_form_stock(self):
        """The variant form inherits the template form, and _inherits delegates fields but not methods."""
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_stock_form_report')
        action['domain'] = [('product_id', 'in', self.ids)]
        return action

    def _mt_form_data(self, warehouses=None, company=None):
        """{product id: {uom (empty = loose): {measure: value}}} from the Coil & Piece Stock report."""
        measures = ['on_hand_weight', 'on_hand_count', 'reserved_count', 'free_count',
                    'incoming_count', 'outgoing_count', 'forecast_count']
        domain = [('product_id', 'in', self.ids),
                  ('company_id', 'in', company.ids if company else self.env.companies.ids)]
        if warehouses is not None:
            domain.append(('warehouse_id', 'in', warehouses.ids))
        groups = self.env['metal.stock.form.report'].sudo()._read_group(
            domain, ['product_id', 'count_uom_id'], ['%s:sum' % m for m in measures])
        data = defaultdict(dict)
        for product, uom, *values in groups:
            data[product.id][uom] = dict(zip(measures, values))
        return data

    @api.depends_context('warehouse_id', 'company', 'allowed_company_ids')
    def _compute_mt_stock_texts(self):
        data = self._mt_form_data(self._mt_context_warehouses())
        for product in self:
            rows = data.get(product.id, {})

            def text(measure):
                return counts_text({uom: vals[measure] for uom, vals in rows.items() if uom})

            product.mt_stock_on_hand_text = text('on_hand_count')
            product.mt_stock_free_text = text('free_count')
            product.mt_stock_incoming_text = text('incoming_count')
            product.mt_stock_outgoing_text = text('outgoing_count')
            product.mt_stock_forecast_text = text('forecast_count')
            product.mt_loose_weight = sum(vals['on_hand_weight'] for uom, vals in rows.items() if not uom)

    def _mt_counts_on_hand_text(self):
        totals = defaultdict(float)
        for rows in self._mt_form_data().values():
            for uom, vals in rows.items():
                if uom:
                    totals[uom] += vals['on_hand_count']
        return counts_text(totals)

    def _mt_stock_by_warehouse(self, company=None):
        """Per warehouse: on-hand and free weight, on-hand and free count per form (warehouse sequence order)."""
        self.ensure_one()
        company = company or self.env.company
        per_wh = defaultdict(lambda: {'on_hand': 0.0, 'free': 0.0, 'counts': defaultdict(float), 'free_counts': defaultdict(float)})
        quants = self.env['stock.quant'].sudo()._read_group(
            [('product_id', 'in', self.ids), ('location_id.usage', '=', 'internal'), ('company_id', '=', company.id)],
            ['location_id'], ['quantity:sum', 'reserved_quantity:sum'])
        for location, quantity, reserved in quants:
            if location.warehouse_id:
                per_wh[location.warehouse_id]['on_hand'] += quantity
                per_wh[location.warehouse_id]['free'] += quantity - reserved
        forms = self.env['metal.stock.form.report'].sudo()._read_group(
            [('product_id', 'in', self.ids), ('company_id', '=', company.id), ('count_uom_id', '!=', False)],
            ['warehouse_id', 'count_uom_id'], ['on_hand_count:sum', 'free_count:sum'])
        for warehouse, uom, on_hand, free in forms:
            if warehouse and (round(on_hand, 4) or round(free, 4)):
                per_wh[warehouse]['counts'][uom] += on_hand
                per_wh[warehouse]['free_counts'][uom] += free
        return [dict(warehouse=wh, **vals) for wh, vals in sorted(per_wh.items(), key=lambda kv: (kv[0].sequence, kv[0].id))
                if not (self.uom_id.is_zero(vals['on_hand']) and not counts_text(vals['counts']))]

    def _mt_stock_by_location(self, company=None, warehouse=None):
        """Per internal location: free weight and free count per form (client 2026-09-21: where exactly is it?)."""
        self.ensure_one()
        company = company or self.env.company
        per_loc = defaultdict(lambda: {'on_hand': 0.0, 'free': 0.0, 'counts': defaultdict(float), 'free_counts': defaultdict(float)})
        domain = [('product_id', 'in', self.ids), ('location_id.usage', '=', 'internal'), ('company_id', '=', company.id)]
        if warehouse:
            domain.append(('location_id', 'child_of', warehouse.view_location_id.id))
        for location, quantity, reserved in self.env['stock.quant'].sudo()._read_group(
                domain, ['location_id'], ['quantity:sum', 'reserved_quantity:sum']):
            per_loc[location]['on_hand'] += quantity
            per_loc[location]['free'] += quantity - reserved
        count_domain = [('product_id', 'in', self.ids), ('company_id', '=', company.id), ('count_uom_id', '!=', False)]
        if warehouse:
            count_domain.append(('warehouse_id', '=', warehouse.id))
        for location, uom, count in self.env['metal.stock.count.report'].sudo()._read_group(
                count_domain, ['location_id', 'count_uom_id'], ['count_qty:sum']):
            if location and round(count, 4):
                per_loc[location]['counts'][uom] += count
                per_loc[location]['free_counts'][uom] += count
        rows = [dict(location=loc, **vals) for loc, vals in per_loc.items()
                if not (self.uom_id.is_zero(vals['on_hand']) and not counts_text(vals['counts']))]
        return sorted(rows, key=lambda r: (r['location'].warehouse_id.sequence if r['location'].warehouse_id else 99,
                                           r['location'].complete_name))

    def _mt_location_hint(self, company=None, warehouse=None, limit=4):
        """'WH/Stock: 990 kg (8 Coil) · WH/Stock/Rack A: 250 kg (50 Piece)' - free stock location by location."""
        self.ensure_one()
        rows = self._mt_stock_by_location(company, warehouse)
        if not rows:
            return self.env._('No stock')
        shown = rows[:limit]
        text = ' · '.join('%s: %s' % (row['location'].complete_name,
                                      self._mt_format_weight_counts(row['free'], row['free_counts']))
                          for row in shown)
        if len(rows) > limit:
            text += self.env._(' · +%s more locations', len(rows) - limit)
        return text

    def _mt_stock_by_lc(self, company=None):
        """On-hand weight per Letter of Credit (lots without LC are grouped under an empty LC)."""
        self.ensure_one()
        company = company or self.env.company
        quants = self.env['stock.quant'].sudo()._read_group(
            [('product_id', 'in', self.ids), ('location_id.usage', '=', 'internal'), ('company_id', '=', company.id)],
            ['lot_id'], ['quantity:sum'])
        per_lc = defaultdict(float)
        for lot, quantity in quants:
            per_lc[lot.mt_lc_id] += quantity
        return {lc: qty for lc, qty in per_lc.items() if not self.uom_id.is_zero(qty)}

    # ------------------------------------------------------------------ text helpers

    def _mt_count_text(self, count, uom):
        """'4 Coil' for printed documents; empty without a form."""
        return '%s %s' % (_fmt(count), uom.name) if count and uom else ''

    def _mt_format_qty(self, weight, count=0.0, uom=None):
        self.ensure_one()
        text = '%s %s' % (_fmt(weight), self.uom_id.name)
        if count and uom:
            text += ' (%s %s)' % (_fmt(count), uom.name)
        return text

    def _mt_format_weight_counts(self, weight, counts):
        self.ensure_one()
        text = '%s %s' % (_fmt(weight), self.uom_id.name)
        detail = counts_text(counts)
        return '%s (%s)' % (text, detail) if detail else text

    def _mt_stock_hint(self, company=None, first_warehouse=None):
        """Free stock per warehouse, e.g. 'WH: 411 kg (4 Coil · 45 Piece) · MH: 50 kg (10 Piece)'."""
        self.ensure_one()
        rows = self._mt_stock_by_warehouse(company)
        if first_warehouse:
            rows.sort(key=lambda r: r['warehouse'] != first_warehouse)
        if not rows:
            return self.env._('No stock')
        return ' · '.join('%s: %s' % (row['warehouse'].code or row['warehouse'].name,
                                      self._mt_format_weight_counts(row['free'], row['free_counts']))
                          for row in rows)
