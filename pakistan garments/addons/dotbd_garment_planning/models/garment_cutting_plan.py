from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from . import garment_calc


class GarmentCuttingPlan(models.Model):
    _name = 'garment.cutting.plan'
    _description = 'Cutting Plan'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.cutting.plan'
    _garment_report_xmlid = 'dotbd_garment_planning.action_report_garment_cutting'
    _garment_editable_states = ('draft',)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('started', 'Cutting Started'),
        ('completed', 'Cutting Completed'),
        ('reconciled', 'Reconciled'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    cutting_date = fields.Date(default=fields.Date.context_today)
    line_ids = fields.One2many('garment.cutting.plan.line', 'cutting_plan_id', 'Colour x Size', copy=True)
    opening_kg = fields.Float('Opening Fabric', digits=(12, 2), help="Dyed fabric already on hand for this order.")
    received_kg = fields.Float('Received from Dyeing', compute='_compute_reconciliation', digits=(12, 2))
    available_kg = fields.Float('Available', compute='_compute_reconciliation', digits=(12, 2))
    consumed_kg = fields.Float('Consumed (good pieces)', compute='_compute_reconciliation', digits=(12, 2))
    rejection_kg = fields.Float('Rejection', compute='_compute_reconciliation', digits=(12, 2))
    wastage_kg = fields.Float('Cutting Wastage', digits=(12, 2), help="End bits and marker loss.")
    issued_kg = fields.Float('Fabric Issued', digits=(12, 2),
                             help="Dyed fabric actually issued to the cutting floor (client spec point 34).")
    returned_kg = fields.Float('Fabric Returned', digits=(12, 2),
                               help="Leftover fabric sent back to the store.")
    variance_kg = fields.Float('Issue Variance', compute='_compute_reconciliation', digits=(12, 2),
                               help="Issued minus consumed, wastage, rejection and returned: it should be zero.")
    allowed_wastage_pct = fields.Float('Allowed Wastage (%)', compute='_compute_allowance', store=True, digits=(5, 2))
    expected_wastage_kg = fields.Float('Expected Wastage', compute='_compute_wastage_variance', digits=(12, 2))
    wastage_variance_kg = fields.Float('Wastage Variance', compute='_compute_wastage_variance', digits=(12, 2),
                                       help="Actual wastage above (+) or below (-) the wastage rule.")
    marker_ids = fields.One2many('garment.cutting.marker', 'cutting_plan_id', 'Markers', copy=True)
    marker_count = fields.Integer(compute='_compute_cut_documents')
    cut_piece_ids = fields.One2many('garment.cut.piece', 'cutting_plan_id', 'Cut Pieces', copy=False)
    session_ids = fields.One2many('garment.cutting.session', 'cutting_plan_id', 'Cutting Sessions', copy=False)
    session_count = fields.Integer(compute='_compute_cut_documents')
    has_open_session = fields.Boolean(compute='_compute_cut_documents')
    cut_piece_count = fields.Integer(compute='_compute_cut_documents')
    cut_piece_qty = fields.Float('Pieces in Bundles', compute='_compute_cut_documents', digits=(12, 2))
    remaining_kg = fields.Float('Remaining', compute='_compute_reconciliation', digits=(12, 2))
    total_required = fields.Float('Required Pcs', compute='_compute_reconciliation')
    total_cut = fields.Float('Cut Pcs', compute='_compute_reconciliation')
    total_good = fields.Float('Good Pcs', compute='_compute_reconciliation')
    total_excess = fields.Float('Excess Pcs', compute='_compute_reconciliation')
    total_rejected = fields.Float('Rejected Pcs', compute='_compute_reconciliation')

    @api.depends('opening_kg', 'wastage_kg', 'issued_kg', 'returned_kg', 'line_ids.fabric_consumed_kg',
                 'line_ids.rejected_qty', 'line_ids.good_qty', 'plan_id.dyeing_plan_ids.line_ids.qty_received')
    def _compute_reconciliation(self):
        """CUT-05: opening + received = available; available - consumed - wastage - rejection = remaining."""
        for plan in self:
            lines = plan.line_ids
            dyeing = plan.plan_id.dyeing_plan_ids.filtered(lambda d: d.state != 'cancel')
            plan.received_kg = sum(dyeing.line_ids.mapped('qty_received'))
            plan.available_kg = plan.opening_kg + plan.received_kg
            plan.consumed_kg = sum(l.good_qty * l.kg_per_piece for l in lines)
            plan.rejection_kg = sum(l.rejected_qty * l.kg_per_piece for l in lines)
            plan.remaining_kg = plan.available_kg - plan.consumed_kg - plan.wastage_kg - plan.rejection_kg
            issued = plan.issued_kg or plan.consumed_kg + plan.wastage_kg + plan.rejection_kg + plan.returned_kg
            plan.variance_kg = issued - plan.consumed_kg - plan.wastage_kg - plan.rejection_kg - plan.returned_kg
            plan.total_required = sum(lines.mapped('so_qty'))
            plan.total_cut = sum(lines.mapped('actual_cut_qty'))
            plan.total_good = sum(lines.mapped('good_qty'))
            plan.total_excess = sum(lines.mapped('excess_qty'))
            plan.total_rejected = sum(lines.mapped('rejected_qty'))

    @api.depends('cutting_date', 'plan_id.line_ids.product_id', 'company_id.garment_loss_formula_id')
    def _compute_allowance(self):
        """The cutting wastage rule this plan is measured against, stored so the Wastage Analysis compares
        actuals with the rule that was agreed when the plan was made (points 28, 34, 62, 67)."""
        for plan in self:
            product_tmpl = plan.plan_id.line_ids[:1].product_id.product_tmpl_id
            formula = plan.company_id.garment_loss_formula_id or self.env.company.garment_loss_formula_id
            plan.allowed_wastage_pct = formula.garment_loss_pct(
                'cutting', product_tmpl=product_tmpl, date=plan.cutting_date)

    @api.depends('issued_kg', 'consumed_kg', 'wastage_kg', 'allowed_wastage_pct')
    def _compute_wastage_variance(self):
        for plan in self:
            base = plan.issued_kg or plan.consumed_kg
            plan.expected_wastage_kg = base * plan.allowed_wastage_pct / 100.0
            plan.wastage_variance_kg = plan.wastage_kg - plan.expected_wastage_kg

    @api.depends('marker_ids', 'cut_piece_ids.qty_pieces', 'session_ids.state')
    def _compute_cut_documents(self):
        for plan in self:
            plan.session_count = len(plan.session_ids)
            plan.has_open_session = bool(plan.session_ids.filtered(lambda s: s.state == 'open'))
            plan.marker_count = len(plan.marker_ids)
            plan.cut_piece_count = len(plan.cut_piece_ids)
            plan.cut_piece_qty = sum(plan.cut_piece_ids.mapped('qty_pieces'))

    def action_generate_cut_pieces(self):
        """One bundle per colour, size and bundle size, sitting in the Cutting location (points 35, 51)."""
        self.ensure_one()
        Bundle = self.env['garment.cut.piece']
        location = self.env['stock.location'].search([
            ('garment_stage_code', '=', 'cutting'), ('company_id', 'in', (self.company_id.id, False))], limit=1)
        bundle_size = 20.0
        created = Bundle
        taken = set(self.cut_piece_ids.mapped('bundle_no'))
        for line in self.line_ids.filtered(lambda l: l.actual_cut_qty or l.planned_cut_qty):
            quantity = line.actual_cut_qty or line.planned_cut_qty
            count = int(-(-quantity // bundle_size))
            remaining = quantity
            for number in range(1, count + 1):
                bundle_no = f"{line.colour_value_id.name or ''}-{line.size_value_id.name or ''}-{str(number).zfill(2)}"
                if bundle_no in taken:
                    remaining -= bundle_size
                    continue
                created |= Bundle.create({
                    'cutting_plan_id': self.id,
                    'cutting_line_id': line.id,
                    'bundle_no': bundle_no,
                    'colour_value_id': line.colour_value_id.id,
                    'size_value_id': line.size_value_id.id,
                    'qty_pieces': min(bundle_size, remaining) if remaining > 0 else bundle_size,
                    'location_id': location.id if location else False,
                })
                remaining -= bundle_size
        if not created:
            return self._garment_notify(_("Nothing to bundle"), _(
                "Record the cut quantities first, or the bundles already exist."), 'info')
        return self._garment_notify(_("Cut pieces registered"), _(
            "%(count)s bundles of cut panels are in %(location)s. Move them to embroidery or sewing from the "
            "Cut Pieces tab.", count=len(created), location=location.display_name if location else _("the cutting floor")))

    def action_new_session(self):
        """Open today's cutting session: choose the garment, make the marker, record what is cut."""
        self.ensure_one()
        if self.state not in ('approved', 'started'):
            raise UserError(_("Approve %s before cutting.", self.name))
        open_session = self.session_ids.filtered(lambda s: s.state == 'open')
        if open_session:
            raise UserError(_("Session %s is still open. Close it before opening a new one.", open_session[0].name))
        garments = self.line_ids.product_id.product_tmpl_id
        session = self.env['garment.cutting.session'].create({
            'cutting_plan_id': self.id,
            'product_tmpl_id': garments.id if len(garments) == 1 else False,
        })
        return {'type': 'ir.actions.act_window', 'res_model': 'garment.cutting.session', 'res_id': session.id,
                'view_mode': 'form', 'name': session.name}

    def action_view_sessions(self):
        return self.plan_id._garment_action('garment.cutting.session', self.session_ids, _('Cutting Sessions'))

    def action_view_cut_pieces(self):
        return self.plan_id._garment_action('garment.cut.piece', self.cut_piece_ids, _('Cut Pieces'))

    def _garment_generate_lines(self):
        """CUT-01: colour x size quantities from the order; kg per piece from size consumption."""
        Consumption = self.env['garment.size.consumption']
        for plan in self:
            existing = plan.line_ids.plan_line_id
            values = []
            for line in plan.plan_id.line_ids - existing:
                fabrics = Consumption._garment_lookup(line.product_id.product_tmpl_id, line.size_value_id)
                allowance = plan.company_id.garment_loss_formula_id.garment_loss_pct(
                    'cutting', product_tmpl=line.product_id.product_tmpl_id)
                values.append(fields.Command.create({
                    'plan_line_id': line.id,
                    'so_qty': line.qty_pcs,
                    'planned_cut_qty': garment_calc.units_needed(line.qty_pcs * (1 + allowance / 100.0), 1),
                    'kg_per_piece': sum(kg for kg, _role in fabrics.values()),
                }))
            plan.line_ids = values
        return True

    def _garment_resync_lines(self):
        """Re-point the carried lines at the revision's own order lines and re-size them.

        A re-planned order gets fresh garment.plan.line records, so a cutting line carried over
        still points at the superseded plan's line. Left alone it would keep the old quantity and
        _garment_generate_lines would add a second row for the same colour and size.
        """
        for plan in self:
            order_lines = {(l.product_id, l.size_value_id): l for l in plan.plan_id.line_ids}
            for line in plan.line_ids:
                order_line = order_lines.get((line.plan_line_id.product_id, line.plan_line_id.size_value_id))
                if not order_line or order_line == line.plan_line_id:
                    continue
                allowance = plan.company_id.garment_loss_formula_id.garment_loss_pct(
                    'cutting', product_tmpl=order_line.product_id.product_tmpl_id)
                line.write({
                    'plan_line_id': order_line.id,
                    'so_qty': order_line.qty_pcs,
                    'planned_cut_qty': garment_calc.units_needed(
                        order_line.qty_pcs * (1 + allowance / 100.0), 1),
                })
            plan._garment_generate_lines()
        return True

    def action_approve(self):
        self._garment_require_manager()
        self.filtered(lambda p: p.state == 'draft').write({'state': 'approved'})

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda p: p.state == 'approved').write({'state': 'draft'})

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_complete(self):
        for plan in self:
            if plan.state not in ('approved', 'started'):
                raise UserError(_("Approve %s and record cutting first.", plan.name))
            if plan.has_open_session:
                raise UserError(_("Close the open cutting session of %s first.", plan.name))
            if plan.line_ids.filtered(lambda l: not l.actual_cut_qty):
                raise UserError(_("Record the actual cut quantity on every colour and size."))
            plan.state = 'completed'

    def action_reconcile(self):
        self._garment_require_manager()
        for plan in self:
            if plan.state != 'completed':
                raise UserError(_("Complete cutting before reconciling %s.", plan.name))
            unposted = plan.line_ids.filtered(lambda l: not l.posted)
            if unposted:
                raise UserError(_("Post cutting to the production orders before reconciling."))
            plan.state = 'reconciled'

    def action_post_to_production(self):
        """Actual fabric consumption onto the released garment production orders; rejected pieces'
        fabric is scrapped against the production order (stock.scrap.production_id)."""
        posted = self.env['garment.cutting.plan.line']
        for plan in self:
            if plan.state not in ('started', 'completed'):
                raise UserError(_("Record cutting on %s before posting.", plan.name))
            for line in plan.line_ids.filtered(lambda l: not l.posted and l.actual_cut_qty):
                line._garment_post()
                posted |= line
        if not posted:
            return self._garment_notify(_("Nothing to post"), _(
                "Every colour and size with an actual cut quantity is already posted."), 'info')
        return self._garment_notify(_("Posted to production"), _(
            "Fabric consumption of %(count)s colour/size lines is on production orders %(names)s; "
            "rejected pieces' fabric is scrapped. Next: Reconcile.",
            count=len(posted), names=", ".join(posted.production_id.mapped('name'))))


class GarmentCuttingPlanLine(models.Model):
    _name = 'garment.cutting.plan.line'
    _description = 'Cutting Plan Line'
    _order = 'cutting_plan_id, colour_value_id, size_value_id, id'

    cutting_plan_id = fields.Many2one('garment.cutting.plan', required=True, ondelete='cascade', index=True)
    plan_id = fields.Many2one(related='cutting_plan_id.plan_id', store=True)
    company_id = fields.Many2one(related='cutting_plan_id.company_id', store=True)
    state = fields.Selection(related='cutting_plan_id.state')
    plan_line_id = fields.Many2one('garment.plan.line', 'Order Line', required=True, ondelete='cascade')
    product_id = fields.Many2one(related='plan_line_id.product_id', store=True, string='Variant')
    colour_value_id = fields.Many2one(related='plan_line_id.colour_value_id', store=True, string='Colour')
    size_value_id = fields.Many2one(related='plan_line_id.size_value_id', store=True, string='Size')
    production_id = fields.Many2one(related='plan_line_id.production_id', string='Production Order')
    so_qty = fields.Float('Required', digits=(12, 2))
    planned_cut_qty = fields.Float('Planned Cut', digits=(12, 2))
    actual_cut_qty = fields.Float('Actual Cut', digits=(12, 2))
    rejected_qty = fields.Float('Rejected', digits=(12, 2))
    good_qty = fields.Float('Good', compute='_compute_split', store=True, digits=(12, 2))
    excess_qty = fields.Float('Excess', compute='_compute_split', store=True, digits=(12, 2))
    short_qty = fields.Float('Short', compute='_compute_split', store=True, digits=(12, 2))
    kg_per_piece = fields.Float('KG per Piece', digits=(12, 4))
    fabric_consumed_kg = fields.Float('Fabric Consumed', compute='_compute_split', store=True, digits=(12, 2))
    posted = fields.Boolean(readonly=True, copy=False)
    scrap_ids = fields.Many2many('stock.scrap', string='Scraps', readonly=True, copy=False)

    @api.depends('so_qty', 'actual_cut_qty', 'rejected_qty', 'kg_per_piece')
    def _compute_split(self):
        for line in self:
            if line.rejected_qty > line.actual_cut_qty:
                line.good_qty = line.excess_qty = line.short_qty = 0.0
            else:
                split = garment_calc.cutting_split(line.so_qty, line.actual_cut_qty, line.rejected_qty)
                line.good_qty = split['good']
                line.excess_qty = split['excess']
                line.short_qty = split['short']
            line.fabric_consumed_kg = line.actual_cut_qty * line.kg_per_piece

    @api.constrains('actual_cut_qty', 'rejected_qty', 'planned_cut_qty', 'kg_per_piece')
    def _check_quantities(self):
        for line in self:
            if min(line.actual_cut_qty, line.rejected_qty, line.planned_cut_qty, line.kg_per_piece) < 0:
                raise ValidationError(_("Cutting quantities cannot be negative."))
            if line.rejected_qty > line.actual_cut_qty:
                raise ValidationError(_("Rejected pieces cannot exceed cut pieces."))

    def write(self, vals):
        if self.filtered('posted') and {'actual_cut_qty', 'rejected_qty', 'kg_per_piece'} & set(vals):
            raise UserError(_("Posted cutting lines cannot be changed."))
        if {'so_qty', 'planned_cut_qty', 'kg_per_piece'} & set(vals):
            self.cutting_plan_id._garment_check_unlocked()
        res = super().write(vals)
        if {'actual_cut_qty', 'rejected_qty'} & set(vals):
            self.cutting_plan_id.filtered(lambda p: p.state == 'approved').write({'state': 'started'})
        return res

    def _garment_post(self):
        self.ensure_one()
        production = self.plan_line_id.plan_id.production_ids.filtered(
            lambda p: p.garment_plan_line_id == self.plan_line_id and p.state not in ('draft', 'done', 'cancel')
        )[:1]
        if not production:
            raise UserError(_(
                "%(variant)s has no released production order. Release the final BOM first.",
                variant=self.product_id.display_name))
        Consumption = self.env['garment.size.consumption']
        fabrics = Consumption._garment_lookup(self.product_id.product_tmpl_id, self.size_value_id)
        scraps = self.env['stock.scrap']
        for fabric_tmpl, (kg_pc, _role) in fabrics.items():
            dyed = fabric_tmpl.product_variant_ids[:1]._garment_variant_for_colour(self.colour_value_id)
            moves = production.move_raw_ids.filtered(lambda m: m.product_id == dyed and m.state not in ('done', 'cancel'))
            if not moves:
                continue
            move = moves[0]
            good_kg = self.good_qty * kg_pc
            move.write({'quantity': move.product_id.uom_id._compute_quantity(good_kg, move.product_uom, rounding_method='HALF-UP'), 'picked': True})
            if self.rejected_qty:
                scrap = self.env['stock.scrap'].create({
                    'product_id': dyed.id,
                    'scrap_qty': self.rejected_qty * kg_pc,
                    'product_uom_id': dyed.uom_id.id,
                    'production_id': production.id,
                    'company_id': production.company_id.id,
                    'origin': self.cutting_plan_id.name,
                })
                scrap.action_validate()
                scraps |= scrap
        self.write({'posted': True, 'scrap_ids': [fields.Command.link(s.id) for s in scraps]})
