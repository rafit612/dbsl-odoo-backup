from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round

from . import garment_calc

BOM_BASE_QTY = 100.0


def bom_demand_qty(per_base_qty, finished_qty, uom, env):
    """How much of a component a BOM written per BOM_BASE_QTY will really ask for.

    Two roundings sit between a plan and a transfer: the BOM keeps the unit's decimals (94.7368 becomes
    94.74 per 100 kg), and Odoo rounds each component demand **up** at the unit's precision. Buying the
    raw requirement therefore leaves the resupply short by a hundredth and it can never be reserved
    (seen on a live database, 18 September 2026). Whoever buys must cover this number.
    """
    digits = env['decimal.precision'].precision_get('Product Unit of Measure')
    per_base = float_round(per_base_qty, precision_digits=digits)
    return float_round(per_base * finished_qty / BOM_BASE_QTY,
                       precision_rounding=uom.rounding or 0.01, rounding_method='UP')


class GarmentStageMixin(models.AbstractModel):
    """Shared behaviour of the stage plans: sequence, company, locks after approval (PLN-04/05)."""
    _name = 'garment.stage.mixin'
    _description = 'Garment Stage Plan'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True

    _garment_sequence_code = None
    _garment_editable_states = ('draft',)
    _garment_locked_fields = ()
    _garment_report_xmlid = None      # PDF offered by the document's own button (client spec §11, §21, §26, §31)

    name = fields.Char(required=True, copy=False, readonly=True, default=lambda self: _('New'), tracking=True)
    plan_id = fields.Many2one('garment.plan', 'Garment Plan', required=True, ondelete='cascade', index=True,
                              check_company=True, tracking=True)
    # A real field, not related: `plan_id` is filtered by company (check_company), so a company taken *from*
    # that same plan leaves the Garment Plan list empty on a new document. It defaults to the user's company and
    # follows the plan once one is chosen.
    company_id = fields.Many2one('res.company', 'Company', required=True, index=True,
                                 default=lambda self: self.env.company,
                                 compute='_compute_company_id', store=True, readonly=False, precompute=True)
    sale_order_id = fields.Many2one(related='plan_id.sale_order_id', store=True, string='Sales Order')
    partner_id = fields.Many2one(related='plan_id.partner_id', store=True, string='Customer')
    project_id = fields.Many2one(related='plan_id.project_id', string='Order Project')
    can_edit_locked = fields.Boolean(compute='_compute_can_edit_locked')
    # Audit trail (client spec point 71): who approved, when, and why a quantity was changed
    approved_by_id = fields.Many2one('res.users', 'Approved by', readonly=True, copy=False, tracking=True)
    approved_date = fields.Datetime('Approved on', readonly=True, copy=False)
    change_reason = fields.Char('Reason for the last change', tracking=True,
                                help="Why a quantity or a date was changed after approval; kept in the chatter.")

    @api.depends('plan_id')
    def _compute_company_id(self):
        for record in self:
            record.company_id = record.plan_id.company_id or record.company_id or self.env.company

    def action_print_pdf(self):
        """The PDF of this document, from a button — users do not have to find Odoo's Print menu."""
        self.ensure_one()
        return self.env.ref(self._garment_report_xmlid).report_action(self)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New') and self._garment_sequence_code:
                vals['name'] = self.env['ir.sequence'].next_by_code(self._garment_sequence_code) or _('New')
        return super().create(vals_list)

    @api.depends('state')
    @api.depends_context('uid')
    def _compute_can_edit_locked(self):
        is_manager = self.env.user.has_group('dotbd_garment_planning.group_garment_manager')
        for record in self:
            record.can_edit_locked = is_manager or record.state in self._garment_editable_states

    _garment_approved_states = ('approved', 'released')

    def write(self, vals):
        if set(vals) & set(self._garment_locked_fields):
            self._garment_check_unlocked()
        if vals.get('state') in self._garment_approved_states and 'approved_by_id' not in vals:
            vals = dict(vals, approved_by_id=self.env.uid, approved_date=fields.Datetime.now())
        return super().write(vals)

    def _garment_check_unlocked(self):
        if self.env.su or self.env.user.has_group('dotbd_garment_planning.group_garment_manager'):
            return
        locked = self.filtered(lambda r: r.state not in self._garment_editable_states)
        if locked:
            raise UserError(_(
                "%(records)s is approved; planning quantities can only be changed by a Garment Planning Manager.",
                records=', '.join(locked.mapped('name'))))

    @api.model
    def _garment_notify(self, title, message, notification_type='success'):
        """Visible feedback for buttons whose result is not obvious on screen; `act_window_close` as next
        reloads the record (onClose) and keeps an x2many dialog open."""
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': notification_type,
                'title': title,
                'message': message,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def _garment_require_manager(self):
        if not self.env.user.has_group('dotbd_garment_planning.group_garment_manager'):
            raise UserError(_("Only a Garment Planning Manager can approve."))

    @api.model
    def _garment_po_qty(self, purchase_lines, product):
        uom = product.uom_id
        return sum(l.product_uom_id._compute_quantity(l.product_qty, uom, round=False) for l in purchase_lines if l.state != 'cancel')

    @api.model
    def _garment_po_received(self, purchase_lines, product):
        uom = product.uom_id
        return sum(l.product_uom_id._compute_quantity(l.qty_received, uom, round=False) for l in purchase_lines if l.state != 'cancel')

    @api.model
    def _garment_sent_moves(self, purchase_lines):
        """Done resupply moves that sent components to the subcontractor for these PO lines."""
        productions = purchase_lines.move_ids.move_orig_ids.production_id
        return productions.move_raw_ids.move_orig_ids.filtered(lambda m: m.state == 'done')

    @api.model
    def _garment_receipt_moves(self, purchase_lines):
        return purchase_lines.move_ids.filtered(lambda m: m.state == 'done')

    def _garment_default_vendor(self, product):
        seller = product._select_seller(quantity=0.0, uom_id=product.uom_id)
        return seller.partner_id

    def _garment_purchase_price(self, product, vendor, qty):
        seller = product._select_seller(partner_id=vendor, quantity=qty, uom_id=product.uom_id)
        return seller.price if seller else 0.0


