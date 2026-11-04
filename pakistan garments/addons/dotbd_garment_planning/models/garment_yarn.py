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
    challan_no = fields.Char(related='picking_id.garment_challan_no', string='Challan No.', store=True)
    allocation_id = fields.Many2one(
        'garment.yarn.allocation', 'Allotment', copy=False, index='btree_not_null', readonly=True,
        help="The yarn allotment (GYA/...) that sent this bag to the knitter. Empty while the bag is in store.")
    reassignment_id = fields.Many2one(
        'garment.yarn.reassignment', 'Used On Another Order', copy=False, index='btree_not_null',
        readonly=True, help="The record of this bag going to a different order.")
    issue_picking_id = fields.Many2one(
        related='allocation_id.picking_id', string='Issue Transfer', store=True)
    issue_challan_no = fields.Char(
        related='allocation_id.challan_no', string='Issue Challan No.', store=True)
    standard_kg = fields.Float('Standard KG', digits=(12, 3))
    actual_kg = fields.Float('Actual KG', digits=(12, 3))
    variance_kg = fields.Float('Difference', compute='_compute_variance', store=True, digits=(12, 3))
    variance_pct = fields.Float('Difference (%)', compute='_compute_variance', store=True, digits=(5, 2))
    state = fields.Selection([
        ('received', 'In Store'),
        ('issued', 'Issued to Knitting'),
        ('reassigned', 'Used on Another Order'),
        ('returned', 'Returned'),
    ], default='received', required=True)
    note = fields.Char('Remarks')

    _bag_uniq = models.Constraint('UNIQUE(fabric_plan_id, product_id, bag_no)',
                                  'This bag number already exists for that yarn on this plan.')

    @api.depends('bag_no', 'product_id')
    def _compute_name(self):
        for bag in self:
            bag.name = f"{bag.product_id.name or ''} · {bag.bag_no or ''}".strip(' ·')

    @api.model
    def _garment_next_bag_number(self, fabric_plan, product):
        """The next free bag number for this yarn on this plan.

        Numbering continues across challans rather than restarting per receipt: the register's unique
        key is (plan, yarn, bag no), and a bag number has to identify one physical bag for the life of
        the order, however many deliveries it came in.
        """
        taken = self.search([('fabric_plan_id', '=', fabric_plan.id),
                             ('product_id', '=', product.id)]).mapped('bag_no')
        numbers = [int(number) for number in taken if (number or '').isdigit()]
        return max(numbers, default=0) + 1

    def action_garment_issue_to_allocation(self):
        """Attach the selected bags to the allocation they are being issued against.

        Reached from the allocation's Select Bags button, which puts the allocation in the context, so
        the storekeeper ticks real bags rather than retyping kilos.
        """
        allocation = self._garment_issue_allocation()
        if not self:
            # the button can be pressed with nothing ticked; "0 bags attached" in green looked like
            # success and left the storekeeper wondering why the bag was still in store
            raise UserError(_(
                "No bag is ticked. Tick the small box at the left of each bag going to the knitter, "
                "then press Issue to this Allocation."))
        wrong_plan = self.filtered(lambda bag: bag.fabric_plan_id != allocation.fabric_plan_id)
        if wrong_plan:
            raise UserError(_(
                "%s belongs to another yarn & fabric plan.",
                ", ".join(wrong_plan.mapped('display_name'))))
        taken = self.filtered(lambda bag: bag.allocation_id and bag.allocation_id != allocation)
        if taken:
            raise UserError(_(
                "%s has already gone out on another allocation.",
                ", ".join(taken.mapped('display_name'))))
        self.write({
            'allocation_id': allocation.id,
            'state': 'issued' if allocation.state in ('issued', 'done') else 'received',
        })
        allocation._garment_allocated_from_bags()
        weight = sum(bag.actual_kg or bag.standard_kg for bag in self)
        if len(self) == 1:
            message = _("1 bag attached to %(allocation)s, %(kg).2f kg by weight.",
                        allocation=allocation.name, kg=weight)
        else:
            message = _("%(count)s bags attached to %(allocation)s, %(kg).2f kg by weight.",
                        count=len(self), allocation=allocation.name, kg=weight)
        return allocation._garment_notify(_("Bags issued"), message)

    def action_garment_take_back(self):
        """Detach bags from their allocation — the storekeeper ticked the wrong ones."""
        if not self:
            raise UserError(_("No bag is ticked. Tick the bags to take back first."))
        allocations = self.allocation_id
        self.write({'allocation_id': False, 'state': 'received'})
        allocations._garment_allocated_from_bags()

    @api.model
    def _garment_issue_allocation(self):
        """The allotment the Select Bags screen is open for.

        The screen is opened from the allotment, so the allotment is the active record. Reading it
        from there as well as from the context is what lets the screen survive a browser reload: the
        address still names the allotment, while a context set by a button would be gone.
        """
        context = self.env.context
        allocation_id = context.get('garment_issue_allocation_id')
        if not allocation_id and context.get('active_model') == 'garment.yarn.allocation':
            allocation_id = context.get('active_id')
        allocation = self.env['garment.yarn.allocation'].browse(allocation_id).exists()
        if not allocation:
            raise UserError(_("Open this list from an allotment's Select Bags button."))
        return allocation

    @api.depends('standard_kg', 'actual_kg')
    def _compute_variance(self):
        for bag in self:
            # no difference until the bag has been weighed: an unweighed bag is not a short bag
            bag.variance_kg = (bag.actual_kg - bag.standard_kg) if bag.actual_kg else 0.0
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
    allocation_date = fields.Date('Issued On', default=fields.Date.context_today, tracking=True,
                                  help="The date the yarn leaves for the knitter.")
    line_ids = fields.One2many('garment.yarn.allocation.line', 'allocation_id', 'Yarn', copy=True)
    picking_id = fields.Many2one(
        'stock.picking', 'Delivery to Knitter', copy=False, index='btree_not_null',
        domain="[('partner_id', '=', knitter_id), ('picking_type_code', '!=', 'incoming'), "
               "('state', '!=', 'cancel')]",
        help="The stock transfer (WH/RES/...) that physically takes this yarn out of our store to the "
             "knitter. It is filled in by itself with the open transfer to this knitter. Validating "
             "that transfer is what moves the yarn; its challan number is the one on the gate pass.")
    # The challan the yarn travels on is the one it arrived on, so the allotment's challan is simply
    # that of the bags issued - or of the delivery, where no bags were ticked.
    challan_no = fields.Char('Challan No.', compute='_compute_challan_no', store=True)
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
            allocation.variance_kg = (allocation.actual_output_kg - allocation.expected_output_kg
                                      ) if allocation.actual_output_kg else 0.0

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
        allocations = super().create(vals_list)
        for allocation in allocations.filtered(lambda a: not a.picking_id and a.knitter_id and a.plan_id):
            allocation.picking_id = allocation._garment_open_delivery()
        return allocations

    def _garment_allocated_from_bags(self):
        """The kilos of an allotment are the kilos of the bags ticked for it (client, 13 October).

        An allotment opens with the whole yarn still to send. When only some bags are ticked - a part
        delivery - leaving that figure made the first allotment claim all the yarn and the next one
        open at zero, so nobody could tell how much fabric to expect from each trip. So once bags are
        attached, each yarn's Allocated is what its bags weigh. A yarn that is not kept in bags on
        this plan keeps the figure that was typed.
        """
        for allocation in self.filtered(lambda a: a.state in ('draft', 'issued')):
            bagged = allocation.fabric_plan_id.bag_ids.product_id       # yarns registered in bags here
            weights = {}
            for bag in allocation.bag_ids:
                weights[bag.product_id] = weights.get(bag.product_id, 0.0) + (bag.actual_kg or bag.standard_kg)
            if not weights and not allocation.line_ids.filtered(lambda l: l.product_id in bagged):
                continue
            commands = []
            for line in allocation.line_ids:
                if line.product_id in bagged:
                    kg = weights.pop(line.product_id, 0.0) if allocation.bag_ids else None
                    if kg is not None and abs(line.allocated_kg - kg) > 0.005:
                        commands.append(fields.Command.update(line.id, {'allocated_kg': kg}))
                else:
                    weights.pop(line.product_id, None)
            for product, kg in weights.items():      # a bag of a yarn the allotment had no line for
                yarn = allocation.fabric_plan_id.yarn_line_ids.filtered(lambda l: l.product_id == product)[:1]
                commands.append(fields.Command.create({'product_id': product.id, 'yarn_line_id': yarn.id,
                                                       'allocated_kg': kg}))
            if commands:
                allocation.with_context(garment_allocation_sync=True).line_ids = commands

    def _garment_open_delivery(self):
        """The transfer still waiting to take this plan's yarn to the knitter, if there is one."""
        self.ensure_one()
        return self.env['stock.picking'].search([
            ('garment_plan_id', '=', self.plan_id.id), ('partner_id', '=', self.knitter_id.id),
            ('picking_type_code', '!=', 'incoming'), ('state', 'not in', ('done', 'cancel')),
            ('id', 'not in', self.fabric_plan_id.allocation_ids.picking_id.ids),
        ], order='id', limit=1)

    def action_generate_lines(self):
        """One line per yarn of the plan, with the allowed wastage of the knitting rule."""
        for allocation in self:
            allocation._garment_check_unlocked()
            existing = allocation.line_ids.product_id
            values = []
            for line in allocation.fabric_plan_id.yarn_line_ids:
                if line.product_id in existing:
                    continue
                # what is still to go: the requirement less what earlier allotments already sent
                before = line._garment_issued_kg(exclude=allocation)
                values.append(fields.Command.create({
                    'product_id': line.product_id.id,
                    'yarn_line_id': line.id,
                    'allocated_kg': max(line._garment_qty_to_cover() - before, 0.0),
                }))
            allocation.line_ids = values
        return self._garment_notify(_("Yarn lines added"), _(
            "One line per yarn of %s, with the allowed wastage of the knitting rule. "
            "Change the allocated kg if you issue less.", self[:1].fabric_plan_id.name or ''))

    bag_ids = fields.One2many('garment.yarn.bag', 'allocation_id', 'Bags Issued')
    bag_count = fields.Integer('Bags', compute='_compute_bags')
    bag_issued_kg = fields.Float('Bags Weight', compute='_compute_bags', digits=(12, 2),
                                 help="Weighed total of the bags actually sent, to compare with the "
                                      "allocated kilos.")

    @api.depends('bag_ids.challan_no', 'picking_id.garment_challan_no')
    def _compute_challan_no(self):
        for allocation in self:
            numbers = sorted({n for n in allocation.bag_ids.mapped('challan_no') if n})
            if not numbers and allocation.picking_id.garment_challan_no:
                numbers = [allocation.picking_id.garment_challan_no]
            allocation.challan_no = ", ".join(numbers) or False

    @api.depends('bag_ids.actual_kg', 'bag_ids.standard_kg')
    def _compute_bags(self):
        for allocation in self:
            bags = allocation.bag_ids
            allocation.bag_count = len(bags)
            allocation.bag_issued_kg = sum(bag.actual_kg or bag.standard_kg for bag in bags)

    def action_issue(self):
        for allocation in self:
            if allocation.state != 'draft':
                continue
            if not allocation.line_ids:
                raise UserError(_("Add the yarn issued to the knitter on %s.", allocation.name))
            allocation.state = 'issued'
            allocation.bag_ids.write({'state': 'issued'})
        return True

    def action_select_bags(self):
        """Pick which bags in store go to this knitter (requirement 4).

        The allocation says how many kilos go out; the bags say *which* yarn physically went, and
        therefore which spinner and which challan the knitter's output can be traced back to.

        A stored action rather than one built here: its address then names the allotment, so the
        screen is still the Select Bags screen after the browser is reloaded.
        """
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'dotbd_garment_planning.action_garment_yarn_bag_select')
        action.update(
            name=_("Bags in store for %s", self.name),
            domain=[('fabric_plan_id', '=', self.fabric_plan_id.id),
                    '|', ('allocation_id', '=', False), ('allocation_id', '=', self.id)],
            context={'garment_issue_allocation_id': self.id, 'active_id': self.id,
                     'active_model': 'garment.yarn.allocation'},
        )
        return action

    def action_view_bags(self):
        return self.plan_id._garment_action('garment.yarn.bag', self.bag_ids, _('Bags Issued'))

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
    allocated_kg = fields.Float('Allocated KG', digits=(12, 2),
                                help="Yarn going to the knitter on this allotment.")
    # Point 3 (12 October): before issuing, the storekeeper sees what the order needs, what earlier
    # allotments already sent, and what is left after this one.
    required_kg = fields.Float('Required', compute='_compute_issue_balance', digits=(12, 2),
                               help="Yarn the knitter needs for this fabric: the requirement, rounded up "
                                    "the way it is bought and the way the knitting order consumes it.")
    issued_before_kg = fields.Float('Already Issued', compute='_compute_issue_balance', digits=(12, 2),
                                    help="Yarn already sent to the knitter on the other allotments of this plan.")
    remaining_kg = fields.Float('Remaining', compute='_compute_issue_balance', digits=(12, 2),
                                help="Still to send after this allotment: Required − Already Issued − Allocated.")
    allowed_wastage_pct = fields.Float('Allowed Wastage (%)', compute='_compute_allowed_wastage',
                                       store=True, readonly=False, digits=(5, 2))
    expected_output_kg = fields.Float('Expected Fabric', compute='_compute_expected', store=True, digits=(12, 2))
    actual_output_kg = fields.Float(
        'Actual Fabric', compute='_compute_actual_output', store=True, readonly=False, digits=(12, 2),
        help="Filled from the fabric this knitter actually sent back, and still editable: a "
             "supervisor's correction stays until more fabric arrives.")
    actual_wastage_kg = fields.Float('Actual Wastage', compute='_compute_variance', store=True, digits=(12, 2))
    actual_wastage_pct = fields.Float('Actual Wastage (%)', compute='_compute_variance', store=True, digits=(5, 2))
    variance_kg = fields.Float('Variance', compute='_compute_variance', store=True, digits=(12, 2))
    note = fields.Char('Remarks')

    @api.depends('allocated_kg', 'yarn_line_id.required_kg', 'allocation_id.state',
                 'allocation_id.fabric_plan_id.allocation_ids.state',
                 'allocation_id.fabric_plan_id.allocation_ids.line_ids.allocated_kg')
    def _compute_issue_balance(self):
        for line in self:
            yarn = line.yarn_line_id
            # what the knitter's order consumes (the requirement rounded up the way it was bought), so
            # sending everything that was bought ends at Remaining 0, not at a red -3 kg
            line.required_kg = yarn._garment_qty_to_cover() if yarn else 0.0
            line.issued_before_kg = yarn._garment_issued_kg(exclude=line.allocation_id) if yarn else 0.0
            line.remaining_kg = line.required_kg - line.issued_before_kg - line.allocated_kg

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

    @api.depends('allocated_kg', 'allocation_id.state', 'allocation_id.knitter_id',
                 'allocation_id.fabric_plan_id.purchase_order_ids.order_line.qty_received',
                 'allocation_id.fabric_plan_id.production_id.move_finished_ids.quantity',
                 'allocation_id.fabric_plan_id.production_id.move_finished_ids.state',
                 'allocation_id.fabric_plan_id.allocation_ids.line_ids.allocated_kg')
    def _compute_actual_output(self):
        """Requirement 2: the fabric the knitter sent back, without anybody typing it.

        The client's own register reconciles per fabric and per knitter, not per allocation, so that is
        what this follows: take the grey fabric received on the plan from this knitter and share it over
        the yarn that was issued, in proportion to the kilos issued. With one allocation that is simply
        the whole receipt; with two open at once each gets its share.

        The dependencies are deliberately on stored fields — `qty_received` on the purchase line, the
        finished moves of an in-house knitting order. `qty_received` on the plan and `qty_produced` on
        the order are not stored, so depending on those would leave this field quietly never
        recomputing, which is the exact fault the revision defect was.
        """
        for line in self:
            allocation = line.allocation_id
            plan = allocation.fabric_plan_id
            knitter = allocation.knitter_id
            # The fabric received on a plan came from that plan's knitter. An allocation to anybody
            # else must not be credited with it — without this check a second knitter's allocation
            # claimed the whole receipt. A plan with no knitter is knitted in-house, so it matches.
            foreign = plan.knitter_id and knitter and plan.knitter_id != knitter
            if not plan or allocation.state == 'cancel' or foreign:
                # Re-assign what is already there: nothing here can be worked out from a receipt, and
                # a stored compute has to assign every record, so this keeps a typed-in value rather
                # than quietly zeroing it.
                line.actual_output_kg = line.actual_output_kg or 0.0
                continue
            siblings = plan.allocation_ids.filtered(
                lambda a: a.state != 'cancel' and a.knitter_id == knitter)
            issued = sum(siblings.line_ids.mapped('allocated_kg'))
            line.actual_output_kg = (plan.qty_received * line.allocated_kg / issued) if issued else 0.0

    @api.depends('allocated_kg', 'expected_output_kg', 'actual_output_kg')
    def _compute_variance(self):
        for line in self:
            line.actual_wastage_kg = (line.allocated_kg - line.actual_output_kg) if line.actual_output_kg else 0.0
            line.actual_wastage_pct = (line.actual_wastage_kg / line.allocated_kg * 100.0) if line.allocated_kg else 0.0
            # no variance until fabric has come back: yarn just sent is not a shortfall
            line.variance_kg = (line.actual_output_kg - line.expected_output_kg) if line.actual_output_kg else 0.0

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


