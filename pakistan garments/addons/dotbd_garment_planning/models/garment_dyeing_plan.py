from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from . import garment_calc
from .garment_fabric_plan import BOM_BASE_QTY


class GarmentDyeingPlan(models.Model):
    _name = 'garment.dyeing.plan'
    _description = 'Dyeing Plan'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.dyeing.plan'
    _garment_report_xmlid = 'dotbd_garment_planning.action_report_garment_dyeing'
    _garment_editable_states = ('draft',)
    _garment_locked_fields = ('dye_mill_id',)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('fabric_sent', 'Fabric Sent'),
        ('processing', 'Processing'),
        ('received', 'Received'),
        ('done', 'Completed'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    dye_mill_id = fields.Many2one('res.partner', 'Dye Mill', tracking=True,
                                  domain=[('garment_vendor_role', 'in', ('dye_mill', False))],
                                  help="The dye mill for every colour. To dye some colours at another mill, change "
                                       "Dye Mill on those colour lines: each mill gets its own order.")
    planning_date = fields.Date(default=fields.Date.context_today)
    deadline = fields.Date('Dyeing Deadline', tracking=True)
    loss_formula_id = fields.Many2one(
        'garment.loss.formula', 'Loss Formula', check_company=True,
        default=lambda self: self.env.company.garment_loss_formula_id)
    dyeing_loss_pct = fields.Float('Dyeing Loss (%)', compute='_compute_dyeing_loss_pct', store=True,
                                  help="Wastage rule used for this dye mill and fabric (client spec point 67).")
    line_ids = fields.One2many('garment.dyeing.plan.line', 'dyeing_plan_id', 'Colours & Fabrics', copy=True)
    purchase_order_ids = fields.One2many('purchase.order', 'garment_dyeing_plan_id', 'Purchase Orders')
    purchase_count = fields.Integer(compute='_compute_totals')
    roll_ids = fields.One2many('garment.fabric.roll', 'dyeing_plan_id', 'Dyed Fabric Rolls',
                               domain=[('stage', '=', 'dyed')])
    roll_count = fields.Integer(compute='_compute_rolls')
    roll_net_kg = fields.Float('Rolls Weighed', compute='_compute_rolls', digits=(12, 2))
    roll_passed_kg = fields.Float('Rolls Approved', compute='_compute_rolls', digits=(12, 2))
    roll_rejected_kg = fields.Float('Rolls Rejected', compute='_compute_rolls', digits=(12, 2))
    required_kg = fields.Float('Dyed Fabric Required', compute='_compute_totals', digits=(12, 2))
    grey_required_kg = fields.Float('Grey Fabric Required', compute='_compute_totals', digits=(12, 2))
    qty_sent = fields.Float('Grey Sent', compute='_compute_totals', digits=(12, 2))
    qty_received = fields.Float('Dyed Received', compute='_compute_totals', digits=(12, 2))
    qty_rejected = fields.Float('Rejected', compute='_compute_totals', digits=(12, 2))
    shortage_kg = fields.Float('Shortage', compute='_compute_totals', digits=(12, 2))
    wastage_kg = fields.Float('Dyeing Wastage', compute='_compute_totals', digits=(12, 2))
    delay_days = fields.Integer(compute='_compute_totals')
    has_colours_to_order = fields.Boolean(
        compute='_compute_has_colours_to_order',
        help="Some colour line has no dye-mill order yet: shows Generate Dyeing BOMs and Create Dye-Mill Order.")

    @api.depends('line_ids.purchase_line_ids.state')
    def _compute_has_colours_to_order(self):
        for plan in self:
            plan.has_colours_to_order = any(
                not line.purchase_line_ids.filtered(lambda p: p.state != 'cancel') for line in plan.line_ids)

    @api.depends('line_ids.required_kg', 'line_ids.grey_required_kg', 'line_ids.qty_sent',
                 'line_ids.qty_received', 'line_ids.qty_rejected', 'purchase_order_ids')
    def _compute_totals(self):
        for plan in self:
            lines = plan.line_ids
            plan.purchase_count = len(plan.purchase_order_ids)
            plan.required_kg = sum(lines.mapped('required_kg'))
            plan.grey_required_kg = sum(lines.mapped('grey_required_kg'))
            plan.qty_sent = sum(lines.mapped('qty_sent'))
            plan.qty_received = sum(lines.mapped('qty_received'))
            plan.qty_rejected = sum(lines.mapped('qty_rejected'))
            plan.shortage_kg = sum(lines.mapped('shortage_kg'))
            plan.wastage_kg = sum(lines.mapped('wastage_kg'))
            plan.delay_days = max(lines.mapped('delay_days') or [0])

    def action_approve(self):
        self._garment_require_manager()
        for plan in self.filtered(lambda p: p.state == 'draft'):
            plan._garment_check_mills()
            if not plan.line_ids:
                raise UserError(_("%s has no colour lines.", plan.name))
            missing = plan.line_ids.filtered(lambda l: not l.lab_dip_id)
            if missing:
                raise UserError(_(
                    "Approved lab dips are required for: %s",
                    ', '.join(missing.mapped('colour_value_id.name'))))
            plan.state = 'approved'
        return True

    def _garment_check_mills(self):
        self.ensure_one()
        missing = self.line_ids.filtered(lambda l: not l.dye_mill_id)
        if missing or not self.line_ids and not self.dye_mill_id:
            raise UserError(_("Choose the dye mill for %(plan)s%(colours)s.", plan=self.name, colours=(
                _(" (colours: %s)", ", ".join(missing.mapped('colour_value_id.name'))) if missing else "")))

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda p: p.state == 'approved').write({'state': 'draft'})

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_done(self):
        """Close the dyeing plan; allowed from Processing when the dye mill will not send the last kilos."""
        self.filtered(lambda p: p.state in ('processing', 'received')).write({'state': 'done'})

    def action_generate_boms(self):
        """DYE-06: subcontract BOM per dyed colour variant: grey fabric grossed up by dyeing loss."""
        for plan in self:
            plan._garment_check_mills()
            for line in plan.line_ids:
                if not line.grey_product_id:
                    raise UserError(_(
                        "Set the grey fabric on dyed fabric %s.", line.dyed_product_id.display_name))
                vals = {
                    'product_tmpl_id': line.dyed_product_id.product_tmpl_id.id,
                    'product_id': line.dyed_product_id.id,
                    'product_qty': BOM_BASE_QTY,
                    'product_uom_id': line.dyed_product_id.uom_id.id,
                    'company_id': plan.company_id.id,
                    'type': 'subcontract',
                    'subcontractor_ids': [fields.Command.set(line.dye_mill_id.ids)],
                    'garment_bom_role': 'dyeing',
                    'garment_plan_id': plan.plan_id.id,
                    'code': "%s %s" % (plan.name, line.colour_value_id.name or ''),
                    'bom_line_ids': [fields.Command.create({
                        'product_id': line.grey_product_id.id,
                        'product_qty': line._garment_grey_per_base(),
                        'product_uom_id': line.grey_product_id.uom_id.id,
                    })],
                }
                if line.bom_id and not line.purchase_line_ids.filtered(lambda p: p.state != 'cancel'):
                    line.bom_id.sudo().bom_line_ids.unlink()
                    line.bom_id.sudo().write(vals)
                elif not line.bom_id:
                    line.bom_id = self.env['mrp.bom'].sudo().create(vals)
        return self._garment_notify(_("Dyeing BOMs ready"), _(
            "%s. Each shows the grey fabric needed per 100 kg of dyed fabric (open it from the colour line).",
            ", ".join(self.line_ids.bom_id.mapped('display_name'))))

    def action_create_po(self):
        orders = self._garment_create_dye_orders()
        return self._garment_notify(_("Dye-mill order created"), _(
            "%s to %s. Open it with the Purchases button and click Confirm Order: the grey fabric is then "
            "sent to the dye mill (Resupply).", ", ".join(orders.mapped('name')),
            ", ".join(orders.partner_id.mapped('name'))))

    def _garment_create_dye_orders(self):
        """DYE-06: one subcontract PO per dye mill; confirming it sends the grey fabric."""
        orders = self.env['purchase.order']
        for plan in self:
            if plan.state != 'approved':
                raise UserError(_("Approve %s before creating the dye-mill order.", plan.name))
            plan._garment_check_grey_approved()
            lines = plan.line_ids.filtered(lambda l: not l.purchase_line_ids.filtered(lambda p: p.state != 'cancel'))
            if not lines:
                raise UserError(_("Every colour of %s is already ordered.", plan.name))
            if lines.filtered(lambda l: not l.bom_id):
                plan.action_generate_boms()
            # one order per dye mill: colours dyed at different mills (client, 17 October)
            for mill in lines.dye_mill_id:
                mill_lines = lines.filtered(lambda l: l.dye_mill_id == mill)
                orders |= self.env['purchase.order'].create(plan.plan_id._garment_link_document({
                    'partner_id': mill.id,
                    'company_id': plan.company_id.id,
                    'origin': "%s / %s / %s" % (plan.plan_id.name, plan.sale_order_id.name, plan.name),
                    'garment_stage': 'dyeing',
                    'garment_dyeing_plan_id': plan.id,
                    'order_line': [fields.Command.create({
                        'product_id': line.dyed_product_id.id,
                        'product_qty': line.required_kg,
                        'product_uom_id': line.dyed_product_id.uom_id.id,
                        'price_unit': self._garment_purchase_price(line.dyed_product_id, mill, line.required_kg),
                        'date_planned': fields.Datetime.to_datetime(plan.deadline) or fields.Datetime.now(),
                        'garment_dyeing_line_id': line.id,
                    }) for line in mill_lines],
                }))
        return orders

    def _garment_check_grey_approved(self):
        """Client spec point 26: grey fabric that failed inspection must not go to the dye mill.

        Only rolls that were inspected count: when no roll was registered the check passes, so a
        factory that does not use the roll register is not blocked.
        """
        self.ensure_one()
        rolls = self.plan_id.fabric_plan_ids.roll_ids
        failed = rolls.filtered(lambda r: r.result == 'fail')
        pending = rolls.filtered(lambda r: r.result in ('pending', 'hold'))
        if rolls and not rolls.filtered(lambda r: r.result == 'pass'):
            raise UserError(_(
                "No grey fabric roll of %(plan)s is approved yet.\n"
                "Open the Yarn & Fabric Plan → tab Grey Fabric Rolls, check GSM and width on each roll, then press "
                "the ✓ button (or set Result = Approved) on the rolls you accept. Rolls left as 'To Inspect' are "
                "not sent to the dye mill.",
                plan=self.plan_id.name))
        if failed or pending:
            self.message_post(body=_(
                "%(failed)s rejected and %(pending)s uninspected grey fabric rolls are not sent to the dye mill.",
                failed=len(failed), pending=len(pending)))
        return True

    def _garment_update_progress_state(self):
        for plan in self.filtered(lambda p: p.state in ('approved', 'fabric_sent', 'processing')):
            lines = plan.line_ids
            if lines and all(
                    l.dyed_product_id.uom_id.compare(l.qty_received + l.qty_rejected, l.required_kg) >= 0 for l in lines):
                plan.state = 'received'
            elif plan.qty_received > 0:
                plan.state = 'processing'
            elif plan.qty_sent > 0:
                plan.state = 'fabric_sent'

    @api.depends('loss_formula_id', 'dye_mill_id', 'planning_date', 'line_ids.dyed_product_id')
    def _compute_dyeing_loss_pct(self):
        for plan in self:
            plan.dyeing_loss_pct = plan.loss_formula_id.garment_loss_pct(
                'dyeing', partner=plan.dye_mill_id, date=plan.planning_date,
                product_tmpl=plan.line_ids[:1].dyed_product_id.product_tmpl_id)

    def action_view_purchases(self):
        return self.plan_id._garment_action('purchase.order', self.purchase_order_ids, _('Purchase Orders'))

    @api.depends('roll_ids.net_kg', 'roll_ids.result')
    def _compute_rolls(self):
        for plan in self:
            rolls = plan.roll_ids
            plan.roll_count = len(rolls)
            plan.roll_net_kg = sum(rolls.mapped('net_kg'))
            plan.roll_passed_kg = sum(rolls.filtered(lambda r: r.result == 'pass').mapped('net_kg'))
            plan.roll_rejected_kg = sum(rolls.filtered(lambda r: r.result == 'fail').mapped('net_kg'))

    def action_generate_rolls(self):
        """Roll register of the dyed fabric: one row per roll, per colour (points 24 and 30)."""
        self.ensure_one()
        Roll = self.env['garment.fabric.roll']
        action = False
        for line in self.line_ids:
            quantity = line.qty_received or line.required_kg
            if not quantity or not line.dyed_product_id:
                continue
            action = Roll._garment_open_register(
                self, stage='dyed', product=line.dyed_product_id, quantity=quantity,
                vendor=line.dye_mill_id or self.dye_mill_id, colour=line.colour_value_id)
        if not action:
            return self._garment_notify(_("Nothing to inspect"), _(
                "Add the colours and their quantities first."), 'info')
        return self.action_view_rolls()

    def action_view_rolls(self):
        return self.plan_id._garment_action('garment.fabric.roll', self.roll_ids, _('Dyed Fabric Rolls'))


