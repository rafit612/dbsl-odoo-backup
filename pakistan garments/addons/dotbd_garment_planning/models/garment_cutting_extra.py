"""Cutting marker and cut-piece register.

Client blueprint *Detail Garments Development Project*, points 33, 34 and 35. The marker says how the
fabric is laid and cut; the cut-piece register says where the cut panels are between cutting and sewing.
"""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class GarmentCuttingMarker(models.Model):
    """Lay length, layers and the size ratio of one lay (point 33)."""
    _name = 'garment.cutting.marker'
    _description = 'Cutting Marker'
    _order = 'cutting_plan_id, id'

    name = fields.Char('Marker No.', required=True, default=lambda self: _('New'))
    cutting_plan_id = fields.Many2one('garment.cutting.plan', required=True, ondelete='cascade', index=True)
    plan_id = fields.Many2one(related='cutting_plan_id.plan_id', store=True)
    session_id = fields.Many2one('garment.cutting.session', 'Cutting Session', index='btree_not_null',
                                 ondelete='set null', domain="[('cutting_plan_id', '=', cutting_plan_id)]")
    company_id = fields.Many2one(related='cutting_plan_id.company_id', store=True)
    state = fields.Selection(related='cutting_plan_id.state')
    colour_value_id = fields.Many2one('product.attribute.value', 'Colour')
    fabric_product_id = fields.Many2one('product.product', 'Fabric',
                                        domain=[('garment_item_type', 'in', ('dyed_fabric', 'grey_fabric'))])
    marker_length_m = fields.Float('Lay Length (m)', digits=(12, 2))
    marker_width_inch = fields.Float('Marker Width (inch)', digits=(12, 2))
    layers = fields.Integer('Layers (plies)', default=1)
    marker_efficiency = fields.Float('Marker Efficiency (%)', digits=(5, 2), default=85.0)
    ratio_line_ids = fields.One2many('garment.cutting.marker.line', 'marker_id', 'Size Ratio of One Layer',
                                     copy=True)
    pieces_per_layer = fields.Integer('Pieces per Layer', compute='_compute_pieces', store=True)
    total_pieces = fields.Integer('Pieces Cut', compute='_compute_pieces', store=True)
    fabric_kg = fields.Float('Fabric Used (kg)', digits=(12, 2))
    kg_per_piece = fields.Float('KG per Piece', compute='_compute_pieces', store=True, digits=(12, 4))
    note = fields.Char('Remarks')

    ratio_missing = fields.Boolean(compute='_compute_ratio_summary',
                                   help="No size ratio yet, so this marker cannot say how many pieces it cuts.")
    ratio_summary = fields.Char('Size Ratio', compute='_compute_ratio_summary',
                                help="Pieces of each size in one layer, e.g. S 1 / M 2 / L 1.")

    @api.depends('ratio_line_ids.size_value_id', 'ratio_line_ids.pieces')
    def _compute_ratio_summary(self):
        for marker in self:
            marker.ratio_missing = not sum(marker.ratio_line_ids.mapped('pieces'))
            marker.ratio_summary = " / ".join(
                f"{line.size_value_id.name} {line.pieces:g}" for line in marker.ratio_line_ids
            ) or _("no size ratio yet")

    @api.depends('ratio_line_ids.pieces', 'layers', 'fabric_kg')
    def _compute_pieces(self):
        for marker in self:
            per_layer = sum(marker.ratio_line_ids.mapped('pieces'))
            marker.pieces_per_layer = per_layer
            marker.total_pieces = per_layer * max(marker.layers, 0)
            marker.kg_per_piece = (marker.fabric_kg / marker.total_pieces) if marker.total_pieces else 0.0

    @api.constrains('layers', 'marker_length_m', 'fabric_kg', 'marker_efficiency')
    def _check_values(self):
        for marker in self:
            if marker.layers < 0 or marker.marker_length_m < 0 or marker.fabric_kg < 0:
                raise ValidationError(_("Marker values cannot be negative."))
            if not 0 <= marker.marker_efficiency <= 100:
                raise ValidationError(_("Marker efficiency is a percentage between 0 and 100."))


