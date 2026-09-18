"""Embroidery and printing stage.

Client blueprint *Detail Garments Development Project*, points 36 to 39. Cut panels leave the factory
to an embroidery or printing vendor and must come back counted: what was sent, what came back, what was
rejected and what it cost. The stage is optional — an order without embroidery simply has no plan.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class GarmentEmbroideryPlan(models.Model):
    _name = 'garment.embroidery.plan'
    _description = 'Embroidery / Printing Plan'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.embroidery.plan'
    _garment_report_xmlid = 'dotbd_garment_planning.action_report_garment_embroidery'
    _garment_editable_states = ('draft',)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('sent', 'Sent to Vendor'),
        ('processing', 'In Process'),
        ('received', 'Received'),
        ('done', 'Completed'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    process_kind = fields.Selection([
        ('embroidery', 'Embroidery'),
        ('printing', 'Printing'),
        ('washing', 'Washing'),
        ('other', 'Other'),
    ], 'Process', default='embroidery', required=True, tracking=True)
    process_type_id = fields.Many2one('garment.process.type', 'Process Type',
                                      domain="[('kind', '=', process_kind)]")
    vendor_id = fields.Many2one('res.partner', 'Vendor', tracking=True)
    service_product_id = fields.Many2one(
        'product.product', 'Service', domain=[('type', '=', 'service')],
        help="Service bought from the vendor; leave empty to price the order by hand.")
    planning_date = fields.Date(default=fields.Date.context_today)
    deadline = fields.Date('Deadline', tracking=True)
    line_ids = fields.One2many('garment.embroidery.plan.line', 'embroidery_plan_id', 'Colour x Size', copy=True)
    purchase_order_ids = fields.One2many('purchase.order', 'garment_embroidery_plan_id', 'Purchase Orders')
    purchase_count = fields.Integer(compute='_compute_purchase_count')
    qty_planned = fields.Float('Planned Pcs', compute='_compute_totals', store=True, digits=(12, 2))
    qty_sent = fields.Float('Sent Pcs', compute='_compute_totals', store=True, digits=(12, 2))
    qty_received = fields.Float('Received Pcs', compute='_compute_totals', store=True, digits=(12, 2))
    qty_rejected = fields.Float('Rejected Pcs', compute='_compute_totals', store=True, digits=(12, 2))
    qty_balance = fields.Float('Balance', compute='_compute_totals', store=True, digits=(12, 2))
    cost_total = fields.Float('Process Cost', compute='_compute_totals', store=True, digits=(12, 2))
    delay_days = fields.Integer(compute='_compute_delay_days')
    has_lines_to_order = fields.Boolean(compute='_compute_has_lines_to_order')
    has_lines_to_receive = fields.Boolean(compute='_compute_has_lines_to_receive')
    note = fields.Char('Remarks')

    @api.depends('line_ids.qty_planned', 'line_ids.qty_sent', 'line_ids.qty_received', 'line_ids.qty_rejected',
                 'line_ids.rate')
    def _compute_totals(self):
        """Stored totals only; screen-only fields have their own compute (Odoo warns when one method
        feeds both stored and unstored fields)."""
        for plan in self:
            lines = plan.line_ids
            plan.qty_planned = sum(lines.mapped('qty_planned'))
            plan.qty_sent = sum(lines.mapped('qty_sent'))
            plan.qty_received = sum(lines.mapped('qty_received'))
            plan.qty_rejected = sum(lines.mapped('qty_rejected'))
            plan.qty_balance = max(plan.qty_sent - plan.qty_received - plan.qty_rejected, 0.0)
            plan.cost_total = sum(line.qty_received * line.rate for line in lines)

    @api.depends('purchase_order_ids')
    def _compute_purchase_count(self):
        for plan in self:
            plan.purchase_count = len(plan.purchase_order_ids)

    @api.depends('deadline', 'state', 'line_ids.actual_receipt_date')
    def _compute_delay_days(self):
        today = fields.Date.context_today(self)
        for plan in self:
            receipts = [d for d in plan.line_ids.mapped('actual_receipt_date') if d]
            last = max(receipts) if receipts else None
            if plan.deadline:
                reference = last or (today if plan.state not in ('done', 'cancel') else None)
                plan.delay_days = (reference - plan.deadline).days if reference and reference > plan.deadline else 0
            else:
                plan.delay_days = 0

    @api.depends('line_ids.purchase_line_ids.state', 'state')
    def _compute_has_lines_to_order(self):
        for plan in self:
            plan.has_lines_to_order = bool(plan.line_ids.filtered(
                lambda l: not l.purchase_line_ids.filtered(lambda p: p.state != 'cancel')))

    @api.depends('line_ids.qty_sent', 'line_ids.qty_received', 'line_ids.qty_rejected')
    def _compute_has_lines_to_receive(self):
        for plan in self:
            plan.has_lines_to_receive = bool(plan.line_ids.filtered(
                lambda l: l.qty_sent and l.qty_received + l.qty_rejected < l.qty_sent))

    def action_receive_all(self):
        """Fill Received with everything that is not rejected, on every line still open.

        Typing Received on every colour and size is the step people forget: the pieces are back in the factory
        but the plan still shows them at the vendor.
        """
        today = fields.Date.context_today(self)
        filled = self.env['garment.embroidery.plan.line']
        for plan in self:
            for line in plan.line_ids.filtered(lambda l: l.qty_sent and l.qty_received + l.qty_rejected < l.qty_sent):
                line.write({
                    'qty_received': max(line.qty_sent - line.qty_rejected, 0.0),
                    'actual_receipt_date': line.actual_receipt_date or today,
                })
                filled |= line
        if not filled:
            return self._garment_notify(_("Nothing to receive"), _(
                "Every line already says what came back. Type the pieces in the Received column to change it."),
                'info')
        return self._garment_notify(_("Received"), _(
            "%(count)s lines: received = sent − rejected. Correct any line by hand in the Received column, and "
            "put the defects and the quality result beside it.", count=len(filled)))

    def action_generate_lines(self):
        """One line per colour and size of the order (point 36)."""
        for plan in self:
            plan._garment_check_unlocked()
            existing = plan.line_ids.plan_line_id
            values = []
            for line in plan.plan_id.line_ids - existing:
                values.append(fields.Command.create({
                    'plan_line_id': line.id,
                    'qty_planned': line.qty_pcs,
                }))
            plan.line_ids = values
        return self._garment_notify(_("Colours and sizes added"), _(
            "Set the rate per piece, then Approve and create the vendor order."))

    def action_approve(self):
        self._garment_require_manager()
        for plan in self.filtered(lambda p: p.state == 'draft'):
            if not plan.line_ids:
                raise UserError(_("Add the colours and sizes of %s first.", plan.name))
            plan.state = 'approved'
        return True

    def action_create_po(self):
        """One purchase order to the embroidery or printing vendor (point 37)."""
        orders = self._garment_create_orders()
        return self._garment_notify(_("Vendor order created"), _(
            "%(orders)s to %(vendor)s. Open it with the Purchases button and confirm it; then record what is "
            "sent and what comes back on the colour and size lines.",
            orders=", ".join(orders.mapped('name')), vendor=", ".join(orders.partner_id.mapped('name'))))

    def _garment_create_orders(self):
        orders = self.env['purchase.order']
        for plan in self:
            if plan.state not in ('approved', 'sent', 'processing'):
                raise UserError(_("Approve %s before creating the vendor order.", plan.name))
            if not plan.vendor_id:
                raise UserError(_("Set the vendor of %s.", plan.name))
            lines = plan.line_ids.filtered(
                lambda l: not l.purchase_line_ids.filtered(lambda p: p.state != 'cancel') and l.qty_planned)
            if not lines:
                raise UserError(_("Every line of %s is already ordered.", plan.name))
            product = plan.service_product_id or plan._garment_default_service()
            order = self.env['purchase.order'].create(plan.plan_id._garment_link_document({
                'partner_id': plan.vendor_id.id,
                'company_id': plan.company_id.id,
                'origin': "%s / %s / %s" % (plan.plan_id.name, plan.sale_order_id.name, plan.name),
                'garment_stage': 'other',
                'garment_embroidery_plan_id': plan.id,
                'order_line': [fields.Command.create({
                    'product_id': product.id,
                    'name': "%s %s %s" % (plan.process_type_id.name or dict(
                        plan._fields['process_kind'].selection).get(plan.process_kind),
                        line.colour_value_id.name or '', line.size_value_id.name or ''),
                    'product_qty': line.qty_planned,
                    'price_unit': line.rate,
                    'date_planned': fields.Datetime.to_datetime(plan.deadline) or fields.Datetime.now(),
                    'garment_embroidery_line_id': line.id,
                }) for line in lines],
            }))
            orders |= order
        return orders

    def _garment_default_service(self):
        """A service product for the process, created once per company."""
        self.ensure_one()
        label = dict(self._fields['process_kind'].selection).get(self.process_kind, _('Process'))
        Product = self.env['product.product'].sudo()
        product = Product.search([('name', '=', label), ('type', '=', 'service'),
                                  ('purchase_ok', '=', True)], limit=1)
        if not product:
            product = Product.create({'name': label, 'type': 'service', 'purchase_ok': True, 'sale_ok': False})
        return product

    def action_send(self):
        self.filtered(lambda p: p.state == 'approved').write({'state': 'sent'})
        return True

    def action_done(self):
        for plan in self.filtered(lambda p: p.state not in ('done', 'cancel')):
            plan.state = 'done'
        return True

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda p: p.state in ('approved', 'sent')).write({'state': 'draft'})

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_view_purchases(self):
        return self.plan_id._garment_action('purchase.order', self.purchase_order_ids, _('Purchase Orders'))

    def _garment_update_progress_state(self):
        for plan in self.filtered(lambda p: p.state in ('approved', 'sent', 'processing')):
            lines = plan.line_ids
            sent = lines.filtered('qty_sent')
            everything_sent = sent and plan.qty_sent >= plan.qty_planned
            if everything_sent and all(l.qty_received + l.qty_rejected >= l.qty_sent for l in sent):
                plan.state = 'received'
            elif plan.qty_received:
                plan.state = 'processing'
            elif plan.qty_sent:
                plan.state = 'sent'


class GarmentEmbroideryPlanLine(models.Model):
    _name = 'garment.embroidery.plan.line'
    _description = 'Embroidery / Printing Line'
    _order = 'embroidery_plan_id, colour_value_id, size_value_id, id'

    embroidery_plan_id = fields.Many2one('garment.embroidery.plan', required=True, ondelete='cascade', index=True)
    plan_id = fields.Many2one(related='embroidery_plan_id.plan_id', store=True)
    company_id = fields.Many2one(related='embroidery_plan_id.company_id', store=True)
    state = fields.Selection(related='embroidery_plan_id.state')
    vendor_id = fields.Many2one(related='embroidery_plan_id.vendor_id', store=True)
    process_kind = fields.Selection(related='embroidery_plan_id.process_kind', store=True)
    plan_line_id = fields.Many2one('garment.plan.line', 'Order Line', required=True, ondelete='cascade')
    product_id = fields.Many2one(related='plan_line_id.product_id', store=True, string='Variant')
    colour_value_id = fields.Many2one(related='plan_line_id.colour_value_id', store=True, string='Colour')
    size_value_id = fields.Many2one(related='plan_line_id.size_value_id', store=True, string='Size')
    qty_planned = fields.Float('Planned', digits=(12, 2))
    qty_sent = fields.Float('Sent', digits=(12, 2))
    qty_received = fields.Float('Received', digits=(12, 2))
    qty_rejected = fields.Float('Rejected', digits=(12, 2))
    qty_balance = fields.Float('Balance', compute='_compute_balance', store=True, digits=(12, 2))
    rate = fields.Float('Rate per Piece', digits='Product Price')
    cost = fields.Float('Cost', compute='_compute_balance', store=True, digits=(12, 2))
    defect_ids = fields.Many2many('garment.defect', string='Defects')
    quality_result = fields.Selection([
        ('pending', 'To Inspect'),
        ('pass', 'Approved'),
        ('fail', 'Rejected'),
    ], default='pending', required=True, string='Quality')
    send_date = fields.Date('Sent On')
    expected_receipt_date = fields.Date('Expected Back')
    actual_receipt_date = fields.Date('Received On')
    purchase_line_ids = fields.One2many('purchase.order.line', 'garment_embroidery_line_id', 'PO Lines')
    note = fields.Char('Remarks')

    @api.depends('qty_sent', 'qty_received', 'qty_rejected', 'rate')
    def _compute_balance(self):
        for line in self:
            line.qty_balance = max(line.qty_sent - line.qty_received - line.qty_rejected, 0.0)
            line.cost = line.qty_received * line.rate

    @api.constrains('qty_planned', 'qty_sent', 'qty_received', 'qty_rejected')
    def _check_quantities(self):
        for line in self:
            if min(line.qty_planned, line.qty_sent, line.qty_received, line.qty_rejected) < 0:
                raise ValidationError(_("Embroidery quantities cannot be negative."))
            if line.qty_received + line.qty_rejected > line.qty_sent:
                raise ValidationError(_(
                    "More pieces came back than were sent for %s.", line.product_id.display_name))

    def write(self, vals):
        res = super().write(vals)
        if {'qty_sent', 'qty_received', 'qty_rejected'} & set(vals):
            self.embroidery_plan_id._garment_update_progress_state()
        return res
