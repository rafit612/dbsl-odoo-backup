"""Yarn accountability: packaging master, bag register, allocation to knitting and yarn return.

Client blueprint *Detail Garments Development Project*, points 11, 13, 14 and 18. Every document here
only records what physically happened to yarn; the stock itself stays in standard Odoo documents.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class GarmentYarnPackaging(models.Model):
    """Standard bag/carton of yarn with its weight in the unit the mill uses, LBS included (point 11)."""
    _name = 'garment.yarn.packaging'
    _description = 'Yarn Packaging'
    _order = 'name'

    name = fields.Char('Packaging', required=True)
    code = fields.Char()
    product_id = fields.Many2one('product.product', 'Yarn', domain=[('garment_item_type', '=', 'yarn')],
                                 help="Leave empty for a packaging usable with any yarn.")
    qty = fields.Float('Standard Weight', required=True, default=25.0, digits=(12, 3))
    uom_id = fields.Many2one('uom.uom', 'Unit', required=True,
                             default=lambda self: self.env.ref('uom.product_uom_kgm', raise_if_not_found=False),
                             help="Weight unit the supplier quotes in: kg, g, lb, oz or ton. "
                                  "The kilo weight beside it is what the plan counts bags with.")
    weight_kg = fields.Float('Standard Weight (kg)', compute='_compute_weight_kg', store=True, digits=(12, 3))
    cones = fields.Integer('Cones per Bag')
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint('UNIQUE(name)', 'This yarn packaging already exists.')

    @api.depends('qty', 'uom_id')
    def _compute_weight_kg(self):
        """LBS, grams or kilos all become kilos; Odoo 19 units share one tree instead of categories,
        so the conversion is only applied when both units hang under the same root unit."""
        kg = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        for packaging in self:
            if kg and packaging._garment_converts_to_kg():
                packaging.weight_kg = packaging.uom_id._compute_quantity(packaging.qty, kg, round=False)
            else:
                packaging.weight_kg = packaging.qty

    @api.constrains('qty')
    def _check_qty(self):
        for packaging in self:
            if packaging.qty <= 0:
                raise ValidationError(_("A packaging weight must be above zero."))

    @api.constrains('uom_id')
    def _check_uom_is_a_weight(self):
        """A bag is a weight. Odoo 19 has no unit categories, so a unit typed by hand ("lb" created on the
        fly) would convert to nothing and the bag count would be wrong — say it instead of silently failing."""
        kg = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        if not kg:
            return
        for packaging in self.filtered('uom_id'):
            if not packaging._garment_converts_to_kg():
                raise ValidationError(_(
                    "%(unit)s is not a weight, so %(name)s cannot be converted to kilos.\n"
                    "Choose kg, g, lb, oz or ton. If the unit you want is missing, activate it in "
                    "Inventory → Configuration → Units of Measure instead of creating a new one.",
                    unit=packaging.uom_id.display_name, name=packaging.name or _("this packaging")))

    def _garment_converts_to_kg(self):
        self.ensure_one()
        kg = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        if not kg or not self.uom_id:
            return False
        root = lambda uom: (uom.parent_path or '').split('/')[0]
        return root(self.uom_id) == root(kg)


class GarmentYarnBag(models.Model):
    """Bag register: what the bag should weigh against what it actually weighed (point 13).

    The kg of the receipt stay in the stock move; this register is the bag-by-bag detail
    the store keeper writes down, and the difference is what the buyer claims from the spinner.
    """
    _name = 'garment.yarn.bag'
    _description = 'Yarn Bag'
    _order = 'fabric_plan_id, product_id, bag_no, id'

    name = fields.Char(compute='_compute_name', store=True)
    fabric_plan_id = fields.Many2one('garment.fabric.plan', 'Yarn & Fabric Plan', required=True,
                                     ondelete='cascade', index=True)
    yarn_line_id = fields.Many2one('garment.fabric.plan.yarn', 'Yarn Line', ondelete='set null')
    plan_id = fields.Many2one(related='fabric_plan_id.plan_id', store=True)
    company_id = fields.Many2one(related='fabric_plan_id.company_id', store=True)
    product_id = fields.Many2one('product.product', 'Yarn', required=True,
                                 domain=[('garment_item_type', '=', 'yarn')])
    packaging_id = fields.Many2one('garment.yarn.packaging', 'Packaging')
    bag_no = fields.Char('Bag No.', required=True)
    lot_id = fields.Many2one('stock.lot', 'Lot / Batch', domain="[('product_id', '=', product_id)]")
    vendor_id = fields.Many2one('res.partner', 'Spinner')
    receipt_date = fields.Date('Received On', default=fields.Date.context_today)
    picking_id = fields.Many2one('stock.picking', 'Receipt')
    standard_kg = fields.Float('Standard KG', digits=(12, 3))
    actual_kg = fields.Float('Actual KG', digits=(12, 3))
    variance_kg = fields.Float('Difference', compute='_compute_variance', store=True, digits=(12, 3))
    variance_pct = fields.Float('Difference (%)', compute='_compute_variance', store=True, digits=(5, 2))
    state = fields.Selection([
        ('received', 'In Store'),
        ('issued', 'Issued to Knitting'),
        ('returned', 'Returned'),
    ], default='received', required=True)
    note = fields.Char('Remarks')

    _bag_uniq = models.Constraint('UNIQUE(fabric_plan_id, product_id, bag_no)',
                                  'This bag number already exists for that yarn on this plan.')

    @api.depends('bag_no', 'product_id')
    def _compute_name(self):
        for bag in self:
            bag.name = f"{bag.product_id.name or ''} · {bag.bag_no or ''}".strip(' ·')

    @api.depends('standard_kg', 'actual_kg')
    def _compute_variance(self):
        for bag in self:
            bag.variance_kg = bag.actual_kg - bag.standard_kg
            bag.variance_pct = (bag.variance_kg / bag.standard_kg * 100.0) if bag.standard_kg else 0.0

    @api.constrains('standard_kg', 'actual_kg')
    def _check_weights(self):
        for bag in self:
            if bag.standard_kg < 0 or bag.actual_kg < 0:
                raise ValidationError(_("Bag weights cannot be negative."))


class GarmentYarnAllocation(models.Model):
    """Yarn issued to a knitter with the output it should give back (point 14)."""
    _name = 'garment.yarn.allocation'
    _description = 'Yarn Allocation to Knitting'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.yarn.allocation'
    _garment_editable_states = ('draft',)
    _garment_report_xmlid = 'dotbd_garment_planning.action_report_garment_yarn_allocation'

    state = fields.Selection([
        ('draft', 'Draft'),
        ('issued', 'Issued'),
        ('done', 'Closed'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    fabric_plan_id = fields.Many2one('garment.fabric.plan', 'Yarn & Fabric Plan', required=True,
                                     ondelete='cascade', index=True, check_company=True)
    knitter_id = fields.Many2one('res.partner', 'Knitter', tracking=True)
    allocation_date = fields.Date('Issued On', default=fields.Date.context_today, tracking=True)
    line_ids = fields.One2many('garment.yarn.allocation.line', 'allocation_id', 'Yarn', copy=True)
    allocated_kg = fields.Float('Allocated', compute='_compute_totals', store=True, digits=(12, 2))
    expected_output_kg = fields.Float('Expected Fabric', compute='_compute_totals', store=True, digits=(12, 2))
    actual_output_kg = fields.Float('Actual Fabric', compute='_compute_totals', store=True, digits=(12, 2))
    variance_kg = fields.Float('Variance', compute='_compute_totals', store=True, digits=(12, 2))

    @api.depends('line_ids.allocated_kg', 'line_ids.expected_output_kg', 'line_ids.actual_output_kg')
    def _compute_totals(self):
        for allocation in self:
            lines = allocation.line_ids
            allocation.allocated_kg = sum(lines.mapped('allocated_kg'))
            allocation.expected_output_kg = sum(lines.mapped('expected_output_kg'))
            allocation.actual_output_kg = sum(lines.mapped('actual_output_kg'))
            allocation.variance_kg = allocation.actual_output_kg - allocation.expected_output_kg

    @api.onchange('fabric_plan_id')
    def _onchange_fabric_plan(self):
        for allocation in self:
            if allocation.fabric_plan_id:
                allocation.plan_id = allocation.fabric_plan_id.plan_id
                allocation.knitter_id = allocation.fabric_plan_id.knitter_id

    @api.model_create_multi
    def create(self, vals_list):
        Fabric = self.env['garment.fabric.plan']
        for vals in vals_list:
            if vals.get('fabric_plan_id') and not vals.get('plan_id'):
                vals['plan_id'] = Fabric.browse(vals['fabric_plan_id']).plan_id.id
        return super().create(vals_list)

    def action_generate_lines(self):
        """One line per yarn of the plan, with the allowed wastage of the knitting rule."""
        for allocation in self:
            allocation._garment_check_unlocked()
            existing = allocation.line_ids.product_id
            values = []
            for line in allocation.fabric_plan_id.yarn_line_ids:
                if line.product_id in existing:
                    continue
                values.append(fields.Command.create({
                    'product_id': line.product_id.id,
                    'yarn_line_id': line.id,
                    'allocated_kg': line.required_kg,
                }))
            allocation.line_ids = values
        return self._garment_notify(_("Yarn lines added"), _(
            "One line per yarn of %s, with the allowed wastage of the knitting rule. "
            "Change the allocated kg if you issue less.", self[:1].fabric_plan_id.name or ''))

    def action_issue(self):
        for allocation in self:
            if allocation.state != 'draft':
                continue
            if not allocation.line_ids:
                raise UserError(_("Add the yarn issued to the knitter on %s.", allocation.name))
            allocation.state = 'issued'
        return True

    def action_done(self):
        self.filtered(lambda a: a.state == 'issued').write({'state': 'done'})
        return True

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda a: a.state in ('issued', 'done')).write({'state': 'draft'})

    def action_cancel(self):
        self.write({'state': 'cancel'})


class GarmentYarnAllocationLine(models.Model):
    _name = 'garment.yarn.allocation.line'
    _description = 'Yarn Allocation Line'
    _order = 'allocation_id, id'

    allocation_id = fields.Many2one('garment.yarn.allocation', required=True, ondelete='cascade', index=True)
    plan_id = fields.Many2one(related='allocation_id.plan_id', store=True)
    company_id = fields.Many2one(related='allocation_id.company_id', store=True)
    state = fields.Selection(related='allocation_id.state')
    knitter_id = fields.Many2one(related='allocation_id.knitter_id', store=True)
    product_id = fields.Many2one('product.product', 'Yarn', required=True,
                                 domain=[('garment_item_type', '=', 'yarn')])
    yarn_line_id = fields.Many2one('garment.fabric.plan.yarn', 'Plan Line', ondelete='set null')
    allocated_kg = fields.Float('Allocated KG', digits=(12, 2))
    allowed_wastage_pct = fields.Float('Allowed Wastage (%)', compute='_compute_allowed_wastage',
                                       store=True, readonly=False, digits=(5, 2))
    expected_output_kg = fields.Float('Expected Fabric', compute='_compute_expected', store=True, digits=(12, 2))
    actual_output_kg = fields.Float('Actual Fabric', digits=(12, 2))
    actual_wastage_kg = fields.Float('Actual Wastage', compute='_compute_variance', store=True, digits=(12, 2))
    actual_wastage_pct = fields.Float('Actual Wastage (%)', compute='_compute_variance', store=True, digits=(5, 2))
    variance_kg = fields.Float('Variance', compute='_compute_variance', store=True, digits=(12, 2))
    note = fields.Char('Remarks')

    @api.depends('product_id', 'allocation_id.knitter_id', 'allocation_id.allocation_date',
                 'allocation_id.fabric_plan_id.fabric_type_id')
    def _compute_allowed_wastage(self):
        for line in self:
            allocation = line.allocation_id
            formula = allocation.company_id.garment_loss_formula_id or self.env.company.garment_loss_formula_id
            line.allowed_wastage_pct = formula.garment_loss_pct(
                'knitting',
                fabric_type=allocation.fabric_plan_id.fabric_type_id,
                partner=allocation.knitter_id,
                date=allocation.allocation_date,
            )

    @api.depends('allocated_kg', 'allowed_wastage_pct')
    def _compute_expected(self):
        for line in self:
            line.expected_output_kg = line.allocated_kg * (1 - (line.allowed_wastage_pct or 0.0) / 100.0)

    @api.depends('allocated_kg', 'expected_output_kg', 'actual_output_kg')
    def _compute_variance(self):
        for line in self:
            line.actual_wastage_kg = (line.allocated_kg - line.actual_output_kg) if line.actual_output_kg else 0.0
            line.actual_wastage_pct = (line.actual_wastage_kg / line.allocated_kg * 100.0) if line.allocated_kg else 0.0
            line.variance_kg = line.actual_output_kg - line.expected_output_kg

    @api.constrains('allocated_kg', 'actual_output_kg', 'allowed_wastage_pct')
    def _check_values(self):
        for line in self:
            if line.allocated_kg < 0 or line.actual_output_kg < 0:
                raise ValidationError(_("Allocation quantities cannot be negative."))
            if not 0 <= line.allowed_wastage_pct < 100:
                raise ValidationError(_("Allowed wastage must be between 0 and 100%."))


class GarmentYarnReturn(models.Model):
    """Yarn coming back from a knitter, as a document and as a real stock transfer (point 18)."""
    _name = 'garment.yarn.return'
    _description = 'Yarn Return from Subcontractor'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.yarn.return'
    _garment_editable_states = ('draft',)
    _garment_report_xmlid = 'dotbd_garment_planning.action_report_garment_yarn_return'

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('done', 'Received'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    fabric_plan_id = fields.Many2one('garment.fabric.plan', 'Yarn & Fabric Plan', ondelete='set null',
                                     index=True, check_company=True)
    allocation_id = fields.Many2one('garment.yarn.allocation', 'Allocation', ondelete='set null')
    vendor_id = fields.Many2one('res.partner', 'Returned by', required=True, tracking=True)
    return_date = fields.Date('Return Date', default=fields.Date.context_today, tracking=True)
    reason = fields.Selection([
        ('leftover', 'Left over after knitting'),
        ('excess', 'Excess issued'),
        ('quality', 'Quality problem'),
        ('other', 'Other'),
    ], default='leftover', required=True, tracking=True)
    line_ids = fields.One2many('garment.yarn.return.line', 'return_id', 'Yarn', copy=True)
    returned_kg = fields.Float('Returned', compute='_compute_returned_kg', store=True, digits=(12, 2))
    picking_id = fields.Many2one('stock.picking', 'Transfer', readonly=True, copy=False)
    note = fields.Char('Remarks')

    @api.depends('line_ids.qty')
    def _compute_returned_kg(self):
        for record in self:
            record.returned_kg = sum(record.line_ids.mapped('qty'))

    @api.onchange('allocation_id')
    def _onchange_allocation_id(self):
        """Pick the allocation and the yarn it issued is already there, with the balance still out.

        Typing the yarn by hand is how the wrong one gets received (client questionnaire, points 5 and 17).
        """
        for record in self.filtered('allocation_id'):
            allocation = record.allocation_id
            record.vendor_id = allocation.knitter_id
            record.fabric_plan_id = allocation.fabric_plan_id
            record.plan_id = allocation.plan_id
            record.line_ids = [(5, 0, 0)] + [
                (0, 0, {'product_id': line.product_id.id,
                        'qty': max(line.allocated_kg - record._garment_returned_before(line.product_id), 0.0)})
                for line in allocation.line_ids
            ]

    def _garment_returned_before(self, product):
        """Kilos of this yarn already committed back against the same allocation, on other documents.

        Only confirmed and received returns count. A draft is somebody still typing, and an abandoned
        one would otherwise block every later return of that yarn for good.
        """
        self.ensure_one()
        if not self.allocation_id:
            return 0.0
        lines = self.env['garment.yarn.return.line'].search([
            ('return_id.allocation_id', '=', self.allocation_id.id),
            ('return_id.state', 'in', ('confirmed', 'done')),
            ('product_id', '=', product.id),
        ])
        return sum(lines.filtered(lambda l: l.return_id != self).mapped('qty'))

    def _garment_check_against_allocation(self):
        """Block yarn the allocation never issued, and quantities above what actually went out.

        The knitter returns leftovers from a specific issue, so a different count or blend coming
        back means the wrong bag was picked. Catching it here keeps it out of stock, costing and the
        knitter's yield figures (client questionnaire, points 5 and 17).
        """
        for record in self.filtered('allocation_id'):
            issued = {line.product_id: line.allocated_kg for line in record.allocation_id.line_ids}
            for line in record.line_ids:
                if line.product_id not in issued:
                    raise UserError(_(
                        "%(yarn)s was never issued on %(allocation)s, so it cannot come back against it.\n\n"
                        "That allocation issued: %(issued)s.\n\n"
                        "Receive this yarn on a return without an allocation, or correct the line.",
                        yarn=line.product_id.display_name, allocation=record.allocation_id.name,
                        issued=', '.join(product.display_name for product in issued) or _('nothing')))
                already = record._garment_returned_before(line.product_id)
                if line.qty > issued[line.product_id] - already + 0.001:
                    raise UserError(_(
                        "%(yarn)s: %(back)s kg is more than is still out at the knitter.\n\n"
                        "Issued on %(allocation)s: %(issued)s kg%(before)s.",
                        yarn=line.product_id.display_name, back='%.2f' % line.qty,
                        allocation=record.allocation_id.name, issued='%.2f' % issued[line.product_id],
                        before=(_(", already returned: %s kg", '%.2f' % already) if already else '')))

    @api.model_create_multi
    def create(self, vals_list):
        Fabric = self.env['garment.fabric.plan']
        for vals in vals_list:
            if vals.get('fabric_plan_id') and not vals.get('plan_id'):
                vals['plan_id'] = Fabric.browse(vals['fabric_plan_id']).plan_id.id
        return super().create(vals_list)

    def action_confirm(self):
        for record in self:
            if record.state != 'draft':
                continue
            if not record.line_ids:
                raise UserError(_("Add the yarn returned on %s.", record.name))
            record._garment_check_against_allocation()
            record.state = 'confirmed'
        return True

    def action_create_transfer(self):
        """A real incoming transfer from the knitter's location, so the yarn is back in stock."""
        created = self.env['stock.picking']
        self._garment_check_against_allocation()   # also guards a draft sent straight to a transfer
        for record in self:
            if record.state not in ('confirmed', 'draft'):
                raise UserError(_("Confirm %s first.", record.name))
            if record.picking_id:
                continue
            picking_type = self.env['stock.picking.type'].search([
                ('code', '=', 'incoming'), ('company_id', '=', record.company_id.id)], limit=1)
            if not picking_type:
                raise UserError(_("No receipt operation type is configured for %s.", record.company_id.display_name))
            source = record.vendor_id.with_company(record.company_id).property_stock_subcontractor \
                or picking_type.default_location_src_id \
                or self.env.ref('stock.stock_location_suppliers', raise_if_not_found=False)
            values = {
                'partner_id': record.vendor_id.id,
                'picking_type_id': picking_type.id,
                'location_id': source.id,
                'location_dest_id': picking_type.default_location_dest_id.id,
                'origin': record.name,
                'company_id': record.company_id.id,
                'move_ids': [fields.Command.create({
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.qty,
                    'product_uom': line.product_id.uom_id.id,
                    'location_id': source.id,
                    'location_dest_id': picking_type.default_location_dest_id.id,
                    'company_id': record.company_id.id,
                }) for line in record.line_ids],
            }
            if record.plan_id:
                values = record.plan_id._garment_link_document(values)
            picking = self.env['stock.picking'].create(values)
            picking.action_confirm()
            record.write({'picking_id': picking.id, 'state': 'confirmed'})
            created |= picking
        if not created:
            return self._garment_notify(_("Transfer already created"), _(
                "Open it with the Transfer field."), 'info')
        return self._garment_notify(_("Transfer created"), _(
            "%s is waiting in Inventory. Validate it there to put the yarn back in stock.",
            ", ".join(created.mapped('name'))))

    def action_done(self):
        for record in self:
            if record.picking_id and record.picking_id.state not in ('done', 'cancel'):
                raise UserError(_("Validate transfer %s in Inventory first.", record.picking_id.name))
            record.state = 'done'
        return True

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda r: r.state in ('confirmed', 'done')).write({'state': 'draft'})

    def action_cancel(self):
        self.write({'state': 'cancel'})


