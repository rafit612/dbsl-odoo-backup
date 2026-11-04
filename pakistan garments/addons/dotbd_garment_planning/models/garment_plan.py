from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from . import garment_calc

# Client spec point 7: the ten statuses a stage can be in. 'none', 'progress' and 'done' are the
# three the plan computes from the stage documents; the others are reached through those documents
# (planning while every document is still a draft, cancelled when they are all cancelled, quality
# statuses from the inspections) and can be set by an automation on a customer's own rules.
STAGE_STATUS = [
    ('none', 'Not Started'),
    ('planning', 'Planning'),
    ('waiting', 'Waiting'),
    ('progress', 'In Progress'),
    ('partial', 'Partially Completed'),
    ('inspection', 'Quality Inspection'),
    ('qc_pass', 'Quality Passed'),
    ('qc_fail', 'Quality Failed'),
    ('done', 'Completed'),
    ('cancelled', 'Cancelled'),
]
CURRENT_STAGES = [
    ('yarn', 'Yarn'),
    ('fabric', 'Grey Fabric'),
    ('dyeing', 'Dyeing'),
    ('cutting', 'Cutting'),
    ('embroidery', 'Embroidery / Printing'),
    ('bom', 'Final BOM'),
    ('production', 'Production'),
    ('packing', 'Packing'),
    ('delivery', 'Delivery'),
    ('done', 'Delivered'),
]


def _status(records, done_states, started_states=None):
    """Stage status from the state of its documents (client spec point 7)."""
    live = records.filtered(lambda r: r.state != 'cancel')
    if not live:
        return 'cancelled' if records else 'none'
    if all(r.state in done_states for r in live):
        return 'done'
    started = [r for r in live if r.state in started_states] if started_states is not None else live
    if started_states is not None and not started:
        return 'planning' if all(r.state == 'draft' for r in live) else 'waiting'
    if any(r.state in done_states for r in live):
        return 'partial'
    return 'progress'


