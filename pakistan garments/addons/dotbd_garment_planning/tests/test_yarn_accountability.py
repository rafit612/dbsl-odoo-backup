from psycopg2.errors import UniqueViolation

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestYarnAccountability(GarmentCommon):
    """Bag register, LBS packaging, allocation to knitting and yarn return (client blueprint 11, 13, 14, 18)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.uom_lb = cls.env.ref('uom.product_uom_lb')
        _order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.fabric = cls.plan.fabric_plan_ids
        cls.fabric.write({'is_subcontracted': True, 'knitter_id': cls.knitter.id})

    def test_the_rfq_expects_the_yarn_on_the_deadline_not_on_the_order_date(self):
        """Odoo's date_planned is the expected arrival; using the order date made every receipt late
        in Vendor Performance."""
        fabric = self.fabric
        fabric.write({'procurement_deadline': '2026-12-24'})
        for line in fabric.yarn_line_ids:
            line.write({'procurement_date': '2026-12-01 00:00:00', 'vendor_id': self.yarn_vendor.id})
        fabric.action_submit()
        fabric.action_approve()
        po_lines = fabric.purchase_order_ids.order_line
        self.assertTrue(po_lines)
        for po_line in po_lines:
            self.assertEqual(po_line.date_planned.date().isoformat(), '2026-12-24',
                             "the purchase expects the yarn on the plan's deadline")

    def test_the_pound_unit_is_available_after_install(self):
        """Odoo ships lb archived, so users could not pick it and typed a new unrelated unit called "lb"
        (reported from a live database, 17 September 2026)."""
        pound = self.env.ref('uom.product_uom_lb')
        self.assertTrue(pound.active, "the setup activates the pound so it appears in the unit list")
        self.assertTrue(self.env['garment.yarn.packaging'].create({
            'name': 'Pound bag', 'qty': 50.0, 'uom_id': pound.id}).weight_kg,
            "and it converts to kilos")

    def test_a_packaging_unit_must_be_a_weight(self):
        units = self.env.ref('uom.product_uom_unit')
        with self.assertRaises(ValidationError):
            self.env['garment.yarn.packaging'].create({'name': 'Bag in units', 'qty': 25.0, 'uom_id': units.id})
        invented = self.env['uom.uom'].create({'name': 'lb (typed by hand)', 'relative_factor': 1.0})
        with self.assertRaises(ValidationError):
            self.env['garment.yarn.packaging'].create({'name': 'Bag in a new unit', 'qty': 100.0,
                                                       'uom_id': invented.id})

    def test_packaging_master_converts_lbs_to_kilos(self):
        packaging = self.env['garment.yarn.packaging'].create({
            'name': 'Cotton bag 100 lbs', 'product_id': self.cotton.id, 'qty': 100.0, 'uom_id': self.uom_lb.id,
        })
        self.assertAlmostEqual(packaging.weight_kg, 45.36, places=1, msg="100 lbs is about 45.36 kg")
        line = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.cotton)
        line.packaging_id = packaging
        self.assertAlmostEqual(line.bag_capacity, packaging.weight_kg, places=3,
                               msg="the packaging weight becomes the bag size")
        with self.assertRaises(ValidationError):
            packaging.qty = 0.0

    def test_yarn_line_carries_the_allowed_wastage(self):
        line = self.fabric.yarn_line_ids[:1]
        self.assertEqual(round(line.allowed_wastage_pct, 2), 3.0, "the knitting rule of the loss formula")
        self.assertGreater(line.required_with_wastage_kg, line.required_kg)
        self.env['garment.wastage.rule'].create({
            'process': 'knitting', 'percentage': 9.0, 'partner_id': self.knitter.id})
        self.fabric.yarn_line_ids.invalidate_recordset()
        self.fabric.yarn_line_ids._compute_allowed_wastage()
        self.assertEqual(round(line.allowed_wastage_pct, 2), 9.0, "the knitter's own rule wins")

    def test_bag_register_is_generated_and_shows_the_difference(self):
        self.fabric.action_generate_bag_register()
        bags = self.fabric.bag_ids
        self.assertTrue(bags, "one row per expected bag")
        for line in self.fabric.yarn_line_ids:
            self.assertEqual(len(bags.filtered(lambda b: b.product_id == line.product_id)), line.bags)
        bag = bags[0]
        bag.actual_kg = bag.standard_kg - 1.5
        self.assertAlmostEqual(bag.variance_kg, -1.5, places=3)
        self.assertLess(bag.variance_pct, 0)
        self.assertAlmostEqual(self.fabric.bag_variance_kg, -1.5, places=3,
                               msg="the plan totals the difference claimed from the spinner")
        self.assertEqual(self.fabric.bag_count, len(bags))
        before = len(bags)
        self.fabric.action_generate_bag_register()
        self.assertEqual(len(self.fabric.bag_ids), before, "generating twice does not duplicate bags")
        with self.assertRaises(ValidationError):
            bag.actual_kg = -1.0

    def test_bag_numbers_are_unique_per_yarn(self):
        self.fabric.action_generate_bag_register()
        bag = self.fabric.bag_ids[0]
        with self.assertRaises(Exception):
            self.env['garment.yarn.bag'].create({
                'fabric_plan_id': self.fabric.id, 'product_id': bag.product_id.id, 'bag_no': bag.bag_no,
            })
            self.env.flush_all()

    def test_allocation_gives_the_expected_output_and_the_variance(self):
        action = self.fabric.action_create_allocation()
        allocation = self.env['garment.yarn.allocation'].browse(action['res_id'])
        self.assertEqual(allocation.knitter_id, self.knitter)
        self.assertEqual(allocation.plan_id, self.plan)
        self.assertEqual(len(allocation.line_ids), len(self.fabric.yarn_line_ids))
        line = allocation.line_ids[0]
        self.assertEqual(round(line.allowed_wastage_pct, 2), 3.0)
        self.assertAlmostEqual(line.expected_output_kg, line.allocated_kg * 0.97, places=2)
        line.actual_output_kg = line.expected_output_kg - 5.0
        self.assertAlmostEqual(line.variance_kg, -5.0, places=2, msg="the knitter gave back 5 kg less")
        self.assertGreater(line.actual_wastage_pct, line.allowed_wastage_pct,
                           "real wastage is above the allowed wastage")
        allocation.action_issue()
        self.assertEqual(allocation.state, 'issued')
        self.assertAlmostEqual(self.fabric.allocation_count, 1)
        allocation.action_done()
        self.assertEqual(allocation.state, 'done')

    def test_allocation_needs_lines_before_it_is_issued(self):
        allocation = self.env['garment.yarn.allocation'].create({
            'plan_id': self.plan.id, 'fabric_plan_id': self.fabric.id, 'knitter_id': self.knitter.id})
        with self.assertRaises(UserError):
            allocation.action_issue()

    def test_yarn_return_creates_a_real_transfer(self):
        action = self.fabric.action_create_yarn_return()
        record = self.env['garment.yarn.return'].browse(action['res_id'])
        self.assertEqual(record.vendor_id, self.knitter)
        record.line_ids = [(0, 0, {'product_id': self.cotton.id, 'qty': 40.0})]
        record.action_confirm()
        self.assertEqual(record.state, 'confirmed')
        self.assertEqual(record.returned_kg, 40.0)
        record.action_create_transfer()
        picking = record.picking_id
        self.assertTrue(picking, "a receipt is created for the returned yarn")
        self.assertEqual(picking.partner_id, self.knitter)
        self.assertEqual(picking.move_ids.product_id, self.cotton)
        self.assertEqual(picking.move_ids.product_uom_qty, 40.0)
        self.assertEqual(picking.garment_plan_id, self.plan, "the transfer carries the plan")
        with self.assertRaises(UserError):
            record.action_done()
        picking.move_ids.quantity = 40.0
        picking.button_validate()
        record.action_done()
        self.assertEqual(record.state, 'done')
        self.assertEqual(self.fabric.yarn_returned_kg, 40.0)

    def test_returned_quantity_must_be_positive(self):
        record = self.env['garment.yarn.return'].create({
            'plan_id': self.plan.id, 'fabric_plan_id': self.fabric.id, 'vendor_id': self.knitter.id})
        with self.assertRaises(ValidationError):
            record.line_ids = [(0, 0, {'product_id': self.cotton.id, 'qty': 0.0})]

    def test_a_return_cannot_carry_yarn_the_allocation_never_issued(self):
        """Client questionnaire, points 5 and 17: the wrong yarn must not reach stock.

        The knitter returns leftovers from one specific issue. A different count coming back means
        the wrong bag was picked, and once it is received it has polluted stock, costing and the
        knitter's measured yield.
        """
        allocation = self.env['garment.yarn.allocation'].browse(self.fabric.action_create_allocation()['res_id'])
        allocation.action_issue()
        issued = allocation.line_ids[0]
        stranger = self.env['product.product'].create({
            'name': 'Cotton 40/1 Combed', 'type': 'consu', 'is_storable': True,
            'garment_item_type': 'yarn', 'uom_id': self.env.ref('uom.product_uom_kgm').id})

        wrong = self.env['garment.yarn.return'].create({
            'plan_id': self.plan.id, 'fabric_plan_id': self.fabric.id, 'vendor_id': self.knitter.id,
            'allocation_id': allocation.id,
            'line_ids': [(0, 0, {'product_id': stranger.id, 'qty': 5.0})]})
        with self.assertRaises(UserError, msg="yarn outside the allocation must be refused"):
            wrong.action_confirm()
        with self.assertRaises(UserError, msg="and refused on the transfer too, not only on confirm"):
            wrong.action_create_transfer()

        # more than is still out at the knitter is refused as well
        too_much = self.env['garment.yarn.return'].create({
            'plan_id': self.plan.id, 'fabric_plan_id': self.fabric.id, 'vendor_id': self.knitter.id,
            'allocation_id': allocation.id,
            'line_ids': [(0, 0, {'product_id': issued.product_id.id, 'qty': issued.allocated_kg + 1})]})
        with self.assertRaises(UserError):
            too_much.action_confirm()

        # the yarn that really went out, within what went out, is accepted
        good = self.env['garment.yarn.return'].create({
            'plan_id': self.plan.id, 'fabric_plan_id': self.fabric.id, 'vendor_id': self.knitter.id,
            'allocation_id': allocation.id,
            'line_ids': [(0, 0, {'product_id': issued.product_id.id, 'qty': 1.0})]})
        good.action_confirm()
        self.assertEqual(good.state, 'confirmed')

    def test_choosing_the_allocation_fills_in_the_yarn_that_went_out(self):
        """Point 5: the user should not have to type the yarn at all."""
        allocation = self.env['garment.yarn.allocation'].browse(self.fabric.action_create_allocation()['res_id'])
        allocation.action_issue()
        record = self.env['garment.yarn.return'].new({'vendor_id': self.knitter.id})
        record.allocation_id = allocation
        record._onchange_allocation_id()
        self.assertEqual(record.line_ids.product_id, allocation.line_ids.product_id,
                         "the allocation's yarn is proposed, and only that yarn")
        self.assertEqual(record.vendor_id, allocation.knitter_id)

    # ------------------------------------------------------------------
    # Challan (client update requirement 3)
    # ------------------------------------------------------------------
    def _challan_picking(self, code='incoming', **vals):
        picking_type = self.env['stock.picking.type'].search(
            [('code', '=', code), ('company_id', '=', self.company.id)], limit=1)
        return self.env['stock.picking'].create(dict({
            'picking_type_id': picking_type.id,
            'partner_id': self.yarn_vendor.id,
            'location_id': picking_type.default_location_src_id.id or self.stock_location.id,
            'location_dest_id': picking_type.default_location_dest_id.id or self.stock_location.id,
        }, **vals))

    def test_the_same_supplier_cannot_send_one_challan_number_twice(self):
        """Requirement 3: the number is keyed in by hand, so the register has to catch a repeat.

        The database refuses it; Odoo turns that into the constraint's own wording at the service
        layer (odoo/service/model.py:213 -> _sql_error_to_message), which is what the storekeeper
        actually reads, so the message is asserted too rather than only the refusal.
        """
        self._challan_picking(garment_challan_no='SP-4471')
        self.env.flush_all()
        with self.assertRaises(UniqueViolation) as caught:
            # the savepoint leaves the cursor usable afterwards, so the message can be read back
            with mute_logger('odoo.sql_db'), self.env.cr.savepoint():
                self._challan_picking(garment_challan_no='SP-4471')
                self.env.flush_all()
        self.assertIn(
            "already recorded against this partner",
            self.env['stock.picking']._sql_error_to_message(caught.exception),
            "the storekeeper must be told the delivery looks entered twice, not shown a database error")

    def test_two_suppliers_may_use_the_same_challan_number(self):
        """An incoming challan number is the supplier's, not ours, and small series collide.

        The client's own yarn register has one spinner numbering challans 2, 51 and 16 beside another
        numbering them 1356485, so a company-wide unique number would refuse their real paperwork.
        """
        other_spinner = self.env['res.partner'].create({'name': 'Second Spinner'})
        self._challan_picking(garment_challan_no='51')
        self._challan_picking(garment_challan_no='51', partner_id=other_spinner.id)
        self.env.flush_all()
        self.assertEqual(
            self.env['stock.picking'].search_count([('garment_challan_no', '=', '51')]), 2)

    def test_a_challan_can_be_reused_once_its_transfer_is_cancelled(self):
        """A mistyped challan must not burn the number for good."""
        first = self._challan_picking(garment_challan_no='SP-4472')
        first.action_cancel()
        self.env.flush_all()
        second = self._challan_picking(garment_challan_no='SP-4472')
        self.env.flush_all()
        self.assertEqual(second.garment_challan_no, 'SP-4472')

    def test_yarn_sent_on_keeps_the_challan_number_it_arrived_on(self):
        """The challan number is a trace key: the same number follows the yarn to the knitter.

        Client, 10 October 2026: "eikhane challan number ek thakbe, no new challan number" - and their
        register's TRANSFER column reads Direct Knitting House, the spinner's challan going straight on.
        """
        receipt = self._challan_picking(garment_challan_no='58450')
        onward = self._challan_picking(code='outgoing', partner_id=self.knitter.id,
                                       garment_source_picking_id=receipt.id)
        self.assertEqual(onward.garment_challan_no, '58450', "the same number, not a new one")
        self.assertEqual(receipt.garment_next_challan_count, 1, "the receipt shows where it went")

        receipt.garment_challan_no = '58451'               # the storekeeper corrects a typo
        self.assertEqual(onward.garment_challan_no, '58451', "and the correction follows the yarn")

        with self.assertRaises(ValidationError):
            onward.garment_source_picking_id = onward

    def test_one_receipt_may_go_to_the_knitter_in_two_trips(self):
        """Five bags today, three tomorrow, both off challan 58452: the number repeats on purpose."""
        receipt = self._challan_picking(garment_challan_no='58452')
        first = self._challan_picking(code='outgoing', partner_id=self.knitter.id,
                                      garment_source_picking_id=receipt.id)
        second = self._challan_picking(code='outgoing', partner_id=self.knitter.id,
                                       garment_source_picking_id=receipt.id)
        self.env.flush_all()
        self.assertEqual((first | second).mapped('garment_challan_no'), ['58452', '58452'],
                         "carrying a challan onward is not the double entry the unique rule is for")

    def test_one_search_finds_the_yarn_at_every_step(self):
        """Tracing: type the number once, get the receipt and what was sent on."""
        receipt = self._challan_picking(garment_challan_no='58453')
        onward = self._challan_picking(code='outgoing', partner_id=self.knitter.id,
                                       garment_source_picking_id=receipt.id)
        found = self.env['stock.picking'].search([('garment_challan_no', '=', '58453')])
        self.assertEqual(found, receipt | onward)

    def test_a_backorder_does_not_inherit_the_challan_number(self):
        """A partial receipt splits in two; both halves claiming one challan would be a lie on paper."""
        receipt = self._challan_picking(garment_challan_no='SP-4474')
        backorder = receipt._create_backorder_picking()
        self.assertFalse(backorder.garment_challan_no,
                         "the second half of a partial delivery needs its own challan")
        self.assertFalse(backorder.garment_challan_date)

    def test_a_backorder_stays_on_the_garment_plan(self):
        """Requirement 6: the second part of a delivery is still the same order's delivery."""
        receipt = self._challan_picking(garment_challan_no='SP-4475', garment_plan_id=self.plan.id)
        backorder = receipt._create_backorder_picking()
        self.assertEqual(backorder.garment_plan_id, self.plan,
                         "otherwise every part-delivery after the first vanishes from the plan")
        self.assertIn(backorder, self.plan.picking_ids)
        self.assertFalse(backorder.garment_challan_no, "while the challan still starts blank")
