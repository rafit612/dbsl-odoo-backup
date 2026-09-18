"""Packing plan, cartons and the export packing list.

Client blueprint *Detail Garments Development Project*, points 48, 49 and 50. Packing is where a
shipment becomes a customs document: every carton is numbered, weighed and measured, and the packing
list that customs, the freight forwarder and the buyer read is printed from the same numbers.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class GarmentPackingPlan(models.Model):
    _name = 'garment.packing.plan'
    _description = 'Packing Plan'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.packing.plan'
    _garment_report_xmlid = 'dotbd_garment_planning.action_report_garment_packing_list'
    _garment_editable_states = ('draft',)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('packed', 'Packed'),
        ('shipped', 'Shipped'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    carton_type_id = fields.Many2one('garment.carton.type', 'Default Carton', tracking=True)
    packing_date = fields.Date('Packing Date', default=fields.Date.context_today)
    shipment_date = fields.Date('Shipment Date')
    export_country_id = fields.Many2one(related='sale_order_id.export_country_id', string='Destination')
    export_reference = fields.Char(related='sale_order_id.export_reference', string='Export Reference')
    picking_id = fields.Many2one('stock.picking', 'Delivery', copy=False,
                                 domain="[('garment_plan_id', '=', plan_id)]",
                                 help="Delivery this packing list belongs to (point 50).")
    carton_ids = fields.One2many('garment.packing.carton', 'packing_plan_id', 'Cartons', copy=True)
    carton_count = fields.Integer('Number of Cartons', compute='_compute_totals', store=True)
    qty_packed = fields.Float('Pieces Packed', compute='_compute_totals', store=True, digits=(12, 2))
    qty_ordered = fields.Float('Pieces Ordered', compute='_compute_order_quantities', digits=(12, 2))
    qty_balance = fields.Float('To Pack', compute='_compute_order_quantities', digits=(12, 2))
    net_kg = fields.Float('Net Weight', compute='_compute_totals', store=True, digits=(12, 3))
    has_cartons_to_weigh = fields.Boolean(compute='_compute_totals', store=True)
    gross_kg = fields.Float('Gross Weight', compute='_compute_totals', store=True, digits=(12, 3))
    cbm = fields.Float('Total CBM', compute='_compute_totals', store=True, digits=(12, 4))
    piece_weight_kg = fields.Float(
        'Weight per Garment (kg)', digits=(12, 3),
        help="Used by Estimate Weights when the garment itself carries no weight. Odoo keeps the weight on "
             "each product variant (colour/size), so one number here is quicker for a whole order.")
    note = fields.Char('Remarks')

    @api.depends('carton_ids.qty_pieces', 'carton_ids.net_kg', 'carton_ids.gross_kg', 'carton_ids.cbm')
    def _compute_totals(self):
        """Stored shipment totals; what is only shown on screen is computed separately (Odoo warns when
        one method feeds both stored and unstored fields)."""
        for plan in self:
            cartons = plan.carton_ids
            plan.carton_count = len(cartons)
            plan.qty_packed = sum(cartons.mapped('qty_pieces'))
            plan.net_kg = sum(cartons.mapped('net_kg'))
            plan.has_cartons_to_weigh = bool(cartons.filtered(lambda c: not c.net_kg))
            plan.gross_kg = sum(cartons.mapped('gross_kg'))
            plan.cbm = sum(cartons.mapped('cbm'))

    @api.depends('plan_id.line_ids.qty_pcs', 'qty_packed')
    def _compute_order_quantities(self):
        for plan in self:
            plan.qty_ordered = sum(plan.plan_id.line_ids.mapped('qty_pcs'))
            plan.qty_balance = max(plan.qty_ordered - plan.qty_packed, 0.0)

    def action_generate_cartons(self):
        """Number the cartons the order needs, filled colour by colour and size by size (point 48)."""
        self.ensure_one()
        self._garment_check_unlocked()
        carton_type = self.carton_type_id
        if not carton_type or not carton_type.max_pieces:
            raise UserError(_(
                "Choose a carton with a number of pieces per carton first "
                "(Garments → Configuration → Carton Types)."))
        Carton = self.env['garment.packing.carton']
        taken = set(self.carton_ids.mapped('carton_no'))
        number = len(taken)
        created = Carton
        for line in self.plan_id.line_ids:
            remaining = line.qty_pcs - sum(self.carton_ids.line_ids.filtered(
                lambda c: c.plan_line_id == line).mapped('qty_pieces'))
            while remaining > 0:
                number += 1
                carton_no = str(number).zfill(4)
                if carton_no in taken:
                    continue
                pieces = min(carton_type.max_pieces, remaining)
                created |= Carton.create({
                    'packing_plan_id': self.id,
                    'carton_no': carton_no,
                    'carton_type_id': carton_type.id,
                    'line_ids': [fields.Command.create({
                        'plan_line_id': line.id,
                        'qty_pieces': pieces,
                    })],
                })
                remaining -= pieces
        if not created:
            return self._garment_notify(_("Nothing to pack"), _(
                "Every piece of the order is already in a carton."), 'info')
        return self._garment_notify(_("Cartons numbered"), _(
            "%(count)s cartons of %(type)s. Weigh them on the Cartons tab, then print the packing list "
            "with the PDF button.", count=len(created), type=carton_type.name))

    def action_estimate_weights(self):
        """Fill the net weight of each carton from the garment's own weight, for the cartons not yet weighed.

        The store weighs cartons one by one; this is the first pass so the packing list is complete, and any
        carton can be corrected by hand afterwards.
        """
        self.ensure_one()
        without_weight = self.env['product.product']
        filled = self.env['garment.packing.carton']
        for carton in self.carton_ids.filtered(lambda c: not c.net_kg):
            net = 0.0
            for line in carton.line_ids:
                product = line.product_id
                weight = product.weight or self.piece_weight_kg
                if not weight:
                    without_weight |= product
                net += line.qty_pieces * weight
            if net:
                carton.net_kg = round(net, 3)
                filled |= carton
        if not filled:
            return self._garment_notify(_("Nothing to estimate"), _(
                "Either every carton is weighed already, or the garments have no weight. Type the "
                "Weight per Garment (kg) above, or set it on each product variant "
                "(Inventory → Products → the garment → Variants → tab Inventory → Weight)."),
                'info')
        message = _("%(count)s cartons weighed from the garment weight. Correct any carton by hand — the store's "
                    "scale wins.", count=len(filled))
        if without_weight:
            message += _(" No weight on: %s.", ", ".join(without_weight.mapped('display_name')[:3]))
        return self._garment_notify(_("Weights estimated"), message)

    def action_approve(self):
        self._garment_require_manager()
        for plan in self.filtered(lambda p: p.state == 'draft'):
            if not plan.carton_ids:
                raise UserError(_("Add the cartons of %s first.", plan.name))
            plan.state = 'approved'
        return True

    def action_packed(self):
        for plan in self.filtered(lambda p: p.state in ('draft', 'approved')):
            missing = plan.carton_ids.filtered(lambda c: not c.net_kg)
            if missing:
                raise UserError(_(
                    "Weigh every carton first; carton %s has no net weight.", missing[0].carton_no))
            plan.state = 'packed'
        return True

    def action_shipped(self):
        self.filtered(lambda p: p.state == 'packed').write({'state': 'shipped'})
        return True

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda p: p.state in ('approved', 'packed')).write({'state': 'draft'})

    def action_cancel(self):
        self.write({'state': 'cancel'})


class GarmentPackingCarton(models.Model):
    _name = 'garment.packing.carton'
    _description = 'Packing Carton'
    _order = 'packing_plan_id, carton_no, id'

    name = fields.Char(compute='_compute_name', store=True)
    packing_plan_id = fields.Many2one('garment.packing.plan', required=True, ondelete='cascade', index=True)
    plan_id = fields.Many2one(related='packing_plan_id.plan_id', store=True)
    company_id = fields.Many2one(related='packing_plan_id.company_id', store=True)
    state = fields.Selection(related='packing_plan_id.state')
    carton_no = fields.Char('Carton No.', required=True)
    carton_type_id = fields.Many2one('garment.carton.type', 'Carton Type')
    line_ids = fields.One2many('garment.packing.carton.line', 'carton_id', 'Contents', copy=True)
    qty_pieces = fields.Float('Pieces', compute='_compute_quantities', store=True, digits=(12, 2))
    net_kg = fields.Float('Net KG', digits=(12, 3))
    tare_kg = fields.Float('Carton Weight', compute='_compute_quantities', store=True, readonly=False, digits=(12, 3))
    gross_kg = fields.Float('Gross KG', compute='_compute_quantities', store=True, readonly=False, digits=(12, 3))
    length_cm = fields.Float('Length', compute='_compute_dimensions', store=True, readonly=False)
    width_cm = fields.Float('Width', compute='_compute_dimensions', store=True, readonly=False)
    height_cm = fields.Float('Height', compute='_compute_dimensions', store=True, readonly=False)
    cbm = fields.Float('CBM', compute='_compute_dimensions', store=True, digits=(12, 4))
    shipping_mark = fields.Char('Shipping Mark')
    note = fields.Char('Remarks')

    _carton_uniq = models.Constraint('UNIQUE(packing_plan_id, carton_no)',
                                     'This carton number already exists on this packing plan.')

    @api.depends('carton_no', 'packing_plan_id')
    def _compute_name(self):
        for carton in self:
            carton.name = _("Carton %s", carton.carton_no or '')

    @api.depends('line_ids.qty_pieces', 'net_kg', 'carton_type_id.tare_weight_kg')
    def _compute_quantities(self):
        for carton in self:
            carton.qty_pieces = sum(carton.line_ids.mapped('qty_pieces'))
            carton.tare_kg = carton.carton_type_id.tare_weight_kg
            carton.gross_kg = carton.net_kg + carton.tare_kg

    @api.depends('carton_type_id.length_cm', 'carton_type_id.width_cm', 'carton_type_id.height_cm',
                 'length_cm', 'width_cm', 'height_cm')
    def _compute_dimensions(self):
        for carton in self:
            carton_type = carton.carton_type_id
            length = carton.length_cm or carton_type.length_cm
            width = carton.width_cm or carton_type.width_cm
            height = carton.height_cm or carton_type.height_cm
            carton.length_cm, carton.width_cm, carton.height_cm = length, width, height
            carton.cbm = length * width * height / 1000000.0

    @api.constrains('net_kg', 'gross_kg')
    def _check_weights(self):
        for carton in self:
            if carton.net_kg < 0 or carton.gross_kg < 0:
                raise ValidationError(_("Carton weights cannot be negative."))
            if carton.gross_kg and carton.gross_kg < carton.net_kg:
                raise ValidationError(_(
                    "Gross weight cannot be below net weight on carton %s.", carton.carton_no))


class GarmentPackingCartonLine(models.Model):
    _name = 'garment.packing.carton.line'
    _description = 'Carton Content'
    _order = 'carton_id, id'

    carton_id = fields.Many2one('garment.packing.carton', required=True, ondelete='cascade', index=True)
    packing_plan_id = fields.Many2one(related='carton_id.packing_plan_id', store=True)
    plan_id = fields.Many2one(related='carton_id.plan_id', store=True)
    company_id = fields.Many2one(related='carton_id.company_id', store=True)
    plan_line_id = fields.Many2one('garment.plan.line', 'Order Line', required=True, ondelete='cascade')
    product_id = fields.Many2one(related='plan_line_id.product_id', store=True, string='Variant')
    colour_value_id = fields.Many2one(related='plan_line_id.colour_value_id', store=True, string='Colour')
    size_value_id = fields.Many2one(related='plan_line_id.size_value_id', store=True, string='Size')
    qty_pieces = fields.Float('Pieces', digits=(12, 2))

    @api.constrains('qty_pieces')
    def _check_qty(self):
        for line in self:
            if line.qty_pieces <= 0:
                raise ValidationError(_("A carton line must hold at least one piece."))
