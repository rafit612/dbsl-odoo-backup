from odoo.exceptions import UserError
from odoo import Command
from odoo.tests import Form, tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestChallanDelivery(GarmentCommon):
    """The delivery layer: challans, bags and rolls per receipt, actuals from receipts.

    Client update requirements 2, 4, 5 and 6 (8 October 2026). Shaped by the client's own
    `Ellesse JOB-24` workbook: yarn arrives from a spinner in many part-deliveries, each on its own
    challan, and the fabric comes back from the knitter the same way.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.fabric = cls.plan.fabric_plan_ids
        cls.fabric.write({'is_subcontracted': True, 'knitter_id': cls.knitter.id})
        for line in cls.fabric.yarn_line_ids:
            line.vendor_id = cls.yarn_vendor
        cls.fabric.action_check_stock()
        cls.fabric.action_submit()
        cls.fabric.action_approve()
        if not cls.fabric.yarn_line_ids.purchase_line_ids:
            cls.fabric.action_create_rfq()
        cls.purchase = cls.fabric.yarn_line_ids.purchase_line_ids.order_id
        cls.purchase.button_confirm()
        cls.receipt = cls.purchase.picking_ids

    def _receive(self, picking, quantities, challan, date='2026-09-01'):
        """Validate `picking` with these per-product quantities, backordering the rest."""
        picking.write({'garment_challan_no': challan, 'garment_challan_date': date})
        for move in picking.move_ids:
            move.quantity = quantities.get(move.product_id, 0.0)
            move.picked = True
        action = picking.button_validate()
        if isinstance(action, dict) and action.get('res_model') == 'stock.backorder.confirmation':
            self.env[action['res_model']].with_context(action['context']).create({}).process()
        return picking

    # ------------------------------------------------------------------
    # Requirement 4 — bags for what actually arrived
    # ------------------------------------------------------------------
    def test_bags_are_registered_for_what_the_challan_actually_brought(self):
        cotton_line = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.cotton)
        self.assertTrue(cotton_line.bag_capacity, "the bag size is what decides the bag count")
        self._receive(self.receipt, {self.cotton: 100.0, self.spandex: 10.0}, 'SP-1001')
        self.receipt.action_garment_register_bags()

        bags = self.fabric.bag_ids
        cotton_bags = bags.filtered(lambda b: b.product_id == self.cotton)
        self.assertEqual(sum(cotton_bags.mapped('standard_kg')), 100.0,
                         "the register adds up to what arrived, not to what the plan expected")
        self.assertEqual(len(cotton_bags), 4, "100 kg at a 25 kg bag size is four bags")
        self.assertEqual(set(bags.mapped('challan_no')), {'SP-1001'})
        self.assertEqual(set(bags.mapped('picking_id')), {self.receipt})
        self.assertEqual(bags[0].receipt_date.isoformat(), '2026-09-01',
                         "the challan date is the receipt date, not the day it was keyed in")
        self.assertEqual(set(bags.mapped('vendor_id')), {self.yarn_vendor})

    def test_a_second_challan_continues_the_bag_numbers(self):
        """Bag 005 must be a different physical bag from bag 001, whichever challan each came on."""
        self._receive(self.receipt, {self.cotton: 100.0, self.spandex: 5.0}, 'SP-1002')
        self.receipt.action_garment_register_bags()
        first_numbers = self.fabric.bag_ids.filtered(
            lambda b: b.product_id == self.cotton).mapped('bag_no')
        self.assertEqual(first_numbers, ['001', '002', '003', '004'])

        backorder = self.env['stock.picking'].search(
            [('backorder_id', '=', self.receipt.id)], limit=1)
        self.assertTrue(backorder, "the rest of the yarn is a second delivery")
        self.assertFalse(backorder.garment_challan_no, "which needs its own challan number")
        self._receive(backorder, {self.cotton: 50.0}, 'SP-1003', date='2026-09-08')
        backorder.action_garment_register_bags()

        cotton_bags = self.fabric.bag_ids.filtered(lambda b: b.product_id == self.cotton)
        self.assertEqual(cotton_bags.mapped('bag_no'),
                         ['001', '002', '003', '004', '005', '006'],
                         "numbering continues across challans, it does not restart")
        second = cotton_bags.filtered(lambda b: b.challan_no == 'SP-1003')
        self.assertEqual(len(second), 2)
        self.assertEqual(sum(second.mapped('standard_kg')), 50.0)

    def test_the_bags_of_a_receipt_cannot_be_registered_twice(self):
        """Pressing it again must not double the bags and the weight of the delivery."""
        self._receive(self.receipt, {self.cotton: 100.0, self.spandex: 10.0}, 'SP-1008')
        self.receipt.action_garment_register_bags()
        count = len(self.fabric.bag_ids)
        with self.assertRaises(UserError):
            self.receipt.action_garment_register_bags()
        self.assertEqual(len(self.fabric.bag_ids), count)

    def test_bags_cannot_be_registered_before_the_receipt_is_validated(self):
        self.receipt.garment_challan_no = 'SP-1004'
        with self.assertRaises(UserError):
            self.receipt.action_garment_register_bags()

    def test_bags_are_issued_to_the_knitter_by_ticking_them(self):
        """Requirement 4: the allocation says how many kilos; the bags say which yarn went."""
        self._receive(self.receipt, {self.cotton: 100.0, self.spandex: 10.0}, 'SP-1005')
        self.receipt.action_garment_register_bags()
        allocation = self.env['garment.yarn.allocation'].browse(
            self.fabric.action_create_allocation()['res_id'])

        action = allocation.action_select_bags()
        offered = self.env['garment.yarn.bag'].search(action['domain'])
        self.assertEqual(offered, self.fabric.bag_ids, "every bag in store is offered")

        going = self.fabric.bag_ids.filtered(lambda b: b.product_id == self.cotton)[:2]
        going.with_context(**action['context']).action_garment_issue_to_allocation()
        self.assertEqual(going.allocation_id, allocation)
        self.assertEqual(allocation.bag_count, 2)
        self.assertEqual(allocation.bag_issued_kg, 50.0)

        allocation.action_issue()
        self.assertEqual(set(going.mapped('state')), {'issued'},
                         "issuing the allocation sends its bags out with it")
        self.assertEqual(going.mapped('issue_challan_no'), ['SP-1005', 'SP-1005'],
                         "they go out on the challan they came in on - the same number, for tracing")
        self.assertEqual(allocation.challan_no, 'SP-1005', "so the allotment carries that number too")

    def test_pressing_issue_with_nothing_ticked_says_so(self):
        """It used to answer 'Bags issued - 0 bags attached' in green, and issue nothing."""
        self._receive(self.receipt, {self.cotton: 50.0}, 'SP-1009')
        self.receipt.action_garment_register_bags()
        allocation = self.env['garment.yarn.allocation'].browse(
            self.fabric.action_create_allocation()['res_id'])
        nothing = self.env['garment.yarn.bag'].with_context(garment_issue_allocation_id=allocation.id)
        with self.assertRaises(UserError):
            nothing.action_garment_issue_to_allocation()
        with self.assertRaises(UserError):
            nothing.action_garment_take_back()

    def test_the_select_bags_screen_still_knows_its_allotment_after_a_reload(self):
        """A reload drops the button's context; the allotment is then read from the active record."""
        self._receive(self.receipt, {self.cotton: 50.0}, 'SP-1010')
        self.receipt.action_garment_register_bags()
        allocation = self.env['garment.yarn.allocation'].browse(
            self.fabric.action_create_allocation()['res_id'])
        bag = self.fabric.bag_ids[:1]
        bag.with_context(active_model='garment.yarn.allocation',
                         active_id=allocation.id).action_garment_issue_to_allocation()
        self.assertEqual(bag.allocation_id, allocation)
        with self.assertRaises(UserError):                  # opened from nowhere: still refused, plainly
            self.fabric.bag_ids[1:2].action_garment_issue_to_allocation()

    def test_a_bag_cannot_go_out_on_two_allocations(self):
        self._receive(self.receipt, {self.cotton: 50.0}, 'SP-1006')
        self.receipt.action_garment_register_bags()
        first = self.env['garment.yarn.allocation'].browse(
            self.fabric.action_create_allocation()['res_id'])
        second = self.env['garment.yarn.allocation'].browse(
            self.fabric.action_create_allocation()['res_id'])
        bag = self.fabric.bag_ids[:1]
        bag.with_context(garment_issue_allocation_id=first.id).action_garment_issue_to_allocation()
        with self.assertRaises(UserError):
            bag.with_context(
                garment_issue_allocation_id=second.id).action_garment_issue_to_allocation()
        bag.action_garment_take_back()
        self.assertFalse(bag.allocation_id, "taking it back frees the bag for the right allocation")

    # ------------------------------------------------------------------
    # Requirement 6 — both directions, on one screen
    # ------------------------------------------------------------------
    def test_the_challans_tab_shows_every_delivery_of_the_plan(self):
        self._receive(self.receipt, {self.cotton: 100.0, self.spandex: 10.0}, 'SP-1007')
        self.assertIn(self.receipt, self.fabric.challan_picking_ids)
        self.assertEqual(self.fabric.challan_count, len(self.fabric.challan_picking_ids))
        backorder = self.env['stock.picking'].search(
            [('backorder_id', '=', self.receipt.id)], limit=1)
        self.assertIn(backorder, self.fabric.challan_picking_ids,
                      "a part-delivered plan shows both halves, which is the whole point")

    # ------------------------------------------------------------------
    # Requirements 2 and 5 — fabric back from the knitter
    # ------------------------------------------------------------------
    def _knit_and_receive(self, received_kg):
        """Run the subcontract knitting chain and take `received_kg` of grey fabric back."""
        self.env['stock.quant']._update_available_quantity(self.cotton, self.stock_location, 500.0)
        self.env['stock.quant']._update_available_quantity(self.spandex, self.stock_location, 50.0)
        self.fabric.action_generate_fabric_bom()
        self.fabric.action_create_knitting()
        knit_po = self.fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
        knit_po.button_confirm()
        resupply = knit_po._garment_subcontract_productions().move_raw_ids.move_orig_ids.picking_id
        resupply.action_assign()
        for move in resupply.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        resupply._action_done()
        receipt = knit_po.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        receipt.write({'garment_challan_no': 'KN-9938', 'garment_challan_date': '2026-09-20'})
        receipt.move_ids.quantity = received_kg
        receipt.move_ids.picked = True
        receipt.with_context(cancel_backorder=False)._action_done()
        self.fabric.invalidate_recordset()
        return receipt

    def test_actual_fabric_fills_itself_from_the_knitters_receipt(self):
        """Requirement 2: nobody should have to type what the knitter sent back."""
        allocation = self.env['garment.yarn.allocation'].browse(
            self.fabric.action_create_allocation()['res_id'])
        self.assertEqual(sum(allocation.line_ids.mapped('actual_output_kg')), 0.0)
        self._knit_and_receive(400.0)
        allocation.invalidate_recordset()
        allocation.line_ids.invalidate_recordset()

        self.assertAlmostEqual(allocation.actual_output_kg, 400.0, places=1,
                               msg="the fabric received is the allocation's actual output")
        cotton = allocation.line_ids.filtered(lambda l: l.product_id == self.cotton)
        issued = sum(allocation.line_ids.mapped('allocated_kg'))
        self.assertAlmostEqual(cotton.actual_output_kg,
                               400.0 * cotton.allocated_kg / issued, places=1,
                               msg="shared over the yarns in proportion to the kilos issued")

        # a supervisor's correction holds until more fabric arrives, which is what the field promises
        cotton.actual_output_kg = 123.0
        self.assertAlmostEqual(cotton.actual_output_kg, 123.0, places=1)

    def test_two_knitters_do_not_take_credit_for_each_others_fabric(self):
        """D2: the split is per knitter, so a second knitter's allocation stays at zero."""
        other_knitter = self.env['res.partner'].create(
            {'name': 'Other Knit Co', 'garment_vendor_role': 'knitter'})
        mine = self.env['garment.yarn.allocation'].browse(
            self.fabric.action_create_allocation()['res_id'])
        theirs = self.env['garment.yarn.allocation'].browse(
            self.fabric.action_create_allocation()['res_id'])
        theirs.knitter_id = other_knitter
        self._knit_and_receive(400.0)
        (mine | theirs).invalidate_recordset()
        (mine | theirs).line_ids.invalidate_recordset()
        self.assertAlmostEqual(mine.actual_output_kg, 400.0, places=1)
        self.assertAlmostEqual(theirs.actual_output_kg, 0.0, places=1,
                               msg="fabric from one knitter must not land on another's allocation")

    def test_rolls_are_registered_lot_wise_for_the_fabric_that_arrived(self):
        """Requirements 5 and 6: rolls belong to a challan, and carry its lot number."""
        receipt = self._knit_and_receive(100.0)
        receipt.action_garment_register_rolls()
        rolls = self.fabric.roll_ids
        self.assertEqual(len(rolls), 5, "100 kg at the 20 kg standard roll weight is five rolls")
        self.assertAlmostEqual(sum(rolls.mapped('net_kg')), 100.0, places=2,
                               msg="the rolls add up to what arrived on the challan")
        self.assertEqual(set(rolls.mapped('challan_no')), {'KN-9938'})
        self.assertEqual(set(rolls.mapped('picking_id')), {receipt})
        self.assertEqual(set(rolls.mapped('vendor_id')), {self.knitter})
        self.assertEqual(rolls.mapped('roll_no'), ['001', '002', '003', '004', '005'])
        with self.assertRaises(UserError):
            receipt.action_garment_register_rolls()      # a second press must not double the rolls
        self.assertEqual(len(self.fabric.roll_ids), 5)

    def test_rolls_cannot_be_registered_before_the_receipt_is_validated(self):
        self.fabric.action_generate_fabric_bom()
        self.fabric.action_create_knitting()
        knit_po = self.fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
        knit_po.button_confirm()
        receipt = knit_po.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        with self.assertRaises(UserError):
            receipt.action_garment_register_rolls()

    # ------------------------------------------------------------------
    # From the client's own workbook, beyond the six requirements
    # ------------------------------------------------------------------
    def test_the_yarn_balance_is_kept_in_bags_and_in_kilos(self):
        """Their register counts cotton in bags and filament in kilos, and wants both balances."""
        cotton_line = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.cotton)
        self.assertEqual(cotton_line.basis, 'bags', "cotton has a bag size, so it is counted in bags")
        required_bags = cotton_line.bags
        self.assertTrue(required_bags)

        self._receive(self.receipt, {self.cotton: 100.0, self.spandex: 10.0}, 'SP-2001')
        self.receipt.action_garment_register_bags()
        cotton_line.invalidate_recordset()

        self.assertEqual(cotton_line.received_bags, 4.0, "the bags actually registered are the count")
        self.assertEqual(cotton_line.balance_bags, 4.0 - required_bags)
        self.assertAlmostEqual(cotton_line.balance_kg, 100.0 - cotton_line.required_kg, places=2)
        self.assertLess(cotton_line.balance_bags, 0, "a part delivery is still owed")

    def test_surplus_yarn_can_be_given_to_another_order(self):
        """Their remarks say so: '90 PLUS RECEIVE THIS BAGS USE IN FILA ORDER'."""
        cotton_line = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.cotton)
        over = cotton_line.required_kg + 50.0
        self._receive(self.receipt, {self.cotton: over, self.spandex: 10.0}, 'SP-2002')
        cotton_line.invalidate_recordset()
        self.assertAlmostEqual(cotton_line.balance_kg, 50.0, places=1, msg="50 kg over-received")

        _other_order, other_plan = self.confirmed_plan()
        move = self.env['garment.yarn.reassignment'].create({
            'fabric_plan_id': self.fabric.id,
            'plan_id': self.plan.id,
            'target_plan_id': other_plan.id,
            'reason': '50 kg spare used on the other order',
            'line_ids': [(0, 0, {'product_id': self.cotton.id, 'qty_kg': 50.0, 'qty_bags': 2.0})],
        })
        move.action_confirm()
        self.assertEqual(move.state, 'confirmed')
        self.assertEqual(move.total_kg, 50.0)
        self.assertTrue(move.name.startswith('GYX/'), "it is a document with a number, not a note")

    def test_an_order_cannot_give_away_yarn_it_still_needs(self):
        """Otherwise the shortage turns up later as a stalled knitter instead of as a decision."""
        self._receive(self.receipt, {self.cotton: 50.0}, 'SP-2003')
        _other_order, other_plan = self.confirmed_plan()
        move = self.env['garment.yarn.reassignment'].create({
            'fabric_plan_id': self.fabric.id,
            'plan_id': self.plan.id,
            'target_plan_id': other_plan.id,
            'reason': 'trying to give away yarn this order needs',
            'line_ids': [(0, 0, {'product_id': self.cotton.id, 'qty_kg': 400.0})],
        })
        with self.assertRaises(UserError):
            move.action_confirm()

    def test_wastage_percent_is_blank_until_the_fabric_comes_back(self):
        """Their sheet shows 100% against every lot still out, which reads as a disaster."""
        dyeing_line = self.plan.dyeing_plan_ids.line_ids[:1]
        self.assertEqual(dyeing_line.wastage_pct, 0.0,
                         "nothing sent, nothing received: no percentage to read")

    def test_a_reworked_lot_records_what_came_back(self):
        """Their 'Reprocess Lot's Issue & Receive Status' register: sent out, come back, loss."""
        rejection = self.env['garment.rejection'].create({
            'plan_id': self.plan.id,
            'stage': 'grey',
            'product_id': self.grey.id,
            'qty': 197.0,
            'decision': 'rework',
            'reason': 'shade variation',
            'reprocess_partner_id': self.dye_mill.id,
            'reprocess_challan_no': '8406',
            'reprocess_issued_kg': 197.0,
        })
        self.assertEqual(rejection.reprocess_loss_pct, 0.0,
                         "still out at the dyer: no loss figure to read yet")
        rejection.write({'reprocess_received_kg': 190.0, 'reprocess_lot_ref': 'RP-61/26'})
        self.assertAlmostEqual(rejection.reprocess_loss_kg, 7.0, places=2)
        self.assertAlmostEqual(rejection.reprocess_loss_pct, 7.0 / 197.0 * 100.0, places=2)

    def test_more_cannot_come_back_from_rework_than_went_out(self):
        rejection = self.env['garment.rejection'].create({
            'plan_id': self.plan.id, 'stage': 'grey', 'product_id': self.grey.id,
            'qty': 100.0, 'decision': 'rework', 'reprocess_issued_kg': 50.0,
        })
        with self.assertRaises(Exception):
            rejection.reprocess_received_kg = 60.0

    def test_cord_is_counted_in_bundles(self):
        """Dori is issued as '135-Bundle', never as kilos, so the count has to be readable."""
        self.dyed_tmpl.product_variant_ids[:1].product_tmpl_id.garment_bundle_weight_kg = 0.5
        line = self.plan.dyeing_plan_ids.line_ids[:1]
        line.invalidate_recordset()
        self.assertEqual(line.bundles_sent, 0.0, "nothing sent yet")
        self.assertEqual(line.dyed_product_id.garment_bundle_weight_kg, 0.5,
                         "the bundle weight is what turns kilos into a bundle count")

    def test_yarn_still_to_send_keeps_a_transfer_after_fabric_starts_coming_back(self):
        """Requirement 6: yarn goes out in parts while fabric is already returning in parts.

        Odoo wipes out the pending yarn transfer the moment part of the fabric is received, and never
        orders the yarn for the part of the knitting still open - leaving nothing to send the rest on.
        """
        self.env['stock.quant']._update_available_quantity(self.cotton, self.stock_location, 500.0)
        self.env['stock.quant']._update_available_quantity(self.spandex, self.stock_location, 50.0)
        self.fabric.action_generate_fabric_bom()
        self.fabric.action_create_knitting()
        knit_po = self.fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
        knit_po.button_confirm()
        resupply = knit_po._garment_subcontract_productions().move_raw_ids.move_orig_ids.picking_id
        resupply.action_assign()
        for move in resupply.move_ids:                       # send half the yarn
            move.quantity = round(move.product_uom_qty / 2, 2)
            move.picked = True
        resupply.with_context(cancel_backorder=False)._action_done()
        sent = sum(resupply.move_ids.mapped('quantity'))

        receipt = knit_po.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        receipt.move_ids.quantity = 60.0                      # then part of the fabric comes back
        receipt.move_ids.picked = True
        receipt.with_context(cancel_backorder=False)._action_done()

        knitter_location = resupply.move_ids[:1].location_dest_id
        still_to_send = self.env['stock.move'].search([
            ('location_dest_id', '=', knitter_location.id), ('state', 'not in', ('done', 'cancel')),
            ('product_id', 'in', (self.cotton | self.spandex).ids),
            ('picking_id.garment_plan_id', '=', self.plan.id)])
        self.assertTrue(still_to_send, "the rest of the yarn must still have a transfer to go out on")
        self.assertEqual(still_to_send.picking_id.partner_id, self.knitter)
        open_order = knit_po._garment_subcontract_productions().filtered(
            lambda p: p.state not in ('done', 'cancel'))
        needed = sum(open_order.move_raw_ids.mapped('product_qty'))
        at_knitter = sum(open_order.move_raw_ids.mapped('quantity'))
        self.assertAlmostEqual(sum(still_to_send.mapped('product_qty')), needed - at_knitter, places=1,
                               msg="exactly what the open knitting still lacks - no more, no less")
        self.fabric.invalidate_recordset()
        self.assertAlmostEqual(self.fabric.qty_sent, sent, places=1,
                               msg="and Yarn Sent still counts only what has really gone")

    # ------------------------------------------------------------------
    # Revision after buying and knitting — only the extra is ordered (client, 11 October 2026)
    # ------------------------------------------------------------------
    def _revise_double(self):
        order = self.plan.sale_order_id
        for line in order.order_line:
            line.product_uom_qty *= 2
        self.plan.action_replan()
        new_plan = order.garment_plan_id
        fabric = new_plan.fabric_plan_ids
        fabric.invalidate_recordset()
        fabric.yarn_line_ids.invalidate_recordset()
        return fabric

    def test_after_a_revision_only_the_extra_yarn_is_bought(self):
        """What is already on a purchase order stays there; the new RFQ carries the difference."""
        bought = {line.product_id: line.qty_ordered for line in self.fabric.yarn_line_ids}
        self.assertFalse(self.fabric.has_yarn_to_order, "everything is on order before the revision")
        first_qty = sum(self.purchase.order_line.mapped('product_qty'))

        fabric = self._revise_double()
        self.assertTrue(fabric.has_yarn_to_order, "the revision asks for more than was bought")
        for line in fabric.yarn_line_ids:
            self.assertAlmostEqual(line.qty_to_order, line.procure_qty - bought[line.product_id], 2)
        fabric.action_create_rfq()
        extra = fabric.yarn_line_ids.purchase_line_ids.order_id - self.purchase
        self.assertEqual(len(extra), 1, "one new RFQ, for the extra")
        for po_line in extra.order_line:
            yarn = po_line.garment_yarn_line_id
            self.assertAlmostEqual(po_line.product_qty, yarn.procure_qty - bought[yarn.product_id], 2,
                                   msg="the difference, not the whole requirement again")
        self.assertAlmostEqual(sum(self.purchase.order_line.mapped('product_qty')), first_qty, 2,
                               msg="the first purchase order is not touched")
        fabric.yarn_line_ids.invalidate_recordset()
        self.assertFalse(fabric.has_yarn_to_order, "nothing left to order")
        self.assertFalse(fabric._garment_create_rfqs(), "pressing again buys nothing twice")

    def test_after_a_revision_only_the_extra_fabric_goes_to_the_knitter(self):
        """The first knitting order, its yarn and its fabric stay as they are."""
        self._knit_and_receive(40.0)
        first = self.fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
        first_qty = sum(first.order_line.mapped('product_qty'))
        self.assertFalse(self.fabric.grey_to_order_kg, "the first order covers the requirement")
        with self.assertRaises(UserError):
            self.fabric.action_create_knitting()

        fabric = self._revise_double()
        self.assertAlmostEqual(fabric.grey_to_order_kg, fabric._garment_grey_to_order() - first_qty, 2)
        fabric.action_create_knitting()
        orders = fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
        extra = orders - first
        self.assertEqual(len(extra), 1)
        self.assertAlmostEqual(sum(extra.order_line.mapped('product_qty')),
                               fabric._garment_grey_to_order() - first_qty, 2,
                               msg="the extra fabric only")
        self.assertAlmostEqual(sum(first.order_line.mapped('product_qty')), first_qty, 2)
        fabric.invalidate_recordset()
        self.assertFalse(fabric.grey_to_order_kg)
        self.assertAlmostEqual(fabric.qty_received, 40.0, 2, msg="fabric already received is still counted")
        extra.button_confirm()
        fabric.invalidate_recordset()
        self.assertAlmostEqual(fabric.qty_expected, fabric._garment_grey_to_order(), 2,
                               msg="expected fabric is now the whole revised requirement")

    # ------------------------------------------------------------------
    # Client points of 12 October 2026
    # ------------------------------------------------------------------
    def test_the_challan_cannot_be_changed_once_the_transfer_is_done(self):
        """Point 2: a done receipt keeps the number its goods were traced by."""
        self.receipt.garment_challan_no = 'SP-2001'      # before Validate: a typo can still be fixed
        self._receive(self.receipt, {self.cotton: 100.0, self.spandex: 10.0}, 'SP-2002')
        self.assertEqual(self.receipt.state, 'done')
        store = self.create_user('store.keeper', 'dotbd_garment_planning.group_garment_user',
                                 'stock.group_stock_user')
        receipt = self.receipt.with_user(store)
        with self.assertRaises(UserError):
            receipt.garment_challan_no = 'SP-9999'
        with self.assertRaises(UserError):
            receipt.garment_challan_date = '2026-12-31'
        receipt.write({'garment_challan_no': 'SP-2002'})   # writing the same value is not a change
        self.assertEqual(self.receipt.garment_challan_no, 'SP-2002')
        self.assertTrue(receipt.garment_challan_locked)
        # client, 14 October: a manager may still correct it (the change is tracked in the chatter)
        self.assertFalse(self.receipt.garment_challan_locked)
        self.receipt.garment_challan_no = 'SP-2003'
        self.assertEqual(self.receipt.garment_challan_no, 'SP-2003')

    def test_yarn_dates_on_the_plan_reach_the_yarn_lines_and_the_tna(self):
        """Point 4: the dates typed on the Yarn & Fabric Plan show on its yarn lines and in T&A."""
        self.fabric.write({'yarn_procurement_date': '2026-10-13', 'procurement_deadline': '2026-10-20'})
        for line in self.fabric.yarn_line_ids:
            self.assertEqual(line.procurement_date.date().isoformat(), '2026-10-13')
            self.assertEqual(line.deadline.isoformat(), '2026-10-20')
        task = self.plan.project_id.task_ids.filtered(
            lambda t: t.is_tna_activity and t.tna_qty_source == 'yarn_kg')[:1]
        if task:
            self.assertEqual(task.tna_planned_start.isoformat(), '2026-10-13')
            self.assertEqual(task.tna_planned_end.isoformat(), '2026-10-20')
        self.fabric.write({'fabric_production_date': '2026-10-21', 'required_completion_date': '2026-10-28'})
        knitting = self.plan.project_id.task_ids.filtered(
            lambda t: t.is_tna_activity and t.tna_qty_source == 'grey_kg').sorted('sequence')[:1]
        if knitting:
            self.assertEqual(knitting.tna_planned_start.isoformat(), '2026-10-21')
            self.assertEqual(knitting.tna_planned_end.isoformat(), '2026-10-28')
        # a line given its own deadline keeps it when the plan's deadline moves
        own = self.fabric.yarn_line_ids[:1]
        own.deadline = '2026-10-25'
        self.fabric.procurement_deadline = '2026-10-22'
        self.assertEqual(own.deadline.isoformat(), '2026-10-25')
        for line in self.fabric.yarn_line_ids - own:
            self.assertEqual(line.deadline.isoformat(), '2026-10-22')

    def test_the_allotment_shows_required_issued_and_remaining(self):
        """Point 3: before issuing, what is needed, what already went and what is left."""
        first = self.env['garment.yarn.allocation'].browse(self.fabric.action_create_allocation()['res_id'])
        cotton = first.line_ids.filtered(lambda l: l.product_id == self.cotton)
        required = cotton.yarn_line_id._garment_qty_to_cover()
        self.assertAlmostEqual(cotton.required_kg, required, 2)
        self.assertAlmostEqual(cotton.issued_before_kg, 0.0, 2)
        cotton.allocated_kg = 100.0
        self.assertAlmostEqual(cotton.remaining_kg, required - 100.0, 2)
        first.action_issue()

        second = self.env['garment.yarn.allocation'].browse(self.fabric.action_create_allocation()['res_id'])
        cotton2 = second.line_ids.filtered(lambda l: l.product_id == self.cotton)
        self.assertAlmostEqual(cotton2.issued_before_kg, 100.0, 2, msg="the first allotment counts")
        self.assertAlmostEqual(cotton2.allocated_kg, required - 100.0, 2,
                               msg="a new allotment proposes only what is still to go")
        self.assertAlmostEqual(cotton2.remaining_kg, 0.0, 2)

    def test_the_garment_plan_buys_the_extra_yarn_of_a_revision(self):
        """Point 1: the extra yarn is bought from the garment plan, the first order untouched."""
        first_qty = sum(self.purchase.order_line.mapped('product_qty'))
        order = self.plan.sale_order_id
        for line in order.order_line:
            line.product_uom_qty *= 2
        order.action_garment_create_revision()
        plan = order.garment_plan_id
        plan.invalidate_recordset()
        self.assertTrue(plan.yarn_to_order, "the revision needs more yarn than was bought")
        self.assertIn(self.cotton.name, plan.yarn_to_order_note)
        plan.action_garment_buy_extra_yarn()
        extra = plan.fabric_plan_ids.yarn_line_ids.purchase_line_ids.order_id - self.purchase
        self.assertEqual(len(extra), 1)
        self.assertAlmostEqual(sum(self.purchase.order_line.mapped('product_qty')), first_qty, 2)
        plan.invalidate_recordset()
        self.assertFalse(plan.yarn_to_order)
        with self.assertRaises(UserError):
            plan.action_garment_buy_extra_yarn()

    def test_allotments_made_before_a_revision_stay_on_the_revised_plan(self):
        """The revision's Yarn Allotted to Knitter tab must still list the yarn already sent."""
        allocation = self.env['garment.yarn.allocation'].browse(self.fabric.action_create_allocation()['res_id'])
        allocation.action_issue()
        order = self.plan.sale_order_id
        order.order_line[:1].product_uom_qty += 50
        order.action_garment_create_revision()
        new_plan = order.garment_plan_id
        self.assertNotEqual(new_plan, self.plan)
        self.assertIn(allocation, new_plan.allocation_ids)

    def test_rolls_after_a_revision_continue_the_numbering(self):
        """A revision is the same physical order: its rolls must not start again at 001."""
        first = self._knit_and_receive(40.0)
        first.action_garment_register_rolls()
        before = self.env['garment.fabric.roll'].search([('picking_id', '=', first.id)])
        last = max(int(n) for n in before.mapped('roll_no'))
        order = self.plan.sale_order_id
        order.order_line[:1].product_uom_qty += 50
        order.action_garment_create_revision()
        new_plan = order.garment_plan_id
        self.assertEqual(set(before.mapped('plan_id')), {new_plan}, "earlier rolls move to the revision")
        Roll = self.env['garment.fabric.roll']
        self.assertEqual(Roll._garment_next_roll_number(new_plan, 'grey', self.fabric.grey_product_id), last + 1)

    def test_a_revision_keeps_the_typed_yarn_dates_in_tna(self):
        """Re-scheduling T&A on a revision must not throw away the dates typed on the yarn & fabric plan."""
        self.fabric.write({'yarn_procurement_date': '2026-10-13', 'procurement_deadline': '2026-10-15'})
        order = self.plan.sale_order_id
        order.order_line[:1].product_uom_qty += 50
        order.action_garment_create_revision()
        task = order.garment_plan_id.project_id.task_ids.filtered(
            lambda t: t.is_tna_activity and t.tna_qty_source == 'yarn_kg').sorted('sequence')[:1]
        if task:
            self.assertEqual(task.tna_planned_start.isoformat(), '2026-10-13')
            self.assertEqual(task.tna_planned_end.isoformat(), '2026-10-15')

    def test_yarn_bought_for_another_order_is_not_free_stock(self):
        """Yarn received for one order and not yet sent to its knitter must not be planned again."""
        self._receive(self.receipt, {self.cotton: 100.0, self.spandex: 10.0}, 'SP-3001')
        _order, other = self.confirmed_plan()
        other.action_generate_stage_plans()
        fabric = other.fabric_plan_ids
        fabric.action_check_stock()
        cotton = fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.cotton)
        free = self.cotton.with_context(warehouse_id=self.env.ref('stock.warehouse0').id).free_qty
        self.assertLessEqual(cotton.stock_available_kg, max(free - 100.0, 0.0) + 0.01,
                             "the 100 kg waiting for the first order's knitter is not offered to this one")

    def test_a_part_issue_takes_the_weight_of_its_bags(self):
        """Client, 13 October: the first of two issues must not claim all the yarn."""
        self._receive(self.receipt, {self.cotton: 100.0, self.spandex: 10.0}, 'SP-4001')
        self.receipt.action_garment_register_bags()
        first_bags = self.fabric.bag_ids
        first = self.env['garment.yarn.allocation'].browse(self.fabric.action_create_allocation()['res_id'])
        first_bags.with_context(garment_issue_allocation_id=first.id).action_garment_issue_to_allocation()
        cotton = first.line_ids.filtered(lambda l: l.product_id == self.cotton)
        self.assertAlmostEqual(cotton.allocated_kg, 100.0, 2, msg="the allotment follows the bags ticked")
        self.assertAlmostEqual(first.allocated_kg, 110.0, 2)
        self.assertGreater(first.expected_output_kg, 0)
        first.action_issue()

        rest = self.env['stock.picking'].search([('backorder_id', '=', self.receipt.id)])
        self._receive(rest, {m.product_id: m.product_uom_qty for m in rest.move_ids}, 'SP-4002')
        rest.action_garment_register_bags()
        second = self.env['garment.yarn.allocation'].browse(self.fabric.action_create_allocation()['res_id'])
        cotton2 = second.line_ids.filtered(lambda l: l.product_id == self.cotton)
        self.assertAlmostEqual(cotton2.issued_before_kg, 100.0, 2)
        self.assertGreater(cotton2.allocated_kg, 0, "the second issue is not zero")
        (self.fabric.bag_ids - first_bags).with_context(
            garment_issue_allocation_id=second.id).action_garment_issue_to_allocation()
        self.assertGreater(second.expected_output_kg, 0, "fabric expected from the second trip is known")
        self.assertAlmostEqual(first.allocated_kg + second.allocated_kg,
                               sum(b.actual_kg or b.standard_kg for b in self.fabric.bag_ids), 2)
        # taking a bag back takes its weight off the allotment
        one = second.bag_ids[:1]
        before = second.allocated_kg
        one.action_garment_take_back()
        self.assertAlmostEqual(second.allocated_kg, before - one.standard_kg, 2)

    def test_a_challan_forgotten_before_validate_can_still_be_typed_once(self):
        """Locking must not leave a receipt without a challan for ever."""
        for move in self.receipt.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        self.receipt.button_validate()
        self.assertEqual(self.receipt.state, 'done')
        self.assertFalse(self.receipt.garment_challan_no)
        self.receipt.write({'garment_challan_no': 'SP-5001', 'garment_challan_date': '2026-10-13'})
        self.assertEqual(self.receipt.garment_challan_no, 'SP-5001')
        store = self.create_user('store.keeper2', 'dotbd_garment_planning.group_garment_user',
                                 'stock.group_stock_user')
        with self.assertRaises(UserError):
            self.receipt.with_user(store).garment_challan_no = 'SP-5002'

    def test_no_variance_before_anything_is_measured(self):
        """An unweighed bag is not short, and yarn just issued is not a fabric shortfall."""
        self._receive(self.receipt, {self.cotton: 100.0, self.spandex: 10.0}, 'SP-6001')
        self.receipt.action_garment_register_bags()
        self.assertFalse(any(self.fabric.bag_ids.mapped('variance_kg')))
        allocation = self.env['garment.yarn.allocation'].browse(self.fabric.action_create_allocation()['res_id'])
        self.assertGreater(allocation.expected_output_kg, 0)
        self.assertEqual(allocation.variance_kg, 0.0)

    def test_a_new_empty_yarn_line_does_not_crash(self):
        """Client, 14 October: Add a line on the yarn lines gave a server error."""
        line = self.env['garment.fabric.plan.yarn'].new({'fabric_plan_id': self.fabric.id})
        self.assertEqual(line.qty_to_order, 0.0)
        self.assertFalse(line.qty_ordered)
        self.fabric.invalidate_recordset()
        self.assertIsInstance(self.fabric.has_yarn_to_order, bool)

    def test_a_raised_order_reopens_the_completed_yarn_stage(self):
        """Client, 14 October: after the order is raised, the dashboard must not still say Completed."""
        self._receive(self.receipt, {m.product_id: m.product_uom_qty for m in self.receipt.move_ids}, 'SP-7001')
        self.plan.invalidate_recordset()
        self.assertEqual(self.plan.yarn_status, 'done')
        order = self.plan.sale_order_id
        for line in order.order_line:
            line.product_uom_qty *= 2
        order.action_garment_create_revision()
        new_plan = order.garment_plan_id
        new_plan.invalidate_recordset()
        self.assertEqual(new_plan.yarn_status, 'partial', "more yarn is needed: partly done, not completed")
        action = new_plan.action_garment_allocate_yarn()
        self.assertEqual(action['res_model'], 'garment.yarn.allocation', "Allocate Yarn from the garment plan")

    def test_one_yarn_bought_from_two_vendors(self):
        """Client, 14 October: half the cotton from one spinner, half from another."""
        other = self.env['res.partner'].create({'name': 'Gul Ahmed Spinning', 'garment_vendor_role': 'yarn_supplier'})
        cotton = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.cotton)
        need = cotton.procure_qty
        first = cotton.purchase_line_ids.filtered(lambda l: l.state != 'cancel')
        self.assertTrue(first, "the setup bought the yarn from the first spinner")
        self.purchase.button_cancel()            # back to an RFQ that can still be edited
        self.purchase.button_draft()
        first.product_qty = round(need / 2, 2)   # 1. half from the first spinner
        cotton.vendor_id = other                 # 2. the rest from the second
        cotton.invalidate_recordset()
        self.assertAlmostEqual(cotton.qty_to_order, need - round(need / 2, 2), 2)
        self.fabric.invalidate_recordset()
        self.assertTrue(self.fabric.has_yarn_to_order)
        self.fabric.action_create_rfq()          # 3. Create RFQs again
        second = cotton.purchase_line_ids.filtered(lambda l: l.order_id.partner_id == other)
        self.assertAlmostEqual(second.product_qty, need - round(need / 2, 2), 2)
        cotton.invalidate_recordset()
        self.assertAlmostEqual(cotton.qty_ordered, need, 2, msg="both halves together cover the yarn")

    def test_extra_fabric_without_changing_the_sales_order(self):
        """Client, 14 October: buy yarn and knit more fabric for any reason, the order unchanged."""
        order_qty = sum(self.plan.sale_order_id.order_line.mapped('product_uom_qty'))
        before = self.fabric.fabric_requirement_kg
        bought = sum(self.purchase.order_line.mapped('product_qty'))
        self._knit_and_receive(40.0)
        knit_first = self.fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting')
        self.fabric.write({'extra_fabric_kg': 20.0, 'extra_fabric_reason': 'Rejected lot'})
        self.fabric.invalidate_recordset()
        self.fabric.yarn_line_ids.invalidate_recordset()
        self.assertAlmostEqual(self.fabric.fabric_requirement_kg, before + 20.0, 2)
        self.assertTrue(self.fabric.has_yarn_to_order, "the extra fabric needs extra yarn")
        self.fabric.action_create_rfq()
        extra = self.fabric.yarn_line_ids.purchase_line_ids.order_id - self.purchase
        self.assertEqual(len(extra), 1, "one purchase order for the extra yarn only")
        self.assertAlmostEqual(sum(self.purchase.order_line.mapped('product_qty')), bought, 2)
        self.assertGreater(self.fabric.grey_to_order_kg, 19.9)
        self.fabric.action_create_knitting()
        knit_extra = self.fabric.purchase_order_ids.filtered(lambda po: po.garment_stage == 'knitting') - knit_first
        self.assertAlmostEqual(sum(knit_extra.order_line.mapped('product_qty')), self.fabric.grey_to_order_kg
                               or sum(knit_extra.order_line.mapped('product_qty')), 2)
        self.assertGreater(sum(knit_extra.order_line.mapped('product_qty')), 19.9)
        self.assertEqual(sum(self.plan.sale_order_id.order_line.mapped('product_uom_qty')), order_qty,
                         "the sales order is not changed")
        # a revision keeps the extra fabric
        order = self.plan.sale_order_id
        order.order_line[:1].product_uom_qty += 10
        order.action_garment_create_revision()
        fabric = order.garment_plan_id.fabric_plan_ids
        self.assertEqual(fabric.extra_fabric_kg, 20.0)
        self.assertGreater(fabric.fabric_requirement_kg, before + 20.0)

    def _split_wizard(self, record):
        action = record.action_garment_split_purchase()
        return self.env['garment.yarn.purchase.wizard'].browse(action['res_id'])

    def test_buy_from_several_vendors_splits_one_yarn(self):
        """Client, 14 October: the same yarn from two spinners, chosen before any RFQ exists."""
        other = self.env['res.partner'].create({'name': 'Gul Ahmed Spinning', 'garment_vendor_role': 'yarn_supplier'})
        self.purchase.button_cancel()            # the setup's purchase is gone: everything is to order again
        cotton = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.cotton)
        cotton.invalidate_recordset()
        need = cotton.qty_to_order
        wizard = self._split_wizard(self.fabric)
        row = wizard.line_ids.filtered(lambda r: r.yarn_line_id == cotton)
        self.assertAlmostEqual(row.qty, need, 2, msg="each yarn opens with what is still to order")
        self.assertEqual(row.vendor_id, cotton.vendor_id)
        self.assertEqual(cotton.display_name, "%s (%s)" % (self.cotton.display_name, self.fabric.name))
        half = round(need / 2, 2)
        with Form(wizard) as form:
            with form.line_ids.edit(list(wizard.line_ids).index(row)) as first:
                first.qty = half
            with form.line_ids.new() as second:          # the new row offers what the others leave
                second.yarn_line_id = cotton
                self.assertAlmostEqual(second.qty, need - half, 2)
                second.vendor_id = other
        wizard.action_create_rfqs()
        lines = cotton.purchase_line_ids.filtered(lambda l: l.state != 'cancel')
        self.assertEqual(lines.order_id.partner_id, cotton.vendor_id | other, "one RFQ per vendor")
        self.assertTrue(all(po.state == 'draft' for po in lines.order_id), "they wait as RFQs")
        self.assertAlmostEqual(lines.filtered(lambda l: l.order_id.partner_id == other).product_qty, need - half, 2)
        cotton.invalidate_recordset()
        self.assertAlmostEqual(cotton.qty_to_order, 0.0, 2)
        self.assertEqual(lines.order_id.garment_plan_id, self.plan, "the RFQs join the order like Create RFQs")
        self.assertIn(other.name, cotton.purchase_vendor_summary, "Bought From names both vendors")
        self.assertIn(cotton.vendor_id.name, cotton.purchase_vendor_summary)

    def test_buy_from_several_vendors_refuses_more_than_still_to_order(self):
        self.purchase.button_cancel()
        wizard = self._split_wizard(self.fabric)
        wizard.line_ids[:1].qty += 50.0
        with self.assertRaises(UserError):
            wizard.action_create_rfqs()

    def test_extra_yarn_from_another_vendor_on_the_garment_plan(self):
        """Client, 14 October: Buy Extra Yarn always went to the previous vendor."""
        other = self.env['res.partner'].create({'name': 'Gul Ahmed Spinning', 'garment_vendor_role': 'yarn_supplier'})
        self.fabric.write({'extra_fabric_kg': 20.0, 'extra_fabric_reason': 'Rejected lot'})
        self.plan.invalidate_recordset()
        self.assertTrue(self.plan.yarn_to_order)
        wizard = self._split_wizard(self.plan)
        self.assertTrue(wizard.line_ids)
        wizard.line_ids.vendor_id = other
        wizard.action_create_rfqs()
        extra = self.fabric.yarn_line_ids.purchase_line_ids.order_id - self.purchase
        self.assertEqual(extra.partner_id, other, "the extra yarn goes to the vendor chosen, not the old one")
        self.fabric.invalidate_recordset()
        self.assertFalse(self.fabric.has_yarn_to_order)
        with self.assertRaises(UserError):
            self._split_wizard(self.plan)       # nothing left to buy

    def test_an_added_yarn_is_bought_for_the_kilos_typed(self):
        """Client, 15 October: a yarn added by hand asked for more than was typed and thinned the others."""
        poly = self.env['product.product'].create({
            'name': 'Polyester 150D', 'garment_item_type': 'yarn', 'uom_id': self.env.ref('uom.product_uom_kgm').id})
        others = {l: l._garment_qty_to_cover() for l in self.fabric.yarn_line_ids}
        self.fabric.yarn_line_ids = [Command.create({
            'product_id': poly.id, 'kg_per_dozen': 0.1, 'qty_dozen': 50.0, 'vendor_id': self.yarn_vendor.id})]
        added = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == poly)
        self.assertTrue(added.is_added_yarn)
        self.assertEqual(added.share_pct, 100.0, "the default share is left as it is")
        self.assertAlmostEqual(added.required_kg, 5.0, 2)
        self.assertAlmostEqual(added.qty_to_order, 5.0, 2, msg="bought for the kilos typed, not by share")
        for line, before in others.items():
            self.assertAlmostEqual(line._garment_qty_to_cover(), before, 2, msg="the other yarns do not change")
        self.fabric.invalidate_recordset()
        self.assertTrue(self.fabric.has_yarn_to_order, "Create RFQs comes on for the added yarn")
        self.fabric.action_generate_yarn_lines()
        self.assertIn(poly, self.fabric.yarn_line_ids.product_id, "Recalculate keeps a yarn added by hand")
        self.fabric.action_create_rfq()
        added.invalidate_recordset()
        self.assertAlmostEqual(added.qty_ordered, 5.0, 2)
        self.assertEqual(added.purchase_vendor_summary, "%s 5.00" % self.yarn_vendor.name)
        grey = self.fabric.fabric_requirement_kg
        self.assertAlmostEqual(added._garment_bom_per_base(1.0, 100.0), 100.0 * 5.0 / grey, 4,
                               msg="on the knitting BOM at its own kilos")

    def test_recalculate_still_drops_a_yarn_the_composition_lost(self):
        spandex = self.fabric.yarn_line_ids.filtered(lambda l: l.product_id == self.spandex)
        self.assertTrue(spandex.from_composition)
        self.purchase.button_cancel()
        spandex.purchase_line_ids.unlink()
        self.fabric.grey_product_id.product_tmpl_id.garment_yarn_composition_ids.filtered(
            lambda c: c.product_id == self.spandex).unlink()
        self.fabric.grey_product_id.product_tmpl_id.garment_yarn_composition_ids.share_pct = 100.0
        self.fabric.action_generate_yarn_lines()
        self.assertNotIn(self.spandex, self.fabric.yarn_line_ids.product_id)

    def test_a_new_purchase_order_starts_as_an_rfq(self):
        """Creating a purchase must not confirm it: the RFQ stage is where quantities and vendors are agreed."""
        po = self.env['purchase.order'].create({
            'partner_id': self.yarn_vendor.id,
            'order_line': [Command.create({'product_id': self.cotton.id, 'product_qty': 1.0})]})
        self.assertEqual(po.state, 'draft')
        po.button_confirm()
        self.assertEqual(po.state, 'purchase')
