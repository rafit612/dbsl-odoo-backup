import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    garment_vendor_role = fields.Selection([
        ('yarn_supplier', 'Yarn Supplier'),
        ('knitter', 'Knitter'),
        ('dye_mill', 'Dye Mill'),
        ('accessory_supplier', 'Accessory Supplier'),
        ('other_subcontractor', 'Other Subcontractor'),
    ], 'Garment Vendor Role', index=True)


GARMENT_STAGE_LOCATIONS = [
    ('cutting', 'Cutting'),
    ('embroidery', 'Embroidery / Printing'),
    ('sewing', 'Sewing'),
    ('finishing', 'Finishing'),
    ('packing', 'Packing'),
    ('leftover', 'Leftover Fabric'),
    ('waste', 'Waste'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    garment_colour_attribute_id = fields.Many2one('product.attribute', 'Colour Attribute')
    garment_size_attribute_id = fields.Many2one('product.attribute', 'Size Attribute')
    garment_tna_template_id = fields.Many2one(
        'project.project', 'Time & Action Template', domain=[('is_template', '=', True)],
        help="Project template copied for every garment order; its tasks are the T&A activities.")
    garment_tna_schedule_mode = fields.Selection([
        ('forward', 'Forward from the order date'),
        ('backward', 'Backward from the delivery date'),
    ], 'T&A Scheduling', default='forward', required=True)
    garment_loss_formula_id = fields.Many2one('garment.loss.formula', 'Default Loss Formula')
    garment_rejected_location_id = fields.Many2one(
        'stock.location', 'Rejected Goods Location', domain=[('usage', '=', 'internal')])
    garment_auto_rfq_on_approval = fields.Boolean(
        'Create RFQs on Yarn Plan Approval', default=True)
    garment_auto_confirm_yarn_po = fields.Boolean(
        'Confirm Yarn Purchase Orders', help="Confirm the yarn RFQs straight away instead of leaving them as requests.")
    garment_delivery_control = fields.Selection([
        ('block', 'Block'), ('none', 'No Control'),
    ], 'Delivery above Produced Quantity', default='block', required=True)
    garment_bag_capacity_kg = fields.Float('Default Yarn Bag Size (kg)', default=25.0)
    garment_roll_weight_kg = fields.Float('Standard Fabric Roll (kg)', default=20.0,
                                          help="Used to open the roll register of a plan (client spec point 24).")
    garment_lot_tracking = fields.Boolean(
        'Track Yarn and Fabric by Lot',
        help="Yarn, grey fabric and dyed fabric are received with a lot or batch number, so a garment can be "
             "traced back to the yarn it was made from (client spec points 12 and 79).")
    garment_export_analytic_prefix = fields.Char('Export Analytic Prefix', default='EXPORT')
    garment_receipt_quality = fields.Selection([
        ('receipt', 'Check on the receipt (1 step)'),
        ('qc_step', 'Receive, Quality Control, then Store (3 steps)'),
    ], 'Receipt Quality Control', default='receipt', required=True,
        help="Check on the receipt: yarn and fabric inspections are done on the receipt itself.\n"
             "3 steps: the warehouses use Odoo's standard 3-step reception (Input, Quality Control, Stock) "
             "and the inspections are done on the Quality Control transfer.")

    def write(self, vals):
        res = super().write(vals)
        if 'garment_receipt_quality' in vals:
            self._garment_apply_reception_steps(switch_back=True)
        if vals.get('garment_lot_tracking'):
            self._garment_apply_lot_tracking()
        return res

    def _garment_apply_lot_tracking(self):
        """Switch every yarn and fabric product to lot tracking (client spec points 12 and 79).

        Switching it off is left to the user product by product: Odoo keeps the lots already received,
        and turning tracking off on a product that has stock is a decision, not a setting.
        """
        from .product import GARMENT_TRACKED_TYPES
        for company in self.sudo().filtered('garment_lot_tracking'):
            products = self.env['product.template'].sudo().search([
                ('garment_item_type', 'in', list(GARMENT_TRACKED_TYPES)),
                ('tracking', '=', 'none'),
                '|', ('company_id', '=', company.id), ('company_id', '=', False),
            ])
            if products:
                products.write({'tracking': 'lot'})
        return True

    def _garment_apply_reception_steps(self, switch_back=False):
        """3-step option: set the standard warehouse reception steps. The 1-step option leaves warehouses as they are,
        except when a user switches the option back (not on upgrade, so a warehouse set up by hand is kept)."""
        for company in self.sudo():
            warehouses = self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)])
            if company.garment_receipt_quality == 'qc_step':
                warehouses.filtered(lambda w: w.reception_steps != 'three_steps').write({'reception_steps': 'three_steps'})
            elif switch_back:
                warehouses.filtered(lambda w: w.reception_steps == 'three_steps').write({'reception_steps': 'one_step'})

    @api.model
    def _garment_apply_setup_all(self):
        """Called from data on every install and upgrade, so new setup steps reach existing databases."""
        self.sudo().search([])._garment_apply_setup()

    def _garment_apply_setup(self):
        """Idempotent setup run at install and from Settings (11_INSTALL_AND_SETUP.md section 3).

        Safe to run again: every step looks for its record before creating it.
        """
        mto = self.env.ref('stock.route_warehouse0_mto', raise_if_not_found=False)
        if mto and not mto.active:
            mto.active = True
        dozen = self.env.ref('uom.product_uom_dozen', raise_if_not_found=False)
        if dozen and not dozen.active:
            dozen.sudo().active = True   # order in dozens; plans convert to pieces
        # yarn is quoted in pounds by most spinners; Odoo ships lb (and its parent oz) archived, so the
        # unit cannot be picked and users end up creating an unrelated unit called "lb" that converts to nothing
        for xmlid in ('uom.product_uom_oz', 'uom.product_uom_lb'):
            unit = self.env.ref(xmlid, raise_if_not_found=False)
            if unit and not unit.active:
                unit.sudo().active = True
        # garments created before 19.0.1.2: sales order quantities in a colour x size grid
        self.env['product.template'].sudo().search([
            ('garment_item_type', '=', 'garment'), ('product_add_mode', '!=', 'matrix'),
        ]).write({'product_add_mode': 'matrix'})
        resupply_route = self.env.ref('mrp_subcontracting.route_resupply_subcontractor_mto', raise_if_not_found=False)
        colour = self.env.ref('dotbd_garment_planning.product_attribute_colour', raise_if_not_found=False)
        size = self.env.ref('dotbd_garment_planning.product_attribute_size', raise_if_not_found=False)
        template = self.env.ref('dotbd_garment_planning.project_template_tna', raise_if_not_found=False)
        Formula = self.env['garment.loss.formula'].sudo()
        self._garment_ensure_piece_capacity()
        for company in self.sudo():
            vals = {}
            if not company.garment_colour_attribute_id and colour:
                vals['garment_colour_attribute_id'] = colour.id
            if not company.garment_size_attribute_id and size:
                vals['garment_size_attribute_id'] = size.id
            if not company.garment_tna_template_id and template:
                vals['garment_tna_template_id'] = template.id
            if not company.garment_loss_formula_id:
                formula = Formula.search([('company_id', '=', company.id), ('fabric_type_id', '=', False)], limit=1)
                if not formula:
                    formula = Formula.create({'name': _('Standard Loss'), 'company_id': company.id})
                vals['garment_loss_formula_id'] = formula.id
            warehouses = self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)])
            for warehouse in warehouses:
                if not warehouse.subcontracting_to_resupply:
                    warehouse.subcontracting_to_resupply = True
                if resupply_route and warehouse not in resupply_route.warehouse_ids:
                    resupply_route.warehouse_ids = [fields.Command.link(warehouse.id)]
            rejected = company.garment_rejected_location_id
            if not rejected and warehouses:
                rejected = company._garment_ensure_rejected_location(warehouses[0])
                vals['garment_rejected_location_id'] = rejected.id
            if vals:
                company.write(vals)
            company._garment_apply_reception_steps()
            for warehouse in warehouses:
                company._garment_ensure_quality_points(warehouse, rejected)
                company._garment_ensure_stage_locations(warehouse)
        return True

    @api.model
    def _garment_ensure_piece_capacity(self):
        """The garment work centres make one piece per cycle. Without a capacity Odoo makes the whole BOM
        quantity (a dozen) one cycle and rounds an order up to whole dozens: 100 pieces would be timed as 108."""
        unit = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
        Capacity = self.env['mrp.workcenter.capacity'].sudo()
        for xmlid in ('workcenter_cutting', 'workcenter_sewing', 'workcenter_quality', 'workcenter_packing'):
            workcenter = self.env.ref('dotbd_garment_planning.%s' % xmlid, raise_if_not_found=False)
            if not workcenter or not unit or workcenter.capacity_ids.filtered(
                    lambda c: not c.product_id and c.product_uom_id == unit):
                continue
            Capacity.create({'workcenter_id': workcenter.id, 'product_uom_id': unit.id, 'capacity': 1.0,
                             'time_start': workcenter.time_start, 'time_stop': workcenter.time_stop})

    def _garment_apply_average_cost(self):
        """Garment materials and garments are valued at average cost. With the standard method at a price
        of 0, the knitted and dyed fabric reach the production order at 0 whatever the yarn, knitting and
        dyeing cost, so Odoo's production cost never matches the garment cost. Run at install and once by
        migration, never on every upgrade: a costing method chosen later by the company stays."""
        root = self.env.ref('dotbd_garment_planning.product_category_garment_root', raise_if_not_found=False)
        if not root:
            return
        categories = self.env['product.category'].sudo().search([('id', 'child_of', root.id)])
        for company in self.sudo():
            categories.with_company(company).filtered(
                lambda c: c.property_cost_method == 'standard').write({'property_cost_method': 'average'})

    def _garment_ensure_stage_locations(self, warehouse):
        """One internal location per stage, plus leftover and waste (client spec points 51 and 78).

        Cut panels, fabric waiting at embroidery and leftover fabric are all real stock; giving each
        stage its own location is what makes 'where is my fabric' answerable and theft visible.
        """
        self.ensure_one()
        Location = self.env['stock.location'].sudo()
        parent = warehouse.view_location_id
        created = Location.browse()
        for code, name in GARMENT_STAGE_LOCATIONS:
            location = Location.with_context(active_test=False).search([
                ('garment_stage_code', '=', code), ('company_id', '=', self.id),
                ('id', 'child_of', parent.id),
            ], limit=1)
            if not location:
                created |= Location.create({
                    'name': name,
                    'location_id': parent.id,
                    'usage': 'internal',
                    'company_id': self.id,
                    'garment_stage_code': code,
                })
        return created

    def _garment_ensure_rejected_location(self, warehouse):
        self.ensure_one()
        Location = self.env['stock.location'].sudo()
        parent = warehouse.view_location_id
        location = Location.search([
            ('location_id', '=', parent.id), ('garment_is_rejected', '=', True), ('company_id', '=', self.id),
        ], limit=1)
        if not location:
            location = Location.create({
                'name': _('Rejected'),
                'location_id': parent.id,
                'usage': 'internal',
                'company_id': self.id,
                'garment_is_rejected': True,
            })
        return location

    def _garment_ensure_quality_points(self, warehouse, rejected_location):
        """Quality points for yarn and fabric receipts and the final garment check (L18).

        Receipt inspections go on the Quality Control operation type when the warehouse uses 3-step reception,
        otherwise on Receipts; existing points are moved, never duplicated.
        """
        self.ensure_one()
        Point = self.env['quality.point'].sudo().with_context(active_test=False)
        instructions = self.env.ref('quality.test_type_instructions', raise_if_not_found=False)
        if not instructions:
            return
        categ = self.env.ref
        receipt_types = warehouse.in_type_id | warehouse.qc_type_id
        receipt_type = warehouse.qc_type_id if warehouse.reception_steps == 'three_steps' and warehouse.qc_type_id \
            else warehouse.in_type_id
        specs = [
            ('yarn_receipt', _('Yarn receipt inspection'), receipt_type, receipt_types,
             categ('dotbd_garment_planning.product_category_yarn', raise_if_not_found=False)),
            ('grey_receipt', _('Grey fabric inspection (knitter receipt)'), receipt_type, receipt_types,
             categ('dotbd_garment_planning.product_category_grey_fabric', raise_if_not_found=False)),
            ('dyed_receipt', _('Dyed fabric inspection (dye-mill receipt)'), receipt_type, receipt_types,
             categ('dotbd_garment_planning.product_category_dyed_fabric', raise_if_not_found=False)),
            ('final_check', _('Final garment inspection'), warehouse.manu_type_id, warehouse.manu_type_id,
             categ('dotbd_garment_planning.product_category_garments', raise_if_not_found=False)),
            # client spec point 53: the remaining checkpoints of the nine stages, on the manufacturing order
            ('cutting_check', _('Cutting inspection'), warehouse.manu_type_id, warehouse.manu_type_id,
             categ('dotbd_garment_planning.product_category_garments', raise_if_not_found=False)),
            ('embroidery_check', _('Embroidery inspection'), warehouse.manu_type_id, warehouse.manu_type_id,
             categ('dotbd_garment_planning.product_category_garments', raise_if_not_found=False)),
            ('printing_check', _('Printing inspection'), warehouse.manu_type_id, warehouse.manu_type_id,
             categ('dotbd_garment_planning.product_category_garments', raise_if_not_found=False)),
            ('sewing_check', _('Sewing inspection (inline)'), warehouse.manu_type_id, warehouse.manu_type_id,
             categ('dotbd_garment_planning.product_category_garments', raise_if_not_found=False)),
            ('packing_check', _('Packing inspection'), warehouse.manu_type_id, warehouse.manu_type_id,
             categ('dotbd_garment_planning.product_category_garments', raise_if_not_found=False)),
        ]
        for code, title, picking_type, family, category in specs:
            if not picking_type:
                continue
            # Search by company and code only. Searching by picking type as well used to miss points whose
            # operation type had been replaced (a restored database, a recreated warehouse) and create a second
            # set — one client database ended up with the nine checkpoints three times.
            points = Point.search([('company_id', '=', self.id), ('garment_setup_code', '=', code)], order='id')
            if points:
                keeper, duplicates = points[0], points[1:]
                if duplicates:
                    duplicates.write({'active': False})
                    _logger.info("Garment setup: archived %s duplicate quality point(s) for %s",
                                 len(duplicates), code)
                values = {'active': True}
                if picking_type not in keeper.picking_type_ids or len(keeper.picking_type_ids) != 1:
                    values['picking_type_ids'] = [fields.Command.set(picking_type.ids)]
                if category and not keeper.product_category_ids:
                    values['product_category_ids'] = [fields.Command.set(category.ids)]
                if rejected_location and not keeper.failure_location_ids:
                    values['failure_location_ids'] = [fields.Command.set(rejected_location.ids)]
                keeper.write(values)
                continue
            Point.create({
                'title': title,
                'company_id': self.id,
                'garment_setup_code': code,
                'picking_type_ids': [fields.Command.set(picking_type.ids)],
                'product_category_ids': [fields.Command.set(category.ids)] if category else False,
                'test_type_id': instructions.id,
                'failure_location_ids': [fields.Command.set(rejected_location.ids)] if rejected_location else False,
                'note': _("Check quantity, quality and documents; move failed goods to the Rejected location."),
            })