class GarmentYarnReassignment(models.Model):
    """Surplus yarn of one order used on another (the old shortage question, points 10 to 14).

    The client's yarn register answers it in the Remarks column: *"90 PLUS RECEIVE THIS BAGS USE IN
    FILA ORDER"*, *"12-BAGS USE IN DIESEL ORDER JOB-20 FOR COLLAR/CUFF"*. Over-received yarn is not
    returned to the spinner and does not sit idle — it goes onto the next job that needs that count.

    Physically nothing moves: the yarn is already in the store and the other order's Check Stock will
    find it. What was missing is the *record* of which order took it, so the first order stops carrying
    yarn it no longer has and the decision is not buried in a spreadsheet note.
    """
    _name = 'garment.yarn.reassignment'
    _description = 'Yarn Reassignment to Another Order'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.yarn.reassignment'
    _garment_editable_states = ('draft',)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    fabric_plan_id = fields.Many2one('garment.fabric.plan', 'From Yarn & Fabric Plan', required=True,
                                     ondelete='cascade', index=True, check_company=True)
    target_plan_id = fields.Many2one('garment.plan', 'To Order', required=True, check_company=True,
                                     tracking=True,
                                     help="The order that is using this yarn instead.")
    reassignment_date = fields.Date('Date', default=fields.Date.context_today, tracking=True)
    reason = fields.Char('Reason', required=True, tracking=True,
                         help="Why the yarn went to the other order, in the words the register would use.")
    line_ids = fields.One2many('garment.yarn.reassignment.line', 'reassignment_id', 'Yarn', copy=True)
    bag_ids = fields.One2many('garment.yarn.bag', 'reassignment_id', 'Bags')
    total_kg = fields.Float('Total KG', compute='_compute_totals', store=True, digits=(12, 2))
    total_bags = fields.Float('Total Bags', compute='_compute_totals', store=True, digits=(12, 2))

    @api.depends('line_ids.qty_kg', 'line_ids.qty_bags')
    def _compute_totals(self):
        for record in self:
            record.total_kg = sum(record.line_ids.mapped('qty_kg'))
            record.total_bags = sum(record.line_ids.mapped('qty_bags'))

    @api.onchange('fabric_plan_id')
    def _onchange_fabric_plan(self):
        for record in self.filtered('fabric_plan_id'):
            record.plan_id = record.fabric_plan_id.plan_id

    def action_confirm(self):
        for record in self:
            if record.state != 'draft':
                continue
            if not record.line_ids:
                raise UserError(_("Add the yarn going to %s.", record.target_plan_id.name))
            if record.target_plan_id == record.plan_id:
                raise UserError(_("The yarn is already on %s — pick the other order.",
                                  record.plan_id.name))
            record._garment_check_against_surplus()
            record.state = 'confirmed'
            record.bag_ids.write({'state': 'reassigned'})
            record.message_post(body=_(
                "%(kg).2f kg of yarn moved to %(target)s. %(reason)s",
                kg=record.total_kg, target=record.target_plan_id._get_html_link(), reason=record.reason))
            record.target_plan_id.message_post(body=_(
                "%(kg).2f kg of yarn taken from %(source)s. %(reason)s",
                kg=record.total_kg, source=record.plan_id._get_html_link(), reason=record.reason))
        return True

    def _garment_check_against_surplus(self):
        """Only yarn this order actually has spare can go to another one.

        Without this the register would let an order give away yarn it still needs, and the shortage
        would surface later as a stalled knitter rather than as a decision somebody took.
        """
        self.ensure_one()
        for line in self.line_ids:
            plan_line = self.fabric_plan_id.yarn_line_ids.filtered(
                lambda l: l.product_id == line.product_id)
            if not plan_line:
                raise UserError(_(
                    "%(yarn)s is not on %(plan)s, so it has no surplus to give away.",
                    yarn=line.product_id.display_name, plan=self.fabric_plan_id.name))
            spare = plan_line.balance_kg - sum(
                other.qty_kg for other in self.search([
                    ('fabric_plan_id', '=', self.fabric_plan_id.id),
                    ('state', '=', 'confirmed'), ('id', '!=', self.id),
                ]).line_ids.filtered(lambda l: l.product_id == line.product_id))
            if line.qty_kg > spare + 0.001:
                raise UserError(_(
                    "%(yarn)s: %(give)s kg is more than the %(spare)s kg %(plan)s has spare. "
                    "Receive the yarn first, or give away less.",
                    yarn=line.product_id.display_name, give=f"{line.qty_kg:.2f}",
                    spare=f"{max(spare, 0.0):.2f}", plan=self.fabric_plan_id.name))

    def action_cancel(self):
        for record in self:
            record.bag_ids.write({'state': 'received'})
            record.bag_ids = [(5, 0, 0)]
            record.state = 'cancel'

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda r: r.state in ('confirmed', 'cancel')).write({'state': 'draft'})


class GarmentYarnReassignmentLine(models.Model):
    _name = 'garment.yarn.reassignment.line'
    _description = 'Yarn Reassignment Line'
    _order = 'reassignment_id, id'

    reassignment_id = fields.Many2one('garment.yarn.reassignment', required=True, ondelete='cascade',
                                      index=True)
    company_id = fields.Many2one(related='reassignment_id.company_id', store=True)
    product_id = fields.Many2one('product.product', 'Yarn', required=True,
                                 domain=[('garment_item_type', '=', 'yarn')])
    qty_kg = fields.Float('KG', digits=(12, 2))
    qty_bags = fields.Float('Bags', digits=(12, 2),
                            help="Bags, when the register counts this yarn in bags rather than kilos.")
    note = fields.Char('Remarks')

    @api.constrains('qty_kg', 'qty_bags')
    def _check_quantities(self):
        for line in self:
            if line.qty_kg <= 0 and line.qty_bags <= 0:
                raise ValidationError(_("Give the quantity going to the other order, in kilos or bags."))