class GarmentDyeingPlanLine(models.Model):
    _name = 'garment.dyeing.plan.line'
    _description = 'Dyeing Plan Line'
    _order = 'dyeing_plan_id, colour_value_id, fabric_seq, id'

    dyeing_plan_id = fields.Many2one('garment.dyeing.plan', required=True, ondelete='cascade', index=True)
    plan_id = fields.Many2one(related='dyeing_plan_id.plan_id', store=True)
    company_id = fields.Many2one(related='dyeing_plan_id.company_id', store=True)
    dye_mill_id = fields.Many2one(
        'res.partner', 'Dye Mill', compute='_compute_dye_mill_id', store=True, readonly=False,
        domain=[('garment_vendor_role', 'in', ('dye_mill', False))],
        help="The mill that dyes this colour. It follows the plan's Dye Mill until the colour is ordered; "
             "change it here to send this colour to another mill.")
    wastage_entered_kg = fields.Float(
        'Wastage (entered)', digits=(12, 2), copy=False,
        help="The dyeing wastage you record yourself, e.g. from the dye mill's report. When filled it replaces "
             "the calculated wastage (grey sent less dyed received and rejected).")
    state = fields.Selection(related='dyeing_plan_id.state')
    colour_value_id = fields.Many2one('product.attribute.value', 'Colour', required=True)
    fabric_seq = fields.Integer('Fabric No.', default=1)
    fabric_role = fields.Selection([
        ('main', 'Main Fabric'), ('secondary', 'Secondary Fabric'), ('other', 'Other Fabric'),
    ], default='main')
    lab_dip_id = fields.Many2one('garment.lab.dip', 'Approved Lab Dip',
                                 domain="[('state', '=', 'approved'), ('colour_value_id', '=', colour_value_id)]")
    dyed_product_id = fields.Many2one('product.product', 'Dyed Fabric', required=True,
                                      domain=[('garment_item_type', '=', 'dyed_fabric')])
    grey_product_id = fields.Many2one(related='dyed_product_id.product_tmpl_id.garment_grey_fabric_id',
                                      string='Grey Fabric', store=True)
    qty_pcs = fields.Float('Pieces')
    qty_dozen = fields.Float('Qty DZN', compute='_compute_qty_dozen', store=True, readonly=False)
    kg_per_dozen = fields.Float('KG/DZN')
    required_kg = fields.Float('Required KG', compute='_compute_required', store=True)
    grey_required_kg = fields.Float('Grey Required KG', compute='_compute_required', store=True)
    bom_id = fields.Many2one('mrp.bom', 'Dyeing BOM', readonly=True, copy=False)
    purchase_line_ids = fields.One2many('purchase.order.line', 'garment_dyeing_line_id', 'PO Lines')
    qty_sent = fields.Float('Grey Sent', compute='_compute_tracking', digits=(12, 2))
    qty_expected = fields.Float('Expected', compute='_compute_tracking', digits=(12, 2))
    qty_received = fields.Float('Received', compute='_compute_tracking', digits=(12, 2))
    qty_rejected = fields.Float('Rejected', digits=(12, 2))
    qty_sent_recorded = fields.Float(
        'Grey Sent (recorded)', readonly=True, copy=False,
        help="Grey fabric sent, stored when resupply transfers are validated; used by the dye-mill analysis.")
    shortage_kg = fields.Float('Shortage', compute='_compute_tracking', digits=(12, 2))
    wastage_kg = fields.Float('Wastage', compute='_compute_tracking', digits=(12, 2))
    # The client's dyeing register headlines this figure and it runs at 4-6%. Their own sheet shows
    # 100% against every lot still out at the dyer, because nothing has come back to divide by yet;
    # that reads as a disaster rather than as "not in". This stays empty until fabric is actually
    # received, so the number only ever means what it says.
    wastage_pct = fields.Float('Wastage (%)', compute='_compute_tracking', digits=(5, 2),
                               help="Grey sent that came back as neither dyed fabric nor rejection, "
                                    "as a share of what was sent. Blank until fabric is received.")
    # Cord and tape go out and come back as a bundle count, which is what the gate pass says
    bundles_sent = fields.Float('Bundles Sent', compute='_compute_bundles', digits=(12, 2))
    bundles_received = fields.Float('Bundles Received', compute='_compute_bundles', digits=(12, 2))

    @api.depends('qty_sent', 'qty_received', 'dyed_product_id.garment_bundle_weight_kg')
    def _compute_bundles(self):
        for line in self:
            weight = line.dyed_product_id.garment_bundle_weight_kg
            line.bundles_sent = (line.qty_sent / weight) if weight else 0.0
            line.bundles_received = (line.qty_received / weight) if weight else 0.0
    send_date = fields.Date('Send Date', compute='_compute_tracking')
    expected_receipt_date = fields.Date('Expected Receipt', compute='_compute_tracking')
    actual_receipt_date = fields.Date('Actual Receipt', compute='_compute_tracking')
    delay_days = fields.Integer('Delay (days)', compute='_compute_tracking')

    @api.depends('dyeing_plan_id.dye_mill_id')
    def _compute_dye_mill_id(self):
        for line in self:
            # a colour already ordered stays with its mill; the others follow the plan
            if not line.purchase_line_ids.filtered(lambda p: p.state != 'cancel'):
                line.dye_mill_id = line.dyeing_plan_id.dye_mill_id or line.dye_mill_id

    @api.depends('qty_pcs')
    def _compute_qty_dozen(self):
        for line in self:
            line.qty_dozen = garment_calc.to_dozen(line.qty_pcs)

    @api.depends('qty_dozen', 'kg_per_dozen', 'dye_mill_id', 'dyeing_plan_id.loss_formula_id.dyeing_loss_pct',
                 'dyeing_plan_id.loss_formula_id.method')
    def _compute_required(self):
        for line in self:
            line.required_kg = line.qty_dozen * line.kg_per_dozen
            line.grey_required_kg = line.dyeing_plan_id.loss_formula_id.gross_up(
                line.required_kg, 'dyeing', partner=line.dye_mill_id or line.dyeing_plan_id.dye_mill_id,
                product_tmpl=line.dyed_product_id.product_tmpl_id)

    def _garment_grey_per_base(self):
        """Grey fabric per BOM_BASE_QTY of this dyed colour — the figure the dyeing BOM stores."""
        self.ensure_one()
        plan = self.dyeing_plan_id
        formula = plan.loss_formula_id or plan.company_id.garment_loss_formula_id
        if not formula:
            return BOM_BASE_QTY
        return formula.gross_up(BOM_BASE_QTY, 'dyeing', partner=self.dye_mill_id or plan.dye_mill_id,
                                product_tmpl=self.dyed_product_id.product_tmpl_id)

    @api.depends('purchase_line_ids.qty_received', 'purchase_line_ids.state', 'qty_rejected', 'required_kg',
                 'wastage_entered_kg')
    def _compute_tracking(self):
        Mixin = self.env['garment.stage.mixin']
        today = fields.Date.context_today(self)
        for line in self:
            product = line.dyed_product_id
            po_lines = line.purchase_line_ids
            sent_moves = Mixin._garment_sent_moves(po_lines)
            receipt_moves = Mixin._garment_receipt_moves(po_lines)
            line.qty_expected = Mixin._garment_po_qty(po_lines, product)
            line.qty_received = Mixin._garment_po_received(po_lines, product)
            line.qty_sent = sum(m.product_uom._compute_quantity(m.quantity, m.product_id.uom_id, round=False) for m in sent_moves)
            line.shortage_kg = max(line.required_kg - line.qty_received - line.qty_rejected, 0.0) if po_lines else 0.0
            if line.qty_sent:
                # grey sent that came back neither as dyed fabric nor as rejection (kg in kg out)
                line.wastage_kg = max(line.qty_sent - line.qty_received - line.qty_rejected, 0.0) if receipt_moves else 0.0
            else:
                line.wastage_kg = 0.0
            if line.wastage_entered_kg:
                line.wastage_kg = line.wastage_entered_kg      # what was recorded beats what is calculated
            # only a lot that has come back has a wastage percentage worth reading
            line.wastage_pct = (line.wastage_kg / line.qty_sent * 100.0) if (
                line.qty_sent and (receipt_moves or line.wastage_entered_kg)) else 0.0
            line.send_date = max(sent_moves.mapped('date')).date() if sent_moves else False
            line.actual_receipt_date = max(receipt_moves.mapped('date')).date() if receipt_moves else False
            planned = po_lines.mapped('date_planned')
            line.expected_receipt_date = max(planned).date() if planned else line.dyeing_plan_id.deadline
            finished = line.actual_receipt_date if line.shortage_kg <= 0 and receipt_moves else None
            line.delay_days = garment_calc.delay_days(
                line.dyeing_plan_id.deadline, finished, today if not finished and po_lines else None)

    def _garment_record_sent(self):
        for line in self:
            if line.dyed_product_id.uom_id.compare(line.qty_sent, line.qty_sent_recorded) != 0:
                line.qty_sent_recorded = line.qty_sent

    @api.constrains('lab_dip_id', 'colour_value_id')
    def _check_lab_dip(self):
        for line in self.filtered('lab_dip_id'):
            if line.lab_dip_id.state != 'approved':
                raise ValidationError(_("Lab dip %s is not approved.", line.lab_dip_id.name))
            if line.lab_dip_id.colour_value_id != line.colour_value_id:
                raise ValidationError(_(
                    "Lab dip %(dip)s is for colour %(dip_colour)s, not %(colour)s.",
                    dip=line.lab_dip_id.name, dip_colour=line.lab_dip_id.colour_value_id.name,
                    colour=line.colour_value_id.name))

    @api.constrains('qty_rejected', 'kg_per_dozen', 'qty_dozen', 'wastage_entered_kg')
    def _check_quantities(self):
        for line in self:
            if min(line.qty_rejected, line.kg_per_dozen, line.qty_dozen, line.wastage_entered_kg) < 0:
                raise ValidationError(_("Dyeing quantities cannot be negative."))

    def write(self, vals):
        if {'kg_per_dozen', 'qty_dozen', 'dyed_product_id', 'colour_value_id', 'lab_dip_id'} & set(vals):
            self.dyeing_plan_id._garment_check_unlocked()
        res = super().write(vals)
        if 'qty_rejected' in vals:
            self.dyeing_plan_id._garment_update_progress_state()
        return res
