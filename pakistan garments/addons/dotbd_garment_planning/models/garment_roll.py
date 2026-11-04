"""Fabric roll register: the roll-by-roll inspection of grey and dyed fabric.

Client blueprint *Detail Garments Development Project*, points 23, 24, 30 and 79. Rolls are the level at
which a mill is paid and a buyer claims: each roll carries its own weight, GSM, width, shrinkage, shade
and result, and can be tied to the stock lot so the garment can be traced back to the roll it was cut from.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

ROLL_STAGES = [
    ('grey', 'Grey Fabric'),
    ('dyed', 'Dyed Fabric'),
]
ROLL_RESULTS = [
    ('pending', 'To Inspect'),
    ('pass', 'Approved'),
    ('hold', 'On Hold'),
    ('fail', 'Rejected'),
]


class GarmentFabricRoll(models.Model):
    _name = 'garment.fabric.roll'
    _description = 'Fabric Roll'
    _order = 'plan_id, stage, product_id, roll_no, id'

    name = fields.Char(compute='_compute_name', store=True)
    stage = fields.Selection(ROLL_STAGES, required=True, default='grey', index=True)
    plan_id = fields.Many2one('garment.plan', 'Garment Plan', required=True, ondelete='cascade', index=True)
    fabric_plan_id = fields.Many2one('garment.fabric.plan', 'Yarn & Fabric Plan', ondelete='cascade', index=True)
    dyeing_plan_id = fields.Many2one('garment.dyeing.plan', 'Dyeing Plan', ondelete='cascade', index=True)
    company_id = fields.Many2one(related='plan_id.company_id', store=True)
    sale_order_id = fields.Many2one(related='plan_id.sale_order_id', store=True, string='Sales Order')
    product_id = fields.Many2one('product.product', 'Fabric', required=True,
                                 domain=[('garment_item_type', 'in', ('grey_fabric', 'dyed_fabric'))])
    colour_value_id = fields.Many2one('product.attribute.value', 'Colour')
    fabric_quality_id = fields.Many2one('garment.fabric.quality', 'Fabric Quality',
                                        compute='_compute_fabric_quality', store=True, readonly=False)
    vendor_id = fields.Many2one('res.partner', 'Mill')
    roll_no = fields.Char('Roll No.', required=True)
    lot_id = fields.Many2one('stock.lot', 'Lot / Batch', domain="[('product_id', '=', product_id)]")
    picking_id = fields.Many2one('stock.picking', 'Receipt')
    challan_no = fields.Char(related='picking_id.garment_challan_no', string='Challan No.', store=True)
    receipt_date = fields.Date('Received On', default=fields.Date.context_today)
    net_kg = fields.Float('Net KG', digits=(12, 3))
    length_m = fields.Float('Length (m)', digits=(12, 2))
    width_inch = fields.Float('Width (inch)', digits=(12, 2))
    gsm = fields.Float('GSM', digits=(12, 2))
    shrinkage_pct = fields.Float('Shrinkage (%)', digits=(5, 2))
    shade = fields.Char('Shade', help="Shade band or lab-dip reference this roll matches.")
    lab_dip_id = fields.Many2one('garment.lab.dip', 'Lab Dip')
    in_tolerance = fields.Boolean('Within Tolerance', compute='_compute_in_tolerance', store=True)
    result = fields.Selection(ROLL_RESULTS, default='pending', required=True, index=True, string='Result')
    defect_ids = fields.Many2many('garment.defect', string='Defects')
    location_id = fields.Many2one('stock.location', 'Stored In')
    note = fields.Char('Remarks')

    _roll_uniq = models.Constraint('UNIQUE(plan_id, stage, product_id, roll_no)',
                                   'This roll number already exists for that fabric on this plan.')

    @api.depends('roll_no', 'product_id')
    def _compute_name(self):
        for roll in self:
            roll.name = f"{roll.product_id.name or ''} · {roll.roll_no or ''}".strip(' ·')

    @api.depends('product_id')
    def _compute_fabric_quality(self):
        for roll in self:
            roll.fabric_quality_id = roll.product_id.product_tmpl_id.garment_fabric_quality_id

    @api.depends('fabric_quality_id', 'gsm', 'width_inch')
    def _compute_in_tolerance(self):
        """The fabric quality master decides whether a measured roll is acceptable (point 21)."""
        for roll in self:
            quality = roll.fabric_quality_id
            roll.in_tolerance = quality.garment_in_tolerance(roll.gsm, roll.width_inch) if quality else True

    @api.constrains('net_kg', 'gsm', 'width_inch', 'length_m')
    def _check_measures(self):
        for roll in self:
            if min(roll.net_kg, roll.gsm, roll.width_inch, roll.length_m) < 0:
                raise ValidationError(_("Roll measurements cannot be negative."))

    @api.model
    @api.model
    def _garment_next_roll_number(self, plan, stage, product):
        """The next free roll number for this fabric on this order, continuing across challans.

        Counted over every revision of the order: a revision is the same physical order, so the rolls
        received after it carry on from the ones received before (they were restarting at 001).
        """
        plans = plan.sale_order_id.garment_plan_ids or plan
        taken = self.search([('plan_id', 'in', plans.ids), ('stage', '=', stage),
                             ('product_id', '=', product.id)]).mapped('roll_no')
        numbers = [int(number) for number in taken if (number or '').isdigit()]
        return max(numbers, default=0) + 1

    @api.model
    def _garment_register_receipt(self, picking, product, quantity, lot=None):
        """Rolls for one fabric arriving on one challan (requirements 5 and 6).

        Driven by the quantity on this transfer, so a knitter delivering in four lots produces four
        sets of rolls, each carrying its own challan and lot number, instead of one set sized from the
        plan that nobody can tie back to a delivery.
        """
        stage = 'grey' if product.garment_item_type == 'grey_fabric' else 'dyed'
        plan_record = self._garment_receipt_stage_record(picking, product, stage)
        if not plan_record:
            raise UserError(_(
                "%(product)s on %(picking)s does not belong to a plan of this order, so there is no "
                "roll register to add it to.",
                product=product.display_name, picking=picking.name))
        plan = plan_record.plan_id
        company = plan.company_id or self.env.company
        standard = company.garment_roll_weight_kg or 20.0
        field = 'fabric_plan_id' if stage == 'grey' else 'dyeing_plan_id'
        colour = product.product_template_attribute_value_ids.product_attribute_value_id.filtered(
            lambda value: value.attribute_id == company.garment_colour_attribute_id)
        number = self._garment_next_roll_number(plan, stage, product)
        created = self.browse()
        remaining = quantity
        while remaining > 0.0001:
            created |= self.create({
                'plan_id': plan.id,
                field: plan_record.id,
                'stage': stage,
                'product_id': product.id,
                'colour_value_id': colour[:1].id,
                'vendor_id': picking.partner_id.id,
                'roll_no': str(number).zfill(3),
                'lot_id': lot.id if lot else False,
                'picking_id': picking.id,
                'receipt_date': picking.garment_challan_date or (
                    picking.date_done and picking.date_done.date()),
                'net_kg': round(min(standard, remaining), 3),
            })
            remaining -= standard
            number += 1
        return created

    @api.model
    def _garment_receipt_stage_record(self, picking, product, stage):
        """The yarn & fabric plan, or dyeing plan, this received fabric belongs to."""
        plans = picking.garment_plan_id
        if not plans:
            plans = picking.move_ids.purchase_line_id.order_id.garment_plan_id
        if stage == 'grey':
            return plans.fabric_plan_ids.filtered(
                lambda f: f.grey_product_id == product and f.state != 'cancel')[:1]
        return plans.dyeing_plan_ids.filtered(
            lambda d: d.state != 'cancel' and product in d.line_ids.dyed_product_id)[:1]

    def _garment_open_register(self, plan_record, stage, product, quantity, vendor=None, colour=None):
        """Create the missing rolls of a received quantity and open them.

        The standard roll weight of the company decides how many rolls a receipt is expected to hold;
        the inspector corrects the weight of every roll and records GSM, width, shrinkage and shade.
        """
        company = plan_record.company_id or self.env.company
        standard = company.garment_roll_weight_kg or 20.0
        plan = plan_record.plan_id
        field = 'fabric_plan_id' if stage == 'grey' else 'dyeing_plan_id'
        existing = self.search([('plan_id', '=', plan.id), ('stage', '=', stage),
                                ('product_id', '=', product.id)])
        expected = int(-(-(quantity or 0.0) // standard)) if quantity else 0
        taken = set(existing.mapped('roll_no'))
        created = self.browse()
        remaining = quantity or 0.0
        for number in range(1, expected + 1):
            roll_no = str(number).zfill(3)
            if roll_no not in taken:
                created |= self.create({
                    'plan_id': plan.id,
                    field: plan_record.id,
                    'stage': stage,
                    'product_id': product.id,
                    'colour_value_id': colour.id if colour else False,
                    'vendor_id': vendor.id if vendor else False,
                    'roll_no': roll_no,
                    'net_kg': round(min(standard, remaining), 3) if remaining > 0 else standard,
                })
            remaining -= standard
        rolls = existing | created
        return {
            'type': 'ir.actions.act_window',
            'name': _('Fabric Rolls'),
            'res_model': 'garment.fabric.roll',
            'view_mode': 'list,form',
            'domain': [('id', 'in', rolls.ids)],
            'context': {
                'default_plan_id': plan.id, f'default_{field}': plan_record.id,
                'default_stage': stage, 'default_product_id': product.id,
            },
        }

    def action_pass(self):
        self.write({'result': 'pass'})
        return True

    def action_hold(self):
        self.write({'result': 'hold'})
        return True

    def action_fail(self):
        self.write({'result': 'fail'})
        return True
