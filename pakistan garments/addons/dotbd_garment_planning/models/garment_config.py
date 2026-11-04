from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from . import garment_calc

ACCESSORY_METHODS = [
    ('per_piece', 'Per Piece'),
    ('per_dozen', 'Per Dozen'),
    ('percentage', 'Percentage of Quantity'),
    ('fixed', 'Fixed Quantity'),
    ('per_colour', 'Per Colour'),
    ('per_size', 'Per Size'),
    ('per_order', 'Per Order'),
    ('consumption', 'Consumption Based'),
]
# Rules whose quantity is not proportional to one garment: computed per order at release.
NON_LINEAR_METHODS = ('fixed', 'per_colour', 'per_size', 'per_order')


class GarmentFabricType(models.Model):
    _name = 'garment.fabric.type'
    _description = 'Fabric Type'
    _order = 'name'

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint('UNIQUE(name)', 'This fabric type already exists.')


class GarmentLossFormula(models.Model):
    _name = 'garment.loss.formula'
    _description = 'Garment Loss Formula'
    _order = 'sequence, id'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    fabric_type_id = fields.Many2one(
        'garment.fabric.type', help="Leave empty to use this formula for every fabric type.")
    knitting_loss_pct = fields.Float('Knitting Loss (%)', digits=(5, 2))
    dyeing_loss_pct = fields.Float('Dyeing Loss (%)', digits=(5, 2))
    cutting_allowance_pct = fields.Float('Cutting Allowance (%)', digits=(5, 2))
    method = fields.Selection([
        ('gross_up', 'Gross up: need / (1 - loss)'),
        ('markup', 'Mark up: need x (1 + loss)'),
    ], required=True, default='gross_up')
    active = fields.Boolean(default=True)

    @api.constrains('knitting_loss_pct', 'dyeing_loss_pct', 'cutting_allowance_pct')
    def _check_pct(self):
        for formula in self:
            for value in (formula.knitting_loss_pct, formula.dyeing_loss_pct, formula.cutting_allowance_pct):
                if value < 0 or value >= 100:
                    raise ValidationError(_("Loss percentages must be between 0 and 100."))

    @api.model
    def _garment_find(self, company, fabric_type=None):
        """Formula for a fabric type, else the company default, else the first active one."""
        domain = [('company_id', '=', company.id)]
        if fabric_type:
            formula = self.search(domain + [('fabric_type_id', '=', fabric_type.id)], limit=1)
            if formula:
                return formula
        return company.garment_loss_formula_id or self.search(domain + [('fabric_type_id', '=', False)], limit=1)

    def garment_loss_pct(self, stage, fabric_type=None, product_tmpl=None, partner=None, date=None):
        """Allowed loss % for a stage: a wastage rule wins, otherwise this formula (client spec point 67)."""
        formula = self[:1]
        fallback = {
            'knitting': formula.knitting_loss_pct,
            'dyeing': formula.dyeing_loss_pct,
            'cutting': formula.cutting_allowance_pct,
        }[stage] if formula else 0.0
        return self.env['garment.wastage.rule'].garment_allowed_pct(
            stage, fabric_type=fabric_type or formula.fabric_type_id, product_tmpl=product_tmpl,
            partner=partner, date=date, company=formula.company_id or self.env.company, fallback=fallback)

    def gross_up(self, need, stage, fabric_type=None, product_tmpl=None, partner=None, date=None):
        """need grossed up by the allowed loss for 'knitting', 'dyeing' or 'cutting'."""
        pct = self.garment_loss_pct(stage, fabric_type=fabric_type, product_tmpl=product_tmpl,
                                    partner=partner, date=date)
        if not pct:
            return need
        return garment_calc.gross_up(need, pct, self[:1].method or 'gross_up')


class GarmentYarnComposition(models.Model):
    _name = 'garment.yarn.composition'
    _description = 'Grey Fabric Yarn Composition'
    _order = 'sequence, id'
    _rec_names_search = ['fabric_tmpl_id', 'product_id']     # import matches the rows by garment / fabric / item

    sequence = fields.Integer(default=10)
    fabric_tmpl_id = fields.Many2one(
        'product.template', 'Grey Fabric', required=True, ondelete='cascade', index=True)
    product_id = fields.Many2one(
        'product.product', 'Yarn', required=True, domain=[('garment_item_type', '=', 'yarn')])
    share_pct = fields.Float('Share (%)', digits=(5, 2), default=100.0)

    @api.constrains('share_pct')
    def _check_share(self):
        if any(line.share_pct <= 0 or line.share_pct > 100 for line in self):
            raise ValidationError(_("Yarn share must be above 0 and at most 100%."))


