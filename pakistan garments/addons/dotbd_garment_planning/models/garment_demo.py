"""Demo data: realistic garment orders at every stage, to learn and demonstrate the module.

Garments > Configuration > Load Demo Data (Planning Manager). Use a test or training database:
the loader confirms purchase orders, moves stock, produces and delivers.
"""
import logging
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


DEMO_STAGES = [
    ('confirmed', '1. Sales order confirmed'),
    ('planned', '2. Stage plans generated'),
    ('yarn', '3. Yarn bought and received'),
    ('knitted', '4. Grey fabric knitted'),
    ('dyed', '5. Fabric dyed'),
    ('released', '6. Final BOM released'),
    ('cut', '7. Cutting posted'),
    ('produced', '8. Garments produced'),
    ('delivered', '9. Delivered'),
]
STAGE_KEYS = [key for key, _label in DEMO_STAGES]
PREFIX = 'GDEMO'

# T&A activities finished at each demo stage
TNA_DONE_AT = {
    'yarn': ['Yarn Procurement'],
    'knitted': ['Knitting', 'Grey Fabric Inspection'],
    'dyed': ['Dyeing', 'Dyed Fabric Inspection'],
    'cut': ['Cutting'],
    'produced': ['Sewing', 'Embroidery', 'Printing', 'Finishing', 'Packing', 'Final Inspection'],
    'delivered': ['Dispatch'],
}

STYLES = {
    'polo': {
        'name': 'Polo Shirt PS-101', 'code': 'POLO', 'price': 6.50, 'sizes': ['S', 'M', 'L'],
        'fabrics': [('pique', 'main', {'S': 0.35, 'M': 0.38, 'L': 0.42})],
        'carton': 20, 'button': 3,
    },
    'tshirt': {
        'name': 'Crew Neck T-Shirt TS-202', 'code': 'TEE', 'price': 3.20, 'sizes': ['S', 'M', 'L', 'XL'],
        'fabrics': [('jersey', 'main', {'S': 0.18, 'M': 0.20, 'L': 0.22, 'XL': 0.25})],
        'carton': 30, 'button': 0,
    },
    'hoodie': {
        'name': 'Fleece Hoodie HD-303', 'code': 'HOOD', 'price': 11.80, 'sizes': ['M', 'L', 'XL'],
        'fabrics': [('fleece', 'main', {'M': 0.62, 'L': 0.68, 'XL': 0.75}), ('rib', 'secondary', {None: 0.06})],
        'carton': 10, 'button': 0,
    },
}

GREY_FABRICS = {
    'pique': ('Grey Pique 220 GSM', 'fabric_type_pique', [('cotton30', 95), ('spandex', 5)], 0.45),
    'jersey': ('Grey Single Jersey 160 GSM', 'fabric_type_single_jersey', [('cotton30', 100)], 0.35),
    'fleece': ('Grey Fleece 280 GSM', 'fabric_type_fleece', [('cotton20', 80), ('polyester', 20)], 0.55),
    'rib': ('Grey Rib 1x1', 'fabric_type_rib', [('cotton30', 95), ('spandex', 5)], 0.50),
}

YARNS = {
    'cotton30': ('Cotton 30/1 Combed', '30/1', '100% Cotton', 25, 3.10),
    'cotton20': ('Cotton 20/1 Carded', '20/1', '100% Cotton', 25, 2.70),
    'spandex': ('Spandex 40D', '40D', '100% Elastane', 5, 8.40),
    'polyester': ('Polyester 150D/48F', '150D', '100% Polyester', 20, 1.90),
}

# fabric weight the buyer orders per style, shown on the order, the plan and the reports
DEMO_GSM = {'GDEMO-STYLE-polo': 220.0, 'GDEMO-STYLE-tshirt': 160.0, 'GDEMO-STYLE-hoodie': 280.0}

COLOURS = [('Black', '#111111'), ('White', '#FFFFFF'), ('Navy', '#1F2A44'), ('Red', '#B3202A')]

CUSTOMERS = [
    ('ABC USA', 'base.us', True),
    ('Nordic Apparel AB', 'base.se', True),
    ('Berlin Fashion GmbH', 'base.de', True),
    ('Tokyo Street Co', 'base.jp', True),
    ('City Uniforms (local)', False, False),
]


class GarmentDemoWizard(models.TransientModel):
    _name = 'garment.demo.wizard'
    _description = 'Load Garment Demo Data'

    order_count = fields.Integer('Number of Orders', default=9, required=True)
    stage_mode = fields.Selection([
        ('mixed', 'Spread the orders over all stages'),
        ('same', 'Take every order to one stage'),
    ], 'Order Progress', default='mixed', required=True)
    target_stage = fields.Selection(DEMO_STAGES, 'Stage', default='released', required=True)
    include_polo = fields.Boolean('Polo Shirt (pique, S-L)', default=True)
    include_tshirt = fields.Boolean('T-Shirt (single jersey, S-XL)', default=True)
    include_hoodie = fields.Boolean('Hoodie (fleece + rib collar, M-XL)', default=True)
    colours_per_order = fields.Integer('Colours per Order', default=2)
    pieces_per_size = fields.Integer('Pieces per Colour and Size', default=100)
    knitting_mode = fields.Selection([
        ('subcontract', 'Subcontracted (knitter)'),
        ('inhouse', 'In-house knitting'),
        ('mixed', 'Both, alternating'),
    ], 'Knitting', default='mixed', required=True)
    export_orders = fields.Boolean('Export Orders', default=True,
                                   help="Export fields and EXPORT/... analytic accounts on most orders.")
    with_rejections = fields.Boolean('Rejections and Wastage', default=True,
                                     help="Record some rejected knitting, dyeing and cutting quantities.")
    with_delays = fields.Boolean('Late Orders', default=True,
                                 help="Back-date some orders so T&A activities are late and delay activities appear.")
    partial_deliveries = fields.Boolean(
        'Deliveries in Parts', default=True,
        help="Subcontracted orders run the real way: yarn arrives on two challans, bags are registered per "
             "challan, yarn goes to the knitter in two trips on the same challan numbers, and the fabric "
             "comes back in two lots with rolls registered per delivery.")
    with_revision = fields.Boolean(
        'Order Revision', default=True,
        help="One knitted order is increased afterwards: a revision buys only the extra yarn and knits "
             "only the extra fabric, received on their own challans.")
    with_vendor_split = fields.Boolean(
        'Two Spinners and a Challan Correction', default=True,
        help="The first subcontracted order buys its cotton from two spinners (Buy from Several Vendors), and "
             "a challan typed wrong is corrected afterwards by a Planning Manager (kept in the chatter).")
    with_extra_fabric = fields.Boolean(
        'Extra Fabric', default=True,
        help="Extra fabric without changing the sales order: on the revised order the whole cycle (extra yarn "
             "from the second spinner, Knit Extra Fabric, Allocate Yarn from the Garment Plan, fabric back); on "
             "the order waiting at the yarn stage a shortage left open, so it shows Partially Completed.")
    set_loss_formula = fields.Boolean('Demo Loss % and Work-Centre Costs', default=True,
                                      help="Knitting 3%, dyeing 8%, and hourly work-centre costs when they are still 0.")
    create_demo_users = fields.Boolean('Demo Users per Role',
                                       help="garment.user / garment.planner / garment.manager / garment.costing / "
                                            "garment.override, password 'demo'.")
    confirm_test_database = fields.Boolean('This is a test or training database')
    stage_preview = fields.Text(compute='_compute_stage_preview')

    @api.depends('order_count', 'stage_mode', 'target_stage')
    def _compute_stage_preview(self):
        labels = dict(DEMO_STAGES)
        for wizard in self:
            stages = wizard._demo_stage_list()
            counts = {}
            for stage in stages:
                counts[stage] = counts.get(stage, 0) + 1
            wizard.stage_preview = '\n'.join(
                '%s × %s' % (counts[key], labels[key]) for key in STAGE_KEYS if key in counts)

    def _demo_stage_list(self):
        self.ensure_one()
        count = max(self.order_count, 0)
        if self.stage_mode == 'same':
            return [self.target_stage] * count
        if count <= 1:
            return [STAGE_KEYS[-1]] * count
        last = len(STAGE_KEYS) - 1
        return [STAGE_KEYS[round(index * last / (count - 1))] for index in range(count)]

    def _demo_styles(self):
        styles = [key for key, flag in (
            ('polo', self.include_polo), ('tshirt', self.include_tshirt), ('hoodie', self.include_hoodie)) if flag]
        if not styles:
            raise UserError(_("Choose at least one garment style."))
        return styles

    def action_load(self):
        self.ensure_one()
        if not self.env.user.has_group('dotbd_garment_planning.group_garment_manager'):
            raise UserError(_("Only a Garment Planning Manager can load demo data."))
        if not self.confirm_test_database:
            raise UserError(_("Demo data confirms purchases, moves stock and produces goods. "
                              "Tick 'This is a test or training database' to continue."))
        if not 1 <= self.order_count <= 30:
            raise UserError(_("Load between 1 and 30 orders at a time."))
        if not 1 <= self.colours_per_order <= len(COLOURS):
            raise UserError(_("Colours per order must be between 1 and %s.", len(COLOURS)))
        if not 1 <= self.pieces_per_size <= 5000:
            raise UserError(_("Pieces per colour and size must be between 1 and 5,000."))
        options = {
            'styles': self._demo_styles(),
            'stages': self._demo_stage_list(),
            'colours_per_order': self.colours_per_order,
            'pieces_per_size': self.pieces_per_size,
            'knitting_mode': self.knitting_mode,
            'export_orders': self.export_orders,
            'with_rejections': self.with_rejections,
            'with_delays': self.with_delays,
            'set_loss_formula': self.set_loss_formula,
            'partial_deliveries': self.partial_deliveries,
            'with_revision': self.with_revision,
            'with_vendor_split': self.with_vendor_split,
            'with_extra_fabric': self.with_extra_fabric,
            'create_demo_users': self.create_demo_users,
        }
        plans = self.env['garment.demo.data'].sudo().with_company(self.env.company)._demo_load(options)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'sticky': True,
                'title': _("Demo data loaded"),
                'message': _("%(count)s garment orders created: %(plans)s. Open Garments > Order Status.",
                             count=len(plans), plans=', '.join(plans.mapped('name'))),
                'next': self.env['ir.actions.act_window']._for_xml_id('dotbd_garment_planning.action_garment_order_status'),
            },
        }


