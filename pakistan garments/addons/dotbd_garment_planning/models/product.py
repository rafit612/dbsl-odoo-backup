from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

GARMENT_ITEM_TYPES = [
    ('garment', 'Garment'),
    ('yarn', 'Yarn'),
    ('grey_fabric', 'Grey Fabric'),
    ('dyed_fabric', 'Dyed Fabric'),
    ('accessory', 'Accessory'),
    ('packing', 'Packing Material'),
]


GARMENT_TRACKED_TYPES = ('yarn', 'grey_fabric', 'dyed_fabric')


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    garment_style_id = fields.Many2one('garment.style', 'Style', index='btree_not_null',
                                      help="Style master of this garment (client spec point 5).")
    garment_fabric_quality_id = fields.Many2one('garment.fabric.quality', 'Fabric Quality',
                                                help="Construction, GSM, width and inspection tolerances (point 21).")
    garment_wastage_pct = fields.Float('Wastage (%)', digits=(5, 2),
                                       help="Extra quantity added when this item is put on a garment BOM (point 42).")
    garment_item_type = fields.Selection(GARMENT_ITEM_TYPES, 'Garment Item Type', index=True)
    yarn_count = fields.Char(help="Yarn count, e.g. 30/1 combed or 40D.")
    yarn_content = fields.Char(help="Fibre content, e.g. 100% cotton.")
    garment_fabric_type_id = fields.Many2one('garment.fabric.type', 'Fabric Type')
    bag_capacity = fields.Float(
        'Bag or Cone Size (kg)', digits=(12, 3),
        help="Yarn is bought in bags or cones of this weight; bags are always rounded up. "
             "Empty uses the company default.")
    # Cord and tape (the client's "Dori") are counted in bundles, not kilos: their register issues
    # "135-Bundle" and "280-Bundel" and the weight loss on dyeing runs near half, so a bundle count
    # that cannot be worked back from kilos is the only way the issue matches the paperwork.
    garment_bundle_weight_kg = fields.Float(
        'Bundle Weight (kg)', digits=(12, 4),
        help="For cord, tape or drawstring issued in bundles: the weight of one bundle, so a weight "
             "can be read as a bundle count and back again.")
    garment_grey_fabric_id = fields.Many2one(
        'product.product', 'Grey Fabric', domain=[('garment_item_type', '=', 'grey_fabric')],
        help="Grey fabric this dyed fabric is dyed from.")
    garment_yarn_composition_ids = fields.One2many(
        'garment.yarn.composition', 'fabric_tmpl_id', 'Yarn Composition')
    garment_size_consumption_ids = fields.One2many(
        'garment.size.consumption', 'product_tmpl_id', 'Fabric Consumption')
    garment_accessory_rule_ids = fields.One2many(
        'garment.accessory.rule', 'product_tmpl_id', 'Accessory Rules')

    @api.constrains('garment_yarn_composition_ids')
    def _check_yarn_composition(self):
        for template in self.filtered('garment_yarn_composition_ids'):
            total = sum(template.garment_yarn_composition_ids.mapped('share_pct'))
            if abs(total - 100.0) > 0.01:
                raise ValidationError(_(
                    "The yarn shares of %(fabric)s add up to %(total)s%%; they must add up to 100%%.",
                    fabric=template.display_name, total=round(total, 2)))

    @api.model_create_multi
    def create(self, vals_list):
        templates = super().create(vals_list)
        templates.filtered('garment_item_type')._garment_apply_item_type()
        return templates

    def write(self, vals):
        res = super().write(vals)
        if vals.get('garment_item_type'):
            self._garment_apply_item_type()
        return res

    def _garment_apply_item_type(self):
        """Storable goods; garments are made to order (MTO + Manufacture), so each sales order
        line gets its own production order linked to it."""
        mto = self.env.ref('stock.route_warehouse0_mto', raise_if_not_found=False)
        manufacture = self.env.ref('mrp.route_warehouse0_manufacture', raise_if_not_found=False)
        for template in self:
            vals = {}
            if template.type != 'consu' or not template.is_storable:
                vals.update(type='consu', is_storable=True)
            if template.garment_item_type == 'garment' and mto and manufacture:
                missing = (mto | manufacture) - template.route_ids
                if missing:
                    vals['route_ids'] = [fields.Command.link(route.id) for route in missing]
            company = template.company_id or self.env.company
            if (template.garment_item_type in GARMENT_TRACKED_TYPES and template.tracking == 'none'
                    and company.garment_lot_tracking):
                # points 12 and 79: yarn and fabric arrive with a lot, so a garment traces back to its yarn
                vals['tracking'] = 'lot'
            if template.garment_item_type == 'garment' and template.product_add_mode != 'matrix':
                # sales order: enter quantities in a colour x size grid (sale_product_matrix)
                vals['product_add_mode'] = 'matrix'
            if vals:
                super(ProductTemplate, template).write(vals)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _garment_attribute_value(self, attribute):
        """Value of `attribute` (e.g. company colour attribute) on this variant, or empty."""
        self.ensure_one()
        if not attribute:
            return self.env['product.attribute.value']
        ptav = self.product_template_attribute_value_ids.filtered(lambda v: v.attribute_id == attribute)
        return ptav.product_attribute_value_id[:1]

    def _garment_variant_for_colour(self, colour_value):
        """Variant of this product's template carrying `colour_value` (dyed fabric per colour).
        Templates without the colour attribute return their single variant."""
        template = self.product_tmpl_id
        variants = template.product_variant_ids
        if not colour_value:
            return variants[:1]
        match = variants.filtered(
            lambda v: colour_value in v.product_template_attribute_value_ids.product_attribute_value_id)
        if match:
            return match[:1]
        has_colour_attribute = colour_value.attribute_id in template.attribute_line_ids.attribute_id
        return self.browse() if has_colour_attribute else variants[:1]