class GarmentSizeConsumption(models.Model):
    _name = 'garment.size.consumption'
    _description = 'Size-wise Fabric Consumption'
    _order = 'product_tmpl_id, fabric_tmpl_id, size_value_id'
    _rec_names_search = ['product_tmpl_id', 'fabric_tmpl_id']     # import matches the rows by garment / fabric / item

    product_tmpl_id = fields.Many2one(
        'product.template', 'Garment', required=True, ondelete='cascade', index=True,
        domain=[('garment_item_type', '=', 'garment')])
    fabric_tmpl_id = fields.Many2one(
        'product.template', 'Dyed Fabric', required=True, domain=[('garment_item_type', '=', 'dyed_fabric')])
    fabric_role = fields.Selection([
        ('main', 'Main Fabric'), ('secondary', 'Secondary Fabric'), ('other', 'Other Fabric'),
    ], default='main', required=True)
    size_value_id = fields.Many2one(
        'product.attribute.value', 'Size',
        help="Leave empty to use the consumption for every size of the garment.")
    kg_per_piece = fields.Float('KG per Piece', digits=(12, 4), required=True)

    _garment_fabric_size_uniq = models.UniqueIndex(
        '(product_tmpl_id, fabric_tmpl_id, COALESCE(size_value_id, 0))',
        'A consumption for this garment, fabric and size already exists.',
    )

    @api.constrains('kg_per_piece')
    def _check_kg(self):
        if any(line.kg_per_piece <= 0 for line in self):
            raise ValidationError(_("KG per piece must be greater than 0."))

    @api.model
    def _garment_lookup(self, product_tmpl, size_value):
        """{dyed fabric template: (kg per piece, role)} for one garment size; size-specific wins."""
        result = {}
        records = self.search([('product_tmpl_id', '=', product_tmpl.id)])
        for rec in records.filtered(lambda r: not r.size_value_id):
            result[rec.fabric_tmpl_id] = (rec.kg_per_piece, rec.fabric_role)
        for rec in records.filtered(lambda r: size_value and r.size_value_id == size_value):
            result[rec.fabric_tmpl_id] = (rec.kg_per_piece, rec.fabric_role)
        return result