class GarmentFabricPlan(models.Model):
    _name = 'garment.fabric.plan'
    _description = 'Yarn & Grey Fabric Plan'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.fabric.plan'
    _garment_report_xmlid = 'dotbd_garment_planning.action_report_garment_fabric_planning'
    _garment_editable_states = ('draft', 'submitted')
    _garment_locked_fields = ('grey_product_id', 'fabric_requirement_kg', 'is_subcontracted', 'knitter_id')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('po_created', 'PO Created'),
        ('yarn_received', 'Yarn Received'),
        ('fabric_ready', 'Fabric Ready'),
        ('done', 'Completed'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    grey_product_id = fields.Many2one(
        'product.product', 'Grey Fabric', required=True, check_company=True,
        domain=[('garment_item_type', '=', 'grey_fabric')], tracking=True)
    fabric_type_id = fields.Many2one(related='grey_product_id.garment_fabric_type_id', string='Fabric Type')
    uom_id = fields.Many2one(related='grey_product_id.uom_id', string='Unit')
    fabric_requirement_kg = fields.Float('Fabric Requirement', tracking=True)
    loss_formula_id = fields.Many2one('garment.loss.formula', 'Loss Formula', compute='_compute_loss_formula',
                                      store=True, readonly=False, check_company=True)
    knitting_loss_pct = fields.Float('Knitting Loss (%)', compute='_compute_knitting_loss_pct', store=True,
                                    help="Wastage rule used for this knitter and fabric; the Wastage Analysis "
                                         "compares the actual loss with it.")
    yarn_required_kg = fields.Float('Yarn Required', compute='_compute_yarn_totals', digits=(12, 2))
    planning_date = fields.Date(default=fields.Date.context_today)
    yarn_procurement_date = fields.Date('Yarn Procurement Date')
    procurement_deadline = fields.Date('Procurement Deadline')
    fabric_production_date = fields.Date('Fabric Production Date')
    required_completion_date = fields.Date('Required Completion Date')
    is_subcontracted = fields.Boolean('Subcontract Knitting', tracking=True)
    knitter_id = fields.Many2one('res.partner', 'Knitter', tracking=True,
                                 domain=[('garment_vendor_role', 'in', ('knitter', False))])
    bom_id = fields.Many2one('mrp.bom', 'Fabric BOM', readonly=True, copy=False)
    production_id = fields.Many2one('mrp.production', 'Knitting Order (in-house)', readonly=True, copy=False)
    purchase_order_ids = fields.One2many('purchase.order', 'garment_fabric_plan_id', 'Purchase Orders')
    purchase_count = fields.Integer(compute='_compute_tracking')
    has_yarn_to_order = fields.Boolean(
        compute='_compute_has_yarn_to_order',
        help="Some yarn line still needs a purchase: shows the Create RFQs button.")
    knitting_started = fields.Boolean(
        compute='_compute_knitting_started',
        help="A knitting order or knitter purchase order exists: hides Generate Fabric BOM and Start Knitting.")
    yarn_line_ids = fields.One2many('garment.fabric.plan.yarn', 'fabric_plan_id', 'Yarn Lines', copy=True)
    qty_sent = fields.Float('Yarn Sent to Knitter', compute='_compute_tracking', digits=(12, 2))
    qty_expected = fields.Float('Fabric Expected', compute='_compute_tracking', digits=(12, 2))
    qty_received = fields.Float('Fabric Received', compute='_compute_tracking', digits=(12, 2))
    qty_balance = fields.Float('Balance', compute='_compute_tracking', digits=(12, 2))
    dispatch_date = fields.Date('Yarn Dispatch Date', compute='_compute_tracking')
    expected_return_date = fields.Date('Expected Return', compute='_compute_tracking')
    actual_receipt_date = fields.Date('Actual Receipt', compute='_compute_tracking')
    rejected_qty = fields.Float('Rejected', digits=(12, 2), tracking=True)
    wastage_qty = fields.Float('Wastage', digits=(12, 2), tracking=True)
    bag_ids = fields.One2many('garment.yarn.bag', 'fabric_plan_id', 'Bag Register')
    bag_count = fields.Integer(compute='_compute_yarn_documents')
    bag_actual_kg = fields.Float('Bags Weighed', compute='_compute_yarn_documents', digits=(12, 2),
                                 help="Total actual weight of the bags already weighed.")
    bag_variance_kg = fields.Float('Bag Difference', compute='_compute_yarn_documents', digits=(12, 2))
    roll_ids = fields.One2many('garment.fabric.roll', 'fabric_plan_id', 'Grey Fabric Rolls',
                               domain=[('stage', '=', 'grey')])
    roll_count = fields.Integer(compute='_compute_rolls')
    roll_net_kg = fields.Float('Rolls Weighed', compute='_compute_rolls', digits=(12, 2))
    roll_passed_kg = fields.Float('Rolls Approved', compute='_compute_rolls', digits=(12, 2))
    roll_rejected_kg = fields.Float('Rolls Rejected', compute='_compute_rolls', digits=(12, 2))
    allocation_ids = fields.One2many('garment.yarn.allocation', 'fabric_plan_id', 'Yarn Allocations')
    allocation_count = fields.Integer(compute='_compute_yarn_documents')
    yarn_return_ids = fields.One2many('garment.yarn.return', 'fabric_plan_id', 'Yarn Returns')
    yarn_return_count = fields.Integer(compute='_compute_yarn_documents')
    yarn_returned_kg = fields.Float('Yarn Returned', compute='_compute_yarn_documents', digits=(12, 2))

    @api.depends('grey_product_id', 'plan_id.company_id')
    def _compute_loss_formula(self):
        Formula = self.env['garment.loss.formula']
        for plan in self:
            if not plan.loss_formula_id:
                plan.loss_formula_id = Formula._garment_find(
                    plan.plan_id.company_id or self.env.company, plan.grey_product_id.garment_fabric_type_id)

    @api.depends('yarn_line_ids.procure_qty', 'yarn_line_ids.purchase_line_ids.state')
    def _compute_has_yarn_to_order(self):
        for plan in self:
            plan.has_yarn_to_order = any(
                not line.purchase_line_ids.filtered(lambda p: p.state != 'cancel')
                and line.product_id.uom_id.compare(line.procure_qty, 0) > 0
                for line in plan.yarn_line_ids)

    @api.depends('production_id.state', 'purchase_order_ids.state', 'purchase_order_ids.garment_stage')
    def _compute_knitting_started(self):
        for plan in self:
            plan.knitting_started = bool(
                (plan.production_id and plan.production_id.state != 'cancel')
                or plan.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting' and po.state != 'cancel'))

    @api.depends('loss_formula_id', 'grey_product_id', 'knitter_id', 'fabric_type_id')
    def _compute_knitting_loss_pct(self):
        """Wastage rule for this knitter and fabric, else the loss formula (client spec point 67)."""
        for plan in self:
            plan.knitting_loss_pct = plan.loss_formula_id.garment_loss_pct(
                'knitting', fabric_type=plan.fabric_type_id, partner=plan.knitter_id,
                product_tmpl=plan.grey_product_id.product_tmpl_id)

    @api.depends('yarn_line_ids.required_kg')
    def _compute_yarn_totals(self):
        for plan in self:
            plan.yarn_required_kg = sum(plan.yarn_line_ids.mapped('required_kg'))

    @api.depends('purchase_order_ids.order_line.qty_received', 'purchase_order_ids.state',
                 'production_id.qty_produced', 'rejected_qty', 'fabric_requirement_kg')
    def _compute_tracking(self):
        for plan in self:
            plan.purchase_count = len(plan.purchase_order_ids)
            product = plan.grey_product_id
            knit_lines = plan.purchase_order_ids.filtered(
                lambda po: po.garment_stage == 'knitting').order_line.filtered(lambda l: l.product_id == product)
            sent_moves = self._garment_sent_moves(knit_lines)
            receipt_moves = self._garment_receipt_moves(knit_lines)
            if plan.production_id:
                production = plan.production_id
                plan.qty_expected = production.product_uom_id._compute_quantity(production.product_qty, product.uom_id, round=False)
                plan.qty_received = production.qty_produced
                sent_moves = production.move_raw_ids.filtered(lambda m: m.state == 'done')
                receipt_moves = production.move_finished_ids.filtered(lambda m: m.state == 'done')
            else:
                plan.qty_expected = self._garment_po_qty(knit_lines, product)
                plan.qty_received = self._garment_po_received(knit_lines, product)
            plan.qty_sent = sum(m.product_uom._compute_quantity(m.quantity, m.product_id.uom_id, round=False) for m in sent_moves)
            plan.qty_balance = max(plan.qty_expected - plan.qty_received - plan.rejected_qty, 0.0)
            plan.dispatch_date = max(sent_moves.mapped('date')).date() if sent_moves else False
            plan.actual_receipt_date = max(receipt_moves.mapped('date')).date() if receipt_moves else False
            planned = knit_lines.mapped('date_planned')
            plan.expected_return_date = max(planned).date() if planned else (
                plan.production_id.date_finished.date() if plan.production_id.date_finished else False)

    def write(self, vals):
        res = super().write(vals)
        if 'rejected_qty' in vals:
            self._garment_update_progress_state()   # a rejection can complete the receipt
        return res

    @api.constrains('rejected_qty', 'wastage_qty', 'fabric_requirement_kg')
    def _check_quantities(self):
        for plan in self:
            if plan.rejected_qty < 0 or plan.wastage_qty < 0 or plan.fabric_requirement_kg < 0:
                raise ValidationError(_("Quantities cannot be negative."))

    # ------------------------------------------------------------------
    # Calculations
    # ------------------------------------------------------------------
    def action_generate_yarn_lines(self):
        """Yarn lines from the grey fabric's yarn composition (YRN-02):
        yarn kg = requirement grossed up by knitting loss, split by share."""
        for plan in self:
            plan._garment_check_unlocked()
            composition = plan.grey_product_id.product_tmpl_id.garment_yarn_composition_ids
            if not composition:
                raise UserError(_("Grey fabric %s has no yarn composition.", plan.grey_product_id.display_name))
            yarn_total = plan.loss_formula_id.gross_up(
                plan.fabric_requirement_kg, 'knitting', fabric_type=plan.fabric_type_id,
                partner=plan.knitter_id, product_tmpl=plan.grey_product_id.product_tmpl_id)
            qty_dozen = plan.plan_id.qty_dozen
            plan.yarn_line_ids.filtered(lambda l: not l.purchase_line_ids).unlink()
            values = []
            for comp in composition:
                if plan.yarn_line_ids.filtered(lambda l: l.product_id == comp.product_id):
                    continue
                share_kg = yarn_total * comp.share_pct / 100.0
                values.append(fields.Command.create({
                    'product_id': comp.product_id.id,
                    'share_pct': comp.share_pct,
                    'qty_dozen': qty_dozen,
                    'kg_per_dozen': share_kg / qty_dozen if qty_dozen else 0.0,
                    'vendor_id': self._garment_default_vendor(comp.product_id).id,
                    'procurement_date': plan.yarn_procurement_date,
                    'deadline': plan.procurement_deadline,
                }))
            plan.yarn_line_ids = values
        return True

    def action_check_stock(self):
        """YRN-04: snapshot free stock per yarn; procurement quantity = required - free."""
        for plan in self:
            warehouse = plan.sale_order_id.warehouse_id
            for line in plan.yarn_line_ids:
                product = line.product_id.with_context(warehouse_id=warehouse.id) if warehouse else line.product_id
                line.stock_available_kg = max(product.free_qty, 0.0)
        lines = self.yarn_line_ids
        # notification text is escaped: separate yarns with " · " rather than line breaks;
        # env._ because _() cannot find the language inside a generator expression
        return self._garment_notify(_("Stock checked"), " · ".join(
            self.env._("%(yarn)s: required %(req).2f kg, free stock %(free).2f kg, buy %(buy).2f kg",
                       yarn=line.product_id.name, req=line.required_kg, free=line.stock_available_kg, buy=line.procure_qty)
            for line in lines) or _("No yarn lines."))

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def action_submit(self):
        for plan in self:
            if plan.state != 'draft':
                continue
            if not plan.yarn_line_ids:
                raise UserError(_("Add yarn lines before submitting %s.", plan.name))
            plan.state = 'submitted'

    def action_approve(self):
        self._garment_require_manager()
        orders = self.env['purchase.order']
        auto_rfq = False
        for plan in self.filtered(lambda p: p.state == 'submitted'):
            plan.state = 'approved'
            if plan.company_id.garment_auto_rfq_on_approval:
                auto_rfq = True
                plan.action_check_stock()
                plan_orders = plan._garment_create_rfqs()
                if plan.company_id.garment_auto_confirm_yarn_po:
                    plan_orders.button_confirm()
                orders |= plan_orders
        if orders:
            message = _("RFQs created: %s. Open them with the Purchases button.", ", ".join(orders.mapped('name')))
        elif auto_rfq:
            message = _("Free stock covers all yarn: nothing to buy.")
        else:
            message = _("Press Create RFQs when you are ready to buy the yarn.")
        return self._garment_notify(_("Approved"), message)

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda p: p.state in ('submitted', 'approved')).write({'state': 'draft'})

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_done(self):
        self.filtered(lambda p: p.state != 'cancel').write({'state': 'done'})

    def action_create_rfq(self):
        orders = self._garment_create_rfqs()
        if not orders:
            return self._garment_notify(_("No RFQs needed"), _("Every yarn line is already ordered or covered by stock."),
                                        notification_type='info')
        return self._garment_notify(_("RFQs created"), _("%s. Open them with the Purchases button.",
                                                        ", ".join(orders.mapped('name'))))

    def _garment_create_rfqs(self):
        """YRN-05: one RFQ per vendor for the yarn still to procure, with plan / SO references."""
        purchase_orders = self.env['purchase.order']
        for plan in self:
            if plan.state not in ('approved', 'po_created', 'yarn_received'):
                raise UserError(_("Approve %s before creating RFQs.", plan.name))
            lines = plan.yarn_line_ids.filtered(
                lambda l: not l.purchase_line_ids.filtered(lambda p: p.state != 'cancel')
                and l.product_id.uom_id.compare(l.procure_qty, 0) > 0)
            missing_vendor = lines.filtered(lambda l: not l.vendor_id)
            if missing_vendor:
                raise UserError(_("Set a vendor on yarn lines: %s", ', '.join(missing_vendor.product_id.mapped('display_name'))))
            by_vendor = defaultdict(lambda: self.env['garment.fabric.plan.yarn'])
            for line in lines:
                by_vendor[line.vendor_id] |= line
            for vendor, vendor_lines in by_vendor.items():
                order = self.env['purchase.order'].create(plan.plan_id._garment_link_document({
                    'partner_id': vendor.id,
                    'company_id': plan.company_id.id,
                    'origin': "%s / %s / %s" % (plan.plan_id.name, plan.sale_order_id.name, plan.name),
                    'garment_stage': 'yarn',
                    'garment_fabric_plan_id': plan.id,
                    'order_line': [fields.Command.create({
                        'product_id': line.product_id.id,
                        'product_qty': line.procure_qty,
                        'product_uom_id': line.product_id.uom_id.id,
                        'price_unit': self._garment_purchase_price(line.product_id, vendor, line.procure_qty),
                        # date_planned is when the yarn must ARRIVE (Odoo's expected date), not when it is ordered
                        'date_planned': fields.Datetime.to_datetime(line.deadline or plan.procurement_deadline)
                                        or line.procurement_date or fields.Datetime.now(),
                        'garment_yarn_line_id': line.id,
                    }) for line in vendor_lines],
                }))
                purchase_orders |= order
            if lines and plan.state == 'approved':
                plan.state = 'po_created'
        return purchase_orders

    def action_generate_fabric_bom(self):
        """YRN-06: grey fabric BOM with yarn components per kg (share grossed up by knitting loss)."""
        # BOMs are created by the plan workflow (group-checked buttons), not by hand: sudo, so a
        # planner without Manufacturing Administrator rights can generate them.
        Bom = self.env['mrp.bom'].sudo()
        for plan in self:
            if not plan.yarn_line_ids:
                raise UserError(_("Add yarn lines before generating the fabric BOM."))
            if plan.is_subcontracted and not plan.knitter_id:
                raise UserError(_("Choose the knitter for subcontracted knitting."))
            product = plan.grey_product_id
            per_unit = plan.loss_formula_id.gross_up(
                1.0, 'knitting', fabric_type=plan.fabric_type_id, partner=plan.knitter_id,
                product_tmpl=plan.grey_product_id.product_tmpl_id)
            total_share = sum(plan.yarn_line_ids.mapped('share_pct')) or 100.0
            vals = {
                'product_tmpl_id': product.product_tmpl_id.id,
                'product_id': product.id,
                # per 100 kg: BOM quantities keep only the unit's decimal places
                'product_qty': BOM_BASE_QTY,
                'product_uom_id': product.uom_id.id,
                'company_id': plan.company_id.id,
                'type': 'subcontract' if plan.is_subcontracted else 'normal',
                'subcontractor_ids': [fields.Command.set(plan.knitter_id.ids)] if plan.is_subcontracted else False,
                'garment_bom_role': 'fabric',
                'garment_plan_id': plan.plan_id.id,
                'code': plan.name,
                'bom_line_ids': [fields.Command.create({
                    'product_id': line.product_id.id,
                    'product_qty': line._garment_bom_per_base(per_unit, total_share),
                    'product_uom_id': line.product_id.uom_id.id,
                }) for line in plan.yarn_line_ids],
            }
            if plan.bom_id and not plan.production_id and not plan.purchase_order_ids.filtered(
                    lambda po: po.garment_stage == 'knitting' and po.state != 'cancel'):
                plan.bom_id.sudo().bom_line_ids.unlink()
                plan.bom_id.sudo().write(vals)
            else:
                plan.bom_id = Bom.create(vals)
        return self._garment_notify(_("Fabric BOM ready"), ", ".join(self.bom_id.mapped('display_name')))

    def _garment_grey_to_order(self):
        """Grey fabric to knit: enough for every dyeing lot.

        Each dyed colour is its own subcontract order and rounds its grey demand up on its own, so two lots
        of 65.2174 kg ask for 65.22 + 65.22 = 130.44 while the plan requirement reads 130.43. Knitting the
        plan figure leaves the dye mill's transfer one hundredth short.
        """
        self.ensure_one()
        uom = self.grey_product_id.uom_id
        plain = float_round(self.fabric_requirement_kg, precision_rounding=uom.rounding or 0.01,
                            rounding_method='UP')
        lots = self.plan_id.dyeing_plan_ids.filtered(lambda p: p.state != 'cancel').line_ids.filtered(
            lambda l: l.grey_product_id == self.grey_product_id)
        if not lots:
            return plain
        return max(plain, sum(
            bom_demand_qty(lot._garment_grey_per_base(), lot.required_kg, uom, self.env) for lot in lots))

    def action_create_knitting(self):
        """YRN-07: in-house knitting MO, or a subcontract PO to the knitter (yarn is resupplied on confirm)."""
        started = []
        for plan in self:
            if plan.state in ('draft', 'submitted', 'cancel'):
                raise UserError(_("Approve %s before starting knitting.", plan.name))
            if not plan.bom_id:
                plan.action_generate_fabric_bom()
            product = plan.grey_product_id
            if plan.is_subcontracted:
                if plan.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting' and po.state != 'cancel'):
                    raise UserError(_("A knitting purchase order already exists for %s.", plan.name))
                knit_order = self.env['purchase.order'].create(plan.plan_id._garment_link_document({
                    'partner_id': plan.knitter_id.id,
                    'company_id': plan.company_id.id,
                    'origin': "%s / %s / %s" % (plan.plan_id.name, plan.sale_order_id.name, plan.name),
                    'garment_stage': 'knitting',
                    'garment_fabric_plan_id': plan.id,
                    'order_line': [fields.Command.create({
                        'product_id': product.id,
                        'product_qty': plan._garment_grey_to_order(),
                        'product_uom_id': product.uom_id.id,
                        'price_unit': self._garment_purchase_price(product, plan.knitter_id, plan.fabric_requirement_kg),
                        'date_planned': plan.fabric_production_date or plan.required_completion_date or fields.Datetime.now(),
                    })],
                }))
                started.append(_("purchase order %(po)s to %(knitter)s — confirm it to send the yarn",
                                 po=knit_order.name, knitter=plan.knitter_id.name))
            else:
                if plan.production_id and plan.production_id.state != 'cancel':
                    raise UserError(_("A knitting order already exists for %s.", plan.name))
                production = self.env['mrp.production'].create(plan.plan_id._garment_link_document({
                    'product_id': product.id,
                    'product_qty': plan._garment_grey_to_order(),
                    'product_uom_id': product.uom_id.id,
                    'bom_id': plan.bom_id.id,
                    'company_id': plan.company_id.id,
                    'origin': "%s / %s" % (plan.plan_id.name, plan.name),
                    'date_start': fields.Datetime.to_datetime(plan.fabric_production_date) or fields.Datetime.now(),
                }))
                production.action_confirm()
                plan.production_id = production
                started.append(_("in-house knitting order %s confirmed", production.name))
        return self._garment_notify(_("Knitting started"), " · ".join(started))

    def _garment_update_progress_state(self):
        """Advance states from standard documents: yarn received, fabric ready."""
        for plan in self.filtered(lambda p: p.state in ('po_created', 'yarn_received', 'approved')):
            yarn_lines = plan.yarn_line_ids.purchase_line_ids.filtered(lambda l: l.state != 'cancel')
            yarn_received = all(
                l.product_uom_id.compare(l.qty_received, l.product_qty) >= 0 for l in yarn_lines
            ) if yarn_lines else True      # no yarn bought: knitting from stock
            fabric_ready = plan.qty_received and plan.qty_expected and plan.grey_product_id.uom_id.compare(
                plan.qty_received + plan.rejected_qty, plan.qty_expected) >= 0
            if fabric_ready and yarn_received:
                plan.state = 'fabric_ready'
            elif yarn_received and plan.state == 'po_created':
                plan.state = 'yarn_received'

    def action_view_purchases(self):
        return self.plan_id._garment_action('purchase.order', self.purchase_order_ids, _('Purchase Orders'))

    # ------------------------------------------------------------------
    # Yarn accountability (client blueprint points 13, 14, 18)
    # ------------------------------------------------------------------
    @api.depends('bag_ids.actual_kg', 'bag_ids.variance_kg', 'allocation_ids', 'yarn_return_ids.returned_kg',
                 'yarn_return_ids.state')
    def _compute_yarn_documents(self):
        for plan in self:
            plan.bag_count = len(plan.bag_ids)
            weighed = plan.bag_ids.filtered('actual_kg')
            plan.bag_actual_kg = sum(weighed.mapped('actual_kg'))
            plan.bag_variance_kg = sum(weighed.mapped('variance_kg'))
            plan.allocation_count = len(plan.allocation_ids)
            plan.yarn_return_count = len(plan.yarn_return_ids)
            plan.yarn_returned_kg = sum(plan.yarn_return_ids.filtered(
                lambda r: r.state != 'cancel').mapped('returned_kg'))

    def action_generate_bag_register(self):
        """One row per expected bag, pre-filled with the standard weight; the store keeper types the actual one."""
        self.ensure_one()
        self._garment_check_yarn_quality()
        Bag = self.env['garment.yarn.bag']
        created = Bag
        for line in self.yarn_line_ids:
            capacity = line.bag_capacity or 0.0
            if not capacity or not line.bags:
                continue
            taken = set(self.bag_ids.filtered(lambda b: b.product_id == line.product_id).mapped('bag_no'))
            remaining = line.required_kg
            for number in range(1, line.bags + 1):
                bag_no = str(number).zfill(3)
                if bag_no in taken:
                    remaining -= capacity
                    continue
                standard = min(capacity, remaining) if remaining > 0 else capacity
                created |= Bag.create({
                    'fabric_plan_id': self.id,
                    'yarn_line_id': line.id,
                    'product_id': line.product_id.id,
                    'packaging_id': line.packaging_id.id,
                    'vendor_id': line.vendor_id.id,
                    'bag_no': bag_no,
                    'standard_kg': round(standard, 3),
                })
                remaining -= capacity
        if not created:
            return self._garment_notify(_("Nothing to add"), _(
                "Every expected bag is already in the register. Add rows by hand for extra bags."), 'info')
        return self._garment_notify(_("Bag register ready"), _(
            "%s bags added with their standard weight. Open the Bag Register tab and type the actual weight of "
            "each bag; the difference is what you claim from the spinner.", len(created)))

    @api.depends('roll_ids.net_kg', 'roll_ids.result')
    def _compute_rolls(self):
        for plan in self:
            rolls = plan.roll_ids
            plan.roll_count = len(rolls)
            plan.roll_net_kg = sum(rolls.mapped('net_kg'))
            plan.roll_passed_kg = sum(rolls.filtered(lambda r: r.result == 'pass').mapped('net_kg'))
            plan.roll_rejected_kg = sum(rolls.filtered(lambda r: r.result == 'fail').mapped('net_kg'))

    def action_generate_rolls(self):
        """Open the roll register with one row per expected roll of the fabric received (point 24)."""
        self.ensure_one()
        return self.env['garment.fabric.roll']._garment_open_register(
            self, stage='grey', product=self.grey_product_id,
            quantity=self.qty_received or self.qty_expected or self.fabric_requirement_kg,
            vendor=self.knitter_id)

    def action_view_rolls(self):
        return self.plan_id._garment_action('garment.fabric.roll', self.roll_ids, _('Grey Fabric Rolls'))

    def _garment_check_yarn_quality(self):
        """No bag register while the yarn of this plan is sitting on a failed inspection (questionnaire point 3).

        Registering bags is the step that accepts the delivery as the factory's own: weights are recorded,
        the claim against the spinner is calculated and the yarn is treated as usable. Doing that for yarn
        that failed inspection buries the failure. A Quality Manager can do it anyway.
        """
        self.ensure_one()
        if self.env.user.has_group('dotbd_garment_planning.group_garment_quality_manager'):
            return
        failed = self.env['quality.check'].search([
            ('picking_id', 'in', self.purchase_order_ids.picking_ids.ids),
            ('quality_state', '=', 'fail'),
        ]).filtered(lambda c: c.product_id in self.yarn_line_ids.product_id)
        if failed:
            raise UserError(_(
                "%(plan)s has yarn waiting on a failed inspection: %(yarn)s.\n\n"
                "Settle it first - pass the inspection after a re-test, or record the decision on "
                "Garments > Quality > Rejected Goods (rework, downgrade, scrap, or return to the supplier). "
                "A Quality Manager can register the bags anyway.",
                plan=self.name,
                yarn=', '.join(check.product_id.display_name for check in failed)))

    def action_view_bags(self):
        return self.plan_id._garment_action('garment.yarn.bag', self.bag_ids, _('Bag Register'))

    def action_create_allocation(self):
        """A yarn allocation to the knitter, with the expected output of every yarn."""
        self.ensure_one()
        allocation = self.env['garment.yarn.allocation'].create({
            'plan_id': self.plan_id.id,
            'fabric_plan_id': self.id,
            'knitter_id': self.knitter_id.id,
        })
        allocation.action_generate_lines()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'garment.yarn.allocation',
            'res_id': allocation.id, 'view_mode': 'form', 'name': _('Yarn Allocation'),
        }

    def action_view_allocations(self):
        return self.plan_id._garment_action('garment.yarn.allocation', self.allocation_ids, _('Yarn Allocations'))

    def action_create_yarn_return(self):
        self.ensure_one()
        record = self.env['garment.yarn.return'].create({
            'plan_id': self.plan_id.id,
            'fabric_plan_id': self.id,
            'vendor_id': self.knitter_id.id or self.partner_id.id,
        })
        return {
            'type': 'ir.actions.act_window', 'res_model': 'garment.yarn.return',
            'res_id': record.id, 'view_mode': 'form', 'name': _('Yarn Return'),
        }

    def action_view_yarn_returns(self):
        return self.plan_id._garment_action('garment.yarn.return', self.yarn_return_ids, _('Yarn Returns'))


