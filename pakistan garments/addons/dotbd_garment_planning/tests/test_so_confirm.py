from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestSoConfirm(GarmentCommon):

    def test_confirm_creates_plan_project_and_draft_mos(self):
        order, plan = self.confirmed_plan()
        self.assertTrue(plan)
        self.assertEqual(plan.state, 'running')
        self.assertEqual(len(plan.line_ids), 6)
        self.assertEqual(plan.qty_pcs, 1000)
        self.assertAlmostEqual(plan.qty_dozen, 83.33, places=2)
        line_bm = plan.line_ids.filtered(lambda l: l.colour_value_id == self.black and l.size_value_id == self.size_m)
        self.assertEqual(line_bm.qty_pcs, 200)

        productions = plan.production_ids
        self.assertEqual(len(productions), 6)
        self.assertEqual(set(productions.mapped('state')), {'draft'}, "Garment MOs wait for the final BOM (AD-4a)")
        self.assertEqual(productions.sale_line_id, order.order_line)
        self.assertEqual(productions.bom_id.garment_bom_role, 'skeleton')
        for line in plan.line_ids:
            self.assertEqual(line.production_id.sale_line_id, line.sale_line_id)
            self.assertEqual(line.production_id.garment_plan_line_id, line)

        project = plan.project_id
        self.assertTrue(project)
        self.assertFalse(project.is_template)
        self.assertEqual(order.project_id, project)
        self.assertEqual(project.garment_plan_id, plan)
        self.assertEqual(len(project.task_ids.filtered('is_tna_activity')), 13)
        self.assertEqual(project.account_id.name, 'EXPORT/ABC-USA/%s' % order.name)
        self.assertEqual(set(productions.mapped('project_id')), {project})

        deliveries = order.picking_ids
        self.assertTrue(deliveries)
        self.assertEqual(deliveries.garment_plan_id, plan)
        self.assertEqual(deliveries.project_id, project)
        self.assertAlmostEqual(order.garment_qty_dozen, plan.qty_dozen)
        self.assertEqual(self.polo.product_add_mode, 'matrix', "garments are entered in a colour x size grid")
        self.assertEqual(plan.current_stage, 'yarn')

    def test_confirm_with_a_delivery_date_already_past(self):
        """A late order, or one entered after the fact, must still confirm.

        The order project runs from confirmation to the delivery date, and project's own constraint is
        `date >= date_start`; a past delivery date used to refuse the whole confirmation with
        "The project's start date must be before its end date" (reported from a live database, 16 September 2026).
        """
        past = fields.Datetime.now() - timedelta(days=5)
        order, plan = self.confirmed_plan(commitment_date=past)
        self.assertTrue(plan, "the order is confirmed and planned")
        project = order.project_id
        self.assertTrue(project)
        self.assertEqual(project.date_start, fields.Date.context_today(order))
        self.assertGreaterEqual(project.date, project.date_start,
                                "the project end date is never before its start date")

    def test_configuration_warning(self):
        _order, plan = self.confirmed_plan()
        self.assertFalse(plan.activity_ids, "the scenario garment is fully configured")
        bare = self.env['product.template'].create({
            'name': 'Bare Tee', 'garment_item_type': 'garment',
            'attribute_line_ids': [(0, 0, {'attribute_id': self.size_attr.id, 'value_ids': [(6, 0, self.size_s.ids)]})],
        })
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [(0, 0, {'product_id': bare.product_variant_id.id, 'product_uom_qty': 12})],
        })
        order.action_confirm()
        plan = order.garment_plan_id
        self.assertTrue(plan.activity_ids)
        self.assertIn('no size-wise fabric consumption', plan.activity_ids.note)

    def test_order_in_dozens(self):
        dozen = self.env.ref('uom.product_uom_dozen')
        self.assertTrue(dozen.active)
        order = self.create_order({(self.black, self.size_s): 10})
        order.order_line.product_uom_id = dozen
        order.action_confirm()
        plan = order.garment_plan_id
        self.assertEqual(plan.line_ids.qty_pcs, 120)
        self.assertAlmostEqual(plan.qty_dozen, 10)
        self.assertEqual(plan.production_ids.product_uom_qty, 120)

    def test_only_one_active_plan(self):
        order, plan = self.confirmed_plan()
        with self.assertRaises(Exception), mute_logger('odoo.sql_db'), self.env.cr.savepoint():
            self.env['garment.plan'].create({'sale_order_id': order.id})
        # superseded plans do not count
        plan.state = 'superseded'
        plan.flush_recordset()
        second = self.env['garment.plan'].create({'sale_order_id': order.id})
        self.assertEqual(order.garment_plan_id, second)

    def test_cancel_and_reconfirm(self):
        order, plan = self.confirmed_plan()
        order._action_cancel()
        self.assertEqual(plan.state, 'cancel')
        order.action_draft()
        order.action_confirm()
        self.assertTrue(order.garment_plan_id)
        self.assertNotEqual(order.garment_plan_id, plan)

    def test_a_closed_plan_can_be_reopened(self):
        """People close a plan by mistake and there was no way back (asked from a live database,
        17 September 2026)."""
        _order, plan = self.confirmed_plan()
        plan.action_done()
        self.assertEqual(plan.state, 'done')
        planner = self.create_user('reopen_planner_test', 'dotbd_garment_planning.group_garment_planner')
        with self.assertRaises(UserError):
            plan.with_user(planner).action_reopen()      # a planner may not reopen
        plan.action_reopen()
        self.assertEqual(plan.state, 'running', "the order continues where it stopped")
        with self.assertRaises(UserError):
            plan.action_reopen()                         # it is not closed any more

    def test_a_cancelled_plan_reopens_only_when_no_other_plan_is_open(self):
        _order, plan = self.confirmed_plan()
        plan.action_cancel()
        self.assertEqual(plan.state, 'cancel')
        plan.action_reopen()
        self.assertEqual(plan.state, 'running')
        plan.action_replan()                              # a newer revision takes over
        self.assertEqual(plan.state, 'superseded')
        with self.assertRaises(UserError):
            plan.action_reopen()                          # a superseded plan is replaced, not closed
        self.assertEqual(plan.sale_order_id.garment_plan_id.state, 'running',
                         "the order keeps exactly one open plan")

    def test_replan_manager_only(self):
        order, plan = self.confirmed_plan()
        planner = self.create_user('planner_replan', 'dotbd_garment_planning.group_garment_planner')
        with self.assertRaises(UserError):
            plan.with_user(planner).action_replan()
        plan.action_generate_stage_plans()
        plan.action_replan()
        new_plan = order.garment_plan_id
        self.assertEqual(plan.state, 'superseded')
        self.assertEqual(new_plan.revision, 1)
        self.assertEqual(new_plan.project_id, plan.project_id)
        self.assertEqual(len(new_plan.production_ids), 6)
        self.assertTrue(new_plan.dyeing_plan_ids)

    def test_a_revision_resizes_the_stage_plans_it_carries_over(self):
        """Req 1: raising the order quantity must raise the yarn requirement, exactly once."""
        order, plan = self.confirmed_plan()
        plan.action_generate_stage_plans()
        fabric = plan.fabric_plan_ids
        self.assertEqual(len(fabric), 1)
        before_kg = fabric.fabric_requirement_kg
        before_yarn = sum(fabric.yarn_line_ids.mapped('required_kg'))
        before_cut = len(plan.cutting_plan_ids.line_ids)
        self.assertTrue(before_kg and before_yarn)

        # buy some of the yarn first: a purchase must survive the revision untouched
        fabric.action_check_stock()
        fabric.action_submit()
        fabric.action_approve()            # may raise the RFQs itself, depending on the company setting
        if not fabric.yarn_line_ids.purchase_line_ids:
            fabric.action_create_rfq()
        purchase = fabric.yarn_line_ids.purchase_line_ids.order_id
        self.assertTrue(purchase, "the RFQ is the commitment the revision must not rewrite")
        purchased_qty = sum(purchase.order_line.mapped('product_qty'))

        for line in order.order_line:
            line.product_uom_qty *= 2
        plan.action_replan()
        new_plan = order.garment_plan_id
        self.assertEqual(new_plan.revision, 1)

        self.assertEqual(len(new_plan.fabric_plan_ids), 1, "the carried plan is re-sized, not duplicated")
        self.assertEqual(len(new_plan.cutting_plan_ids), 1)
        self.assertEqual(len(new_plan.cutting_plan_ids.line_ids), before_cut,
                         "the cutting lines are re-pointed at the revision, not added again")
        self.assertEqual(new_plan.cutting_plan_ids.line_ids.plan_line_id, new_plan.line_ids)
        self.assertAlmostEqual(new_plan.fabric_plan_ids.fabric_requirement_kg, before_kg * 2, 2)
        self.assertAlmostEqual(sum(new_plan.fabric_plan_ids.yarn_line_ids.mapped('required_kg')),
                               before_yarn * 2, 2)
        self.assertAlmostEqual(sum(purchase.order_line.mapped('product_qty')), purchased_qty, 2,
                               "what was already bought stays bought")

        # and generating again changes nothing: the action is a re-size, not an add
        new_plan.action_generate_stage_plans()
        self.assertEqual(len(new_plan.fabric_plan_ids), 1)
        self.assertEqual(len(new_plan.cutting_plan_ids.line_ids), before_cut)
        self.assertAlmostEqual(new_plan.fabric_plan_ids.fabric_requirement_kg, before_kg * 2, 2)

    def test_the_revision_writes_what_changed_in_the_chatter(self):
        """A revision must say what changed, not only that it was created — client, 10 October 2026."""
        order, plan = self.confirmed_plan()
        plan.action_generate_stage_plans()
        before_kg = plan.fabric_plan_ids.fabric_requirement_kg
        line = order.order_line[:1]
        old_qty = line.product_uom_qty
        line.product_uom_qty = old_qty * 2
        plan.action_replan()
        new_plan = order.garment_plan_id
        after_kg = new_plan.fabric_plan_ids.fabric_requirement_kg
        body = " ".join(new_plan.message_ids.mapped('body'))
        self.assertIn(f"Revision 1 replaces {plan.name}", body)
        self.assertIn(f"{old_qty:.0f} → {old_qty * 2:.0f} pcs", body, "the order change is recorded")
        self.assertIn(f"{before_kg:,.2f} kg → {after_kg:,.2f} kg", body, "and the fabric that follows it")
        self.assertIn("bags", body, "yarn shows its bags too")
        self.assertIn("Purchase orders already placed were not changed", body)
        self.assertIn("revision 1", " ".join(plan.message_ids.mapped('body')),
                      "the superseded plan points at its revision")

    def test_the_garment_plan_shows_its_yarn_and_it_moves_with_the_revision(self):
        """The merchandiser reads 'cotton, kilos, bags' on the order, not inside each fabric plan."""
        order, plan = self.confirmed_plan()
        plan.action_generate_stage_plans()
        self.assertEqual(plan.yarn_line_ids, plan.fabric_plan_ids.yarn_line_ids)
        self.assertIn(self.cotton, plan.yarn_line_ids.product_id)
        before = sum(plan.yarn_line_ids.mapped('required_kg'))
        order.order_line[:1].product_uom_qty *= 2
        plan.action_replan()
        new_plan = order.garment_plan_id
        self.assertFalse(plan.yarn_line_ids, "the yarn went with the fabric plan to the revision")
        self.assertEqual(new_plan.yarn_line_ids, new_plan.fabric_plan_ids.yarn_line_ids)
        self.assertGreater(sum(new_plan.yarn_line_ids.mapped('required_kg')), before,
                           "and it shows the revision's larger requirement")

    def test_the_order_asks_for_a_revision_the_moment_it_changes(self):
        """The Create New Revision button belongs on the order, where the change is made."""
        order, plan = self.confirmed_plan()
        plan.action_generate_stage_plans()
        self.assertFalse(order.garment_revision_needed, "order and plan agree: nothing to revise")
        self.assertFalse(plan.order_changed)

        line = order.order_line[:1]
        old_qty = line.product_uom_qty
        line.product_uom_qty = old_qty + 60
        self.assertTrue(order.garment_revision_needed, "the order moved, the plan did not")
        self.assertIn(f"{old_qty:.0f} → {old_qty + 60:.0f} pcs", order.garment_revision_note)
        self.assertIn("Total:", order.garment_revision_note)
        self.assertTrue(plan.order_changed, "the plan warns as well")

        order.action_garment_create_revision()
        new_plan = order.garment_plan_id
        self.assertEqual(new_plan.revision, 1)
        self.assertFalse(order.garment_revision_needed, "revised: order and plan agree again")
        self.assertFalse(new_plan.order_changed)

    def test_a_later_revision_keeps_the_earlier_ones_in_its_chatter(self):
        """Increase, then decrease: the plan in front of the user must still show the increase."""
        order, plan = self.confirmed_plan()
        plan.action_generate_stage_plans()
        line = order.order_line[:1]
        start = line.product_uom_qty

        line.product_uom_qty = start + 120                       # revision 1: increase
        plan.action_replan()
        first = order.garment_plan_id
        line.product_uom_qty = start + 30                        # revision 2: decrease
        first.action_replan()
        second = order.garment_plan_id
        self.assertEqual(second.revision, 2)

        body = " ".join(second.message_ids.mapped('body'))
        self.assertIn(f"{start:.0f} → {start + 120:.0f} pcs", body,
                      "revision 1's increase is still on the latest plan")
        self.assertIn(f"{start + 120:.0f} → {start + 30:.0f} pcs", body, "next to revision 2's decrease")
        subtype = self.env.ref('dotbd_garment_planning.mt_garment_revision')
        notes = second.message_ids.filtered(lambda m: m.subtype_id == subtype)
        self.assertEqual(len(notes), 2, "one note per revision, none dropped, none doubled")

        order_body = " ".join(order.message_ids.mapped('body'))
        self.assertIn(f"{start:.0f} → {start + 120:.0f} pcs", order_body, "the order keeps the history too")
        self.assertIn(f"{start + 120:.0f} → {start + 30:.0f} pcs", order_body)

    def test_non_garment_order_untouched(self):
        product = self.env['product.product'].create({'name': 'Plain Item', 'is_storable': True})
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [(0, 0, {'product_id': product.id, 'product_uom_qty': 5})],
        })
        order.action_confirm()
        self.assertFalse(order.garment_plan_ids)
        self.assertFalse(order.is_garment_order)

    def test_skeleton_bom_blocks_manual_confirm(self):
        _order, plan = self.confirmed_plan()
        with self.assertRaises(UserError):
            plan.production_ids[:1].action_confirm()

    def test_manual_purchase_with_order_project_joins_plan(self):
        order, plan = self.confirmed_plan()
        vendor = self.env['res.partner'].create({'name': 'Trims Vendor'})
        trim = self.env['product.product'].create({'name': 'Button Test', 'is_storable': True})
        purchase = self.env['purchase.order'].create({
            'partner_id': vendor.id, 'project_id': plan.project_id.id,
            'order_line': [(0, 0, {'product_id': trim.id, 'product_qty': 100, 'price_unit': 0.02})],
        })
        self.assertEqual(purchase.garment_plan_id, plan, "the order project links a hand-made purchase to the plan")
        self.assertIn(purchase, plan.purchase_order_ids)
        other = self.env['purchase.order'].create({'partner_id': vendor.id})
        self.assertFalse(other.garment_plan_id)
        other.project_id = plan.project_id
        self.assertEqual(other.garment_plan_id, plan)
        purchase.button_confirm()
        self.assertEqual(purchase.picking_ids.garment_plan_id, plan)

    def test_non_export_analytic_name(self):
        order, plan = self.confirmed_plan(is_export=False)
        self.assertEqual(plan.project_id.account_id.name, order.name)

    def test_a_fabric_without_colour_variants_counts_every_colour(self):
        """One dyed-fabric product for all colours: every colour must be planned, not only the last.

        Client, 13 October 2026: an order of four colours planned the fabric of one, and raising the
        other three in a revision changed nothing.
        """
        plain = self.env['product.template'].create({
            'name': 'Dyed Terry (no colour variants)', 'garment_item_type': 'dyed_fabric',
            'garment_grey_fabric_id': self.grey.id, 'is_storable': True,
            'uom_id': self.dyed_tmpl.uom_id.id,
        })
        self.polo.garment_size_consumption_ids.write({'fabric_tmpl_id': plain.id})
        order, plan = self.confirmed_plan(quantities={
            (self.black, self.size_m): 100, (self.white, self.size_m): 100})
        plan.action_generate_stage_plans()
        lines = plan.dyeing_plan_ids.line_ids
        self.assertEqual(len(lines), 2, "one dyeing line per colour, although the fabric is one product")
        self.assertEqual(set(lines.mapped('colour_value_id')), {self.black, self.white})
        fabric = plan.fabric_plan_ids
        both = fabric.fabric_requirement_kg
        self.assertAlmostEqual(both, sum(lines.mapped('grey_required_kg')), 2)

        order.order_line.filtered(lambda l: self.black in l.product_id.product_template_attribute_value_ids
                                  .product_attribute_value_id).product_uom_qty = 300      # not the last colour
        order.action_garment_create_revision()
        new_plan = order.garment_plan_id
        self.assertEqual(len(new_plan.dyeing_plan_ids.line_ids), 2, "re-sized, not duplicated")
        self.assertAlmostEqual(new_plan.fabric_plan_ids.fabric_requirement_kg, both * 2, 1,
                               msg="100 + 100 pcs became 300 + 100: the fabric doubles")
