from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestEmbroidery(GarmentCommon):
    """Optional embroidery / printing stage: vendor order, issue and receipt, quality (points 36-39)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env['res.partner'].create({'name': 'Star Embroidery'})
        _order, cls.plan = cls.confirmed_plan()
        cls.embroidery = cls.env['garment.embroidery.plan'].create({
            'plan_id': cls.plan.id, 'process_kind': 'embroidery', 'vendor_id': cls.vendor.id,
            'deadline': '2026-12-31',
        })

    def test_a_new_plan_can_pick_its_garment_plan(self):
        """The Garment Plan list was empty on a new Embroidery / Printing document: the field filters by company,
        and the company was taken from that same field (reported from a live database, 17 September 2026)."""
        draft = self.env['garment.embroidery.plan'].new({})
        self.assertEqual(draft.company_id, self.env.company,
                         "a new document already knows its company, so garment plans can be listed")
        allowed = self.env['garment.plan'].search([
            ('company_id', 'in', (self.env.company.id, False)), ('state', '!=', 'cancelled')])
        self.assertIn(self.plan, allowed, "and this order's plan is one of them")
        saved = self.env['garment.embroidery.plan'].create({'plan_id': self.plan.id, 'vendor_id': self.vendor.id})
        self.assertEqual(saved.company_id, self.plan.company_id, "once a plan is chosen the company follows it")

    def test_the_stage_is_optional(self):
        _order, plain_plan = self.confirmed_plan()
        self.assertFalse(plain_plan.embroidery_plan_ids, "no embroidery plan is created by default")
        self.assertEqual(plain_plan.embroidery_status, 'none',
                         "an order without embroidery work shows the stage as not started")
        self.assertEqual(self.plan.embroidery_status, 'planning',
                         "a draft embroidery plan puts the stage in Planning")

    def test_a_line_added_by_hand_must_name_its_order_line(self):
        """The Colour x Size table showed a blank row that could not be filled: colour and size come from the
        order line, and that field was not on screen (reported from a live database, 17 September 2026)."""
        with self.assertRaises(Exception):
            self.embroidery.write({'line_ids': [(0, 0, {'qty_planned': 100.0, 'rate': 0.30})]})
            self.env.flush_all()
        line = self.plan.line_ids[0]
        self.embroidery.write({'line_ids': [(0, 0, {'plan_line_id': line.id, 'qty_planned': 100.0, 'rate': 0.30})]})
        self.assertEqual(self.embroidery.line_ids.colour_value_id, line.colour_value_id,
                         "with the order line chosen, colour and size fill themselves")

    def test_lines_come_from_the_order_and_are_ordered_from_the_vendor(self):
        self.embroidery.action_generate_lines()
        lines = self.embroidery.line_ids
        self.assertEqual(len(lines), len(self.plan.line_ids), "one line per colour and size")
        self.assertAlmostEqual(self.embroidery.qty_planned, sum(self.plan.line_ids.mapped('qty_pcs')), places=2)
        lines.write({'rate': 0.35})

        with self.assertRaises(UserError):
            self.embroidery.action_create_po()      # not approved yet
        self.embroidery.action_approve()
        self.embroidery.action_create_po()
        order = self.embroidery.purchase_order_ids
        self.assertEqual(len(order), 1)
        self.assertEqual(order.partner_id, self.vendor)
        self.assertEqual(order.garment_plan_id, self.plan, "the vendor order carries the plan")
        self.assertEqual(order.project_id, self.plan.project_id, "and the order project, so the cost counts")
        self.assertEqual(len(order.order_line), len(lines))
        self.assertEqual(order.order_line[0].garment_embroidery_line_id, lines[0])
        self.assertAlmostEqual(sum(order.order_line.mapped('price_unit')) / len(lines), 0.35, places=2)

    def test_sent_received_rejected_and_the_plan_status(self):
        self.embroidery.action_generate_lines()
        self.embroidery.action_approve()
        lines = self.embroidery.line_ids
        for each in lines:
            each.write({'qty_sent': each.qty_planned, 'rate': 0.5})
        self.assertEqual(self.embroidery.state, 'sent', "sending pieces moves the plan on")
        self.assertEqual(self.plan.embroidery_status, 'progress')
        line = lines[0]
        line.write({'qty_received': line.qty_sent - 10.0, 'qty_rejected': 5.0, 'quality_result': 'pass'})
        self.assertAlmostEqual(line.qty_balance, 5.0, places=2, msg="5 pieces are still at the vendor")
        self.assertAlmostEqual(line.cost, line.qty_received * 0.5, places=2)
        self.assertEqual(self.embroidery.state, 'processing')
        line.qty_received = line.qty_sent - 5.0
        for each in lines - line:
            each.write({'qty_received': each.qty_sent})
        self.assertEqual(self.embroidery.state, 'received', "everything sent is accounted for")
        self.embroidery.action_done()
        self.assertEqual(self.plan.embroidery_status, 'done')

    def test_receive_all_fills_what_came_back(self):
        """Users typed Sent and Rejected but left Received at 0, so the balance stayed at the vendor
        (reported from a live database, 17 September 2026)."""
        self.embroidery.action_generate_lines()
        self.embroidery.line_ids.write({'rate': 0.30})
        self.embroidery.action_approve()
        for line in self.embroidery.line_ids:
            line.write({'qty_sent': line.qty_planned, 'qty_rejected': 2})
        self.assertTrue(self.embroidery.has_lines_to_receive, "the Receive All button is offered")
        self.assertEqual(self.embroidery.qty_received, 0.0)
        self.embroidery.action_receive_all()
        for line in self.embroidery.line_ids:
            self.assertEqual(line.qty_received, line.qty_sent - 2, "received = sent - rejected")
            self.assertTrue(line.actual_receipt_date, "with the date it came back")
        self.assertEqual(self.embroidery.qty_balance, 0.0, "nothing is left at the vendor")
        self.assertAlmostEqual(self.embroidery.cost_total, self.embroidery.qty_received * 0.30, places=2,
                               msg="you pay for the pieces that came back")
        self.assertEqual(self.embroidery.state, 'received')
        self.assertFalse(self.embroidery.has_lines_to_receive, "and the button disappears")

    def test_more_cannot_come_back_than_was_sent(self):
        self.embroidery.action_generate_lines()
        line = self.embroidery.line_ids[0]
        line.qty_sent = 50.0
        with self.assertRaises(ValidationError):
            line.qty_received = 60.0

    def test_the_plan_cannot_be_approved_empty(self):
        empty = self.env['garment.embroidery.plan'].create({'plan_id': self.plan.id, 'vendor_id': self.vendor.id})
        with self.assertRaises(UserError):
            empty.action_approve()
