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
        action = self._wizard(create_demo_users=True, with_revision=False).action_load()
        self.assertEqual(action['tag'], 'display_notification')
        plans = self.env['garment.plan'].search([('sale_order_id.client_order_ref', 'like', 'DEMO-PO-')], order='id')
        self.assertEqual(len(plans), 9)
        confirmed, planned, yarn, knitted, dyed, released, cut, produced, delivered = plans

        self.assertEqual(len(confirmed.production_ids), len(confirmed.line_ids))
        self.assertFalse(confirmed.dyeing_plan_ids)
        self.assertTrue(planned.dyeing_plan_ids and planned.fabric_plan_ids and planned.final_bom_ids)
        self.assertEqual(yarn.yarn_status, 'partial', "the yarn-stage order is left with Extra Fabric still to buy")
        self.assertTrue(yarn.yarn_to_order)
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
            'yarn', 'yarn', 'yarn', 'dyeing', 'bom', 'cutting', 'production', 'delivery', 'done'],
            "the yarn-stage order waits at Yarn until its extra yarn is bought")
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
        self._wizard(order_count=2, with_revision=False).action_load()
        self.assertEqual(self.env['product.template'].search_count([('default_code', 'like', 'GDEMO-')]), products,
                         "master data is reused")
        self.assertEqual(self.env['garment.plan'].search_count([('sale_order_id.client_order_ref', 'like', 'DEMO-PO-')]), 11)

    def test_deliveries_in_parts_and_a_revision(self):
        """The demo runs the client's real flow: two challans each way, bags and rolls per delivery, a revision."""
        self._wizard(order_count=4, stage_mode='same', target_stage='knitted', knitting_mode='subcontract',
                     include_hoodie=False, include_tshirt=False, with_rejections=False,
                     with_vendor_split=False, with_extra_fabric=False).action_load()
        plans = self.env['garment.plan'].search([('sale_order_id.client_order_ref', 'like', 'DEMO-PO-'),
                                                 ('state', '=', 'running')], order='id')
        self.assertEqual(len(plans), 4)
        fabric = plans.filtered(lambda p: not p.revision)[:1].fabric_plan_ids[:1]
        receipts = fabric.bag_ids.picking_id
        self.assertEqual(len(receipts), 2, "yarn arrived on two challans")
        self.assertEqual(len(set(receipts.mapped('garment_challan_no'))), 2)
        sent = fabric.allocation_ids.picking_id
        self.assertTrue(set(sent.mapped('garment_challan_no')) <= set(receipts.mapped('garment_challan_no')),
                        "the yarn went to the knitter on the challans it arrived on")
        self.assertEqual(len(fabric.allocation_ids), 2)
        self.assertTrue(all(fabric.allocation_ids.mapped('bag_ids')), "every allotment has its bags")
        rolls = self.env['garment.fabric.roll'].search([('plan_id', '=', fabric.plan_id.id), ('stage', '=', 'grey')])
        self.assertEqual(len(set(rolls.picking_id.ids)), 2, "fabric came back in two deliveries")
        self.assertTrue(all(fabric.allocation_ids.mapped('actual_output_kg')), "Actual Fabric filled by itself")
        self.assertAlmostEqual(fabric.qty_balance, 0.0, 1)
        revised = plans.filtered(lambda p: p.revision)
        self.assertEqual(len(revised), 1, "one order was revised")
        rf = revised.fabric_plan_ids[:1]
        yarn_orders = rf.purchase_order_ids.filtered(lambda po: po.garment_stage == 'yarn' and po.state != 'cancel')
        knit_orders = rf.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting' and po.state != 'cancel')
        self.assertEqual(len(yarn_orders), 2, "the first purchase and one for the extra only")
        self.assertEqual(len(knit_orders), 2, "the first knitting order and one for the extra only")
        self.assertFalse(revised.yarn_to_order)
        self.assertGreater(len(rf.allocation_ids), 2, "earlier allotments stay on the revised plan")

    def test_two_spinners_challan_correction_and_extra_fabric(self):
        """Client, 14 October: the demo shows a yarn from two spinners, a corrected challan and extra fabric."""
        self._wizard(order_count=2, stage_mode='same', target_stage='knitted', knitting_mode='subcontract',
                     include_hoodie=False, include_tshirt=False, with_rejections=False).action_load()
        plans = self.env['garment.plan'].search([('sale_order_id.client_order_ref', 'like', 'DEMO-PO-'),
                                                 ('state', '=', 'running')], order='id')
        revised = plans.filtered(lambda p: p.revision)
        self.assertEqual(len(revised), 1)
        fabric = revised.fabric_plan_ids[:1]
        cotton = fabric.yarn_line_ids[:1]
        spinners = cotton.purchase_line_ids.filtered(lambda l: l.state != 'cancel').order_id.partner_id
        self.assertIn('Gul Ahmed Spinning', spinners.mapped('name'), "one yarn from two spinners")
        self.assertIn('Premier Yarn Traders', spinners.mapped('name'))
        # the challan typed wrong was corrected, and the bags follow
        challan = 'SP%05d-1' % fabric.id
        receipt = self.env['stock.picking'].search([('garment_challan_no', '=', challan), ('picking_type_code', '=', 'incoming')])
        self.assertEqual(len(receipt), 1)
        self.assertFalse(self.env['garment.yarn.bag'].search_count([('challan_no', '=', challan + '0')]),
                         "no bag keeps the wrong number")
        self.assertTrue(any('Corrected' in (m.body or '') for m in receipt.message_ids))
        # the extra fabric went round the whole cycle, the sales order unchanged by it
        self.assertEqual(fabric.extra_fabric_kg, 10.0)
        knit = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting' and po.state != 'cancel')
        self.assertEqual(len(knit), 3, "the first knitting order, the revision's extra, the extra fabric")
        self.assertFalse(revised.yarn_to_order, "the extra yarn was bought")
        self.assertGreater(len(revised.allocation_ids), 3)

    def test_an_open_shortage_shows_partially_completed(self):
        self._wizard(order_count=1, stage_mode='same', target_stage='yarn', knitting_mode='subcontract',
                     include_hoodie=False, include_tshirt=False).action_load()
        plan = self.env['garment.plan'].search([('sale_order_id.client_order_ref', 'like', 'DEMO-PO-')], limit=1)
        self.assertEqual(plan.fabric_plan_ids[:1].extra_fabric_kg, 15.0)
        self.assertTrue(plan.yarn_to_order)
        self.assertEqual(plan.yarn_status, 'partial')