class GarmentCuttingMarkerLine(models.Model):
    _name = 'garment.cutting.marker.line'
    _description = 'Cutting Marker Size Ratio'
    _order = 'marker_id, size_value_id, id'

    marker_id = fields.Many2one('garment.cutting.marker', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='marker_id.company_id', store=True)
    size_value_id = fields.Many2one('product.attribute.value', 'Size', required=True)
    pieces = fields.Integer('Pieces of this Size', default=1,
                            help="How many pieces of this size the marker holds in ONE layer.")

    @api.constrains('pieces')
    def _check_pieces(self):
        for line in self:
            if line.pieces < 0:
                raise ValidationError(_("Pieces per layer cannot be negative."))


class GarmentCutPiece(models.Model):
    """Bundles of cut panels, with the location they are sitting in (points 35, 51, 78)."""
    _name = 'garment.cut.piece'
    _description = 'Cut Piece Bundle'
    _order = 'cutting_plan_id, colour_value_id, size_value_id, bundle_no, id'

    name = fields.Char(compute='_compute_name', store=True)
    cutting_plan_id = fields.Many2one('garment.cutting.plan', required=True, ondelete='cascade', index=True)
    cutting_line_id = fields.Many2one('garment.cutting.plan.line', 'Colour / Size Line', ondelete='cascade')
    plan_id = fields.Many2one(related='cutting_plan_id.plan_id', store=True)
    company_id = fields.Many2one(related='cutting_plan_id.company_id', store=True)
    marker_id = fields.Many2one('garment.cutting.marker', 'Marker')
    session_id = fields.Many2one('garment.cutting.session', 'Cutting Session', index='btree_not_null',
                                 ondelete='set null')
    bundle_no = fields.Char('Bundle No.', required=True)
    colour_value_id = fields.Many2one('product.attribute.value', 'Colour')
    size_value_id = fields.Many2one('product.attribute.value', 'Size')
    qty_pieces = fields.Float('Pieces', digits=(12, 2))
    qty_returned = fields.Float('Returned', digits=(12, 2))
    location_id = fields.Many2one('stock.location', 'Location', domain=[('usage', '=', 'internal')],
                                  help="Where the bundle is now: cutting floor, embroidery, sewing…")
    state = fields.Selection([
        ('cut', 'Cut'),
        ('embroidery', 'At Embroidery / Printing'),
        ('sewing', 'Issued to Sewing'),
        ('returned', 'Returned'),
        ('scrapped', 'Scrapped'),
    ], default='cut', required=True, index=True)
    note = fields.Char('Remarks')

    _bundle_uniq = models.Constraint('UNIQUE(cutting_plan_id, bundle_no)',
                                     'This bundle number already exists on this cutting plan.')

    @api.depends('bundle_no', 'colour_value_id', 'size_value_id')
    def _compute_name(self):
        for bundle in self:
            parts = [bundle.bundle_no or '', bundle.colour_value_id.name or '', bundle.size_value_id.name or '']
            bundle.name = " · ".join(part for part in parts if part)

    @api.constrains('qty_pieces', 'qty_returned')
    def _check_quantities(self):
        for bundle in self:
            if bundle.qty_pieces < 0 or bundle.qty_returned < 0:
                raise ValidationError(_("Cut piece quantities cannot be negative."))
            if bundle.qty_returned > bundle.qty_pieces:
                raise ValidationError(_("More pieces returned than were cut in bundle %s.", bundle.bundle_no))

    def action_move_to(self, stage):
        """Move bundles to a stage and to that stage's location."""
        location = self.env['stock.location'].search([
            ('garment_stage_code', '=', stage), ('company_id', 'in', self.company_id.ids + [False]),
        ], limit=1)
        values = {'state': 'sewing' if stage == 'sewing' else stage}
        if location:
            values['location_id'] = location.id
        self.write(values)
        return True

    def action_to_embroidery(self):
        return self.action_move_to('embroidery')

    def action_to_sewing(self):
        return self.action_move_to('sewing')