class GarmentAccessoryRule(models.Model):
    _name = 'garment.accessory.rule'
    _description = 'Garment Accessory Rule'
    _order = 'product_tmpl_id, sequence, id'
    _rec_names_search = ['product_tmpl_id', 'component_id']     # import matches the rows by garment / fabric / item

    sequence = fields.Integer(default=10)
    product_tmpl_id = fields.Many2one(
        'product.template', 'Garment', required=True, ondelete='cascade', index=True,
        domain=[('garment_item_type', '=', 'garment')])
    component_id = fields.Many2one('product.product', 'Component', required=True)
    section = fields.Selection([
        ('accessory', 'Accessory'), ('packing', 'Packing'), ('fabric', 'Other Fabric'),
    ], default='accessory', required=True)
    calc_method = fields.Selection(ACCESSORY_METHODS, 'Calculation', required=True, default='per_piece')
    factor = fields.Float(digits=(12, 4), default=1.0, required=True,
                          help="Quantity per piece, per dozen, per colour, per size or per order; "
                               "percentage for the percentage method.")
    pack_size = fields.Float(
        'Pieces per Pack', digits=(12, 2),
        help="For cartons and similar: garments per pack, the quantity is rounded up to whole packs.")
    rounding = fields.Selection([('none', 'No Rounding'), ('up', 'Round Up')], default='none', required=True)
    colour_value_ids = fields.Many2many(
        'product.attribute.value', 'garment_accessory_rule_colour_rel', 'rule_id', 'value_id',
        'Only Colours', help="Leave empty for every colour.")
    size_value_ids = fields.Many2many(
        'product.attribute.value', 'garment_accessory_rule_size_rel', 'rule_id', 'value_id',
        'Only Sizes', help="Leave empty for every size.")
    # Client spec point 42: every accessory carries its own wastage and its own lead time
    wastage_pct = fields.Float('Wastage (%)', digits=(5, 2), compute='_compute_wastage_pct', store=True,
                               readonly=False,
                               help="Extra quantity added on the BOM for this component; "
                                    "empty uses the wastage set on the product.")
    lead_time_days = fields.Integer('Lead Time (days)', compute='_compute_wastage_pct', store=True, readonly=False,
                                    help="Days the supplier needs; used to plan when to order the component.")
    is_linear = fields.Boolean(compute='_compute_is_linear')

    @api.depends('component_id')
    def _compute_wastage_pct(self):
        for rule in self:
            rule.wastage_pct = rule.component_id.product_tmpl_id.garment_wastage_pct
            seller = rule.component_id.seller_ids[:1]
            rule.lead_time_days = seller.delay if seller else 0

    @api.depends('calc_method', 'pack_size', 'rounding')
    def _compute_is_linear(self):
        for rule in self:
            rule.is_linear = (
                rule.calc_method not in NON_LINEAR_METHODS
                and not rule.pack_size
                and rule.rounding == 'none'
            )

    @api.constrains('factor', 'pack_size')
    def _check_factor(self):
        if any(rule.factor < 0 or rule.pack_size < 0 for rule in self):
            raise ValidationError(_("Factor and pieces per pack cannot be negative."))

    def _applies_to(self, colour_value, size_value):
        self.ensure_one()
        if self.colour_value_ids and colour_value not in self.colour_value_ids:
            return False
        if self.size_value_ids and size_value not in self.size_value_ids:
            return False
        return True

    def _qty_per_piece(self):
        """BOM line quantity for one garment (linear rules only), wastage included."""
        self.ensure_one()
        return garment_calc.accessory_qty(self.calc_method, self.factor, 1.0) * self._garment_wastage_factor()

    def _garment_wastage_factor(self):
        """1 + the component's own wastage (client spec point 42)."""
        self.ensure_one()
        pct = self.wastage_pct or self.component_id.product_tmpl_id.garment_wastage_pct or 0.0
        return 1.0 + pct / 100.0

    def _order_qty(self, lines):
        """Total component quantity for plan lines this rule applies to."""
        self.ensure_one()
        lines = lines.filtered(lambda l: self._applies_to(l.colour_value_id, l.size_value_id))
        qty_pcs = sum(lines.mapped('qty_pcs'))
        qty = garment_calc.accessory_qty(
            self.calc_method, self.factor, qty_pcs,
            pack_size=self.pack_size, rounding=self.rounding,
            colour_count=len(lines.colour_value_id) or 1,
            size_count=len(lines.size_value_id) or 1,
        )
        if self.rounding == 'up' or self.pack_size:
            return qty, lines      # whole packs and cartons: wastage would break the rounding
        return qty * self._garment_wastage_factor(), lines


class GarmentLabDip(models.Model):
    _name = 'garment.lab.dip'
    _description = 'Lab Dip'
    _inherit = ['mail.thread']
    _order = 'submitted_date desc, id desc'

    name = fields.Char('Lab Dip Reference', required=True, tracking=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    colour_value_id = fields.Many2one('product.attribute.value', 'Colour', required=True, tracking=True)
    partner_id = fields.Many2one('res.partner', 'Buyer', tracking=True)
    dye_mill_id = fields.Many2one('res.partner', 'Dye Mill', tracking=True)
    fabric_tmpl_id = fields.Many2one('product.template', 'Dyed Fabric',
                                     domain=[('garment_item_type', '=', 'dyed_fabric')])
    shade_reference = fields.Char()
    submitted_date = fields.Date(default=fields.Date.context_today)
    approved_date = fields.Date(readonly=True, tracking=True)
    state = fields.Selection([
        ('submitted', 'Submitted'), ('approved', 'Approved'), ('rejected', 'Rejected'),
    ], default='submitted', required=True, tracking=True)
    note = fields.Text()

    def action_approve(self):
        self.write({'state': 'approved', 'approved_date': fields.Date.context_today(self)})

    def action_reject(self):
        self.write({'state': 'rejected', 'approved_date': False})

    def action_reset(self):
        self.write({'state': 'submitted', 'approved_date': False})
