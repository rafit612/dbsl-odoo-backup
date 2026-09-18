from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .garment_fabric_plan import BOM_BASE_QTY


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
                    'product_qty': BOM_BASE_QTY * formula.gross_up(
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
                'product_qty': BOM_BASE_QTY * rule._qty_per_piece(),
                'product_uom_id': rule.component_id.uom_id.id,
                'bom_product_template_attribute_value_ids': [fields.Command.set(self._garment_ptav(filter_values).ids)],
            })
        return values

    def _garment_operation_values(self):
        values = []
        for sequence, xmlid in enumerate((
                'workcenter_cutting', 'workcenter_sewing', 'workcenter_quality', 'workcenter_packing'), start=1):
            workcenter = self.env.ref('dotbd_garment_planning.%s' % xmlid, raise_if_not_found=False)
            if workcenter and workcenter.active and workcenter.company_id in (self.company_id, self.env['res.company']):
                values.append(fields.Command.create({
                    'name': workcenter.name,
                    'workcenter_id': workcenter.id,
                    'sequence': sequence * 10,
                    'time_mode': 'manual',
                    'time_cycle_manual': 0.0,
                }))
        return values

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
                # per 100 pieces: kg per piece such as 0.345 keeps its precision
                'product_qty': BOM_BASE_QTY,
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
        return self._garment_notify(_("BOM generated"), _(
            "%s: fabric, accessories and operations per 100 pieces. Check the Components tab, then Submit.",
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

    def _garment_apply_order_extras(self, productions):
        """Split each order-level quantity over the matching production orders by pieces;
        whole-unit rules keep whole units and the largest order takes the remainder."""
        self.ensure_one()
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
                if qty <= 0:
                    continue
                move_vals = production._get_move_raw_values(
                    extra.component_id, qty, extra.component_id.uom_id)
                self.env['stock.move'].create(move_vals)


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
            self.env['garment.bom.cost.line'].create([dict(row, final_bom_id=record.id) for row in rows])
        return self._garment_notify(_("Cost computed"), " · ".join(
            self.env._("%(name)s: %(pc)s per piece, %(dz)s per dozen", name=record.name,
                       pc=record.currency_id.format(record.final_cost),
                       dz=record.currency_id.format(record.final_cost_dozen))
            for record in self) + ". " + _("See the Cost Structure tab."))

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
            rows.append({
                'level': level, 'product_id': product.id, 'cost_type': 'subcontract', 'qty': qty,
                'uom_id': product.uom_id.id, 'unit_cost': price, 'total': price * qty,
                'name': _("Subcontracting: %s", ', '.join(bom.subcontractor_ids.mapped('name'))),
            })
        for operation in bom.operation_ids:
            minutes = operation.time_cycle_manual * factor
            rate = operation.workcenter_id.costs_hour
            rows.append({
                'level': level, 'cost_type': 'manufacturing', 'qty': minutes / 60.0, 'unit_cost': rate,
                'total': minutes / 60.0 * rate, 'name': _("Operation: %s", operation.name),
            })
        for line in bom.bom_line_ids:
            if line._skip_bom_line(product):
                continue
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
                unit_cost = line.product_id.standard_price
                rows.append({
                    'level': level + 1, 'product_id': line.product_id.id, 'cost_type': 'material',
                    'qty': component_qty, 'uom_id': line.product_id.uom_id.id,
                    'unit_cost': unit_cost, 'total': unit_cost * component_qty,
                    'name': line.product_id.display_name,
                })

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
    unit_cost = fields.Monetary('Unit Cost')
    total = fields.Monetary('Total')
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