class StockLocation(models.Model):
    _inherit = 'stock.location'

    garment_is_rejected = fields.Boolean('Garment Rejected Location', copy=False)
    garment_stage_code = fields.Selection(GARMENT_STAGE_LOCATIONS, 'Garment Stage', copy=False, index='btree_not_null',
                                          help="Stage this location belongs to (client spec points 51 and 78).")


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    def write(self, vals):
        res = super().write(vals)
        if vals.get('reception_steps'):
            # reception steps changed here or in Inventory: move the receipt inspections to the checking step
            for warehouse in self.sudo():
                company = warehouse.company_id
                company._garment_ensure_quality_points(warehouse, company.garment_rejected_location_id)
        return res


class QualityPoint(models.Model):
    _inherit = 'quality.point'

    garment_setup_code = fields.Char(copy=False, readonly=True, index='btree_not_null')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    garment_colour_attribute_id = fields.Many2one(
        related='company_id.garment_colour_attribute_id', readonly=False)
    garment_size_attribute_id = fields.Many2one(
        related='company_id.garment_size_attribute_id', readonly=False)
    garment_tna_template_id = fields.Many2one(
        related='company_id.garment_tna_template_id', readonly=False)
    garment_tna_schedule_mode = fields.Selection(
        related='company_id.garment_tna_schedule_mode', readonly=False)
    garment_loss_formula_id = fields.Many2one(
        related='company_id.garment_loss_formula_id', readonly=False)
    garment_rejected_location_id = fields.Many2one(
        related='company_id.garment_rejected_location_id', readonly=False)
    garment_auto_rfq_on_approval = fields.Boolean(
        related='company_id.garment_auto_rfq_on_approval', readonly=False)
    garment_auto_confirm_yarn_po = fields.Boolean(
        related='company_id.garment_auto_confirm_yarn_po', readonly=False)
    garment_delivery_control = fields.Selection(
        related='company_id.garment_delivery_control', readonly=False)
    garment_bag_capacity_kg = fields.Float(
        related='company_id.garment_bag_capacity_kg', readonly=False)
    garment_roll_weight_kg = fields.Float(
        related='company_id.garment_roll_weight_kg', readonly=False)
    garment_lot_tracking = fields.Boolean(
        related='company_id.garment_lot_tracking', readonly=False)
    garment_export_analytic_prefix = fields.Char(
        related='company_id.garment_export_analytic_prefix', readonly=False)
    garment_receipt_quality = fields.Selection(
        related='company_id.garment_receipt_quality', readonly=False)

    def action_garment_apply_setup(self):
        self.env['res.company'].search([])._garment_apply_setup()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("Garment setup applied to every company and warehouse."),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
