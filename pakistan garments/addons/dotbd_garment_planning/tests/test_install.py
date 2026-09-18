from odoo.tests import TransactionCase, tagged

from odoo.addons.dotbd_garment_planning.hooks import GARMENT_SETTINGS


@tagged('post_install', '-at_install')
class TestInstall(TransactionCase):
    """11_INSTALL_AND_SETUP.md section 8: one install gives a working garment setup."""

    def test_settings_switched_on(self):
        implied = self.env.ref('base.group_user').all_implied_ids
        for xmlid in ('product.group_product_variant', 'uom.group_uom', 'stock.group_production_lot',
                      'stock.group_lot_on_delivery_slip', 'stock.group_stock_multi_locations',
                      'stock.group_adv_location', 'mrp.group_mrp_routings', 'analytic.group_analytic_accounting'):
            self.assertIn(self.env.ref(xmlid), implied, xmlid)
        self.assertEqual(len(GARMENT_SETTINGS), 8)

    def test_routes_locations_quality(self):
        self.assertTrue(self.env.ref('stock.route_warehouse0_mto').active)
        company = self.env.company
        resupply = self.env.ref('mrp_subcontracting.route_resupply_subcontractor_mto')
        for warehouse in self.env['stock.warehouse'].search([('company_id', '=', company.id)]):
            self.assertTrue(warehouse.subcontracting_to_resupply)
            self.assertIn(warehouse, resupply.warehouse_ids)
            codes = self.env['quality.point'].search([
                ('garment_setup_code', '!=', False), ('picking_type_ids', 'in', (warehouse.in_type_id | warehouse.manu_type_id).ids),
            ]).mapped('garment_setup_code')
            self.assertEqual(sorted(codes), sorted([
            'yarn_receipt', 'grey_receipt', 'dyed_receipt', 'cutting_check', 'embroidery_check',
            'printing_check', 'sewing_check', 'final_check', 'packing_check',
        ]), "the nine checkpoints of the client's stage list (point 53)")
        self.assertTrue(company.garment_rejected_location_id.garment_is_rejected)
        self.assertEqual(company.garment_rejected_location_id.usage, 'internal')

    def test_starting_data(self):
        company = self.env.company
        self.assertEqual(company.garment_colour_attribute_id, self.env.ref('dotbd_garment_planning.product_attribute_colour'))
        self.assertEqual(company.garment_size_attribute_id, self.env.ref('dotbd_garment_planning.product_attribute_size'))
        template = company.garment_tna_template_id
        self.assertTrue(template.is_template)
        self.assertEqual(len(template.task_ids.filtered('is_tna_activity')), 13)
        self.assertTrue(company.garment_loss_formula_id)
        self.assertTrue(self.env.ref('dotbd_garment_planning.product_attribute_style'))
        self.assertTrue(self.env.ref('uom.product_uom_dozen').active)
        for xmlid in ('workcenter_cutting', 'workcenter_sewing', 'workcenter_quality', 'workcenter_packing'):
            self.assertTrue(self.env.ref('dotbd_garment_planning.%s' % xmlid).active)
        for code in ('garment.plan', 'garment.fabric.plan', 'garment.dyeing.plan', 'garment.cutting.plan', 'garment.final.bom'):
            self.assertTrue(self.env['ir.sequence'].search_count([('code', '=', code)]), code)

    def _yarn_order(self):
        vendor = self.env['res.partner'].create({'name': 'QC Yarn Vendor'})
        yarn = self.env['product.template'].create({
            'name': 'QC Yarn', 'garment_item_type': 'yarn',
            'categ_id': self.env.ref('dotbd_garment_planning.product_category_yarn').id,
        }).product_variant_id
        order = self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'order_line': [(0, 0, {'product_id': yarn.id, 'product_qty': 50, 'price_unit': 3})],
        })
        order.button_confirm()
        return order

    def _receipt_codes(self, picking_type):
        return sorted(self.env['quality.point'].search([
            ('garment_setup_code', '!=', False), ('picking_type_ids', 'in', picking_type.ids),
        ]).mapped('garment_setup_code'))

    def test_three_step_reception_option(self):
        company = self.env.company
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
        self.assertEqual(company.garment_receipt_quality, 'receipt', "1 step is the default")
        self.assertEqual(warehouse.reception_steps, 'one_step')
        receipt_codes = ['dyed_receipt', 'grey_receipt', 'yarn_receipt']
        Point = self.env['quality.point'].with_context(active_test=False)
        count = Point.search_count([('garment_setup_code', '!=', False)])

        settings = self.env['res.config.settings'].create({})
        settings.garment_receipt_quality = 'qc_step'
        settings.execute()
        self.assertEqual(warehouse.reception_steps, 'three_steps')
        self.assertEqual(self._receipt_codes(warehouse.qc_type_id), receipt_codes)
        self.assertEqual(self._receipt_codes(warehouse.in_type_id), [])
        self.assertEqual(sorted(self._receipt_codes(warehouse.manu_type_id)), sorted([
            'cutting_check', 'embroidery_check', 'printing_check', 'sewing_check', 'final_check',
            'packing_check']), "the production checkpoints stay on the manufacturing operation type")
        company._garment_apply_setup()
        self.assertEqual(Point.search_count([('garment_setup_code', '!=', False)]), count, "points moved, not copied")

        company.garment_receipt_quality = 'receipt'
        self.assertEqual(warehouse.reception_steps, 'one_step', "switching the option back restores 1 step")
        self.assertEqual(self._receipt_codes(warehouse.in_type_id), receipt_codes)
        # an upgrade in 1-step mode keeps a warehouse the client set to 3 steps by hand
        warehouse.reception_steps = 'three_steps'
        company._garment_apply_setup()
        self.assertEqual(warehouse.reception_steps, 'three_steps')
        self.assertEqual(self._receipt_codes(warehouse.qc_type_id), receipt_codes)

        company.garment_receipt_quality = 'qc_step'
        order = self._yarn_order()
        receipt = order.picking_ids
        self.assertEqual(receipt.picking_type_id, warehouse.in_type_id)
        self.assertFalse(receipt.check_ids, "nothing to inspect at the dock")
        receipt.action_assign()
        receipt.move_ids.picked = True
        self.assertTrue(receipt.button_validate())
        self.assertEqual(order.order_line.qty_received, 50, "the purchase is received at the first step")
        quality = receipt.move_ids.move_dest_ids.picking_id
        self.assertEqual(quality.picking_type_id, warehouse.qc_type_id)
        self.assertEqual(quality.check_ids.point_id.garment_setup_code, 'yarn_receipt')
        quality.check_ids.do_pass()
        quality.move_ids.picked = True
        self.assertTrue(quality.button_validate())
        storage = quality.move_ids.move_dest_ids.picking_id
        self.assertEqual(storage.picking_type_id, warehouse.store_type_id)
        self.assertEqual(storage.location_dest_id, warehouse.lot_stock_id)

    def test_yarn_receipt_gets_quality_check(self):
        order = self._yarn_order()
        checks = order.picking_ids.check_ids
        self.assertTrue(checks, "the yarn receipt inspection is created from the setup quality point")
        self.assertEqual(checks.point_id.garment_setup_code, 'yarn_receipt')

    def test_setup_is_idempotent(self):
        Point = self.env['quality.point'].with_context(active_test=False)
        Location = self.env['stock.location'].with_context(active_test=False)
        before = (Point.search_count([('garment_setup_code', '!=', False)]),
                  Location.search_count([('garment_is_rejected', '=', True)]),
                  self.env['garment.loss.formula'].search_count([]))
        self.env['res.config.settings'].create({}).action_garment_apply_setup()
        self.env['res.company'].search([])._garment_apply_setup()
        after = (Point.search_count([('garment_setup_code', '!=', False)]),
                 Location.search_count([('garment_is_rejected', '=', True)]),
                 self.env['garment.loss.formula'].search_count([]))
        self.assertEqual(before, after)

    def test_new_warehouse_gets_setup(self):
        warehouse = self.env['stock.warehouse'].create({'name': 'Second Factory', 'code': 'WH2'})
        self.env.company._garment_apply_setup()
        self.assertIn(warehouse, self.env.ref('mrp_subcontracting.route_resupply_subcontractor_mto').warehouse_ids)
        self.assertEqual(self.env['quality.point'].search_count([
            ('garment_setup_code', '!=', False), ('picking_type_ids', 'in', warehouse.in_type_id.ids)]), 3)

    def test_roles(self):
        admin = self.env.ref('base.user_admin')
        self.assertTrue(admin.has_group('dotbd_garment_planning.group_garment_manager'))
        self.assertTrue(admin.has_group('dotbd_garment_planning.group_garment_costing'))
        user = self.env['res.users'].create({
            'name': 'Garment User', 'login': 'garment_user_install',
            'group_ids': [(6, 0, [self.env.ref('dotbd_garment_planning.group_garment_user').id])],
        })
        for xmlid in ('sales_team.group_sale_salesman', 'purchase.group_purchase_user', 'stock.group_stock_user',
                      'mrp.group_mrp_user', 'project.group_project_user', 'quality.group_quality_user'):
            self.assertTrue(user.has_group(xmlid), xmlid)
        self.assertFalse(user.has_group('dotbd_garment_planning.group_garment_manager'))
        for model in ('sale.order', 'purchase.order', 'stock.picking', 'mrp.production', 'project.task',
                      'quality.check', 'garment.plan', 'garment.fabric.plan'):
            self.assertTrue(self.env[model].with_user(user).has_access('read'), model)
        manager = self.env['res.users'].create({
            'name': 'Garment Manager', 'login': 'garment_manager_install',
            'group_ids': [(6, 0, [self.env.ref('dotbd_garment_planning.group_garment_manager').id])],
        })
        for xmlid in ('mrp.group_mrp_manager', 'purchase.group_purchase_manager', 'stock.group_stock_manager',
                      'project.group_project_manager', 'quality.group_quality_manager'):
            self.assertTrue(manager.has_group(xmlid), xmlid)

    def test_settings_page_opens(self):
        settings = self.env['res.config.settings'].create({})
        self.assertEqual(settings.garment_colour_attribute_id, self.env.company.garment_colour_attribute_id)
        self.env['res.config.settings'].get_views([(False, 'form')])
