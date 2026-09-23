"""Masters added for the client's detailed blueprint (points 5, 21, 42, 54, 66, 67).

They stay optional: nothing in the existing flow requires them, and an empty master behaves exactly as before.
"""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

WASTAGE_PROCESSES = [
    ('knitting', 'Knitting'),
    ('dyeing', 'Dyeing'),
    ('cutting', 'Cutting'),
    ('embroidery', 'Embroidery'),
    ('printing', 'Printing'),
    ('sewing', 'Sewing'),
    ('packing', 'Packing'),
]
PROCESS_KINDS = [
    ('dyeing', 'Dyeing'),
    ('printing', 'Printing'),
    ('embroidery', 'Embroidery'),
    ('washing', 'Washing'),
    ('other', 'Other'),
]
DEFECT_CATEGORIES = [
    ('yarn', 'Yarn'),
    ('fabric', 'Fabric'),
    ('dyeing', 'Dyeing'),
    ('cutting', 'Cutting'),
    ('embroidery', 'Embroidery / Printing'),
    ('garment', 'Garment'),
    ('packing', 'Packing'),
]


class GarmentSeason(models.Model):
    _name = 'garment.season'
    _description = 'Garment Season'
    _order = 'date_start desc, name'

    name = fields.Char(required=True)
    code = fields.Char()
    date_start = fields.Date('Starts')
    date_end = fields.Date('Ends')
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint('UNIQUE(name)', 'This season already exists.')


class GarmentBrand(models.Model):
    _name = 'garment.brand'
    _description = 'Garment Brand'
    _order = 'name'

    name = fields.Char(required=True)
    partner_id = fields.Many2one('res.partner', 'Buyer', help="Customer this brand belongs to.")
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint('UNIQUE(name)', 'This brand already exists.')


class GarmentStyle(models.Model):
    _name = 'garment.style'
    _description = 'Garment Style'
    _order = 'name'

    name = fields.Char('Style', required=True)
    code = fields.Char('Style Reference')
    brand_id = fields.Many2one('garment.brand')
    season_id = fields.Many2one('garment.season')
    partner_id = fields.Many2one('res.partner', 'Buyer')
    product_tmpl_ids = fields.One2many('product.template', 'garment_style_id', 'Garments')
    note = fields.Html()
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint('UNIQUE(name)', 'This style already exists.')


class GarmentProcessType(models.Model):
    """Dyeing, printing, embroidery and washing types (client spec point 66)."""
    _name = 'garment.process.type'
    _description = 'Garment Process Type'
    _order = 'kind, name'

    name = fields.Char(required=True)
    kind = fields.Selection(PROCESS_KINDS, required=True, default='dyeing')
    note = fields.Char('Description')
    active = fields.Boolean(default=True)

    _name_kind_uniq = models.Constraint('UNIQUE(name, kind)', 'This process type already exists.')


class GarmentFabricQuality(models.Model):
    """Fabric quality master: construction, GSM, width and the tolerances used at inspection (point 21)."""
    _name = 'garment.fabric.quality'
    _description = 'Fabric Quality'
    _order = 'name'

    name = fields.Char('Fabric Quality', required=True)
    code = fields.Char('Code')
    fabric_type_id = fields.Many2one('garment.fabric.type')
    construction = fields.Char(help="For example 40s single jersey, 2x2 rib.")
    composition = fields.Char(help="For example 95 % cotton, 5 % elastane.")
    yarn_count = fields.Char()
    gsm = fields.Float('GSM')
    width_inch = fields.Float('Width (inch)')
    tolerance_gsm = fields.Float('GSM Tolerance', default=5.0)
    tolerance_width = fields.Float('Width Tolerance (inch)', default=1.0)
    note = fields.Char('Remarks')
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint('UNIQUE(name)', 'This fabric quality already exists.')

    def garment_in_tolerance(self, gsm=0.0, width=0.0):
        """True when a measured roll is inside the tolerances of this quality."""
        self.ensure_one()
        gsm_ok = not self.gsm or abs(gsm - self.gsm) <= self.tolerance_gsm
        width_ok = not self.width_inch or abs(width - self.width_inch) <= self.tolerance_width
        return gsm_ok and width_ok