class GarmentDemoData(models.AbstractModel):
    _name = 'garment.demo.data'
    _description = 'Garment Demo Data Loader'

    # ------------------------------------------------------------------
    # Master data (created once, reused by later loads)
    # ------------------------------------------------------------------
    def _demo_ref(self, key):
        return '%s-%s' % (PREFIX, key)

    def _demo_partner(self, key, vals):
        Partner = self.env['res.partner']
        partner = Partner.search([('ref', '=', self._demo_ref(key))], limit=1)
        return partner or Partner.create(dict(vals, ref=self._demo_ref(key), is_company=True))

    def _demo_product(self, key, vals, sellers=()):
        """Create the demo product, or reuse the one that already carries this reference.

        A database can already hold a product with the demo reference: an earlier run, an import, or a
        copied database. Reusing it blindly broke the load (a 'garment' that is not marked as a garment
        produces an order with no plan), so the fields the demo depends on are repaired on reuse.
        """
        Template = self.env['product.template'].with_context(active_test=False)
        template = Template.search([('default_code', '=', self._demo_ref(key))], limit=1)
        if not template:
            vals = dict(vals, default_code=self._demo_ref(key))
            if sellers:
                vals['seller_ids'] = [fields.Command.create({'partner_id': p.id, 'price': price}) for p, price in sellers]
            return Template.create(vals)
        self._demo_repair_product(template, vals)
        return template

    def _demo_repair_product(self, template, vals):
        """Put back the fields the demo needs on a product that already existed under the demo reference."""
        repair = {}
        if not template.active:
            repair['active'] = True
        for field in ('garment_item_type', 'categ_id', 'garment_fabric_type_id', 'garment_grey_fabric_id'):
            wanted = vals.get(field)
            if wanted and template[field] != (wanted if field == 'garment_item_type' else self.env[
                    template._fields[field].comodel_name].browse(wanted)):
                repair[field] = wanted
        if vals.get('garment_yarn_composition_ids') and not template.garment_yarn_composition_ids:
            repair['garment_yarn_composition_ids'] = vals['garment_yarn_composition_ids']
        if vals.get('attribute_line_ids') and not template.attribute_line_ids:
            repair['attribute_line_ids'] = vals['attribute_line_ids']
        if repair:
            categ = repair.pop('categ_id', None)
            # variants first: a new category recomputes the average cost of the variants it finds
            if repair:
                template.write(repair)
            if categ:
                template.write({'categ_id': categ})
                repair['categ_id'] = categ
            _logger.info("Demo data: repaired %s on existing product %s (%s)",
                         ", ".join(sorted(repair)), template.display_name, template.default_code)
        return template

    def _demo_value(self, attribute, name, sequence, colour=None):
        Value = self.env['product.attribute.value']
        value = Value.search([('attribute_id', '=', attribute.id), ('name', '=', name)], limit=1)
        return value or Value.create({
            'attribute_id': attribute.id, 'name': name, 'sequence': sequence, 'html_color': colour or False})

    def _demo_master_data(self, options):
        company = self.env.company
        ref = self.env.ref
        md = {'company': company}
        colour_attr, size_attr = company.garment_colour_attribute_id, company.garment_size_attribute_id
        if not colour_attr or not size_attr:
            raise UserError(_("Set the colour and size attributes in Settings > Garments first."))
        md['colours'] = [self._demo_value(colour_attr, name, seq, html) for seq, (name, html) in enumerate(COLOURS, 1)]
        md['sizes'] = {name: self._demo_value(size_attr, name, seq)
                       for seq, name in enumerate(['S', 'M', 'L', 'XL'], 1)}

        if options.get('set_loss_formula'):
            formula = company.garment_loss_formula_id
            if formula and not formula.knitting_loss_pct and not formula.dyeing_loss_pct:
                formula.write({'knitting_loss_pct': 3.0, 'dyeing_loss_pct': 8.0})
            for xmlid, rate in (('workcenter_cutting', 4.0), ('workcenter_sewing', 3.5),
                                ('workcenter_quality', 3.0), ('workcenter_packing', 2.5)):
                workcenter = ref('dotbd_garment_planning.%s' % xmlid, raise_if_not_found=False)
                if workcenter and not workcenter.costs_hour:
                    workcenter.costs_hour = rate

        md['customers'] = [
            (self._demo_partner('CUST%s' % i, {
                'name': name, 'country_id': ref(country).id if country else False}), export)
            for i, (name, country, export) in enumerate(CUSTOMERS)]
        vendor = lambda key, name, role: self._demo_partner(key, {'name': name, 'garment_vendor_role': role})
        md['yarn_vendor'] = vendor('YARN', 'Premier Yarn Traders', 'yarn_supplier')
        md['yarn_vendor2'] = vendor('YARN2', 'Gul Ahmed Spinning', 'yarn_supplier')
        md['knitter'] = vendor('KNIT', 'Knit Line Mills', 'knitter')
        md['dye_mills'] = [vendor('DYE1', 'ABC Dyeing', 'dye_mill'), vendor('DYE2', 'Coastal Dye House', 'dye_mill')]
        md['trims'] = vendor('TRIM', 'Trims & Packaging Co', 'accessory_supplier')

        uom_kg, uom_unit = ref('uom.product_uom_kgm'), ref('uom.product_uom_unit')
        categ = lambda key: ref('dotbd_garment_planning.product_category_%s' % key).id
        md['yarns'] = {}
        for key, (name, count, content, bag, price) in YARNS.items():
            md['yarns'][key] = self._demo_product('YARN-%s' % key, {
                'name': name, 'garment_item_type': 'yarn', 'uom_id': uom_kg.id, 'yarn_count': count,
                'yarn_content': content, 'bag_capacity': bag, 'standard_price': price, 'categ_id': categ('yarn'),
            }, [(md['yarn_vendor'], price)]).product_variant_id
        md['grey'], md['dyed'] = {}, {}
        for key, (name, fabric_type, composition, knit_price) in GREY_FABRICS.items():
            grey = self._demo_product('GREY-%s' % key, {
                'name': name, 'garment_item_type': 'grey_fabric', 'uom_id': uom_kg.id,
                'garment_fabric_type_id': ref('dotbd_garment_planning.%s' % fabric_type).id,
                'categ_id': categ('grey_fabric'),
                'garment_yarn_composition_ids': [fields.Command.create({
                    'product_id': md['yarns'][yarn].id, 'share_pct': share}) for yarn, share in composition],
            }, [(md['knitter'], knit_price)]).product_variant_id
            md['grey'][key] = grey
            dyed = self._demo_product('DYED-%s' % key, {
                'name': name.replace('Grey', 'Dyed'), 'garment_item_type': 'dyed_fabric', 'uom_id': uom_kg.id,
                'garment_fabric_type_id': grey.garment_fabric_type_id.id, 'garment_grey_fabric_id': grey.id,
                'categ_id': categ('dyed_fabric'),
                'attribute_line_ids': [fields.Command.create({
                    'attribute_id': colour_attr.id, 'value_ids': [fields.Command.set([c.id for c in md['colours']])]})],
            }, [(mill, 1.25 + 0.1 * i) for i, mill in enumerate(md['dye_mills'])])
            md['dyed'][key] = dyed

        trim = lambda key, name, price, item_type='accessory', unit=uom_unit, categ_key='accessories': self._demo_product(
            key, {'name': name, 'garment_item_type': item_type, 'uom_id': unit.id, 'standard_price': price,
                  'categ_id': categ(categ_key)}, [(md['trims'], price)]).product_variant_id
        md['trims_products'] = {
            'button': trim('BUTTON', 'Button 18L', 0.02),
            'main_label': trim('MAINLABEL', 'Main Label', 0.03),
            'care_label': trim('CARELABEL', 'Care Label', 0.01),
            'drawcord': trim('DRAWCORD', 'Drawcord 140 cm', 0.12),
            'thread': trim('THREAD', 'Sewing Thread 5000 m Cone', 1.10),
            'polybag': trim('POLYBAG', 'Polybag', 0.02, 'packing', categ_key='packing'),
            'carton': trim('CARTON', 'Export Carton 5-ply', 0.85, 'packing', categ_key='packing'),
        }
        md['size_labels'] = {size: trim('SIZELABEL-%s' % size, 'Size Label %s' % size, 0.01) for size in md['sizes']}
        md['styles'] = {key: self._demo_style(md, key) for key in options['styles']}

        for colour in md['colours']:
            name = 'LD-DEMO-%s' % colour.name.upper()
            dip = self.env['garment.lab.dip'].search([('name', '=', name), ('company_id', '=', company.id)], limit=1)
            if not dip:
                dip = self.env['garment.lab.dip'].create({
                    'name': name, 'colour_value_id': colour.id, 'dye_mill_id': md['dye_mills'][0].id,
                    'shade_reference': 'Demo shade %s' % colour.name})
                dip.action_approve()
        md['lab_dips'] = {dip.colour_value_id: dip for dip in self.env['garment.lab.dip'].search([
            ('name', 'like', 'LD-DEMO-'), ('state', '=', 'approved'), ('company_id', '=', company.id)])}

        self._demo_blueprint_masters(md)

        if options.get('create_demo_users'):
            self._demo_users()
        return md

    def _demo_blueprint_masters(self, md):
        """Masters of the client's detailed blueprint: packaging, fabric qualities, defects, cartons, rules."""
        company = md['company']
        Packaging = self.env['garment.yarn.packaging']
        lb = self.env.ref('uom.product_uom_lb', raise_if_not_found=False)
        if lb and not Packaging.search_count([('name', '=', 'Yarn bag 100 lbs')]):
            Packaging.create({'name': 'Yarn bag 100 lbs', 'qty': 100.0, 'uom_id': lb.id, 'cones': 20})
        Quality = self.env['garment.fabric.quality']
        md['fabric_qualities'] = {}
        for key, grey in md['grey'].items():
            name = 'Quality %s' % grey.name
            quality = Quality.search([('name', '=', name)], limit=1) or Quality.create({
                'name': name, 'code': key.upper(), 'fabric_type_id': grey.garment_fabric_type_id.id,
                'construction': '30s single jersey' if key == 'jersey' else '2x2 rib',
                'gsm': 180.0, 'width_inch': 60.0, 'tolerance_gsm': 5.0, 'tolerance_width': 1.0,
            })
            md['fabric_qualities'][key] = quality
            for product in (grey, md['dyed'][key]):
                template = product if product._name == 'product.template' else product.product_tmpl_id
                if not template.garment_fabric_quality_id:
                    template.garment_fabric_quality_id = quality
        Defect = self.env['garment.defect']
        md['defects'] = {}
        for name, category in (('Hole', 'fabric'), ('Oil stain', 'fabric'), ('Shade variation', 'dyeing'),
                               ('Miss stitch', 'garment'), ('Wrong size label', 'packing')):
            md['defects'][name] = Defect.search([('name', '=', name), ('category', '=', category)], limit=1) \
                or Defect.create({'name': name, 'category': category})
        Carton = self.env['garment.carton.type']
        md['carton_type'] = Carton.search([('name', '=', 'Export 5-ply 60x40x30')], limit=1) or Carton.create({
            'name': 'Export 5-ply 60x40x30', 'code': 'EXP5',
            'product_id': md['trims_products']['carton'].id,
            'length_cm': 60.0, 'width_cm': 40.0, 'height_cm': 30.0,
            'tare_weight_kg': 0.8, 'max_pieces': 60,
        })
        Rule = self.env['garment.wastage.rule']
        for process, percentage, partner in (('knitting', 3.0, False), ('knitting', 4.5, md['knitter']),
                                             ('dyeing', 8.0, False), ('cutting', 2.0, False)):
            domain = [('process', '=', process), ('company_id', '=', company.id),
                      ('partner_id', '=', partner.id if partner else False)]
            if not Rule.search_count(domain):
                Rule.create({'process': process, 'percentage': percentage,
                             'partner_id': partner.id if partner else False, 'company_id': company.id})
        Process = self.env['garment.process.type']
        for name, kind in (('Reactive dyeing', 'dyeing'), ('Pigment printing', 'printing'),
                           ('Flat embroidery', 'embroidery'), ('Enzyme wash', 'washing')):
            if not Process.search_count([('name', '=', name), ('kind', '=', kind)]):
                Process.create({'name': name, 'kind': kind})
        season = self.env['garment.season'].search([('name', '=', 'Spring/Summer 2027')], limit=1) \
            or self.env['garment.season'].create({'name': 'Spring/Summer 2027', 'code': 'SS27'})
        brand = self.env['garment.brand'].search([('name', '=', 'Demo Brand')], limit=1) \
            or self.env['garment.brand'].create({'name': 'Demo Brand'})
        md['season'], md['brand'] = season, brand
        Style = self.env['garment.style']
        for key, template in md.get('styles', {}).items():
            name = template.name
            style = Style.search([('name', '=', name)], limit=1) or Style.create({
                'name': name, 'code': (template.default_code or key).upper(),
                'brand_id': brand.id, 'season_id': season.id,
            })
            if not template.garment_style_id:
                template.garment_style_id = style
        return md

    def _demo_style(self, md, key):
        spec = STYLES[key]
        company = md['company']
        sizes = [md['sizes'][size] for size in spec['sizes']]
        Template = self.env['product.template'].with_context(active_test=False)
        template = Template.search([('default_code', '=', self._demo_ref('STYLE-%s' % key))], limit=1)
        trims = md['trims_products']
        rules = [
            {'component_id': trims['main_label'].id, 'calc_method': 'per_piece', 'factor': 1},
            {'component_id': trims['care_label'].id, 'calc_method': 'per_piece', 'factor': 1},
            {'component_id': trims['thread'].id, 'calc_method': 'consumption', 'factor': 150, 'pack_size': 5000,
             'rounding': 'up'},
            {'component_id': trims['polybag'].id, 'calc_method': 'per_piece', 'factor': 1, 'section': 'packing'},
            {'component_id': trims['carton'].id, 'calc_method': 'per_piece', 'factor': 1,
             'pack_size': spec['carton'], 'rounding': 'up', 'section': 'packing'},
        ] + [{'component_id': md['size_labels'][size.name].id, 'calc_method': 'per_piece', 'factor': 1,
              'size_value_ids': [fields.Command.set(size.ids)]} for size in sizes]
        if spec['button']:
            rules.append({'component_id': trims['button'].id, 'calc_method': 'per_piece', 'factor': spec['button']})
        if key == 'hoodie':
            rules.append({'component_id': trims['drawcord'].id, 'calc_method': 'per_piece', 'factor': 1})
        consumptions = []
        for fabric_key, role, per_size in spec['fabrics']:
            for size_name, kg in per_size.items():
                consumptions.append({
                    'fabric_tmpl_id': md['dyed'][fabric_key].id, 'fabric_role': role, 'kg_per_piece': kg,
                    'size_value_id': md['sizes'][size_name].id if size_name else False})
        values = {
            'name': spec['name'], 'default_code': self._demo_ref('STYLE-%s' % key), 'garment_item_type': 'garment',
            'uom_id': self.env.ref('uom.product_uom_unit').id, 'list_price': spec['price'],
            'categ_id': self.env.ref('dotbd_garment_planning.product_category_garments').id,
            'attribute_line_ids': [
                fields.Command.create({'attribute_id': company.garment_colour_attribute_id.id,
                                       'value_ids': [fields.Command.set([c.id for c in md['colours']])]}),
                fields.Command.create({'attribute_id': company.garment_size_attribute_id.id,
                                       'value_ids': [fields.Command.set([s.id for s in sizes])]}),
            ],
            'garment_size_consumption_ids': [fields.Command.create(v) for v in consumptions],
            'garment_accessory_rule_ids': [fields.Command.create(v) for v in rules],
        }
        if not template:
            return Template.create(values)
        self._demo_repair_product(template, values)
        if not template.garment_size_consumption_ids:
            template.garment_size_consumption_ids = values['garment_size_consumption_ids']
        if not template.garment_accessory_rule_ids:
            template.garment_accessory_rule_ids = values['garment_accessory_rule_ids']
        if template.product_add_mode != 'matrix':
            template.product_add_mode = 'matrix'
        if template.garment_item_type != 'garment' or not template.attribute_line_ids:
            raise UserError(_(
                "The product %(product)s already uses the demo reference %(code)s but is not a garment "
                "(no colour and size variants). Rename or archive it, or give it Garment Item Type = Garment "
                "with colour and size attributes, then load the demo data again.",
                product=template.display_name, code=template.default_code))
        return template

    def _demo_users(self):
        Users = self.env['res.users'].with_context(no_reset_password=True)
        for login, name, groups in (
            ('garment.user', 'Demo Garment User', ['group_garment_user']),
            ('garment.planner', 'Demo Planner', ['group_garment_planner']),
            ('garment.manager', 'Demo Planning Manager', ['group_garment_manager', 'group_garment_costing']),
            ('garment.costing', 'Demo Costing', ['group_garment_costing']),
            ('garment.override', 'Demo Delivery Override', ['group_garment_user', 'group_garment_delivery_override']),
        ):
            if Users.with_context(active_test=False).search_count([('login', '=', login)]):
                continue
            Users.create({
                'name': name, 'login': login, 'password': 'demo',
                'company_id': self.env.company.id, 'company_ids': [fields.Command.set(self.env.company.ids)],
                'group_ids': [fields.Command.set([self.env.ref('dotbd_garment_planning.%s' % g).id for g in groups])],
            })

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def _demo_load(self, options):
        md = self._demo_master_data(options)
        plans = self.env['garment.plan']
        styles = options['styles']
        for index, stage in enumerate(options['stages']):
            plans |= self._demo_order(md, options, index, stage, md['styles'][styles[index % len(styles)]])
        if options.get('with_delays'):
            self.env['project.task']._cron_garment_tna_delays()
        return plans

    def _demo_variant(self, template, colour, size):
        return template.product_variant_ids.filtered(
            lambda v: {colour, size} <= set(v.product_template_attribute_value_ids.product_attribute_value_id))

    def _demo_order(self, md, options, index, stage, template):
        level = STAGE_KEYS.index(stage)
        customer, export = md['customers'][index % len(md['customers'])]
        export = export and options.get('export_orders')
        colours = [md['colours'][(index + i) % len(md['colours'])] for i in range(options['colours_per_order'])]
        sizes = template.valid_product_template_attribute_line_ids.filtered(
            lambda l: l.attribute_id == md['company'].garment_size_attribute_id).value_ids.sorted('sequence')
        base = options['pieces_per_size']
        lines = []
        for c_index, colour in enumerate(colours):
            for s_index, size in enumerate(sizes):
                qty = base * (2 if 0 < s_index < len(sizes) - 1 else 1) * (1 if c_index == 0 else 1.5)
                lines.append(fields.Command.create({
                    'product_id': self._demo_variant(template, colour, size).id,
                    'product_uom_qty': round(qty),
                    'garment_gsm': DEMO_GSM.get(template.default_code or '', 0.0),
                }))
        order = self.env['sale.order'].create({
            'partner_id': customer.id,
            'client_order_ref': 'DEMO-PO-%04d' % (7000 + index),
            'is_export': export,
            'export_country_id': customer.country_id.id if export else False,
            'export_reference': 'EXP-DEMO-%03d' % index if export else False,
            'export_cost_center': 'EXPORT-%s' % (customer.country_id.code or 'XX') if export else False,
            'shipment_ref': 'MSKU%07d' % (1234500 + index) if export else False,
            'lc_contract_ref': 'LC-DEMO-%03d' % index if export else False,
            'order_line': lines,
        })
        order.action_confirm()
        plan = order.garment_plan_id
        if not plan:
            # never let the next line fail with "Expected singleton": say what is wrong with the data
            not_garments = order.order_line.product_id.filtered(
                lambda p: p.garment_item_type != 'garment').mapped('display_name')
            raise UserError(_(
                "The demo order %(order)s was confirmed but no Garment Plan was created.\n"
                "%(reason)s\n"
                "Fix the product (Inventory → Products → tab Garments → Garment Item Type) or archive it, "
                "then load the demo data again.",
                order=order.name,
                reason=_("These products of the order are not marked as garments: %s", ", ".join(not_garments))
                if not_garments else _("The order has no garment line.")))
        # Late orders: move the order into the past so early T&A activities are overdue
        days_back = 10 + 6 * level if options.get('with_delays') and index % 3 == 0 else 3 * level
        order_date = fields.Datetime.now() - timedelta(days=days_back)
        order.write({'date_order': order_date, 'commitment_date': order_date + timedelta(days=60)})
        plan.action_reschedule_tna()
        plan.message_post(body=_("Demo order loaded up to stage: %s", dict(DEMO_STAGES)[stage]))
        if level >= STAGE_KEYS.index('planned'):
            plan.action_generate_stage_plans()
        steps = [
            ('yarn', self._demo_step_yarn), ('knitted', self._demo_step_knitting), ('dyed', self._demo_step_dyeing),
            ('released', self._demo_step_release), ('cut', self._demo_step_cutting),
            ('produced', self._demo_step_production), ('delivered', self._demo_step_delivery),
        ]
        for step_stage, step in steps:
            if level >= STAGE_KEYS.index(step_stage):
                step(md, options, plan, index, stage)
                self._demo_tna_actuals(plan, step_stage, options, index)
        if level >= STAGE_KEYS.index('cut'):
            self._demo_step_embroidery(md, options, plan, index, stage)
        if level >= STAGE_KEYS.index('produced'):
            self._demo_step_packing(md, options, plan, index, stage)
        if level >= STAGE_KEYS.index('dyed'):
            self._demo_rejection(md, options, plan, index)
        if stage == 'produced':
            self._demo_step_delivery(md, options, plan, index, stage, partial=True)
        return plan.sale_order_id.garment_plan_id or plan   # a revised order returns its current plan

    # ------------------------------------------------------------------
    # Stage steps
    # ------------------------------------------------------------------
    def _demo_stock(self, product, qty):
        location = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1).lot_stock_id
        if qty > 0:
            self.env['stock.quant']._update_available_quantity(product, location, qty)

    def _demo_validate(self, pickings, quantities=None):
        for picking in pickings.filtered(lambda p: p.state not in ('done', 'cancel')):
            picking.action_assign()
            for check in picking.check_ids.filtered(lambda c: c.quality_state == 'none'):
                check.do_pass()
            for move in picking.move_ids:
                move.quantity = (quantities or {}).get(move.product_id, move.product_uom_qty)
                move.picked = True
            picking.with_context(cancel_backorder=True)._action_done()
            # 3-step reception: the receipt creates a Quality Control transfer, which creates a Storage transfer
            warehouse = picking.picking_type_id.warehouse_id
            self._demo_validate(picking.move_ids.move_dest_ids.picking_id.filtered(
                lambda p: p.picking_type_id in (warehouse.qc_type_id | warehouse.store_type_id)))

    def _demo_tna_actuals(self, plan, step_stage, options, index):
        names = TNA_DONE_AT.get(step_stage, [])
        late = options.get('with_delays') and index % 3 == 0
        for task in plan.project_id.task_ids.filtered(lambda t: t.is_tna_activity and t.name in names):
            end = task.tna_planned_end or fields.Date.context_today(self)
            task.write({
                'tna_actual_start': task.tna_planned_start,
                'tna_actual_end': end + timedelta(days=2) if late else end,
                'tna_actual_qty': task.tna_required_qty,
            })

    def _demo_step_yarn(self, md, options, plan, index, stage):
        today = fields.Date.context_today(self)
        for f_index, fabric in enumerate(plan.fabric_plan_ids):
            # in mixed mode the order that is revised goes to the knitter, so the revision and the extra
            # fabric show their challans, allotments and extra knitting orders
            showcase = stage == 'knitted' and not options.get('_revised') and (
                options.get('with_revision') or options.get('with_extra_fabric'))
            subcontract = options['knitting_mode'] == 'subcontract' or (
                options['knitting_mode'] == 'mixed' and ((index + f_index) % 2 == 0 or showcase))
            fabric.write({
                'is_subcontracted': subcontract, 'knitter_id': md['knitter'].id if subcontract else False,
                'yarn_procurement_date': today, 'procurement_deadline': today + timedelta(days=7),
                'fabric_production_date': today + timedelta(days=14), 'required_completion_date': today + timedelta(days=21),
            })
            # the knitter is known now, so the yarn lines are recalculated with that knitter's wastage rule
            fabric.action_generate_yarn_lines()
            # part of the first yarn is already in stock: the plan buys only the difference
            first = fabric.yarn_line_ids[:1]
            if first and index % 2 == 0:
                self._demo_stock(first.product_id, round(first.required_kg * 0.25, 2))
            fabric.action_submit()
            fabric.action_approve()
            if not fabric.purchase_order_ids:
                fabric.action_check_stock()
                fabric.action_create_rfq()
            split = options.get('with_vendor_split') and fabric.is_subcontracted and not options.get('_split')
            if split:
                options['_split'] = True        # one order is enough to show it
                self._demo_split_vendors(md, fabric)
            orders = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'yarn' and po.state != 'cancel')
            orders.filtered(lambda po: po.state in ('draft', 'sent')).button_confirm()
            if options.get('partial_deliveries') and fabric.is_subcontracted:
                self._demo_yarn_in_parts(fabric, orders, today, typo=split)
                # a second spinner delivers on its own challan
                for s_index, receipt in enumerate(orders.picking_ids.filtered(
                        lambda p: p.state not in ('done', 'cancel') and p.picking_type_code == 'incoming')):
                    self._demo_receive_part(receipt, None, self._demo_challan('GA', fabric, s_index + 1),
                                            today + timedelta(days=2))
                    receipt.action_garment_register_bags()
            else:
                self._demo_validate(orders.picking_ids)
        if options.get('with_extra_fabric') and stage == 'yarn' and not options.get('_shortage'):
            fabric = plan.fabric_plan_ids.filtered(lambda f: f.state != 'cancel')[:1]
            if fabric:
                options['_shortage'] = True
                fabric.write({'extra_fabric_kg': 15.0, 'extra_fabric_reason': 'Demo: samples for the buyer'})
                plan.message_post(body=_(
                    "Demo: 15 kg Extra Fabric was added for samples without changing the sales order. The extra "
                    "yarn is not bought yet, so the yarn is Partially Completed: try Buy Extra Yarn or Buy from "
                    "Several Vendors."))

    def _demo_step_knitting(self, md, options, plan, index, stage):
        rejections = options.get('with_rejections')
        for fabric in plan.fabric_plan_ids:
            for line in fabric.yarn_line_ids:       # yarn from stock covers the in-house order exactly
                self._demo_stock(line.product_id, 0.5)
            fabric.action_create_knitting()
            requirement = fabric.fabric_requirement_kg
            received = round(requirement * (0.985 if rejections else 1.0), 2)
            partial = options.get('partial_deliveries') and fabric.is_subcontracted
            if partial:
                knit_po = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
                knit_po.button_confirm()
                self._demo_knit_in_parts(md, options, fabric, knit_po, received)
            elif fabric.is_subcontracted:
                knit_po = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
                knit_po.button_confirm()
                productions = knit_po._garment_subcontract_productions()
                self._demo_validate(productions.move_raw_ids.move_orig_ids.picking_id)
                self._demo_validate(knit_po.picking_ids, {fabric.grey_product_id: received})
            else:
                production = fabric.production_id
                self._demo_produce(production)
            if rejections:
                fabric.rejected_qty = max(fabric.qty_expected - fabric.qty_received, 0.0) if fabric.is_subcontracted else 0.0
                fabric.wastage_qty = round(requirement * 0.005, 2)
            if not partial:     # in parts, bags, allotments and rolls were made per delivery above
                self._demo_yarn_accountability(md, options, fabric, index)
                self._demo_rolls(md, options, fabric, 'grey', fabric.grey_product_id,
                                 fabric.qty_received or fabric.fabric_requirement_kg, fabric.knitter_id)
            fabric._garment_update_progress_state()
            showcase = stage == 'knitted' and (
                (options.get('with_revision') and not options.get('_revised'))
                or (options.get('with_extra_fabric') and not options.get('_extra')))
            if fabric.state == 'fabric_ready' and not showcase:
                fabric.action_done()
        if options.get('with_revision') and stage == 'knitted' and not options.get('_revised'):
            options['_revised'] = True          # one revised order is enough to show it
            new_plan = self._demo_revision(md, options, plan, index)
            if new_plan and options.get('with_extra_fabric'):
                self._demo_extra_fabric_cycle(md, options, new_plan)
        elif options.get('with_extra_fabric') and stage == 'knitted' and not options.get('_extra'):
            options['_extra'] = True
            self._demo_extra_fabric_cycle(md, options, plan)

    def _demo_step_dyeing(self, md, options, plan, index, stage):
        rejections = options.get('with_rejections')
        for dyeing in plan.dyeing_plan_ids:
            dyeing.write({
                'dye_mill_id': md['dye_mills'][index % len(md['dye_mills'])].id,
                'deadline': fields.Date.context_today(self) + timedelta(days=30),
            })
            for line in dyeing.line_ids:
                line.lab_dip_id = md['lab_dips'].get(line.colour_value_id)
            if len(dyeing.line_ids) > 1 and index % 2 == 0:
                # the last colour goes to the other dye mill: one order per mill
                dyeing.line_ids[-1:].dye_mill_id = md['dye_mills'][(index + 1) % len(md['dye_mills'])]
            dyeing.action_approve()
            for grey in dyeing.line_ids.grey_product_id:   # top up rounding differences of the knitting receipt
                need = sum(dyeing.line_ids.filtered(lambda l: l.grey_product_id == grey).mapped('grey_required_kg'))
                self._demo_stock(grey, round(need * 0.03, 2) + 1.0)
            order = dyeing._garment_create_dye_orders()
            order.button_confirm()        # one order per dye mill
            productions = order._garment_subcontract_productions()
            self._demo_validate(productions.move_raw_ids.move_orig_ids.picking_id)
            quantities = {}
            for line in dyeing.line_ids:
                quantities[line.dyed_product_id] = quantities.get(line.dyed_product_id, 0.0) + round(
                    line.required_kg * (0.985 if rejections else 1.0), 2)
            self._demo_validate(order.picking_ids, quantities)
            if rejections:
                for line in dyeing.line_ids:
                    line.qty_rejected = max(line.required_kg - line.qty_received, 0.0)
                # the dye mill's report gives its own wastage figure for the first colour
                first = dyeing.line_ids[:1]
                if first.qty_sent:
                    first.wastage_entered_kg = round(first.qty_sent * 0.05, 2)
            for line in dyeing.line_ids:
                self._demo_rolls(md, options, dyeing, 'dyed', line.dyed_product_id,
                                 line.qty_received or line.required_kg, dyeing.dye_mill_id,
                                 colour=line.colour_value_id)
            dyeing._garment_update_progress_state()
            if dyeing.state == 'received':
                dyeing.action_done()

    def _demo_step_release(self, md, options, plan, index, stage):
        for final_bom in plan.final_bom_ids:
            final_bom.other_cost_per_dozen = 4.80
            final_bom.action_generate_bom()
            final_bom.action_compute_cost()
            final_bom.action_submit()
            final_bom.action_approve()
            final_bom.action_release()

    def _demo_step_cutting(self, md, options, plan, index, stage):
        rejections = options.get('with_rejections')
        for cutting in plan.cutting_plan_ids:
            cutting.action_approve()
            # the cutting floor works in daily sessions: about 60% the first day, the rest the next day
            totals = {line: (line.so_qty + 2 + (l_index % 3), 1 if rejections and l_index % 2 else 0)
                      for l_index, line in enumerate(cutting.line_ids)}
            today = fields.Date.context_today(self)
            for day in (0, 1):
                session = self.env['garment.cutting.session'].create({
                    'cutting_plan_id': cutting.id, 'session_date': today - timedelta(days=1 - day)})
                for sline in session.line_ids:
                    cut, rejected = totals[sline.cutting_line_id]
                    first = round(cut * 0.6)
                    sline.write({'actual_cut_qty': first if day == 0 else cut - first,
                                 'rejected_qty': 0 if day == 0 else rejected})
                session.action_close()
            dyed_needed = {}
            for production in plan.production_ids:
                for move in production.move_raw_ids.filtered(lambda m: m.product_id.garment_item_type == 'dyed_fabric'):
                    dyed_needed[move.product_id] = dyed_needed.get(move.product_id, 0.0) + move.product_uom_qty
            for product, qty in dyed_needed.items():
                self._demo_stock(product, round(qty * 0.05, 2) + 2.0)   # opening fabric covers over-cutting
            cutting.write({'opening_kg': round(sum(dyed_needed.values()) * 0.05, 2), 'wastage_kg': round(sum(dyed_needed.values()) * 0.01, 2)})
            cutting.write({'issued_kg': round(sum(dyed_needed.values()) * 1.05, 2),
                           'returned_kg': round(sum(dyed_needed.values()) * 0.01, 2)})
            cutting.action_complete()
            cutting.action_post_to_production()
            cutting.action_reconcile()
            cutting.action_generate_cut_pieces()

    # ------------------------------------------------------------------
    # Deliveries in parts: the client's real flow (requirements 3 to 6)
    # ------------------------------------------------------------------
    def _demo_challan(self, prefix, fabric, part):
        """A challan number unique per supplier: the plan's id keeps reloads from repeating numbers."""
        return '%s%05d-%s' % (prefix, fabric.id, part)

    def _demo_receive_part(self, picking, quantities, challan, date, lot=None):
        """Validate `picking` for these quantities only, on its own challan; the rest stays as a backorder."""
        picking.action_assign()
        for check in picking.check_ids.filtered(lambda c: c.quality_state == 'none'):
            check.do_pass()
        vals = {'garment_challan_no': challan, 'garment_challan_date': date}
        if lot and picking.garment_needs_lot:
            vals['garment_lot_no'] = lot
        picking.write(vals)
        for move in picking.move_ids:
            move.quantity = quantities.get(move.product_id, 0.0) if quantities is not None else move.product_uom_qty
            move.picked = bool(move.quantity)
        picking._garment_apply_lot_no()
        picking.with_context(cancel_backorder=False)._action_done()
        warehouse = picking.picking_type_id.warehouse_id
        self._demo_validate(picking.move_ids.move_dest_ids.picking_id.filtered(
            lambda p: p.picking_type_id in (warehouse.qc_type_id | warehouse.store_type_id)))
        return self.env['stock.picking'].search([('backorder_id', '=', picking.id),
                                                 ('state', 'not in', ('done', 'cancel'))], limit=1)

    def _demo_yarn_in_parts(self, fabric, orders, today, typo=False):
        """Yarn arrives on two challans; bags are registered for what each one brought.

        With `typo`, the first challan is typed wrong at Validate and corrected afterwards by a Planning
        Manager: the chatter keeps the wrong number and the bags follow the correction."""
        receipt = orders.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))[:1]
        if not receipt:
            return
        first = {m.product_id: round(m.product_uom_qty * 0.6, 2) for m in receipt.move_ids}
        challan = self._demo_challan('SP', fabric, 1)
        rest = self._demo_receive_part(receipt, first, challan + '0' if typo else challan, today)
        receipt.action_garment_register_bags()
        if typo:
            receipt.garment_challan_no = challan
            receipt.message_post(body=_("Demo: challan %(wrong)s was typed at Validate; the paper says %(right)s. "
                                        "Corrected by a Planning Manager.", wrong=challan + '0', right=challan))
        if rest:
            self._demo_receive_part(rest, None, self._demo_challan('SP', fabric, 2), today + timedelta(days=3))
            rest.action_garment_register_bags()
        for b_index, bag in enumerate(fabric.bag_ids):
            bag.actual_kg = round(bag.standard_kg - (0.4 if b_index % 6 == 5 else 0.0), 3)

    def _demo_open_delivery(self, fabric):
        return self.env['stock.picking'].search([
            ('garment_plan_id', '=', fabric.plan_id.id), ('partner_id', '=', fabric.knitter_id.id),
            ('picking_type_code', '!=', 'incoming'), ('state', 'not in', ('done', 'cancel'))], order='id', limit=1)

    def _demo_knit_in_parts(self, md, options, fabric, knit_po, received):
        """Yarn to the knitter in one trip per yarn challan, fabric back in two lots, rolls per delivery."""
        today = fields.Date.context_today(self)
        Allocation = self.env['garment.yarn.allocation']
        receipts = fabric.bag_ids.picking_id.sorted('id')
        for r_index, receipt in enumerate(receipts):
            delivery = self._demo_open_delivery(fabric)
            if not delivery:
                break
            bags = fabric.bag_ids.filtered(lambda b: b.picking_id == receipt and b.state == 'received')
            sent = {}
            for move in receipt.move_ids.filtered(lambda m: m.state == 'done'):
                sent[move.product_id] = sent.get(move.product_id, 0.0) + move.quantity
            allocation = Allocation.create({'plan_id': fabric.plan_id.id, 'fabric_plan_id': fabric.id,
                                            'knitter_id': fabric.knitter_id.id, 'picking_id': delivery.id,
                                            'allocation_date': today + timedelta(days=r_index * 3)})
            allocation.action_generate_lines()
            for line in allocation.line_ids:
                if line.product_id in sent:
                    line.allocated_kg = sent[line.product_id]
                else:
                    line.unlink()
            bags.with_context(garment_issue_allocation_id=allocation.id).action_garment_issue_to_allocation()
            allocation.action_issue()
            delivery.action_assign()
            delivery.write({'garment_source_picking_id': receipt.id,
                            'garment_challan_date': today + timedelta(days=r_index * 3)})
            for move in delivery.move_ids:
                move.quantity = min(sent.get(move.product_id, 0.0), move.product_uom_qty)
                move.picked = bool(move.quantity)
            if any(delivery.move_ids.mapped('quantity')):
                delivery.with_context(cancel_backorder=False)._action_done()
        # whatever the knitting order still lacks (rounding) goes from stock on the last challan
        leftover = self._demo_open_delivery(fabric)
        if leftover and receipts:
            leftover.action_assign()
            leftover.write({'garment_source_picking_id': receipts[-1].id})
            for move in leftover.move_ids:
                move.quantity = move.product_uom_qty
                move.picked = True
            leftover.with_context(cancel_backorder=True)._action_done()
        grey = fabric.grey_product_id
        receipt = knit_po.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))[:1]
        part = round(received * 0.55, 2)
        rest = self._demo_receive_part(receipt, {grey: part}, self._demo_challan('KN', fabric, 1),
                                       today + timedelta(days=10), lot=self._demo_challan('LOT', fabric, 1))
        receipt.action_garment_register_rolls()
        if rest:
            self._demo_receive_part(rest, {grey: round(received - part, 2)}, self._demo_challan('KN', fabric, 2),
                                    today + timedelta(days=14), lot=self._demo_challan('LOT', fabric, 2))
            rest.action_garment_register_rolls()
            # the knitter is not sending more: close what is left open
            more = self.env['stock.picking'].search([('backorder_id', '=', rest.id), ('state', 'not in', ('done', 'cancel'))])
            more.action_cancel()
        rolls = self.env['garment.fabric.roll'].search([('plan_id', '=', fabric.plan_id.id), ('stage', '=', 'grey'),
                                                        ('product_id', '=', grey.id)])
        self._demo_measure_rolls(md, options, rolls)

    def _demo_measure_rolls(self, md, options, rolls, colour=None):
        for r_index, roll in enumerate(rolls):
            bad = options.get('with_rejections') and r_index and r_index % 7 == 0
            roll.write({
                'gsm': 200.0 if bad else 178.0 + r_index % 5,
                'width_inch': 60.0 + (r_index % 3) * 0.25,
                'shrinkage_pct': 3.0 + (r_index % 2),
                'shade': ('Shade %s' % colour.name) if colour else False,
                'result': 'fail' if bad else 'pass',
                'defect_ids': [fields.Command.set(md['defects']['Hole'].ids)] if bad else False,
            })

    def _demo_revision(self, md, options, plan, index):
        """The buyer raises the order after knitting: only the extra yarn and fabric are raised."""
        order = plan.sale_order_id
        line = order.order_line.filtered(lambda l: l.product_id.garment_item_type == 'garment')[:1]
        if not line:
            return False
        line.product_uom_qty = round(line.product_uom_qty * 1.5)
        order.action_garment_create_revision()
        new_plan = order.garment_plan_id
        today = fields.Date.context_today(self)
        if new_plan.yarn_to_order:
            new_plan.action_garment_buy_extra_yarn()
        for fabric in new_plan.fabric_plan_ids.filtered(lambda f: f.state != 'cancel' and f.is_subcontracted):
            yarn_orders = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'yarn' and po.state != 'cancel')
            yarn_orders.filtered(lambda po: po.state in ('draft', 'sent')).button_confirm()
            receipt = yarn_orders.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))[:1]
            if receipt:
                self._demo_receive_part(receipt, None, self._demo_challan('SP', fabric, 3), today + timedelta(days=16))
                receipt.action_garment_register_bags()
            if not fabric.grey_to_order_kg:
                continue
            before = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
            fabric.action_create_knitting()
            knit_extra = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting') - before
            knit_extra.button_confirm()
            delivery = self._demo_open_delivery(fabric)
            if delivery and receipt:
                allocation = self.env['garment.yarn.allocation'].create({
                    'plan_id': new_plan.id, 'fabric_plan_id': fabric.id, 'knitter_id': fabric.knitter_id.id,
                    'picking_id': delivery.id})
                allocation.action_generate_lines()
                fabric.bag_ids.filtered(lambda b: b.picking_id == receipt).with_context(
                    garment_issue_allocation_id=allocation.id).action_garment_issue_to_allocation()
                allocation.action_issue()
                delivery.action_assign()
                delivery.write({'garment_source_picking_id': receipt.id})
                for move in delivery.move_ids:
                    move.quantity = move.product_uom_qty
                    move.picked = True
                delivery.with_context(cancel_backorder=True)._action_done()
            back = knit_extra.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))[:1]
            if back:
                self._demo_receive_part(back, None, self._demo_challan('KN', fabric, 3), today + timedelta(days=24),
                                        lot=self._demo_challan('LOT', fabric, 3))
                back.action_garment_register_rolls()
            fabric._garment_update_progress_state()
        new_plan.message_post(body=_("Demo: the buyer raised the order after knitting. Only the extra yarn and "
                                     "the extra fabric were ordered, received and sent to the knitter."))
        return new_plan

    def _demo_split_vendors(self, md, fabric):
        """Half the first yarn from the second spinner: lower it on the RFQ, Buy from Several Vendors for the rest."""
        rfq = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'yarn' and po.state in ('draft', 'sent'))[:1]
        yarn = fabric.yarn_line_ids[:1]
        line = rfq.order_line.filtered(lambda l: l.product_id == yarn.product_id)[:1]
        if not line:
            return
        line.product_qty = round(line.product_qty / 2, 2)
        wizard = self.env['garment.yarn.purchase.wizard'].browse(fabric.action_garment_split_purchase()['res_id'])
        wizard.line_ids.filtered(lambda r: r.yarn_line_id == yarn).vendor_id = md['yarn_vendor2']
        wizard.action_create_rfqs()
        fabric.message_post(body=_("Demo: %s is bought from two spinners, half each (Buy from Several Vendors).",
                                   yarn.product_id.display_name))

    def _demo_extra_fabric_cycle(self, md, options, plan):
        """Extra fabric for a production problem, the sales order unchanged: the whole cycle."""
        today = fields.Date.context_today(self)
        fabric = plan.fabric_plan_ids.filtered(lambda f: f.state not in ('cancel', 'done') and f.is_subcontracted)[:1]
        if not fabric:
            return False
        fabric.write({'extra_fabric_kg': 10.0, 'extra_fabric_reason': 'Demo: rejected lot at the knitter'})
        if not fabric.has_yarn_to_order:
            return False
        # the extra cotton from the second spinner, the rest from the vendor on the yarn line
        wizard = self.env['garment.yarn.purchase.wizard'].browse(fabric.action_garment_split_purchase()['res_id'])
        wizard.line_ids.filtered(lambda r: r.yarn_line_id == fabric.yarn_line_ids[:1]).vendor_id = md['yarn_vendor2']
        yarn_orders = lambda: fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'yarn')
        before = yarn_orders()
        wizard.action_create_rfqs()
        orders = yarn_orders() - before
        orders.button_confirm()
        receipts = orders.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel') and p.picking_type_code == 'incoming')
        for r_index, receipt in enumerate(receipts):
            self._demo_receive_part(receipt, None, self._demo_challan('EX', fabric, r_index + 1), today + timedelta(days=18))
            receipt.action_garment_register_bags()
        if fabric.grey_to_order_kg:
            before = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
            fabric.action_create_knitting()
            knit_extra = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting') - before
            knit_extra.button_confirm()
        else:
            knit_extra = self.env['purchase.order']
        # the extra yarn goes to the knitter from the Garment Plan, tab Yarn Allotted to Knitter
        action = plan.action_garment_allocate_yarn()
        allocation = self.env['garment.yarn.allocation'].browse(action.get('res_id')) if action.get('res_id') \
            else self.env['garment.yarn.allocation'].browse(fabric.action_create_allocation()['res_id'])
        bags = fabric.bag_ids.filtered(lambda b: b.picking_id in receipts and b.state == 'received')
        delivery = allocation.picking_id
        if bags and delivery:
            bags.with_context(garment_issue_allocation_id=allocation.id).action_garment_issue_to_allocation()
            allocation.action_issue()
            delivery.action_assign()
            delivery.write({'garment_challan_no': self._demo_challan('DL', fabric, 9),
                            'garment_challan_date': today + timedelta(days=19)})
            for move in delivery.move_ids:
                move.quantity = move.product_uom_qty
                move.picked = True
            delivery.with_context(cancel_backorder=True)._action_done()
        back = knit_extra.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))[:1]
        if back:
            self._demo_receive_part(back, None, self._demo_challan('KN', fabric, 9), today + timedelta(days=26),
                                    lot=self._demo_challan('LOT', fabric, 9))
            back.action_garment_register_rolls()
        fabric._garment_update_progress_state()
        if fabric.state == 'fabric_ready':      # the extra fabric is back too: the fabric plan is complete
            fabric.action_done()
        plan.message_post(body=_(
            "Demo: 10 kg Extra Fabric for a rejected lot, the sales order unchanged. The extra cotton came from "
            "a second spinner (Buy from Several Vendors), the knitter got an extra order (Knit Extra Fabric), "
            "and the yarn went from the Garment Plan (Allocate Yarn)."))
        return fabric

    def _demo_yarn_accountability(self, md, options, fabric, index):
        """Bag register with one short bag, and a yarn allocation with the knitter's real output."""
        packaging = self.env['garment.yarn.packaging'].search([('name', '=', 'Yarn bag 100 lbs')], limit=1)
        if packaging:
            for line in fabric.yarn_line_ids[:1]:
                line.packaging_id = packaging
        if not fabric.bag_ids:
            fabric.action_generate_bag_register()
        for b_index, bag in enumerate(fabric.bag_ids):
            short = options.get('with_rejections') and b_index % 5 == 0
            bag.write({
                'actual_kg': round(bag.standard_kg - (0.9 if short else 0.0), 3),
                'vendor_id': md['yarn_vendor'].id,
            })
        if fabric.is_subcontracted and not fabric.allocation_ids:
            allocation = self.env['garment.yarn.allocation'].create({
                'plan_id': fabric.plan_id.id, 'fabric_plan_id': fabric.id, 'knitter_id': fabric.knitter_id.id,
            })
            allocation.action_generate_lines()
            allocation.action_issue()
            for line in allocation.line_ids:
                factor = 0.96 if options.get('with_rejections') else 0.97
                line.actual_output_kg = round(line.allocated_kg * factor, 2)
        return True

    def _demo_rolls(self, md, options, record, stage, product, quantity, vendor, colour=None):
        """Roll register with measured GSM and width; one roll out of tolerance when rejections are on."""
        if not product or not quantity:
            return False
        Roll = self.env['garment.fabric.roll']
        existing = Roll.search_count([('plan_id', '=', record.plan_id.id), ('stage', '=', stage),
                                      ('product_id', '=', product.id)])
        if existing:
            return False
        Roll._garment_open_register(record, stage=stage, product=product, quantity=quantity,
                                    vendor=vendor, colour=colour)
        rolls = Roll.search([('plan_id', '=', record.plan_id.id), ('stage', '=', stage),
                             ('product_id', '=', product.id)])
        for r_index, roll in enumerate(rolls):
            bad = options.get('with_rejections') and r_index and r_index % 7 == 0
            roll.write({
                'gsm': 200.0 if bad else 178.0 + r_index % 5,
                'width_inch': 60.0 + (r_index % 3) * 0.25,
                'shrinkage_pct': 3.0 + (r_index % 2),
                'shade': ('Shade %s' % colour.name) if colour else False,
                'result': 'fail' if bad else 'pass',
                'defect_ids': [fields.Command.set(md['defects']['Hole'].ids)] if bad else False,
            })
        return rolls

    def _demo_step_embroidery(self, md, options, plan, index, stage):
        """Every second order goes through an embroidery vendor (the stage is optional)."""
        if index % 2 or plan.embroidery_plan_ids:
            return False
        vendor = self._demo_partner('EMB', {'name': 'Star Embroidery House'})
        embroidery = self.env['garment.embroidery.plan'].create({
            'plan_id': plan.id, 'process_kind': 'embroidery', 'vendor_id': vendor.id,
            'deadline': fields.Date.context_today(self) + timedelta(days=10),
        })
        embroidery.action_generate_lines()
        embroidery.line_ids.write({'rate': 0.35})
        embroidery.action_approve()
        embroidery._garment_create_orders().button_confirm()
        today = fields.Date.context_today(self)
        for l_index, line in enumerate(embroidery.line_ids):
            rejected = 2.0 if options.get('with_rejections') and l_index % 3 == 0 else 0.0
            line.write({
                'qty_sent': line.qty_planned,
                'qty_received': line.qty_planned - rejected,
                'qty_rejected': rejected,
                'quality_result': 'pass',
                'send_date': today - timedelta(days=6),
                'expected_receipt_date': today - timedelta(days=2),
                'actual_receipt_date': today - timedelta(days=1),
                'defect_ids': [fields.Command.set(md['defects']['Miss stitch'].ids)] if rejected else False,
            })
        return embroidery

    def _demo_step_packing(self, md, options, plan, index, stage):
        """Packing plan with numbered, weighed cartons and the export packing list."""
        if plan.packing_plan_ids:
            return False
        packing = self.env['garment.packing.plan'].create({
            'plan_id': plan.id, 'carton_type_id': md['carton_type'].id,
            'shipment_date': fields.Date.context_today(self) + timedelta(days=3),
        })
        if index % 2 == 0 and len(plan.line_ids) > 1:
            # assorted cartons: one tenth of every colour and size in each carton, one weight for all cartons
            packing.packing_method = 'ratio'
            packing.action_load_ratio_lines()
            for row in packing.ratio_line_ids:
                row.qty_pieces = row.plan_line_id.qty_pcs // 10
            packing.carton_net_kg = round(packing.ratio_pieces * 0.21, 3)
        packing.action_generate_cartons()
        for c_index, carton in enumerate(packing.carton_ids):
            carton.write({
                'net_kg': carton.net_kg or round(carton.qty_pieces * 0.21, 3),
                'shipping_mark': '%s / %s' % (plan.partner_id.name, plan.sale_order_id.name),
            })
        packing.action_packed()
        delivery = plan.sale_order_id.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')[:1]
        if delivery:
            delivery.garment_plan_id = plan
            packing.picking_id = delivery
        return packing

    def _demo_rejection(self, md, options, plan, index):
        """One rejected-goods decision per third order, so the workflow is visible in the demo."""
        if index % 3 or not options.get('with_rejections'):
            return False
        roll = self.env['garment.fabric.roll'].search([
            ('plan_id', '=', plan.id), ('result', '=', 'fail')], limit=1)
        if not roll:
            return False
        rejection = self.env['garment.rejection'].create({
            'plan_id': plan.id, 'stage': 'grey' if roll.stage == 'grey' else 'dyed',
            'product_id': roll.product_id.id, 'qty': roll.net_kg or 20.0,
            'roll_id': roll.id, 'vendor_id': roll.vendor_id.id,
            'defect_ids': [fields.Command.set(md['defects']['Hole'].ids)],
            'reason': 'Out of GSM tolerance at inspection',
        })
        rejection.action_return_to_supplier()
        return rejection

    def _demo_produce(self, production):
        for move in production.move_raw_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
            missing = move.product_uom_qty - move.product_id.with_context(
                location=move.location_id.id).free_qty
            self._demo_stock(move.product_id, round(max(missing, 0.0), 2) + 1.0)
        production.action_assign()
        posted = {move: move.quantity for move in production.move_raw_ids if move.picked}
        production.qty_producing = production.product_qty
        production._set_qty_producing()
        for move in production.move_raw_ids:
            if move in posted:
                move.quantity = posted[move]       # keep the consumption posted from cutting
            move.picked = True
        for check in production.check_ids.filtered(lambda c: c.quality_state == 'none'):
            check.do_pass()
        production.with_context(skip_backorder=True, skip_consumption=True, skip_redirection=True).button_mark_done()

    def _demo_step_production(self, md, options, plan, index, stage):
        for production in plan.production_ids.filtered(
                lambda p: p.state in ('confirmed', 'progress', 'to_close') and p.product_id.garment_item_type == 'garment'):
            self._demo_produce(production)

    def _demo_step_delivery(self, md, options, plan, index, stage, partial=False):
        deliveries = plan.sale_order_id.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel'))
        for delivery in deliveries:
            delivery.action_assign()
            ship = delivery.move_ids[:2] if partial else delivery.move_ids
            for move in delivery.move_ids:
                move.quantity = move.product_uom_qty if move in ship else 0.0
                move.picked = move in ship
            delivery.with_context(cancel_backorder=False)._action_done()