class GarmentYarnReturnLine(models.Model):
    _name = 'garment.yarn.return.line'
    _description = 'Yarn Return Line'
    _order = 'return_id, id'

    return_id = fields.Many2one('garment.yarn.return', required=True, ondelete='cascade', index=True)
    plan_id = fields.Many2one(related='return_id.plan_id', store=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    state = fields.Selection(related='return_id.state')
    vendor_id = fields.Many2one(related='return_id.vendor_id', store=True)
    allocation_product_ids = fields.Many2many('product.product', compute='_compute_allocation_product_ids',
                                              help="The yarn the chosen allocation issued: the list to pick from.")
    product_id = fields.Many2one('product.product', 'Yarn', required=True,
                                 domain="allocation_product_ids and [('id', 'in', allocation_product_ids)]"
                                        " or [('garment_item_type', '=', 'yarn')]")
    qty = fields.Float('Returned KG', digits=(12, 2))
    lot_id = fields.Many2one('stock.lot', 'Lot / Batch', domain="[('product_id', '=', product_id)]")
    bag_ids = fields.Many2many('garment.yarn.bag', string='Bags')
    note = fields.Char('Remarks')

    @api.depends('return_id.allocation_id')
    def _compute_allocation_product_ids(self):
        for line in self:
            line.allocation_product_ids = line.return_id.allocation_id.line_ids.product_id

    @api.constrains('qty')
    def _check_qty(self):
        for line in self:
            if line.qty <= 0:
                raise ValidationError(_("A returned quantity must be above zero."))