class GarmentFabricPlanYarn(models.Model):
    _name = 'garment.fabric.plan.yarn'
    _description = 'Yarn Plan Line'
    _order = 'fabric_plan_id, sequence, id'

    sequence = fields.Integer(default=10)
    fabric_plan_id = fields.Many2one('garment.fabric.plan', required=True, ondelete='cascade', index=True)
    plan_id = fields.Many2one(related='fabric_plan_id.plan_id', store=True)
    company_id = fields.Many2one(related='fabric_plan_id.company_id', store=True)
    state = fields.Selection(related='fabric_plan_id.state')
    product_id = fields.Many2one('product.product', 'Yarn', required=True,
                                 domain=[('garment_item_type', '=', 'yarn')])
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    yarn_count = fields.Char(related='product_id.yarn_count', string='Count')
    yarn_content = fields.Char(related='product_id.yarn_content', string='Content')
    share_pct = fields.Float('Share (%)', digits=(5, 2), default=100.0)
    yield_pct = fields.Float('Yield (%)', digits=(5, 2), default=100.0)
    kg_per_dozen = fields.Float('KG/DZN')
    qty_dozen = fields.Float('Qty DZN')
    required_kg = fields.Float('Required KG', compute='_compute_required', store=True)
    packaging_id = fields.Many2one('garment.yarn.packaging', 'Packaging',
                                   help="Standard bag of this yarn; its weight becomes the bag size (point 11).")
    bag_capacity = fields.Float('Bag Size', compute='_compute_bag_capacity', store=True, readonly=False, digits=(12, 3))
    bags = fields.Integer('Bags', compute='_compute_required', store=True)
    allowed_wastage_pct = fields.Float('Allowed Wastage (%)', compute='_compute_allowed_wastage', store=True,
                                       readonly=False, digits=(5, 2),
                                       help="Wastage rule of the knitting process for this yarn (point 9).")
    required_with_wastage_kg = fields.Float('Required + Wastage', compute='_compute_required', store=True,
                                            digits=(12, 2))
    bag_ids = fields.One2many('garment.yarn.bag', 'yarn_line_id', 'Bag Register')
    stock_available_kg = fields.Float('Free Stock', readonly=True)
    procure_qty = fields.Float('Procurement Qty', compute='_compute_procure_qty', store=True)
    vendor_id = fields.Many2one('res.partner', 'Vendor')
    procurement_date = fields.Datetime('Procurement Date')
    deadline = fields.Date('Deadline')
    purchase_line_ids = fields.One2many('purchase.order.line', 'garment_yarn_line_id', 'PO Lines')
    qty_ordered = fields.Float('Ordered', compute='_compute_po_quantities', digits=(12, 2))
    qty_received = fields.Float('Received', compute='_compute_po_quantities', digits=(12, 2))

    _yarn_uniq = models.Constraint('UNIQUE(fabric_plan_id, product_id)', 'Each yarn appears once per fabric plan.')

    @api.depends('product_id.bag_capacity', 'packaging_id.weight_kg', 'company_id.garment_bag_capacity_kg')
    def _compute_bag_capacity(self):
        for line in self:
            line.bag_capacity = (line.packaging_id.weight_kg or line.product_id.bag_capacity
                                 or line.company_id.garment_bag_capacity_kg
                                 or self.env.company.garment_bag_capacity_kg)

    @api.depends('product_id', 'fabric_plan_id.fabric_type_id', 'fabric_plan_id.knitter_id',
                 'fabric_plan_id.planning_date')
    def _compute_allowed_wastage(self):
        """Point 9: the yarn requirement carries the wastage % it is allowed to lose in knitting."""
        for line in self:
            plan = line.fabric_plan_id
            formula = plan.loss_formula_id or plan.company_id.garment_loss_formula_id
            line.allowed_wastage_pct = formula.garment_loss_pct(
                'knitting', fabric_type=plan.fabric_type_id, partner=plan.knitter_id, date=plan.planning_date)

    @api.depends('kg_per_dozen', 'qty_dozen', 'yield_pct', 'bag_capacity', 'allowed_wastage_pct')
    def _compute_required(self):
        for line in self:
            line.required_kg = garment_calc.required_kg(line.kg_per_dozen, line.qty_dozen, line.yield_pct or 100.0)
            line.required_with_wastage_kg = line.required_kg * (1 + (line.allowed_wastage_pct or 0.0) / 100.0)
            line.bags = garment_calc.units_needed(line.required_kg, line.bag_capacity)

    @api.depends('required_kg', 'stock_available_kg', 'share_pct',
                 'fabric_plan_id.fabric_requirement_kg', 'fabric_plan_id.loss_formula_id',
                 'fabric_plan_id.yarn_line_ids.share_pct')
    def _compute_procure_qty(self):
        for line in self:
            line.procure_qty = max(line._garment_qty_to_cover() - line.stock_available_kg, 0.0)

    def _garment_bom_per_base(self, per_unit, total_share):
        """This yarn's quantity per BOM_BASE_QTY of grey fabric — the figure the fabric BOM stores."""
        self.ensure_one()
        return BOM_BASE_QTY * per_unit * self.share_pct / (total_share or 100.0)

    def _garment_qty_to_cover(self):
        """The yarn to have: the plan requirement, or what the knitting BOM will ask for if that is more."""
        self.ensure_one()
        plan = self.fabric_plan_id
        if not plan or not plan.fabric_requirement_kg or not plan.grey_product_id:
            return self.required_kg
        formula = plan.loss_formula_id or plan.company_id.garment_loss_formula_id
        if not formula:
            return self.required_kg
        per_unit = formula.gross_up(1.0, 'knitting', fabric_type=plan.fabric_type_id, partner=plan.knitter_id,
                                    product_tmpl=plan.grey_product_id.product_tmpl_id)
        total_share = sum(plan.yarn_line_ids.mapped('share_pct')) or 100.0
        demand = bom_demand_qty(self._garment_bom_per_base(per_unit, total_share),
                                plan._garment_grey_to_order(), self.product_id.uom_id, self.env)
        return max(self.required_kg, demand)

    @api.depends('purchase_line_ids.product_qty', 'purchase_line_ids.qty_received', 'purchase_line_ids.state')
    def _compute_po_quantities(self):
        Mixin = self.env['garment.stage.mixin']
        for line in self:
            line.qty_ordered = Mixin._garment_po_qty(line.purchase_line_ids, line.product_id)
            line.qty_received = Mixin._garment_po_received(line.purchase_line_ids, line.product_id)

    @api.constrains('yield_pct', 'kg_per_dozen', 'qty_dozen', 'share_pct')
    def _check_values(self):
        for line in self:
            if line.yield_pct <= 0 or line.yield_pct > 100:
                raise ValidationError(_("Yield must be above 0 and at most 100%."))
            if line.kg_per_dozen < 0 or line.qty_dozen < 0 or line.share_pct < 0:
                raise ValidationError(_("Yarn quantities cannot be negative."))

    def write(self, vals):
        if {'kg_per_dozen', 'qty_dozen', 'yield_pct', 'share_pct', 'product_id'} & set(vals):
            self.fabric_plan_id._garment_check_unlocked()
        return super().write(vals)
