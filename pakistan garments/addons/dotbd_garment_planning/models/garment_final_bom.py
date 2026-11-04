import base64
import io
from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError


# client, 27 October: the garment BOM is written per dozen (fabric and dyeing BOMs stay per 100 kg)
GARMENT_BOM_QTY = 12.0


class GarmentFinalBom(models.Model):
    _name = 'garment.final.bom'
    _description = 'Garment Final BOM'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.final.bom'
    _garment_report_xmlid = 'dotbd_garment_planning.action_report_garment_bom_cost'
    _garment_editable_states = ('draft',)
    _garment_locked_fields = ('product_tmpl_id', 'other_cost_per_dozen')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('released', 'MO Released'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    product_tmpl_id = fields.Many2one('product.template', 'Garment', required=True,
                                      domain=[('garment_item_type', '=', 'garment')])
    bom_id = fields.Many2one('mrp.bom', 'Bill of Materials', readonly=True, copy=False)
    bom_line_ids = fields.One2many(related='bom_id.bom_line_ids', string='BOM Lines')
    rule_ids = fields.One2many(related='product_tmpl_id.garment_accessory_rule_ids', string='Accessory Rules')
    currency_id = fields.Many2one(related='company_id.currency_id')
    other_cost_per_dozen = fields.Monetary('Other Cost per Dozen', help="Export, testing and other costs per dozen.")
    # standard minutes of one garment per operation (SMV), kept here so Generate BOM never loses them
    minutes_cutting = fields.Float('Cutting', digits=(12, 2), help="Minutes to cut one piece.")
    minutes_sewing = fields.Float('Sewing', digits=(12, 2), help="Minutes to sew one piece (SMV).")
    minutes_quality = fields.Float('Quality Check', digits=(12, 2), help="Minutes to check one piece.")
    minutes_packing = fields.Float('Packing', digits=(12, 2), help="Minutes to pack one piece.")
    order_extra_ids = fields.One2many('garment.final.bom.extra', 'final_bom_id', 'Order-level Components', readonly=True)
    production_ids = fields.Many2many('mrp.production', compute='_compute_production_ids', string='Production Orders')

    def _compute_production_ids(self):
        for record in self:
            record.production_ids = record.plan_id.production_ids.filtered(
                lambda p: p.product_id.product_tmpl_id == record.product_tmpl_id)

    def _garment_plan_lines(self):
        self.ensure_one()
        return self.plan_id.line_ids.filtered(lambda l: l.product_id.product_tmpl_id == self.product_tmpl_id)

    # ------------------------------------------------------------------
    # BOM generation (BOM-01..03)
    # ------------------------------------------------------------------
    def _garment_ptav(self, values):
        """product.template.attribute.value records of the garment for attribute values."""
        self.ensure_one()
        return self.product_tmpl_id.valid_product_template_attribute_line_ids.product_template_value_ids.filtered(
            lambda v: v.product_attribute_value_id in values)

    def _garment_fabric_line_values(self, lines):
        """One BOM line per dyed fabric x colour (x size when consumption is size-specific)."""
        self.ensure_one()
        Consumption = self.env['garment.size.consumption']
        formula = self.company_id.garment_loss_formula_id
        seen = {}
        for line in lines:
            for fabric_tmpl, (kg_pc, _role) in Consumption._garment_lookup(self.product_tmpl_id, line.size_value_id).items():
                dyed = fabric_tmpl.product_variant_ids[:1]._garment_variant_for_colour(line.colour_value_id)
                if not dyed:
                    raise UserError(_(
                        "Dyed fabric %(fabric)s has no variant for colour %(colour)s.",
                        fabric=fabric_tmpl.display_name, colour=line.colour_value_id.name))
                # a fabric with any size-specific consumption gets one line per size, so a generic
                # consumption never doubles up with a size-specific one
                size_specific = bool(line.size_value_id) and bool(Consumption.search_count([
                    ('product_tmpl_id', '=', self.product_tmpl_id.id), ('fabric_tmpl_id', '=', fabric_tmpl.id),
                    ('size_value_id', '!=', False)]))
                filter_values = line.colour_value_id | (line.size_value_id if size_specific else line.size_value_id.browse())
                key = (dyed.id, tuple(sorted(filter_values.ids)))
                if key in seen:
                    continue
                seen[key] = {
                    'product_id': dyed.id,
                    'product_qty': GARMENT_BOM_QTY * formula.gross_up(
                        kg_pc, 'cutting', product_tmpl=self.product_tmpl_id),
                    'product_uom_id': dyed.uom_id.id,
                    'bom_product_template_attribute_value_ids': [fields.Command.set(self._garment_ptav(filter_values).ids)],
                }
        return list(seen.values())

    def _garment_rule_line_values(self):
        self.ensure_one()
        values = []
        for rule in self.product_tmpl_id.garment_accessory_rule_ids.filtered('is_linear'):
            filter_values = rule.colour_value_ids | rule.size_value_ids
            values.append({
                'product_id': rule.component_id.id,
                'product_qty': GARMENT_BOM_QTY * rule._qty_per_piece(),
                'product_uom_id': rule.component_id.uom_id.id,
                'bom_product_template_attribute_value_ids': [fields.Command.set(self._garment_ptav(filter_values).ids)],
            })
        return values

    _garment_minute_fields = (('workcenter_cutting', 'minutes_cutting'), ('workcenter_sewing', 'minutes_sewing'),
                              ('workcenter_quality', 'minutes_quality'), ('workcenter_packing', 'minutes_packing'))

    def _garment_operation_values(self):
        values = []
        for sequence, (xmlid, minutes_field) in enumerate(self._garment_minute_fields, start=1):
            workcenter = self.env.ref('dotbd_garment_planning.%s' % xmlid, raise_if_not_found=False)
            if workcenter and workcenter.active and workcenter.company_id in (self.company_id, self.env['res.company']):
                values.append(fields.Command.create({
                    'name': workcenter.name,
                    'workcenter_id': workcenter.id,
                    'sequence': sequence * 10,
                    'time_mode': 'manual',
                    'time_cycle_manual': self._garment_cycle_minutes(workcenter, self[minutes_field], GARMENT_BOM_QTY),
                }))
        return values

    def _garment_cycle_minutes(self, workcenter, minutes_per_piece, base=None):
        """Odoo times an operation per cycle of the work centre, and a work centre without a capacity makes
        the whole BOM quantity one cycle (mrp_workcenter._get_capacity, default_capacity). The minutes per
        piece become minutes per cycle, so Odoo's BOM and MO overviews cost the same labour. `base` is the
        BOM quantity: a dozen for a new BOM, 100 pieces for one generated before 19.0.3.69."""
        uom = self.product_tmpl_id.uom_id
        base = base or self.bom_id.product_qty or GARMENT_BOM_QTY
        capacity = workcenter._get_capacity(self.env['product.product'], uom, base)[0] or 1.0
        return minutes_per_piece * capacity

    def _garment_sync_minutes(self):
        """Put the minutes per piece on the operations of the generated bill of materials (per Odoo cycle)."""
        for record in self.filtered('bom_id'):
            for xmlid, minutes_field in record._garment_minute_fields:
                workcenter = self.env.ref('dotbd_garment_planning.%s' % xmlid, raise_if_not_found=False)
                operations = record.bom_id.sudo().operation_ids.filtered(lambda o: o.workcenter_id == workcenter)
                if operations:
                    operations.write({'time_cycle_manual': record._garment_cycle_minutes(workcenter, record[minutes_field])})

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            # the minutes of a garment do not change from one order to the next: start from the last ones
            previous = self.search([('product_tmpl_id', '=', record.product_tmpl_id.id), ('id', '!=', record.id),
                                    ('company_id', '=', record.company_id.id)], order='id desc', limit=1)
            if previous and not any(record[f] for _x, f in self._garment_minute_fields):
                record.write({f: previous[f] for _x, f in self._garment_minute_fields})
        return records

    def write(self, vals):
        res = super().write(vals)
        if {f for _x, f in self._garment_minute_fields} & set(vals):
            self._garment_sync_minutes()
        return res

    def action_generate_bom(self):
        for record in self:
            record._garment_check_unlocked()
            lines = record._garment_plan_lines()
            if not lines:
                raise UserError(_("The plan has no order lines for %s.", record.product_tmpl_id.display_name))
            line_values = record._garment_fabric_line_values(lines) + record._garment_rule_line_values()
            if not line_values:
                raise UserError(_(
                    "Configure size-wise fabric consumption or accessory rules on %s.",
                    record.product_tmpl_id.display_name))
            vals = {
                'product_tmpl_id': record.product_tmpl_id.id,
                # per dozen, as garments are costed and ordered
                'product_qty': GARMENT_BOM_QTY,
                'product_uom_id': record.product_tmpl_id.uom_id.id,
                'company_id': record.company_id.id,
                'type': 'normal',
                'code': record.name,
                'garment_bom_role': 'final',
                'garment_plan_id': record.plan_id.id,
                'bom_line_ids': [fields.Command.create(v) for v in line_values],
            }
            if self.env.user.has_group('mrp.group_mrp_routings'):
                vals['operation_ids'] = record._garment_operation_values()
            if record.bom_id:
                record.bom_id.sudo().bom_line_ids.unlink()
                record.bom_id.sudo().operation_ids.unlink()
                record.bom_id.sudo().write(vals)
            else:
                # older final BOMs of the same garment stay but come after this one
                record.bom_id = self.env['mrp.bom'].sudo().create(dict(vals, sequence=0))
            record._garment_compute_order_extras(lines)
            record._garment_put_order_extras_on_bom()
            record._garment_put_services_on_bom()
        return self._garment_notify(_("BOM generated"), _(
            "%s: fabric, accessories and operations per dozen. Check the Components tab, then Submit.",
            ", ".join(self.bom_id.mapped('display_name'))))

    def _garment_compute_order_extras(self, lines):
        """Non-linear rules (cartons, fixed, per colour / size / order) are computed for the whole order."""
        self.ensure_one()
        self.order_extra_ids.unlink()
        values = []
        for rule in self.product_tmpl_id.garment_accessory_rule_ids.filtered(lambda r: not r.is_linear):
            qty, matched = rule._order_qty(lines)
            if qty:
                values.append({
                    'final_bom_id': self.id,
                    'rule_id': rule.id,
                    'component_id': rule.component_id.id,
                    'product_qty': qty,
                    'plan_line_ids': [fields.Command.set(matched.ids)],
                })
        self.env['garment.final.bom.extra'].create(values)

    def _garment_put_order_extras_on_bom(self):
        """Order-level components (cartons, packs, per colour / size / order) go on the BOM too, at this
        order's quantity per dozen, so Odoo's BOM overview and Compute Price from BoM include them.
        Production orders skip these lines: they get the whole units of the order at release instead."""
        self.ensure_one()
        bom = self.bom_id.sudo()
        bom.bom_line_ids.filtered('garment_order_level').unlink()
        values = []
        for extra in self.order_extra_ids:
            pieces = sum(extra.plan_line_ids.mapped('qty_pcs'))
            if not pieces:
                continue
            filter_values = extra.rule_id.colour_value_ids | extra.rule_id.size_value_ids
            values.append(fields.Command.create({
                'product_id': extra.component_id.id,
                'product_qty': extra.product_qty / pieces * bom.product_qty,
                'product_uom_id': extra.component_id.uom_id.id,
                'garment_order_level': True,
                'bom_product_template_attribute_value_ids': [fields.Command.set(self._garment_ptav(filter_values).ids)],
            }))
        if values:
            bom.write({'bom_line_ids': values})

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def action_submit(self):
        for record in self.filtered(lambda r: r.state == 'draft'):
            if not record.bom_id:
                record.action_generate_bom()
            record.state = 'submitted'

    def action_approve(self):
        self._garment_require_manager()
        self.filtered(lambda r: r.state == 'submitted').write({'state': 'approved'})

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda r: r.state in ('submitted', 'approved')).write({'state': 'draft'})

    def action_cancel(self):
        if self.filtered(lambda r: r.state == 'released'):
            raise UserError(_("A released final BOM cannot be cancelled."))
        self.write({'state': 'cancel'})

    def action_release(self):
        """MO-01: draft garment production orders take the approved BOM, order-level components are
        added and the orders are confirmed."""
        self._garment_require_manager()
        released = self.env['mrp.production']
        for record in self:
            if record.state != 'approved':
                raise UserError(_("Approve %s before releasing production.", record.name))
            productions = record.production_ids.filtered(lambda p: p.state == 'draft')
            if not productions:
                raise UserError(_("No draft production orders wait for %s.", record.product_tmpl_id.display_name))
            ctx_productions = productions.with_context(garment_release=True)
            for production in ctx_productions:
                production.write({
                    'bom_id': record.bom_id.id,
                    'project_id': production.project_id.id or record.plan_id.project_id.id,
                })
            record._garment_apply_order_extras(ctx_productions)
            ctx_productions.action_confirm()
            record.state = 'released'
            released |= productions
        return self._garment_notify(_("Production released"), _(
            "%(count)s production orders confirmed with this BOM: %(names)s. Components are reserved from stock; "
            "cutting can start.", count=len(released), names=", ".join(released.mapped('name'))))

    def _garment_apply_recreated_extras(self, production, plan_line):
        """A production order made again after release gets its share of the order-level components,
        by pieces, as at release."""
        self.ensure_one()
        quantities = defaultdict(float)
        for extra in self.order_extra_ids.filtered(lambda e: plan_line in e.plan_line_ids):
            total = sum(extra.plan_line_ids.mapped('qty_pcs')) or 1.0
            qty = extra.product_qty * plan_line.qty_pcs / total
            if extra.rule_id.rounding == 'up' or extra.rule_id.pack_size:
                qty = float(-(-qty // 1))
            quantities[extra.component_id] += qty
        self._garment_set_order_level_moves(production, quantities)

    def _garment_apply_order_extras(self, productions):
        """Split each order-level quantity over the matching production orders by pieces;
        whole-unit rules keep whole units and the largest order takes the remainder."""
        self.ensure_one()
        quantities = defaultdict(lambda: defaultdict(float))
        for extra in self.order_extra_ids:
            targets = productions.filtered(lambda p: p.garment_plan_line_id in extra.plan_line_ids)
            if not targets:
                continue
            total_pcs = sum(targets.mapped('product_qty')) or 1.0
            whole = extra.rule_id.rounding == 'up' or extra.rule_id.pack_size
            allocated = 0.0
            ordered = targets.sorted('product_qty')
            for index, production in enumerate(ordered):
                if index == len(ordered) - 1:
                    qty = extra.product_qty - allocated
                else:
                    qty = extra.product_qty * production.product_qty / total_pcs
                    if whole:
                        qty = int(qty)
                allocated += qty
                quantities[production][extra.component_id] += qty
        for production in productions:
            self._garment_set_order_level_moves(production, quantities.get(production, {}))

    def _garment_set_order_level_moves(self, production, quantities):
        """The order-level BOM lines give a draft production order a share by pieces (3.33 cartons);
        it gets the order's whole units instead. The moves stay on their BOM line, so Odoo's MO overview
        and Update BoM treat them as BOM components."""
        bom_lines = production.bom_id.bom_line_ids.filtered(
            lambda l: l.garment_order_level and not l._skip_bom_line(production.product_id))
        for component in bom_lines.product_id | self.env['product.product'].concat(*quantities):
            qty = quantities.get(component, 0.0)
            component_moves = production.move_raw_ids.filtered(
                lambda m: m.bom_line_id in bom_lines and m.product_id == component and m.state not in ('done', 'cancel'))
            if component_moves:
                move = component_moves[0]
                (component_moves - move).unlink()
                if qty > 0:
                    move.product_uom_qty = component.uom_id._compute_quantity(qty, move.product_uom)
                else:
                    move.unlink()
            elif qty > 0:
                line = bom_lines.filtered(lambda l: l.product_id == component)[:1]
                self.env['stock.move'].create(production._get_move_raw_values(
                    component, qty, component.uom_id, bom_line=line or False))


class GarmentFinalBomCost(models.Model):
    """RPT-7 multi-level cost per garment piece: Material + Subcontracting + Manufacturing + Other."""
    _inherit = 'garment.final.bom'

    cost_line_ids = fields.One2many('garment.bom.cost.line', 'final_bom_id', 'Cost Structure', readonly=True)
    material_cost = fields.Monetary('Material Cost / pc', compute='_compute_cost_totals')
    subcontract_cost = fields.Monetary('Subcontracting Cost / pc', compute='_compute_cost_totals')
    manufacturing_cost = fields.Monetary('Manufacturing Cost / pc', compute='_compute_cost_totals')
    other_cost = fields.Monetary('Other Cost / pc', compute='_compute_cost_totals')
    final_cost = fields.Monetary('Final Cost / pc', compute='_compute_cost_totals')
    final_cost_dozen = fields.Monetary('Final Cost / dozen', compute='_compute_cost_totals')

    @api.depends('cost_line_ids.total', 'cost_line_ids.cost_type', 'other_cost_per_dozen')
    def _compute_cost_totals(self):
        for record in self:
            totals = {'material': 0.0, 'subcontract': 0.0, 'manufacturing': 0.0}
            for line in record.cost_line_ids:
                totals[line.cost_type] += line.total
            record.material_cost = totals['material']
            record.subcontract_cost = totals['subcontract']
            record.manufacturing_cost = totals['manufacturing']
            record.other_cost = record.other_cost_per_dozen / 12.0
            record.final_cost = sum(totals.values()) + record.other_cost
            record.final_cost_dozen = record.final_cost * 12.0

    def action_compute_cost(self):
        for record in self:
            if not record.bom_id:
                raise UserError(_("Generate the BOM of %s first.", record.name))
            record.cost_line_ids.unlink()
            variant = record._garment_plan_lines().product_id[:1] or record.product_tmpl_id.product_variant_id
            rows = [{
                'level': 0, 'product_id': variant.id, 'cost_type': 'material', 'qty': 1.0,
                'uom_id': variant.uom_id.id, 'unit_cost': 0.0, 'total': 0.0,
                'name': _("%s (1 piece)", variant.display_name), 'is_header': True,
            }]
            record._garment_cost_rows(record.bom_id, variant, 1.0, 0, rows, set())
            record._garment_order_cost_rows(rows)
            self.env['garment.bom.cost.line'].create([dict(row, final_bom_id=record.id) for row in rows])
        message = " · ".join(
            self.env._("%(name)s: %(pc)s per piece, %(dz)s per dozen", name=record.name,
                       pc=record.currency_id.format(record.final_cost),
                       dz=record.currency_id.format(record.final_cost_dozen))
            for record in self) + ". " + _("See the Cost Structure tab.")
        lines = self.cost_line_ids.filtered(lambda l: not l.is_header)
        no_price = lines.filtered(lambda l: l.cost_type != 'manufacturing' and not l.unit_cost)
        no_time = lines.filtered(lambda l: l.cost_type == 'manufacturing' and not l.qty)
        warnings = []
        if no_price:
            warnings.append(_("No price found for: %s. Give them a cost (product Cost, vendor price list, or a "
                              "purchase order of this order).", ", ".join(sorted(set(no_price.mapped('name'))))))
        if no_time:
            warnings.append(_("Operations without minutes: %s. Type the minutes per piece on the BOM operations.",
                              ", ".join(sorted(set(no_time.mapped('name'))))))
        if warnings:
            return self._garment_notify(_("Cost computed - some costs are missing"),
                                        message + " " + " ".join(warnings), 'warning')
        return self._garment_notify(_("Cost computed"), message)

    def action_update_odoo_costs(self):
        """Give Odoo the prices the garment cost already uses, so Odoo's BOM overview, production orders and
        stock value show the same cost (client, 23 October). Only missing prices are filled: a product cost,
        vendor price or average already in Odoo is never changed."""
        if not self.env.user.has_group('dotbd_garment_planning.group_garment_costing'):
            raise UserError(_("Only Garment Costing users can update Odoo's costs."))
        notes = []
        for record in self:
            if not record.bom_id:
                raise UserError(_("Generate the BOM of %s first.", record.name))
            done = record._garment_put_services_on_bom()
            record.action_compute_cost()
            headers = record.cost_line_ids.filtered(lambda l: l.is_header and l.level and l.product_id)
            done += record._garment_fill_subcontract_prices(headers.product_id)
            # bought items: the order's purchase price (Odoo revalues their stock at it)
            for line in record.cost_line_ids.filtered(
                    lambda l: not l.is_header and l.cost_type == 'material' and l.product_id and l.unit_cost):
                product = line.product_id
                if not product.standard_price and product.type == 'consu':
                    product.sudo().standard_price = line.unit_cost
                    done.append(_("%(product)s cost %(price)s", product=product.display_name,
                                  price=record.currency_id.format(line.unit_cost)))
            # knitted / dyed fabric with no cost: Odoo's own BOM price, from the bottom up
            for header in headers.sorted('level', reverse=True):
                product = header.product_id
                bom = self.env['mrp.bom']._bom_find(product, company_id=record.company_id.id).get(product)
                if bom and not product.standard_price:
                    price = product._compute_bom_price(bom)
                    if price:
                        product.sudo().standard_price = price
                        done.append(_("%(product)s cost %(price)s", product=product.display_name,
                                      price=record.currency_id.format(price)))
            record.action_compute_cost()
            if done:
                record.message_post(body=_("Odoo costs updated from this order: %s.", "; ".join(done)))
            notes.append(_("%(name)s: %(count)s prices given to Odoo.", name=record.name, count=len(done)))
        return self._garment_notify(_("Odoo costs updated"), " ".join(notes) + " " + _(
            "Odoo's BOM Overview now shows this cost. Stock already on hand is valued at the new costs; "
            "finished production orders keep the value they had. See the chatter for the list."))

    def _garment_put_services_on_bom(self):
        """Embroidery / printing bought for the order goes on the BOM as a service line (production orders
        skip services), at the order's pieces per dozen garments, and the service gets the order's rate."""
        self.ensure_one()
        bom = self.bom_id.sudo()
        bom.bom_line_ids.filtered(lambda l: l.garment_order_level and l.product_id.type == 'service').unlink()
        pieces = sum(self.plan_id.line_ids.mapped('qty_pcs'))
        done, values = [], []
        # the order's purchases are read for the BOM, also by a planner without purchase or sales access
        lines = self.sudo()._garment_plan_purchase_lines(stages=('other',)).filtered(
            lambda l: l.product_id.type == 'service')
        for product in lines.product_id:
            product_lines = lines.filtered(lambda l: l.product_id == product)
            qty = sum(l.product_uom_id._compute_quantity(l.product_qty, product.uom_id, round=False)
                      for l in product_lines)
            if not qty or not pieces:
                continue
            price = sum(self.sudo()._garment_line_amount(l) for l in product_lines) / qty
            # a service has no stock: its cost is this order's rate
            product.sudo().standard_price = price
            values.append(fields.Command.create({
                'product_id': product.id, 'product_qty': qty / pieces * bom.product_qty,
                'product_uom_id': product.uom_id.id, 'garment_order_level': True,
            }))
            done.append(_("%(product)s on the BOM at %(price)s", product=product.display_name,
                          price=self.currency_id.format(price)))
        if values:
            bom.write({'bom_line_ids': values})
        return done

    def _garment_fill_subcontract_prices(self, products):
        """A knitter or dye mill without a price for the fabric gets the price of this order's order."""
        done = []
        for product in products:
            bom = self.env['mrp.bom']._bom_find(
                product, bom_type='subcontract', company_id=self.company_id.id).get(product)
            if not bom or not bom.subcontractor_ids:
                continue
            partner = bom.subcontractor_ids[:1]
            seller = product._select_seller(partner_id=partner, quantity=1.0, uom_id=product.uom_id)
            if seller and seller.price:
                continue
            price, _source = self._garment_order_unit_price(product)
            if not price:
                continue
            if seller:
                seller.sudo().write({'price': price, 'currency_id': self.currency_id.id})
            else:
                self.env['product.supplierinfo'].sudo().create({
                    'partner_id': partner.id, 'product_tmpl_id': product.product_tmpl_id.id,
                    'product_id': product.id, 'price': price, 'currency_id': self.currency_id.id,
                    'company_id': self.company_id.id,
                })
            done.append(_("%(vendor)s price for %(product)s %(price)s", vendor=partner.name,
                          product=product.display_name, price=self.currency_id.format(price)))
        return done

    def _garment_plan_purchase_lines(self, product=None, stages=None):
        """Confirmed purchase lines of this order (every revision of it)."""
        self.ensure_one()
        plans = self.plan_id.sale_order_id.garment_plan_ids or self.plan_id
        domain = [('order_id.garment_plan_id', 'in', plans.ids), ('state', 'in', ('purchase', 'done'))]
        if product:
            domain.append(('product_id', '=', product.id))
        if stages:
            domain.append(('order_id.garment_stage', 'in', stages))
        return self.env['purchase.order.line'].sudo().search(domain)

    def _garment_line_amount(self, line):
        """A purchase line's untaxed amount in the company currency."""
        company = self.company_id or self.env.company
        currency = line.order_id.currency_id
        amount = line.price_subtotal
        if currency and currency != company.currency_id:
            amount = currency._convert(amount, company.currency_id, company, line.order_id.date_order or fields.Date.today())
        return amount

    def _garment_order_unit_price(self, product):
        """(unit price in the product's unit, source) from this order's purchase orders, else the last one."""
        self.ensure_one()
        # a line without a price is an unknown price, not a free one
        lines = self._garment_plan_purchase_lines(product).filtered(lambda l: l.price_unit > 0)
        source = _("This order's purchase")
        if not lines:
            lines = self.env['purchase.order.line'].sudo().search([
                ('product_id', '=', product.id), ('state', 'in', ('purchase', 'done')), ('price_unit', '>', 0),
                ('company_id', '=', (self.company_id or self.env.company).id)], order='id desc', limit=1)
            source = _("Last purchase")
        qty = sum(l.product_uom_id._compute_quantity(l.product_qty, product.uom_id, round=False) for l in lines)
        if not qty:
            return 0.0, ''
        return sum(self._garment_line_amount(l) for l in lines) / qty, source

    def _garment_unit_cost(self, product):
        if product.standard_price:
            return product.standard_price, _("Product cost")
        price, source = self._garment_order_unit_price(product)
        return (price, source) if price else (0.0, _("No price"))

    def _garment_order_cost_rows(self, rows):
        """Costs of the order that are not in the bill of materials: embroidery / printing orders and the
        order-level components, per piece of the order."""
        self.ensure_one()
        pieces = sum(self.plan_id.line_ids.mapped('qty_pcs')) or 1.0
        for line in self._garment_plan_purchase_lines(stages=('other',)):
            per_piece = self._garment_line_amount(line) / pieces
            rows.append({
                'level': 0, 'product_id': line.product_id.id, 'cost_type': 'subcontract', 'qty': 1.0,
                'unit_cost': per_piece, 'total': per_piece, 'price_source': _("This order's purchase"),
                'name': _("Embroidery / printing: %(vendor)s, %(product)s", vendor=line.order_id.partner_id.name,
                          product=line.product_id.display_name),
            })
        for extra in self.order_extra_ids:
            extra_pieces = sum(extra.plan_line_ids.mapped('qty_pcs')) or pieces
            unit_cost, source = self._garment_unit_cost(extra.component_id)
            qty = extra.product_qty / extra_pieces
            rows.append({
                'level': 1, 'product_id': extra.component_id.id, 'cost_type': 'material', 'qty': qty,
                'uom_id': extra.uom_id.id, 'unit_cost': unit_cost, 'total': unit_cost * qty,
                'price_source': source, 'name': _("%s (order-level)", extra.component_id.display_name),
            })

    def _garment_cost_rows(self, bom, product, qty, level, rows, visited):
        """Explode `bom` for `qty` of `product`; components with their own BOM are costed through it."""
        if bom.id in visited:
            return
        visited = visited | {bom.id}
        factor = qty / (bom.product_qty or 1.0)
        company = self.company_id
        if bom.type == 'subcontract':
            seller = product._select_seller(
                partner_id=bom.subcontractor_ids[:1], quantity=qty, uom_id=product.uom_id)
            price = seller.currency_id._convert(seller.price, company.currency_id, company, fields.Date.today()) \
                if seller and seller.currency_id else (seller.price if seller else 0.0)
            source = _("Vendor price list")
            if not price:
                # the knitting / dyeing order of this garment order carries the agreed price
                price, source = self._garment_order_unit_price(product)
                source = source or _("No price")
            rows.append({
                'level': level, 'product_id': product.id, 'cost_type': 'subcontract', 'qty': qty,
                'uom_id': product.uom_id.id, 'unit_cost': price, 'total': price * qty, 'price_source': source,
                'name': _("Subcontracting: %s", ', '.join(bom.subcontractor_ids.mapped('name'))),
            })
        for operation in bom.operation_ids:
            # Odoo's own duration for the BOM quantity (cycles, set-up and clean-up), shared out per piece, so
            # this cost is the one Odoo's BOM overview and production orders show
            bom_qty = bom.product_qty or 1.0
            minutes = operation.with_context(product=product, quantity=bom_qty).time_total * qty / bom_qty
            rate = operation.workcenter_id.costs_hour
            rows.append({
                'level': level, 'cost_type': 'manufacturing', 'qty': minutes / 60.0, 'unit_cost': rate,
                'total': minutes / 60.0 * rate, 'name': _("Operation: %s", operation.name),
                'price_source': _("Work centre rate") if minutes else _("No minutes on the operation"),
            })
        for line in bom.bom_line_ids:
            if line._skip_bom_line(product) or line.garment_order_level:
                continue    # order-level components and services are costed from the order below
            line_qty = line.product_qty * factor
            component_qty = line.product_uom_id._compute_quantity(line_qty, line.product_id.uom_id, round=False)
            sub_bom = self.env['mrp.bom']._bom_find(line.product_id, company_id=company.id).get(line.product_id)
            if sub_bom and sub_bom != bom:
                rows.append({
                    'level': level + 1, 'product_id': line.product_id.id, 'cost_type': 'material',
                    'qty': component_qty, 'uom_id': line.product_id.uom_id.id, 'unit_cost': 0.0, 'total': 0.0,
                    'name': _("%s (made from components below)", line.product_id.display_name), 'is_header': True,
                })
                self._garment_cost_rows(sub_bom, line.product_id, component_qty, level + 1, rows, visited)
            else:
                unit_cost, source = self._garment_unit_cost(line.product_id)
                rows.append({
                    'level': level + 1, 'product_id': line.product_id.id, 'cost_type': 'material',
                    'qty': component_qty, 'uom_id': line.product_id.uom_id.id, 'price_source': source,
                    'unit_cost': unit_cost, 'total': unit_cost * component_qty,
                    'name': line.product_id.display_name,
                })

    def action_export_excel(self):
        """The final BOM in Excel (client, 27 October): the components per piece, per dozen and for the
        whole order, and the cost structure, with the totals as formulas."""
        self.ensure_one()
        if not self.bom_id:
            raise UserError(_("Generate the BOM of %s first.", self.name))
        import xlsxwriter  # noqa: PLC0415 - an Odoo requirement, imported where it is used like Odoo does
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True})
        title = book.add_format({'bold': True, 'font_size': 14})
        head = book.add_format({'bold': True, 'bg_color': '#E8EEF4', 'border': 1, 'text_wrap': True, 'valign': 'vcenter'})
        cell = book.add_format({'border': 1})
        bold = book.add_format({'border': 1, 'bold': True})
        num4 = book.add_format({'border': 1, 'num_format': '#,##0.0000'})
        num2 = book.add_format({'border': 1, 'num_format': '#,##0.00'})
        bold2 = book.add_format({'border': 1, 'bold': True, 'num_format': '#,##0.00'})
        bold4 = book.add_format({'border': 1, 'bold': True, 'num_format': '#,##0.0000'})
        col = xlsxwriter.utility.xl_col_to_name

        def header_block(sheet, name):
            sheet.write(0, 0, name, title)
            info = [(_("Final BOM"), self.name or ''), (_("Garment"), self.product_tmpl_id.display_name or ''),
                    (_("Sales Order"), self.sale_order_id.name or ''), (_("Garment Plan"), self.plan_id.name or ''),
                    (_("Buyer"), self.plan_id.partner_id.name or ''), (_("PO #"), self.sale_order_id.export_reference or ''),
                    (_("Order Pieces"), sum(self._garment_plan_lines().mapped('qty_pcs'))), (_("Status"), dict(
                        self._fields['state']._description_selection(self.env)).get(self.state, ''))]
            for i, (label, value) in enumerate(info):
                sheet.write(2 + i % 4, (i // 4) * 3, label, bold)
                sheet.write(2 + i % 4, (i // 4) * 3 + 1, value)
            return 7

        # 1. Bill of materials
        sheet = book.add_worksheet(_("Bill of Materials")[:31])
        row = header_block(sheet, _("FINAL BILL OF MATERIALS"))
        plan_lines = self._garment_plan_lines()
        heads = [_("Component"), _("Applies to"), _("Unit"), _("Per Piece"), _("Per Dozen"), _("Order-level"),
                 _("Order Pieces"), _("Order Quantity")]
        sheet.write_row(row, 0, heads, head)
        for line in self.bom_id.bom_line_ids:
            row += 1
            pieces = sum(plan_lines.filtered(lambda l: not line._skip_bom_line(l.product_id)).mapped('qty_pcs'))
            sheet.write(row, 0, line.product_id.display_name, cell)
            sheet.write(row, 1, ", ".join(line.bom_product_template_attribute_value_ids.mapped('name')) or _("All"), cell)
            sheet.write(row, 2, line.product_uom_id.name or '', cell)
            sheet.write_number(row, 3, line.garment_qty_per_piece, num4)
            sheet.write_formula(row, 4, "=%s%d*12" % (col(3), row + 1), num4, line.garment_qty_per_dozen)
            sheet.write(row, 5, _("Yes") if line.garment_order_level else '', cell)
            sheet.write_number(row, 6, pieces, num2)
            sheet.write_formula(row, 7, "=%s%d*%s%d" % (col(3), row + 1, col(6), row + 1), num2,
                                line.garment_qty_per_piece * pieces)
        operations = self.bom_id.operation_ids
        if operations:
            row += 2
            sheet.write_row(row, 0, [_("Operation"), _("Work Centre"), _("Minutes per Piece"), _("Minutes per Dozen")], head)
            minutes = dict((xmlid, self[field]) for xmlid, field in self._garment_minute_fields)
            for operation in operations:
                row += 1
                xmlid = operation.workcenter_id.get_external_id().get(operation.workcenter_id.id, '').split('.')[-1]
                per_piece = minutes.get(xmlid, 0.0)
                sheet.write(row, 0, operation.name, cell)
                sheet.write(row, 1, operation.workcenter_id.name, cell)
                sheet.write_number(row, 2, per_piece, num2)
                sheet.write_formula(row, 3, "=%s%d*12" % (col(2), row + 1), num2, per_piece * 12)
        sheet.set_column(0, 0, 42)
        sheet.set_column(1, 1, 26)
        sheet.set_column(2, 7, 13)

        # 2. Cost structure (who may see costs)
        if self.env.user.has_group('dotbd_garment_planning.group_garment_costing'):
            if not self.cost_line_ids:
                self.action_compute_cost()
            sheet = book.add_worksheet(_("Cost Structure")[:31])
            row = header_block(sheet, _("COST STRUCTURE - PER PIECE"))
            sheet.write_row(row, 0, [_("Component / Cost"), _("Cost Type"), _("Quantity"), _("Unit"),
                                     _("Unit Cost"), _("Total"), _("Price From")], head)
            first = row + 1
            types = dict(self.env['garment.bom.cost.line']._fields['cost_type']._description_selection(self.env))
            for line in self.cost_line_ids:
                row += 1
                fmt = bold if line.is_header else cell
                sheet.write(row, 0, "    " * line.level + (line.name or ''), fmt)
                sheet.write(row, 1, types.get(line.cost_type, ''), fmt)
                sheet.write_number(row, 2, line.qty, num4)
                sheet.write(row, 3, line.uom_id.name or '', cell)
                if line.is_header:
                    sheet.write_row(row, 4, ['', '', ''], cell)
                    continue
                sheet.write_number(row, 4, line.unit_cost, num4)
                sheet.write_formula(row, 5, "=%s%d*%s%d" % (col(2), row + 1, col(4), row + 1), num4, line.total)
                sheet.write(row, 6, line.price_source or '', cell)
            last = row + 1
            row += 2
            for label, ctype in ((_("Material Cost"), 'material'), (_("Subcontracting Cost"), 'subcontract'),
                                 (_("Manufacturing Cost"), 'manufacturing')):
                sheet.write(row, 4, label, bold)
                sheet.write_formula(row, 5, '=SUMIF(%s%d:%s%d,"%s",%s%d:%s%d)' % (
                    col(1), first + 1, col(1), last, types.get(ctype, ''), col(5), first + 1, col(5), last), bold4)
                row += 1
            sheet.write(row, 4, _("Other Cost"), bold)
            sheet.write_number(row, 5, self.other_cost, bold4)
            row += 1
            sheet.write(row, 4, _("Final Cost per Piece"), bold)
            sheet.write_formula(row, 5, "=SUM(%s%d:%s%d)" % (col(5), row - 3, col(5), row), bold4)
            row += 1
            sheet.write(row, 4, _("Final Cost per Dozen"), bold)
            sheet.write_formula(row, 5, "=%s%d*12" % (col(5), row), bold2)
            sheet.set_column(0, 0, 52)
            sheet.set_column(1, 1, 16)
            sheet.set_column(2, 5, 13)
            sheet.set_column(6, 6, 22)

        book.close()
        filename = "%s.xlsx" % (_("Final BOM %s", self.name or '')).replace('/', '-')
        attachment = self.env['ir.attachment'].create({
            'name': filename, 'type': 'binary', 'datas': base64.b64encode(output.getvalue()),
            'res_model': self._name, 'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%s?download=true' % attachment.id,
                'target': 'self'}

    def action_open_bom_overview(self):
        self.ensure_one()
        if not self.bom_id:
            raise UserError(_("Generate the BOM first."))
        return {
            'type': 'ir.actions.client',
            'tag': 'mrp_bom_report',
            'name': _("BoM Overview"),
            'context': {'model': 'report.mrp.report_bom_structure', 'active_id': self.bom_id.id},
        }


class GarmentBomCostLine(models.Model):
    _name = 'garment.bom.cost.line'
    _description = 'Garment BOM Cost Line'
    _order = 'final_bom_id, id'

    final_bom_id = fields.Many2one('garment.final.bom', required=True, ondelete='cascade', index=True)
    plan_id = fields.Many2one(related='final_bom_id.plan_id', store=True)
    product_tmpl_id = fields.Many2one(related='final_bom_id.product_tmpl_id', store=True, string='Garment')
    currency_id = fields.Many2one(related='final_bom_id.currency_id')
    level = fields.Integer()
    name = fields.Char('Component / Cost')
    product_id = fields.Many2one('product.product', 'Component')
    cost_type = fields.Selection([
        ('material', 'Material'), ('subcontract', 'Subcontracting'), ('manufacturing', 'Manufacturing'),
    ], required=True)
    qty = fields.Float('Quantity', digits=(12, 4))
    uom_id = fields.Many2one('uom.uom', 'Unit')
    # per piece: four decimals, so a 0.003 label is not rounded away and Odoo's cost for a dozen matches
    unit_cost = fields.Float('Unit Cost', digits=(12, 4))
    total = fields.Float('Total', digits=(12, 4))
    price_source = fields.Char('Price From', help="Where the unit cost was taken from.")
    is_header = fields.Boolean()


class GarmentFinalBomExtra(models.Model):
    _name = 'garment.final.bom.extra'
    _description = 'Garment Order-level Component'
    _order = 'final_bom_id, id'

    final_bom_id = fields.Many2one('garment.final.bom', required=True, ondelete='cascade', index=True)
    rule_id = fields.Many2one('garment.accessory.rule', required=True, ondelete='cascade')
    component_id = fields.Many2one('product.product', 'Component', required=True)
    calc_method = fields.Selection(related='rule_id.calc_method')
    uom_id = fields.Many2one(related='component_id.uom_id', string='Unit')
    product_qty = fields.Float('Order Quantity', digits='Product Unit')
    plan_line_ids = fields.Many2many('garment.plan.line', string='Order Lines')


class MrpBomLine(models.Model):
    _inherit = 'mrp.bom.line'

    garment_order_level = fields.Boolean(
        'Order-level', readonly=True, copy=False,
        help="A component counted for the whole order (cartons, packs, per colour or size). It is in the "
             "BOM for costing; production orders get the order's whole units of it at release instead.")
    garment_qty_per_piece = fields.Float(
        'Per Piece', compute='_compute_garment_qty_per_piece', digits=(12, 4),
        help="Quantity for one garment.")

    garment_qty_per_dozen = fields.Float(
        'Per Dozen', compute='_compute_garment_qty_per_piece', digits=(12, 4),
        help="Quantity for one dozen garments, whatever quantity the BOM is written for.")

    @api.depends('product_qty', 'bom_id.product_qty', 'bom_id.product_uom_id')
    def _compute_garment_qty_per_piece(self):
        for line in self:
            bom = line.bom_id
            pieces = bom.product_uom_id._compute_quantity(bom.product_qty, bom.product_tmpl_id.uom_id) \
                if bom.product_uom_id and bom.product_tmpl_id else bom.product_qty
            line.garment_qty_per_piece = line.product_qty / (pieces or 1.0)
            line.garment_qty_per_dozen = line.garment_qty_per_piece * 12.0
