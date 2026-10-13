from odoo import api, fields, models


class MetalCutKind(models.Model):
    """A kind of cut: which machine does it and what usually comes out (Mother Coil → Coils on the slitting line...).

    Choosing it on a cutting order fills the forms and makes the work order for that work centre."""
    _name = 'metal.cut.kind'
    _description = 'Kind of Cut'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', 'Company')
    workcenter_id = fields.Many2one('mrp.workcenter', 'Work Centre', check_company=True,
                                    help="The machine or team that does this cut. The order shows there in Shop Floor.")
    input_form_id = fields.Many2one('uom.uom', 'Input Form', help="What is cut: Mother Coil, Coil, Piece...")
    output_form_id = fields.Many2one('uom.uom', 'Output Form', help="What comes out: offered on new output lines.")
    duration = fields.Float('Usual Duration (minutes)', help="Expected time of the work order.")
    note = fields.Char('What it is')


class MetalCutOutput(models.Model):
    """One thing that comes out of a cutting order: a product in a form, counted and weighed."""
    _name = 'metal.cut.output'
    _description = 'Cutting Output'
    _order = 'sequence, id'
    _check_company_auto = True

    production_id = fields.Many2one('mrp.production', 'Cutting Order', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='production_id.company_id', store=True)
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one('product.product', 'Output Product', required=True, check_company=True,
                                 domain="[('is_storable', '=', True)]")
    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    count_uom_id = fields.Many2one('uom.uom', 'Form', compute='_compute_count_uom_id', store=True, readonly=False,
                                   precompute=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit')
    weight_qty = fields.Float('Weight', digits='Product Unit')
    location_dest_id = fields.Many2one('stock.location', 'Put In', check_company=True,
                                       domain="[('usage', '=', 'internal')]",
                                       help="Empty: the store the input coil is in.")
    lot_id = fields.Many2one('stock.lot', 'Lot', readonly=True, copy=False)

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for output in self:
            output.mt_allowed_count_uom_ids = output.product_id.product_tmpl_id.mt_form_ids.count_uom_id

    @api.depends('product_id')
    def _compute_count_uom_id(self):
        for output in self:
            forms = output.product_id.product_tmpl_id.mt_form_ids.count_uom_id
            wanted = output.production_id.mt_cut_kind_id.output_form_id
            if output.count_uom_id and (not forms or output.count_uom_id in forms):
                continue
            output.count_uom_id = wanted if wanted and (not forms or wanted in forms) else forms[:1] or wanted

    @api.onchange('count_qty', 'count_uom_id')
    def _onchange_count(self):
        """Typing the number offers the weight (number × the form's usual weight); the real weight is typed after."""
        for output in self:
            form = output.product_id.product_tmpl_id.mt_form_ids.filtered(lambda f: f.count_uom_id == output.count_uom_id)[:1]
            if form.weight and output.count_qty and not output.weight_qty:
                output.weight_qty = output.count_qty * form.weight
