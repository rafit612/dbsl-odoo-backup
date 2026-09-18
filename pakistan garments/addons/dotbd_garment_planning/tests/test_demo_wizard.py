from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDemoWizard(TransactionCase):
    """Load Demo Data: orders at every stage, master data reused, options respected."""

    def _wizard(self, **vals):
        return self.env['garment.demo.wizard'].create(dict({
            'order_count': 9, 'pieces_per_size': 10, 'confirm_test_database': True,
        }, **vals))

    def test_requires_confirmation_and_manager(self):
        wizard = self._wizard(confirm_test_database=False)
        with self.assertRaises(UserError):
            wizard.action_load()
        planner = self.env['res.users'].create({
            'name': 'Demo Planner Test', 'login': 'demo_planner_test',
            'group_ids': [(6, 0, [self.env.ref('dotbd_garment_planning.group_garment_planner').id])],
        })
        with self.assertRaises(Exception):
            self._wizard().with_user(planner).action_load()

    def test_stage_preview(self):
        wizard = self._wizard()
        self.assertEqual(wizard._demo_stage_list(), [
            'confirmed', 'planned', 'yarn', 'knitted', 'dyed', 'released', 'cut', 'produced', 'delivered'])
        self.assertIn('1 × 9. Delivered', wizard.stage_preview)
        wizard.write({'stage_mode': 'same', 'target_stage': 'dyed', 'order_count': 3})
        self.assertEqual(wizard._demo_stage_list(), ['dyed'] * 3)

    def test_load_when_a_product_already_uses_the_demo_reference(self):
        """A database can already hold a product with the demo code (earlier run, import, copied database).

        Reusing it blindly produced an order with no garment plan and the load died with
        "Expected singleton: garment.plan()" — reported from an Odoo.sh testing build, 16 September 2026.
        """
        stale = self.env['product.template'].create({
            'name': 'Polo Shirt PS-101 (pre-existing)', 'default_code': 'GDEMO-STYLE-polo',
        })
        self.assertFalse(stale.garment_item_type, "the stale product is not a garment yet")
        self._wizard(order_count=1, stage_mode='same', target_stage='confirmed',
                     include_polo=True, include_tshirt=False, include_hoodie=False).action_load()
        plan = self.env['garment.plan'].search([('sale_order_id.client_order_ref', 'like', 'DEMO-PO-')], limit=1)
        self.assertTrue(plan, "the demo order gets its garment plan")
        self.assertTrue(plan.line_ids, "with colour and size lines")
        self.assertEqual(stale.garment_item_type, 'garment', "the existing product was repaired, not duplicated")
        self.assertTrue(stale.garment_size_consumption_ids, "and it got the fabric consumption it needs")
        self.assertEqual(plan.line_ids.product_id.product_tmpl_id, stale, "the order uses that same product")

    def test_load_with_three_step_reception(self):
        self.env.company.garment_receipt_quality = 'qc_step'
        self._wizard(order_count=1, stage_mode='same', target_stage='dyed', knitting_mode='subcontract').action_load()
        plan = self.env['garment.plan'].search([('sale_order_id.client_order_ref', 'like', 'DEMO-PO-')])
        self.assertEqual(plan.dyeing_status, 'done')
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        quality = self.env['stock.picking'].search([('picking_type_id', '=', warehouse.qc_type_id.id)])
        self.assertTrue(quality.check_ids, "inspections are done on the Quality Control transfers")
        self.assertEqual(set(quality.mapped('state')), {'done'})

    def test_load_every_stage(self):
        action = self._wizard(create_demo_users=True).action_load()
        self.assertEqual(action['tag'], 'display_notification')
        plans = self.env['garment.plan'].search([('sale_order_id.client_order_ref', 'like', 'DEMO-PO-')], order='id')
        self.assertEqual(len(plans), 9)
        confirmed, planned, yarn, knitted, dyed, released, cut, produced, delivered = plans

        self.assertEqual(len(confirmed.production_ids), len(confirmed.line_ids))
        self.assertFalse(confirmed.dyeing_plan_ids)
        self.assertTrue(planned.dyeing_plan_ids and planned.fabric_plan_ids and planned.final_bom_ids)
        self.assertEqual(yarn.yarn_status, 'done')
        self.assertEqual(knitted.fabric_status, 'done')
        self.assertEqual(set(knitted.fabric_plan_ids.mapped('state')), {'done'})
        self.assertEqual(dyed.dyeing_status, 'done')
        self.assertEqual(released.bom_status, 'done')
        garment_mos = released.production_ids.filtered(lambda p: p.product_id.garment_item_type == 'garment')
        self.assertEqual(set(garment_mos.mapped('state')), {'confirmed'})
        self.assertEqual(released.mo_status, 'none')
        self.assertEqual(knitted.mo_status, 'none', "knitting orders are not garment production")
        self.assertTrue(released.final_bom_ids.cost_line_ids)
        self.assertEqual(set(cut.cutting_plan_ids.mapped('state')), {'reconciled'})
        self.assertTrue(cut.cutting_plan_ids.line_ids.scrap_ids, "rejected pieces scrapped")
        self.assertEqual(produced.fg_status, 'done')
        self.assertEqual(produced.delivery_status, 'progress', "produced orders get a partial delivery")
        self.assertEqual(delivered.delivery_status, 'done')
        self.assertEqual(delivered.current_stage, 'done')
        self.assertEqual(plans.mapped('current_stage'), [
            'yarn', 'yarn', 'fabric', 'dyeing', 'bom', 'cutting', 'production', 'delivery', 'done'])
        self.assertEqual(planned.bom_status, 'planning', "a draft final BOM is in Planning, not in progress")

        hoodie_plans = plans.filtered(lambda p: 'Hoodie' in p.line_ids.product_id.product_tmpl_id.name)
        self.assertTrue(hoodie_plans)
        self.assertEqual(len(hoodie_plans[0].fabric_plan_ids.grey_product_id), 2, "hoodie: fleece body + rib collar")
        all_fabric = plans.fabric_plan_ids.filtered(lambda f: f.state not in ('draft', 'submitted'))
        self.assertEqual(set(all_fabric.mapped('is_subcontracted')), {True, False}, "mixed knitting")
        self.assertTrue(plans.project_id.task_ids.activity_ids, "late orders get T&A delay activities")
        self.assertTrue(plans.filtered('sale_order_id.is_export'))
        self.assertTrue(self.env['garment.dye.mill.report'].search_count([('plan_id', 'in', plans.ids)]))
        self.assertTrue(self.env['res.users'].search_count([('login', '=', 'garment.planner')]))

        products = self.env['product.template'].search_count([('default_code', 'like', 'GDEMO-')])
        self._wizard(order_count=2).action_load()
        self.assertEqual(self.env['product.template'].search_count([('default_code', 'like', 'GDEMO-')]), products,
                         "master data is reused")
        self.assertEqual(self.env['garment.plan'].search_count([('sale_order_id.client_order_ref', 'like', 'DEMO-PO-')]), 11)
