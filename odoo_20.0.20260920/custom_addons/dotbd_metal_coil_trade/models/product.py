from collections import defaultdict

from odoo import api, fields, models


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

    _form_uniq = models.Constraint('unique(product_tmpl_id, count_uom_id)', 'Each form can be used only once per product.')


class ProductTemplate(models.Model):
    _inherit = 'product.template'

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

    def action_mt_view_form_stock(self):
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_coil_trade.action_metal_stock_form_report')
        action['domain'] = [('product_tmpl_id', 'in', self.ids)]
        return action


class ProductProduct(models.Model):
    _inherit = 'product.product'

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

    def action_mt_view_form_stock(self):
        """The variant form inherits the template form, and _inherits delegates fields but not methods."""
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_coil_trade.action_metal_stock_form_report')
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
            [('product_id', '=', self.id), ('location_id.usage', '=', 'internal'), ('company_id', '=', company.id)],
            ['location_id'], ['quantity:sum', 'reserved_quantity:sum'])
        for location, quantity, reserved in quants:
            if location.warehouse_id:
                per_wh[location.warehouse_id]['on_hand'] += quantity
                per_wh[location.warehouse_id]['free'] += quantity - reserved
        forms = self.env['metal.stock.form.report'].sudo()._read_group(
            [('product_id', '=', self.id), ('company_id', '=', company.id), ('count_uom_id', '!=', False)],
            ['warehouse_id', 'count_uom_id'], ['on_hand_count:sum', 'free_count:sum'])
        for warehouse, uom, on_hand, free in forms:
            if warehouse and (round(on_hand, 4) or round(free, 4)):
                per_wh[warehouse]['counts'][uom] += on_hand
                per_wh[warehouse]['free_counts'][uom] += free
        return [dict(warehouse=wh, **vals) for wh, vals in sorted(per_wh.items(), key=lambda kv: (kv[0].sequence, kv[0].id))
                if not (self.uom_id.is_zero(vals['on_hand']) and not counts_text(vals['counts']))]

    def _mt_stock_by_lc(self, company=None):
        """On-hand weight per Letter of Credit (lots without LC are grouped under an empty LC)."""
        self.ensure_one()
        company = company or self.env.company
        quants = self.env['stock.quant'].sudo()._read_group(
            [('product_id', '=', self.id), ('location_id.usage', '=', 'internal'), ('company_id', '=', company.id)],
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