class GarmentPlan(models.Model):
    _name = 'garment.plan'
    _description = 'Garment Plan'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(required=True, copy=False, readonly=True, default=lambda self: _('New'), tracking=True)
    revision = fields.Integer(default=0, readonly=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, readonly=True, default=lambda self: self.env.company)
    sale_order_id = fields.Many2one(
        'sale.order', 'Sales Order', required=True, readonly=True, index=True, check_company=True, tracking=True)
    partner_id = fields.Many2one(related='sale_order_id.partner_id', store=True, string='Customer')
    commitment_date = fields.Datetime(related='sale_order_id.commitment_date', string='Delivery Date', store=True)
    currency_id = fields.Many2one(related='sale_order_id.currency_id')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('running', 'Running'),
        ('done', 'Done'),
        ('superseded', 'Superseded'),
        ('cancel', 'Cancelled'),
    ], default='running', required=True, tracking=True, copy=False)
    line_ids = fields.One2many('garment.plan.line', 'plan_id', 'Order Lines', copy=False)
    customer_po = fields.Char(related='sale_order_id.client_order_ref', string='Customer PO', store=True)
    style_id = fields.Many2one('garment.style', 'Style', compute='_compute_style', store=True, readonly=False)
    season_id = fields.Many2one('garment.season', 'Season', compute='_compute_style', store=True, readonly=False)
    brand_id = fields.Many2one('garment.brand', 'Brand', compute='_compute_style', store=True, readonly=False)
    production_manager_id = fields.Many2one('res.users', 'Production Manager', tracking=True,
                                            domain="[('share', '=', False)]")
    project_id = fields.Many2one('project.project', 'Order Project', readonly=True, copy=False, check_company=True)
    analytic_account_id = fields.Many2one(
        'account.analytic.account', related='project_id.account_id', string='Analytic Account')
    task_ids = fields.One2many(related='project_id.task_ids', string='T&A Tasks')
    fabric_plan_ids = fields.One2many('garment.fabric.plan', 'plan_id', 'Yarn & Fabric Plans')
    # The merchandiser looks for the yarn that went to the knitter on the *order*, not by opening each
    # yarn & fabric plan in turn — the client asked for it as "Garment Plan > Yarn Allotted to Knitter".
    order_changed = fields.Boolean(compute='_compute_order_changed')
    order_change_note = fields.Text('What Changed on the Order', compute='_compute_order_changed')

    @api.depends('sale_order_id.garment_revision_needed', 'sale_order_id.garment_plan_id')
    def _compute_order_changed(self):
        for plan in self:
            order = plan.sale_order_id
            changed = order.garment_plan_id == plan and order.garment_revision_needed
            plan.order_changed = changed
            plan.order_change_note = order.garment_revision_note if changed else False

    # Point 1 (12 October): after a revision the extra yarn is bought from the garment plan itself.
    yarn_to_order = fields.Boolean(compute='_compute_yarn_to_order')
    yarn_to_order_note = fields.Text('Yarn Still to Buy', compute='_compute_yarn_to_order')
    fabric_to_knit_note = fields.Text('Fabric Still to Knit', compute='_compute_yarn_to_order')
    # A colour whose dyed fabric names no grey fabric gets no Yarn & Fabric Plan, so its yarn is never
    # planned and a revision of that colour changes nothing. Said on the plan instead of silently.
    missing_grey_note = fields.Text('Fabric Without Grey Fabric', compute='_compute_yarn_to_order')

    @api.depends('fabric_plan_ids.has_yarn_to_order', 'fabric_plan_ids.yarn_line_ids.qty_to_order',
                 'fabric_plan_ids.grey_to_order_kg', 'dyeing_plan_ids.line_ids.grey_product_id')
    def _compute_yarn_to_order(self):
        for plan in self:
            fabrics = plan.fabric_plan_ids.filtered(
                lambda f: f.state in ('approved', 'po_created', 'yarn_received', 'fabric_ready'))
            lines = fabrics.yarn_line_ids.filtered(
                lambda l: l.product_id and l.product_id.uom_id.compare(l.qty_to_order, 0) > 0)
            plan.yarn_to_order = bool(lines)
            plan.yarn_to_order_note = "\n".join(
                "%s: %.2f kg (%s)" % (l.product_id.name, l.qty_to_order, l.fabric_plan_id.name) for l in lines) or False
            knit = fabrics.filtered(lambda f: f.knitting_started and f.grey_to_order_kg)
            plan.fabric_to_knit_note = "\n".join(
                "%s: %.2f kg (%s)" % (f.grey_product_id.name, f.grey_to_order_kg, f.name) for f in knit) or False
            missing = plan.dyeing_plan_ids.filtered(lambda d: d.state != 'cancel').line_ids.filtered(
                lambda l: not l.grey_product_id)
            plan.missing_grey_note = ", ".join(missing.dyed_product_id.mapped('display_name')) or False

    def action_garment_allocate_yarn(self):
        """Allot yarn to the knitter from the garment plan (client, 14 October: the extra yarn of a revision)."""
        self.ensure_one()
        fabrics = self.fabric_plan_ids.filtered(lambda f: f.state in (
            'approved', 'po_created', 'yarn_received', 'fabric_ready'))
        if not fabrics:
            raise UserError(_("Approve the Yarn & Fabric Plan of %s before allotting yarn to the knitter.", self.name))
        if len(fabrics) == 1:
            return fabrics.action_create_allocation()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'garment.fabric.plan', 'name': _('Choose the fabric'),
            'domain': [('id', 'in', fabrics.ids)], 'view_mode': 'list,form', 'context': {'create': False},
            'help': _("Open the fabric the yarn is for and press Allocate Yarn."),
        }

    def action_garment_buy_extra_yarn(self):
        """Create the purchase order for the yarn a revision added — the extra only (point 1)."""
        self.ensure_one()
        fabrics = self.fabric_plan_ids.filtered(lambda f: f.has_yarn_to_order and f.state in (
            'approved', 'po_created', 'yarn_received', 'fabric_ready'))
        if not fabrics:
            raise UserError(_("No yarn is left to buy on %s.", self.name))
        orders = fabrics._garment_create_rfqs()
        message = _("%(orders)s for the extra yarn only. Earlier purchase orders were not changed.",
                    orders=", ".join(orders.mapped('name')))
        self.message_post(body=message)
        return self.env['garment.fabric.plan']._garment_notify(_("Purchase order created"), message)

    missing_production_note = fields.Text(compute='_compute_missing_production')

    @api.depends('line_ids.production_id.state', 'state')
    def _compute_missing_production(self):
        for plan in self:
            lines = plan._garment_lines_without_production() if plan.state == 'running' else plan.line_ids.browse()
            plan.missing_production_note = "\n".join(
                "%s: %g pcs" % (line.product_id.display_name, line.qty_pcs) for line in lines) or False

    def _garment_lines_without_production(self):
        self.ensure_one()
        return self.line_ids.filtered(lambda l: l.qty_pcs > 0 and (
            not l.production_id or l.production_id.state == 'cancel'))

    def action_garment_recreate_productions(self):
        """Make again the production orders that were deleted or cancelled by mistake (client, 20 October):
        same variant and pieces, the plan, project and sales order line, and the customer delivery waiting
        for them. Once the final BOM is released they take it and are confirmed, otherwise they wait in
        draft for the release like the others."""
        self.ensure_one()
        lines = self._garment_lines_without_production()
        if not lines:
            raise UserError(_("Every order line of %s has its production order.", self.name))
        Production = self.env['mrp.production'].sudo()
        created = Production
        for line in lines:
            product = line.product_id
            sol = line.sale_line_id
            # the first step of the customer delivery waits for this order (make-to-order link)
            chain = frontier = sol.move_ids
            while frontier:
                frontier = frontier.move_orig_ids - chain
                chain |= frontier
            # deleting the order turned that step to 'from stock'; it goes back to waiting for production
            waiting = chain.filtered(lambda m: not m.move_orig_ids and m.state not in ('done', 'cancel'))
            final = self.final_bom_ids.filtered(
                lambda b: b.state == 'released' and b.product_tmpl_id == product.product_tmpl_id)[:1]
            skeleton = self.env['mrp.bom'].sudo().search([
                ('product_tmpl_id', '=', product.product_tmpl_id.id), ('garment_bom_role', '=', 'skeleton'),
                ('company_id', 'in', (self.company_id.id, False))], limit=1)
            bom = final.bom_id or skeleton
            vals = self._garment_link_document({
                'product_id': product.id,
                'product_qty': line.qty_pcs,
                'product_uom_id': product.uom_id.id,
                'company_id': self.company_id.id,
                'origin': self.sale_order_id.name,
                'sale_line_id': sol.id,
                'garment_plan_line_id': line.id,
            })
            if bom:
                vals['bom_id'] = bom.id
            if waiting:
                waiting.write({'procure_method': 'make_to_order'})
                vals['move_dest_ids'] = [fields.Command.set(waiting.ids)]
            production = Production.with_context(garment_release=True).create(vals)
            line.production_id = production
            if final:
                final._garment_apply_recreated_extras(production, line)
                production.with_context(garment_release=True).action_confirm()
            created |= production
        message = _("Production orders made again: %s.", ", ".join(created.mapped('name')))
        self.message_post(body=message)
        return self.env['garment.fabric.plan']._garment_notify(_("Production orders recreated"), message)

    def action_garment_split_purchase(self):
        """Buy the yarn still to order from the vendors the planner chooses, several per yarn if needed."""
        self.ensure_one()
        return self.env['garment.yarn.purchase.wizard']._garment_open(self.fabric_plan_ids)

    # The yarn of every fabric of the order, on the order itself: a merchandiser checking a revision
    # looks for "cotton, how many kilos, how many bags" here, not inside each yarn & fabric plan.
    yarn_line_ids = fields.One2many('garment.fabric.plan.yarn', 'plan_id', 'Yarn',
                                    domain=[('fabric_plan_id.state', '!=', 'cancel')])
    allocation_ids = fields.One2many('garment.yarn.allocation', 'plan_id', 'Yarn Allotted to Knitter')
    allocation_count = fields.Integer('Allotments', compute='_compute_allocation_totals')
    allocated_kg = fields.Float('Yarn Allotted', compute='_compute_allocation_totals', digits=(12, 2))
    allocated_bags = fields.Float('Bags Allotted', compute='_compute_allocation_totals', digits=(12, 2))

    @api.depends('allocation_ids.allocated_kg', 'allocation_ids.bag_count', 'allocation_ids.state')
    def _compute_allocation_totals(self):
        for plan in self:
            live = plan.allocation_ids.filtered(lambda a: a.state != 'cancel')
            plan.allocation_count = len(live)
            plan.allocated_kg = sum(live.mapped('allocated_kg'))
            plan.allocated_bags = sum(live.mapped('bag_count'))
    dyeing_plan_ids = fields.One2many('garment.dyeing.plan', 'plan_id', 'Dyeing Plans')
    cutting_plan_ids = fields.One2many('garment.cutting.plan', 'plan_id', 'Cutting Plans')
    embroidery_plan_ids = fields.One2many('garment.embroidery.plan', 'plan_id', 'Embroidery / Printing Plans')
    packing_plan_ids = fields.One2many('garment.packing.plan', 'plan_id', 'Packing Plans')
    final_bom_ids = fields.One2many('garment.final.bom', 'plan_id', 'Final BOMs')
    production_ids = fields.One2many('mrp.production', 'garment_plan_id', 'Production Orders',
                                     help="Garment, knitting and subcontracting orders of the plan.")
    purchase_order_ids = fields.One2many('purchase.order', 'garment_plan_id', 'Purchase Orders')
    picking_ids = fields.One2many('stock.picking', 'garment_plan_id', 'Transfers')
    qty_pcs = fields.Float('Pieces', compute='_compute_qty', store=True, digits='Product Unit')
    qty_dozen = fields.Float('Dozens', compute='_compute_qty', store=True)
    qty_produced = fields.Float('Produced', compute='_compute_progress', digits='Product Unit')
    qty_delivered = fields.Float('Delivered', compute='_compute_progress', digits='Product Unit')
    production_count = fields.Integer(compute='_compute_counts')
    purchase_count = fields.Integer(compute='_compute_counts')
    picking_count = fields.Integer(compute='_compute_counts')
    task_count = fields.Integer(compute='_compute_counts')
    has_stage_plans = fields.Boolean(compute='_compute_counts')

    yarn_status = fields.Selection(STAGE_STATUS, compute='_compute_stage_status', store=True)
    fabric_status = fields.Selection(STAGE_STATUS, 'Grey Fabric Status', compute='_compute_stage_status', store=True)
    tna_status = fields.Selection(STAGE_STATUS, 'T&A Status', compute='_compute_stage_status', store=True)
    dyeing_status = fields.Selection(STAGE_STATUS, compute='_compute_stage_status', store=True)
    cutting_status = fields.Selection(STAGE_STATUS, compute='_compute_stage_status', store=True)
    embroidery_status = fields.Selection(STAGE_STATUS, 'Embroidery / Printing Status',
                                         compute='_compute_stage_status', store=True)
    packing_status = fields.Selection(STAGE_STATUS, 'Packing Status', compute='_compute_stage_status', store=True)
    bom_status = fields.Selection(STAGE_STATUS, 'Final BOM Status', compute='_compute_stage_status', store=True)
    mo_status = fields.Selection(STAGE_STATUS, 'Production Status', compute='_compute_stage_status', store=True)
    fg_status = fields.Selection(STAGE_STATUS, 'Finished Goods Status', compute='_compute_stage_status', store=True)
    delivery_status = fields.Selection(STAGE_STATUS, compute='_compute_stage_status', store=True)
    current_stage = fields.Selection(
        CURRENT_STAGES, compute='_compute_stage_status', store=True, group_expand=True, tracking=True)
    planned_completion_date = fields.Date(compute='_compute_dates', store=True)
    actual_completion_date = fields.Date(compute='_compute_stage_status', store=True)
    delay_days = fields.Integer(compute='_compute_delay_days')
    note = fields.Html()

    _sale_order_active_uniq = models.UniqueIndex(
        "(sale_order_id) WHERE state NOT IN ('cancel', 'superseded')",
        "An active garment plan already exists for this sales order.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('garment.plan') or _('New')
        return super().create(vals_list)

    @api.depends('line_ids.product_id')
    def _compute_style(self):
        """Style, season and brand come from the garment ordered; a planner may override them."""
        for plan in self:
            style = plan.line_ids.product_id.product_tmpl_id.garment_style_id[:1]
            if style:
                plan.style_id = style
                plan.season_id = style.season_id
                plan.brand_id = style.brand_id
            else:
                plan.style_id = plan.style_id
                plan.season_id = plan.season_id
                plan.brand_id = plan.brand_id

    @api.depends('line_ids.qty_pcs')
    def _compute_qty(self):
        for plan in self:
            plan.qty_pcs = sum(plan.line_ids.mapped('qty_pcs'))
            plan.qty_dozen = garment_calc.to_dozen(plan.qty_pcs)

    @api.depends('line_ids.qty_produced', 'line_ids.qty_delivered')
    def _compute_progress(self):
        for plan in self:
            plan.qty_produced = sum(plan.line_ids.mapped('qty_produced'))
            plan.qty_delivered = sum(plan.line_ids.mapped('qty_delivered'))

    def _compute_counts(self):
        for plan in self:
            plan.production_count = len(plan.production_ids)
            plan.purchase_count = len(plan.purchase_order_ids)
            plan.picking_count = len(plan.picking_ids)
            plan.task_count = len(plan.project_id.task_ids)
            # different models: check each set, a union across models is not allowed
            plan.has_stage_plans = any(
                records.filtered(lambda r: r.state != 'cancel')
                for records in (plan.fabric_plan_ids, plan.dyeing_plan_ids, plan.cutting_plan_ids))

    @api.depends(
        'fabric_plan_ids.state', 'dyeing_plan_ids.state', 'cutting_plan_ids.state', 'embroidery_plan_ids.state', 'packing_plan_ids.state',
        'final_bom_ids.state',
        'project_id.task_ids.state', 'project_id.task_ids.tna_actual_start', 'production_ids.state', 'production_ids.qty_produced',
        'line_ids.qty_pcs', 'line_ids.sale_line_id.qty_delivered', 'sale_order_id.picking_ids.date_done',
        'fabric_plan_ids.fabric_requirement_kg', 'fabric_plan_ids.yarn_line_ids.procure_qty',
        'fabric_plan_ids.yarn_line_ids.purchase_line_ids.qty_received',
        'fabric_plan_ids.purchase_order_ids.order_line.qty_received', 'fabric_plan_ids.rejected_qty',
    )
    def _compute_stage_status(self):
        for plan in self:
            fabric = plan.fabric_plan_ids
            plan.yarn_status = _status(fabric, ('yarn_received', 'fabric_ready', 'done'), ('po_created', 'yarn_received', 'fabric_ready', 'done'))
            plan.fabric_status = _status(fabric, ('fabric_ready', 'done'), ('yarn_received', 'fabric_ready', 'done'))
            # Client, 14 October: when the order is raised after the yarn or fabric was complete, the
            # stage is not complete any more - it is partly done until the extra has arrived too.
            live = fabric.filtered(lambda f: f.state not in ('cancel', 'done'))
            if plan.yarn_status == 'done' and any(
                    l.product_id and l.product_id.uom_id.compare(l.procure_qty, l.qty_received) > 0
                    for l in live.yarn_line_ids):
                plan.yarn_status = 'partial'
            if plan.fabric_status == 'done' and any(
                    f.grey_product_id and f.grey_product_id.uom_id.compare(
                        f._garment_grey_to_order(), f.qty_received + f.rejected_qty) > 0 for f in live):
                plan.fabric_status = 'partial'
            plan.dyeing_status = _status(plan.dyeing_plan_ids, ('received', 'done'), ('fabric_sent', 'processing', 'received', 'done'))
            plan.cutting_status = _status(plan.cutting_plan_ids, ('completed', 'reconciled'), ('started', 'completed', 'reconciled'))
            plan.embroidery_status = _status(plan.embroidery_plan_ids, ('received', 'done'),
                                             ('sent', 'processing', 'received', 'done'))
            plan.packing_status = _status(plan.packing_plan_ids, ('packed', 'shipped'), ('packed', 'shipped'))
            plan.bom_status = _status(plan.final_bom_ids, ('released',), ('submitted', 'approved', 'released'))
            tasks = plan.project_id.task_ids.filtered(lambda t: t.state != '1_canceled')
            if not tasks or not any(t.tna_actual_start or t.state == '1_done' for t in tasks):
                plan.tna_status = 'none'
            elif all(t.state == '1_done' for t in tasks):
                plan.tna_status = 'done'
            else:
                plan.tna_status = 'progress'
            # garment orders only: knitting and subcontract orders are linked to the plan too
            productions = plan.production_ids.filtered(
                lambda p: p.state != 'cancel' and p.product_id.garment_item_type == 'garment')
            if not productions or all(p.state in ('draft', 'confirmed') and not p.qty_produced for p in productions):
                plan.mo_status = 'none'     # released but not started: cutting comes first
            elif all(p.state == 'done' for p in productions):
                plan.mo_status = 'done'
            else:
                plan.mo_status = 'progress'
            lines = plan.line_ids
            ordered = sum(lines.mapped('qty_pcs'))
            produced = sum(lines.mapped('qty_produced'))
            delivered = sum(lines.mapped('qty_delivered'))
            plan.fg_status = 'done' if ordered and produced >= ordered else ('progress' if produced else 'none')
            plan.delivery_status = 'done' if ordered and delivered >= ordered else ('progress' if delivered else 'none')
            plan.current_stage = plan._garment_current_stage()
            if plan.delivery_status == 'done':
                done_dates = plan.sale_order_id.picking_ids.filtered(
                    lambda p: p.picking_type_code == 'outgoing' and p.date_done).mapped('date_done')
                plan.actual_completion_date = max(done_dates).date() if done_dates else fields.Date.context_today(plan)
            else:
                plan.actual_completion_date = False

    def _garment_current_stage(self):
        """Where the order is pending (spec section 35): the first stage that is not completed.
        A stage that never started is skipped when a later stage is already under way
        (e.g. fabric bought instead of knitted)."""
        self.ensure_one()
        stages = [
            # execution order: cutting is posted to production orders released by the final BOM
            ('yarn', self.yarn_status), ('fabric', self.fabric_status), ('dyeing', self.dyeing_status),
            ('bom', self.bom_status), ('cutting', self.cutting_status),
            ('embroidery', self.embroidery_status),
            ('production', 'done' if self.fg_status == 'done' else ('progress' if self.mo_status != 'none' else 'none')),
            # packing comes before delivery (client, 27 October)
            ('packing', self.packing_status),
            ('delivery', self.delivery_status),
        ]
        # 'planning' and 'waiting' are statuses of documents that exist but have not started work yet
        not_started = ('none', 'planning', 'waiting', 'cancelled')
        for index, (stage, status) in enumerate(stages):
            if status == 'done':
                continue
            later_started = any(later not in not_started for _stage, later in stages[index + 1:])
            if status in not_started and later_started:
                continue
            return stage
        return 'done'

    @api.depends('commitment_date', 'sale_order_id.date_order')
    def _compute_dates(self):
        for plan in self:
            date = plan.commitment_date or plan.sale_order_id.expected_date
            plan.planned_completion_date = date.date() if date else False

    @api.depends('planned_completion_date', 'actual_completion_date')
    def _compute_delay_days(self):
        today = fields.Date.context_today(self)
        for plan in self:
            plan.delay_days = garment_calc.delay_days(
                plan.planned_completion_date, plan.actual_completion_date,
                today if plan.state == 'running' else None)

    # ------------------------------------------------------------------
    # Hub: every document the plan creates goes through this helper
    # ------------------------------------------------------------------
    def _garment_link_document(self, vals):
        """Add plan and order project to the create/write values of a PO, transfer, MO or BOM.
        A document without project_id silently drops out of order profitability."""
        self.ensure_one()
        vals.setdefault('garment_plan_id', self.id)
        if self.project_id:
            vals.setdefault('project_id', self.project_id.id)
        return vals

    def _garment_link_records(self, *recordsets):
        """Link already-created standard documents (subcontract MOs, resupply transfers...)."""
        self.ensure_one()
        for record in (rec for records in recordsets for rec in records):
            vals = {}
            if 'garment_plan_id' in record._fields and not record.garment_plan_id:
                vals['garment_plan_id'] = self.id
            if self.project_id and 'project_id' in record._fields and not record.project_id:
                vals['project_id'] = self.project_id.id
            if vals:
                record.sudo().write(vals)

    # ------------------------------------------------------------------
    # Stage document generation
    # ------------------------------------------------------------------
    def _garment_fabric_requirements(self):
        """Dyed fabric kg per (dyed fabric template, colour) for the whole order, from size consumption.

        :return: {(dyed_tmpl, colour_value): {'kg': float, 'pcs': float, 'role': str}}
        """
        self.ensure_one()
        Consumption = self.env['garment.size.consumption']
        result = {}
        # a line cut to 0 (a colour the buyer dropped) needs no fabric: leaving it in would keep a 0 kg
        # dyeing line for a colour that is no longer on the order
        for line in self.line_ids.filtered(lambda l: l.qty_pcs > 0):
            for fabric_tmpl, (kg_pc, role) in Consumption._garment_lookup(
                    line.product_id.product_tmpl_id, line.size_value_id).items():
                key = (fabric_tmpl, line.colour_value_id)
                entry = result.setdefault(key, {'kg': 0.0, 'pcs': 0.0, 'role': role})
                entry['kg'] += line.qty_pcs * kg_pc
                entry['pcs'] += line.qty_pcs
        return result

    def _garment_sync_yarn_tna(self):
        """The Yarn Procurement activity of the T&A runs from the earliest yarn date to the latest deadline.

        Read from the yarn lines (which follow the Yarn & Fabric Plan's dates), so what the planner types
        on the plan is what the T&A shows, without typing it twice.
        """
        for plan in self.filtered('project_id'):
            lines = plan.fabric_plan_ids.filtered(lambda f: f.state != 'cancel').yarn_line_ids
            starts = [d.date() for d in lines.mapped('procurement_date') if d]
            ends = [d for d in lines.mapped('deadline') if d]
            task = plan.project_id.task_ids.filtered(
                lambda t: t.is_tna_activity and t.tna_qty_source == 'yarn_kg').sorted('sequence')[:1]
            vals = {}
            if starts:
                vals['tna_planned_start'] = min(starts)
            if ends:
                vals['tna_planned_end'] = max(ends)
            if task and vals:
                task.write(vals)
            # and knitting runs from the Fabric Production Date to the Required Completion Date
            fabrics = plan.fabric_plan_ids.filtered(lambda f: f.state != 'cancel')
            knit_start = [d for d in fabrics.mapped('fabric_production_date') if d]
            knit_end = [d for d in fabrics.mapped('required_completion_date') if d]
            knitting = plan.project_id.task_ids.filtered(
                lambda t: t.is_tna_activity and t.tna_qty_source == 'grey_kg').sorted('sequence')[:1]
            vals = {}
            if knit_start:
                vals['tna_planned_start'] = min(knit_start)
            if knit_end:
                vals['tna_planned_end'] = max(knit_end)
            if knitting and vals:
                knitting.write(vals)

    def _garment_tna_quantities(self):
        """Quantities T&A activities can take as their required quantity."""
        self.ensure_one()
        dyed_kg = grey_kg = yarn_kg = 0.0
        Formula = self.env['garment.loss.formula']
        for (fabric_tmpl, _colour), data in self._garment_fabric_requirements().items():
            formula = Formula._garment_find(self.company_id, fabric_tmpl.garment_fabric_type_id)
            dyed_kg += data['kg']
            grey = formula.gross_up(data['kg'], 'dyeing')
            grey_kg += grey
            yarn_kg += formula.gross_up(grey, 'knitting')
        return {
            'order_pcs': self.qty_pcs,
            'order_dozen': self.qty_dozen,
            'dyed_kg': dyed_kg,
            'grey_kg': grey_kg,
            'yarn_kg': yarn_kg,
        }

    def action_print_pdf(self):
        """Plan status PDF from a button (client spec §36 p.23–25 report 1 and 8)."""
        self.ensure_one()
        return self.env.ref('dotbd_garment_planning.action_report_garment_plan').report_action(self)

    def action_print_tna_pdf(self):
        """Time & Action PDF from a button (client spec §15 p.11)."""
        self.ensure_one()
        return self.env.ref('dotbd_garment_planning.action_report_garment_tna').report_action(self)

    def action_reschedule_tna(self):
        for plan in self.filtered('project_id'):
            plan.project_id.task_ids._garment_schedule_tna(plan)
            plan._garment_sync_yarn_tna()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': _("T&A rescheduled"),
                'message': _("Will Start and Will End of the activities are recalculated from the current quantities. "
                             "Open the Time & Action tab."),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def action_generate_stage_plans(self):
        """Create draft dyeing, yarn & fabric and cutting plans and final BOM drafts from configuration."""
        for plan in self:
            if plan.state != 'running':
                raise UserError(_("Only running plans can generate stage plans."))
            requirements = plan._garment_fabric_requirements()
            if not requirements:
                raise UserError(_(
                    "No fabric consumption is configured for the garments of %(plan)s. "
                    "Add size-wise consumption on the garment product first.", plan=plan.name))
            if plan.dyeing_plan_ids.filtered(lambda d: d.state != 'cancel'):
                # re-run on a plan that already has its stages (a revision, or a corrected order):
                # re-size what is there rather than create a second set
                plan._garment_resync_stage_plans(requirements)
            else:
                plan._garment_create_dyeing_plan(requirements)
                plan._garment_create_fabric_plans()
            if not plan.cutting_plan_ids.filtered(lambda c: c.state != 'cancel'):
                self.env['garment.cutting.plan'].create({'plan_id': plan.id})._garment_generate_lines()
            for template in plan.line_ids.product_id.product_tmpl_id:
                if not plan.final_bom_ids.filtered(lambda b: b.product_tmpl_id == template and b.state != 'cancel'):
                    self.env['garment.final.bom'].create({'plan_id': plan.id, 'product_tmpl_id': template.id})
            links = [record._get_html_link() for records in (
                plan.fabric_plan_ids, plan.dyeing_plan_ids, plan.cutting_plan_ids, plan.final_bom_ids)
                for record in records.filtered(lambda r: r.state != 'cancel')]
            plan.message_post(body=Markup("%s<br/>%s") % (
                _("Stage plans ready (open the Yarn & Grey Fabric, Dyeing, Cutting and Final BOM tabs):"),
                Markup(", ").join(links)))
        # visible feedback: the work happens in the tabs, the header badges stay "Not Started" until work starts
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': _("Stage plans created"),
                'message': _("Yarn & fabric, dyeing and cutting plans and the final BOM are ready. "
                             "Open the Yarn & Grey Fabric, Dyeing, Cutting and Final BOM tabs."),
                'next': {'type': 'ir.actions.act_window_close'},   # reloads the record (onClose), keeps dialogs open
            },
        }

    def _garment_dyeing_line_values(self, requirements):
        """Dyeing line values keyed by (dyed variant, colour), one per fabric x colour.

        Shared by the first generation and by the re-sync a revision needs, so a revised order
        is sized by exactly the same rules as a new one.
        """
        self.ensure_one()
        role_order = {'main': 0, 'secondary': 1, 'other': 2}
        fabric_seq = {}
        values = {}
        for (fabric_tmpl, colour), data in sorted(
                requirements.items(),
                key=lambda item: (item[0][1].sequence, item[0][1].id, role_order.get(item[1]['role'], 3), item[0][0].id)):
            # DYE-04 "Fabric 1, Fabric 2...": numbered per colour, main fabric first
            fabric_seq[colour] = fabric_seq.get(colour, 0) + 1
            dyed = fabric_tmpl.product_variant_ids[:1]._garment_variant_for_colour(colour)
            if not dyed:
                raise UserError(_(
                    "Dyed fabric %(fabric)s has no variant for colour %(colour)s.",
                    fabric=fabric_tmpl.display_name, colour=colour.name))
            # keyed by fabric AND colour: a dyed fabric with no colour variants is one product for every
            # colour, and keyed by product alone each colour replaced the one before it, so only the
            # last colour of the order was planned
            values[(dyed, colour)] = {
                'colour_value_id': colour.id,
                'fabric_seq': fabric_seq[colour],
                'fabric_role': data['role'],
                'dyed_product_id': dyed.id,
                'qty_pcs': data['pcs'],
                'kg_per_dozen': data['kg'] / garment_calc.to_dozen(data['pcs']) if data['pcs'] else 0.0,
            }
        return values

    def _garment_create_dyeing_plan(self, requirements):
        self.ensure_one()
        return self.env['garment.dyeing.plan'].create({
            'plan_id': self.id,
            'line_ids': [fields.Command.create(vals)
                         for vals in self._garment_dyeing_line_values(requirements).values()],
        })

    def _garment_create_fabric_plans(self):
        """One yarn & grey fabric plan per grey fabric, sized from the dyeing plan's grey requirement.

        Safe to re-run: a grey fabric that already has a plan gets that plan re-sized, never a
        second one. That is what makes a revision update the plans it carried over instead of
        duplicating them.
        """
        self.ensure_one()
        dyeing_lines = self.dyeing_plan_ids.filtered(lambda d: d.state != 'cancel').line_ids
        plans = self.env['garment.fabric.plan']
        for grey in dyeing_lines.grey_product_id:
            grey_lines = dyeing_lines.filtered(lambda l: l.grey_product_id == grey)
            requirement = sum(grey_lines.mapped('grey_required_kg'))
            plan = self.fabric_plan_ids.filtered(
                lambda f: f.grey_product_id == grey and f.state != 'cancel')[:1]
            if plan:
                plan.fabric_requirement_kg = requirement + plan.extra_fabric_kg   # extra fabric stays
            else:
                plan = plans.create({
                    'plan_id': self.id,
                    'grey_product_id': grey.id,
                    'fabric_requirement_kg': requirement,
                })
            plan.action_generate_yarn_lines()
            plans |= plan
        return plans

    def _garment_resync_stage_plans(self, requirements=None):
        """Re-size the stage plans this plan already has to its own current quantities.

        Called when an order is re-planned: the revision carries the stage plans over, and without
        this they would still hold the quantities of the order as it was before the change.

        Only the *requirement* side is touched. Purchase orders, receipts, bags, rolls and anything
        else recording what physically happened are left exactly as they are: what was already
        bought stays bought, and the extra still to buy surfaces through Check Stock as usual.
        """
        self.ensure_one()
        requirements = requirements if requirements is not None else self._garment_fabric_requirements()
        if not requirements:
            return
        wanted = self._garment_dyeing_line_values(requirements)
        dyeing = self.dyeing_plan_ids.filtered(lambda d: d.state != 'cancel')[:1]
        if dyeing:
            commands = []
            kept = self.env['garment.dyeing.plan.line']
            for (dyed, colour), vals in wanted.items():
                line = (dyeing.line_ids - kept).filtered(
                    lambda l: l.dyed_product_id == dyed and l.colour_value_id == colour)[:1]
                kept |= line
                commands.append(fields.Command.update(line.id, vals) if line
                                else fields.Command.create(vals))
            for line in dyeing.line_ids - kept:
                # a colour the revision dropped goes, unless it was already ordered or has a BOM —
                # those record a commitment the revision does not undo
                if not (line.purchase_line_ids or line.bom_id):
                    commands.append(fields.Command.delete(line.id))
            dyeing.line_ids = commands
        self._garment_create_fabric_plans()
        self.cutting_plan_ids.filtered(lambda c: c.state != 'cancel')._garment_resync_lines()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_replan(self):
        """Supersede this plan and start a new revision on the same order (managers only)."""
        if not self.env.user.has_group('dotbd_garment_planning.group_garment_manager'):
            raise UserError(_("Only a Garment Planning Manager can re-plan an order."))
        new_plans = self.browse()
        for plan in self.filtered(lambda p: p.state in ('draft', 'running')):
            before = plan._garment_requirement_snapshot()   # taken before the stage plans move away
            plan.state = 'superseded'
            plan.flush_recordset(['state'])   # the unique index must see it before the new plan is inserted
            new_plan = plan.sale_order_id._garment_create_plan(revision=plan.revision + 1, project=plan.project_id)
            for documents in (plan.picking_ids, plan.purchase_order_ids):
                documents.sudo().write({'garment_plan_id': new_plan.id})
            for stage in ('fabric_plan_ids', 'dyeing_plan_ids', 'cutting_plan_ids', 'final_bom_ids'):
                plan[stage].filtered(lambda r: r.state not in ('cancel',)).write({'plan_id': new_plan.id})
            # what physically happened goes with the order too: yarn allotted to the knitter, yarn
            # returned, rolls, rejections and yarn moved between orders. Left behind, the revision's
            # "Yarn Allotted to Knitter" tab would miss every allotment made before the change.
            for model in ('garment.yarn.allocation', 'garment.yarn.return', 'garment.fabric.roll',
                          'garment.rejection', 'garment.yarn.reassignment'):
                self.env[model].sudo().search([('plan_id', '=', plan.id)]).write({'plan_id': new_plan.id})
            self.env['garment.yarn.reassignment'].sudo().search(
                [('target_plan_id', '=', plan.id)]).write({'target_plan_id': new_plan.id})
            # the carried plans still hold the old order's quantities — size them to the revision
            new_plan._garment_resync_stage_plans()
            # the revision re-schedules T&A from the template; the dates typed on the yarn & fabric
            # plans are what the planner agreed, so they win again
            new_plan._garment_sync_yarn_tna()
            changes = new_plan._garment_revision_message(plan, before, new_plan._garment_requirement_snapshot())
            # Each revision is a new plan with an empty chatter. Bring the earlier revisions' notes
            # along first, oldest first, so the plan in front of the user tells the whole story -
            # an increase followed by a decrease shows both, not only the last one.
            revision_subtype = self.env.ref('dotbd_garment_planning.mt_garment_revision')
            earlier = self.env['mail.message'].sudo().search([
                ('model', '=', 'garment.plan'), ('res_id', '=', plan.id),
                ('subtype_id', '=', revision_subtype.id)], order='id')
            for message in earlier:
                message.copy({'res_id': new_plan.id})
            new_plan.message_post(body=changes, subtype_xmlid='dotbd_garment_planning.mt_garment_revision')
            # the order is the one record that stays the same through every revision
            plan.sale_order_id.message_post(body=Markup("%s %s") % (
                _("Garment plan revised: %s.", new_plan._get_html_link()), changes))
            plan.message_post(body=Markup("%s<br/>%s") % (
                _("Superseded by %(plan)s (revision %(rev)s).",
                  plan=new_plan._get_html_link(), rev=new_plan.revision), changes))
            new_plans |= new_plan
        return new_plans._garment_open_form()

    def _garment_requirement_snapshot(self):
        """What the order asks for and what that needs, at this moment — for the revision's record."""
        self.ensure_one()
        snap = {'lines': {}, 'fabric': {}, 'yarn': {}, 'dyeing': {}}
        for line in self.line_ids:
            snap['lines'][line.product_id] = snap['lines'].get(line.product_id, 0.0) + line.qty_pcs
        for fabric in self.fabric_plan_ids.filtered(lambda f: f.state != 'cancel'):
            snap['fabric'][fabric.grey_product_id] = fabric.fabric_requirement_kg
            for yarn in fabric.yarn_line_ids:
                key = (fabric.grey_product_id, yarn.product_id)
                snap['yarn'][key] = (yarn.required_kg, yarn.bags)
        for line in self.dyeing_plan_ids.filtered(lambda d: d.state != 'cancel').line_ids:
            key = (line.dyed_product_id, line.colour_value_id)
            snap['dyeing'][key] = snap['dyeing'].get(key, 0.0) + line.qty_pcs
        return snap

    def _garment_revision_message(self, previous, before, after):
        """Chatter record of what a revision changed: the order, then the requirement that follows it.

        Without it the revision only says it was created, and nobody can see afterwards that 360 pieces
        became 600, or that the cotton went from 7 bags to 10 — which is the first thing a merchandiser
        is asked when the yarn doesn't match the order.
        """
        self.ensure_one()

        def kg(value):
            return f"{value:,.2f} kg"

        def label(product):
            # the internal reference is noise in a message people read; colour and size stay
            return product.with_context(display_default_code=False).display_name

        order_rows, need_rows = [], []
        for product in sorted(set(before['lines']) | set(after['lines']), key=lambda p: p.display_name):
            old, new = before['lines'].get(product, 0.0), after['lines'].get(product, 0.0)
            if abs(old - new) < 0.001:
                continue
            if not old:
                order_rows.append(_("%(item)s: added, %(new).0f pcs", item=label(product), new=new))
            elif not new:
                order_rows.append(_("%(item)s: %(old).0f → 0 pcs (dropped)", item=label(product), old=old))
            else:
                order_rows.append(_("%(item)s: %(old).0f → %(new).0f pcs",
                                    item=label(product), old=old, new=new))
        old_total, new_total = sum(before['lines'].values()), sum(after['lines'].values())
        for grey in sorted(set(before['fabric']) | set(after['fabric']), key=lambda p: p.display_name):
            old, new = before['fabric'].get(grey, 0.0), after['fabric'].get(grey, 0.0)
            if abs(old - new) >= 0.005:
                need_rows.append(_("%(fabric)s: %(old)s → %(new)s",
                                   fabric=label(grey), old=kg(old), new=kg(new)))
        for key in sorted(set(before['yarn']) | set(after['yarn']), key=lambda k: k[1].display_name):
            (old_kg, old_bags), (new_kg, new_bags) = before['yarn'].get(key, (0.0, 0)), after['yarn'].get(key, (0.0, 0))
            if abs(old_kg - new_kg) < 0.005 and old_bags == new_bags:
                continue
            if old_bags or new_bags:
                need_rows.append(_("%(yarn)s: %(old)s → %(new)s (%(ob)s → %(nb)s bags)",
                                   yarn=label(key[1]), old=kg(old_kg), new=kg(new_kg),
                                   ob=old_bags, nb=new_bags))
            else:
                need_rows.append(_("%(yarn)s: %(old)s → %(new)s",
                                   yarn=label(key[1]), old=kg(old_kg), new=kg(new_kg)))
        for dyed, colour in sorted(set(after['dyeing']) - set(before['dyeing']),
                                   key=lambda k: (k[0].display_name, k[1].name or '')):
            name = label(dyed)
            if colour and colour.name not in name:      # a fabric with colour variants already names it
                name = "%s (%s)" % (name, colour.name)
            need_rows.append(_("Dyeing: %s added", name))

        def block(title, rows):
            if not rows:
                return Markup("")
            return Markup("<p><b>%s</b></p><ul>%s</ul>") % (
                title, Markup("").join(Markup("<li>%s</li>") % row for row in rows))

        head = Markup("<p><b>%s</b></p>") % _(
            "Revision %(rev)s replaces %(old)s — order %(was).0f → %(now).0f pcs.",
            rev=self.revision, old=previous.name, was=old_total, now=new_total)
        if not order_rows and not need_rows:
            return head + Markup("<p>%s</p>") % _("No quantity changed; the requirement is the same.")
        return (head + block(_("Order changed"), order_rows)
                + block(_("Requirement recalculated"), need_rows)
                + Markup("<p><i>%s</i></p>") % _(
                    "Purchase orders already placed were not changed. On the Yarn & Fabric Plan, Create RFQs "
                    "buys only the extra yarn and Knit Extra Fabric orders only the extra fabric."))

    def action_cancel(self):
        self.filtered(lambda p: p.state in ('draft', 'running')).write({'state': 'cancel'})

    def action_done(self):
        self.filtered(lambda p: p.state == 'running').write({'state': 'done'})

    def action_reopen(self):
        """Put a closed or cancelled plan back to Running (managers only).

        Closing a plan is a click away, and people close them by mistake; nothing is deleted when a plan is
        closed, so reopening simply lets the order continue where it stopped.
        """
        if not self.env.user.has_group('dotbd_garment_planning.group_garment_manager'):
            raise UserError(_("Only a Garment Planning Manager can reopen a plan."))
        for plan in self:
            if plan.state not in ('done', 'cancel'):
                raise UserError(_("%s is not closed.", plan.name))
            if plan.sale_order_id.state == 'cancel':
                raise UserError(_(
                    "The sales order %s is cancelled, so its plan cannot be reopened. Confirm the order again "
                    "or re-plan it.", plan.sale_order_id.name))
            other = self.search([('sale_order_id', '=', plan.sale_order_id.id), ('id', '!=', plan.id),
                                 ('state', 'in', ('draft', 'running'))], limit=1)
            if other:
                raise UserError(_(
                    "%(order)s already has an open plan (%(plan)s). Close that one first, or use Re-plan.",
                    order=plan.sale_order_id.name, plan=other.name))
            plan.state = 'running'
            plan.message_post(body=_("Plan reopened by %s.", self.env.user.name))
        return True

    def _garment_open_form(self):
        if len(self) != 1:
            return {
                'type': 'ir.actions.act_window', 'res_model': 'garment.plan', 'name': _('Garment Plans'),
                'view_mode': 'list,form', 'domain': [('id', 'in', self.ids)],
            }
        return {'type': 'ir.actions.act_window', 'res_model': 'garment.plan', 'res_id': self.id, 'view_mode': 'form'}

    def _garment_action(self, model, records, name):
        action = {
            'type': 'ir.actions.act_window', 'res_model': model, 'name': name,
            'domain': [('id', 'in', records.ids)], 'view_mode': 'list,form',
            'context': {'create': False},
        }
        if len(records) == 1:
            action.update(view_mode='form', res_id=records.id)
        return action

    def action_view_productions(self):
        return self._garment_action('mrp.production', self.production_ids, _('Production Orders'))

    def _garment_live_action(self, model, name):
        """A list that follows the plan, not a fixed set of records.

        A list opened on a fixed set of ids goes stale the moment a part delivery creates its backorder:
        coming back to it through the breadcrumb, the new transfer is not there and the storekeeper
        cannot find the delivery still to come.
        """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': model, 'name': name,
            'domain': [('garment_plan_id', '=', self.id)], 'view_mode': 'list,form',
            'context': {'create': False},
        }

    def action_view_purchases(self):
        return self._garment_live_action('purchase.order', _('Purchase Orders'))

    def action_view_pickings(self):
        return self._garment_live_action('stock.picking', _('Transfers'))

    def action_view_tasks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'project.task', 'name': _('Time & Action'),
            'domain': [('project_id', '=', self.project_id.id)],
            'view_mode': 'list,gantt,form',
            'views': [(self.env.ref('dotbd_garment_planning.project_task_view_list_tna').id, 'list'),
                      (False, 'gantt'), (False, 'form')],
            'context': {'default_project_id': self.project_id.id},
        }

    def action_view_project(self):
        self.ensure_one()
        return self.project_id.action_view_tasks() if self.project_id else False

    def action_view_profitability(self):
        """Standard project dashboard: profitability panel of the order project (AD-13)."""
        self.ensure_one()
        if not self.project_id:
            raise UserError(_("This plan has no order project."))
        action = self.project_id.project_update_all_action()
        action['context'] = {'active_id': self.project_id.id, 'default_project_id': self.project_id.id}
        action['domain'] = [('project_id', '=', self.project_id.id)]
        return action

    def action_view_sale_order(self):
        return self._garment_action('sale.order', self.sale_order_id, _('Sales Order'))