class GarmentDefect(models.Model):
    """Defect master for inspections (point 54)."""
    _name = 'garment.defect'
    _description = 'Garment Defect'
    _order = 'category, name'

    name = fields.Char('Defect', required=True)
    code = fields.Char()
    category = fields.Selection(DEFECT_CATEGORIES, required=True, default='fabric')
    is_critical = fields.Boolean('Critical', help="A critical defect fails the whole lot.")
    note = fields.Char('Description')
    active = fields.Boolean(default=True)

    _name_category_uniq = models.Constraint('UNIQUE(name, category)', 'This defect already exists in that category.')


class GarmentCartonType(models.Model):
    """Carton and packing types used by the packing plan (points 48, 49, 66)."""
    _name = 'garment.carton.type'
    _description = 'Carton Type'
    _order = 'name'

    name = fields.Char(required=True)
    code = fields.Char()
    product_id = fields.Many2one('product.product', 'Carton Product',
                                 domain=[('garment_item_type', '=', 'packing')])
    length_cm = fields.Float('Length (cm)')
    width_cm = fields.Float('Width (cm)')
    height_cm = fields.Float('Height (cm)')
    cbm = fields.Float('CBM', compute='_compute_cbm', store=True, digits=(12, 4))
    tare_weight_kg = fields.Float('Empty Weight (kg)')
    max_pieces = fields.Integer('Pieces per Carton')
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint('UNIQUE(name)', 'This carton type already exists.')

    @api.depends('length_cm', 'width_cm', 'height_cm')
    def _compute_cbm(self):
        for carton in self:
            carton.cbm = carton.length_cm * carton.width_cm * carton.height_cm / 1000000.0


class GarmentWastageRule(models.Model):
    """Allowed wastage per process, with fabric, vendor and date (point 67).

    Resolution: the most specific rule wins (vendor + fabric type, then vendor, then fabric type, then general).
    When no rule matches, the loss formula of the company is used, so existing databases keep their behaviour.
    """
    _name = 'garment.wastage.rule'
    _description = 'Wastage Rule'
    _order = 'process, sequence, id'

    name = fields.Char(compute='_compute_name', store=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    process = fields.Selection(WASTAGE_PROCESSES, required=True, default='knitting')
    percentage = fields.Float('Allowed Wastage (%)', required=True, digits=(5, 2))
    fabric_type_id = fields.Many2one('garment.fabric.type', help="Leave empty for every fabric type.")
    product_tmpl_id = fields.Many2one('product.template', 'Product', help="Leave empty for every product.")
    partner_id = fields.Many2one('res.partner', 'Vendor', help="Leave empty for every vendor.")
    date_from = fields.Date('Valid From')
    date_to = fields.Date('Valid To')
    active = fields.Boolean(default=True)

    @api.depends('process', 'percentage', 'fabric_type_id', 'partner_id')
    def _compute_name(self):
        for rule in self:
            parts = [dict(WASTAGE_PROCESSES).get(rule.process, '')]
            if rule.fabric_type_id:
                parts.append(rule.fabric_type_id.name)
            if rule.partner_id:
                parts.append(rule.partner_id.name)
            rule.name = '%s %.2f %%' % (' · '.join(p for p in parts if p), rule.percentage)

    @api.constrains('percentage')
    def _check_percentage(self):
        for rule in self:
            if not 0 <= rule.percentage < 100:
                raise ValidationError(_("Allowed wastage must be between 0 and 100 %%."))

    @api.model
    def garment_allowed_pct(self, process, fabric_type=None, product_tmpl=None, partner=None, date=None,
                            company=None, fallback=None):
        """Allowed wastage % for one process, or `fallback` (loss formula) when no rule matches."""
        company = company or self.env.company
        date = date or fields.Date.context_today(self)
        rules = self.search([
            ('company_id', '=', company.id), ('process', '=', process),
            '|', ('date_from', '=', False), ('date_from', '<=', date),
            '|', ('date_to', '=', False), ('date_to', '>=', date),
        ])
        candidates = rules.filtered(lambda r: (
            (not r.fabric_type_id or r.fabric_type_id == fabric_type)
            and (not r.product_tmpl_id or r.product_tmpl_id == product_tmpl)
            and (not r.partner_id or r.partner_id == partner)))
        if not candidates:
            return fallback if fallback is not None else 0.0

        def score(rule):
            return (bool(rule.partner_id) * 4) + (bool(rule.product_tmpl_id) * 2) + bool(rule.fabric_type_id)

        return sorted(candidates, key=lambda r: (-score(r), r.sequence, r.id))[0].percentage