class GarmentPlanLine(models.Model):
    _name = 'garment.plan.line'
    _description = 'Garment Plan Line'
    _order = 'plan_id, colour_value_id, size_value_id, id'

    plan_id = fields.Many2one('garment.plan', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='plan_id.company_id', store=True)
    plan_state = fields.Selection(related='plan_id.state', store=True, string='Plan Status')
    sale_order_id = fields.Many2one(related='plan_id.sale_order_id', store=True, string='Sales Order')
    partner_id = fields.Many2one(related='plan_id.partner_id', store=True, string='Customer')
    current_stage = fields.Selection(related='plan_id.current_stage', store=True, string='Current Stage')
    planned_completion_date = fields.Date(related='plan_id.planned_completion_date', string='Planned Completion')
    actual_completion_date = fields.Date(related='plan_id.actual_completion_date', string='Actual Completion')
    delay_days = fields.Integer(related='plan_id.delay_days', string='Delay (days)')
    sale_line_id = fields.Many2one('sale.order.line', 'Sales Order Line', readonly=True)
    product_id = fields.Many2one('product.product', 'Variant', required=True, readonly=True)
    colour_value_id = fields.Many2one('product.attribute.value', 'Colour', compute='_compute_attributes', store=True)
    size_value_id = fields.Many2one('product.attribute.value', 'Size', compute='_compute_attributes', store=True)
    qty_pcs = fields.Float('Pieces', digits='Product Unit', readonly=True)
    gsm = fields.Float(related='sale_line_id.garment_gsm', store=True, string='GSM')
    qty_dozen = fields.Float('Dozens', compute='_compute_qty_dozen', store=True)
    production_id = fields.Many2one('mrp.production', 'Production Order', readonly=True)
    qty_cut = fields.Float('Cut (good)', compute='_compute_quantities', digits='Product Unit')
    qty_produced = fields.Float('Produced', compute='_compute_quantities', digits='Product Unit')
    qty_embroidered = fields.Float('Embroidered / Printed', compute='_compute_quantities', digits='Product Unit')
    qty_packed = fields.Float('Packed', compute='_compute_quantities', digits='Product Unit')
    qty_delivered = fields.Float(related='sale_line_id.qty_delivered', string='Delivered')
    qty_balance = fields.Float('Balance to Deliver', compute='_compute_quantities', digits='Product Unit')
    # client, 27 October: what packing can really take - finished, in the store and in no carton yet
    qty_ready = fields.Float(
        'Ready to Pack', compute='_compute_quantities', digits='Product Unit',
        help="Garments produced for this line that are in the store and not in a carton yet.")

    @api.depends('product_id', 'plan_id.name')
    def _compute_display_name(self):
        for line in self:
            line.display_name = line.product_id.display_name or line.plan_id.name or ''

    @api.depends('product_id', 'plan_id.company_id.garment_colour_attribute_id',
                 'plan_id.company_id.garment_size_attribute_id')
    def _compute_attributes(self):
        for line in self:
            company = line.plan_id.company_id or self.env.company
            line.colour_value_id = line.product_id._garment_attribute_value(company.garment_colour_attribute_id)
            line.size_value_id = line.product_id._garment_attribute_value(company.garment_size_attribute_id)

    @api.depends('qty_pcs')
    def _compute_qty_dozen(self):
        for line in self:
            line.qty_dozen = garment_calc.to_dozen(line.qty_pcs)

    @api.depends('production_id.qty_produced', 'plan_id.production_ids.qty_produced', 'qty_pcs',
                 'sale_line_id.qty_delivered')
    def _compute_quantities(self):
        cutting_lines = self.env['garment.cutting.plan.line'].search([
            ('plan_line_id', 'in', self.ids), ('cutting_plan_id.state', '!=', 'cancel')])
        embroidery_lines = self.env['garment.embroidery.plan.line'].search([
            ('plan_line_id', 'in', self.ids), ('embroidery_plan_id.state', '!=', 'cancel')])
        carton_lines = self.env['garment.packing.carton.line'].search([
            ('plan_line_id', 'in', self.ids), ('packing_plan_id.state', '!=', 'cancel')])
        for line in self:
            productions = line.plan_id.production_ids.filtered(
                lambda p: p.sale_line_id == line.sale_line_id and p.state != 'cancel'
            ) if line.sale_line_id else line.production_id
            line.qty_produced = sum(productions.mapped('qty_produced'))
            line.qty_cut = sum(cutting_lines.filtered(lambda c: c.plan_line_id == line).mapped('good_qty'))
            line.qty_embroidered = sum(
                embroidery_lines.filtered(lambda e: e.plan_line_id == line).mapped('qty_received'))
            line.qty_packed = sum(carton_lines.filtered(lambda c: c.plan_line_id == line).mapped('qty_pieces'))
            line.qty_balance = max(line.qty_pcs - line.qty_delivered, 0.0)
            warehouse = self.env['stock.warehouse'].search(
                [('company_id', '=', (line.plan_id.company_id or self.env.company).id)], limit=1)
            on_hand = line.product_id.with_context(warehouse_id=warehouse.id).qty_available \
                if line.product_id and warehouse else 0.0
            line.qty_ready = max(min(line.qty_produced - line.qty_packed, on_hand), 0.0)
