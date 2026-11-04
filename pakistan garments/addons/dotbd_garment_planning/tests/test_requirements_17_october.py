from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestRequirements17October(GarmentCommon):
    """Client requirements of 17 October: GSM on the order, several dye mills and recorded dyeing
    wastage, and cutting recorded in daily sessions."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.cutting = cls.plan.cutting_plan_ids
        cls.dyeing = cls.plan.dyeing_plan_ids
        cls.other_mill = cls.env['res.partner'].create({'name': 'Coastal Dye House', 'garment_vendor_role': 'dye_mill'})

    # ------------------------------------------------------------------
    # Requirement 3: cutting sessions
    # ------------------------------------------------------------------
    def test_cutting_is_recorded_in_daily_sessions(self):
        self.cutting.action_approve()
        action = self.cutting.action_new_session()
        session = self.env['garment.cutting.session'].browse(action['res_id'])
        self.assertTrue(session.name.startswith('CS/'), "a session number")
        self.assertEqual(session.state, 'open')
        self.assertEqual(len(session.line_ids), len(self.cutting.line_ids), "every colour and size to cut")
        with self.assertRaises(UserError):
            self.cutting.action_new_session()          # one open session at a time
        with self.assertRaises(UserError):
            self.cutting.action_complete()             # not while a session is open

        first = session.line_ids[0]
        target = first.cutting_line_id
        first.write({'actual_cut_qty': 60.0, 'rejected_qty': 2.0})
        self.assertEqual(first.good_qty, 58.0)
        self.assertEqual(first.to_cut_qty, target.so_qty)
        session.action_close()
        self.assertEqual(session.state, 'closed')
        self.assertEqual(target.actual_cut_qty, 60.0, "the day's pieces reach the cutting plan")
        self.assertEqual(target.rejected_qty, 2.0)
        self.assertEqual(self.cutting.state, 'started')
        with self.assertRaises(UserError):
            first.actual_cut_qty = 99.0                # a closed session is history

        session2 = self.env['garment.cutting.session'].browse(self.cutting.action_new_session()['res_id'])
        line2 = session2.line_ids.filtered(lambda l: l.cutting_line_id == target)
        self.assertEqual(line2.good_before_qty, 58.0, "the next day knows what was cut before")
        self.assertEqual(line2.to_cut_qty, max(target.so_qty - 58.0, 0.0))
        line2.write({'actual_cut_qty': 10.0})
        session2.action_close()
        self.assertEqual(target.actual_cut_qty, 70.0, "sessions add up")
        self.assertEqual(self.cutting.session_count, 2)

        session2.action_reopen()                       # a wrong figure: the manager reopens
        self.assertEqual(target.actual_cut_qty, 60.0, "reopening takes the session's pieces off again")
        session2.action_close()

        session.action_generate_cut_pieces()
        bundles = session.cut_piece_ids
        self.assertTrue(bundles)
        self.assertEqual(sum(bundles.mapped('qty_pieces')), 58.0, "bundles for the good pieces of that day")
        self.assertTrue(all(b.bundle_no.startswith(session.name.split('/')[-1]) for b in bundles))

    def test_a_cutter_can_run_a_session(self):
        self.cutting.action_approve()
        cutter = self.create_user('cutter', 'dotbd_garment_planning.group_garment_user')
        session = self.env['garment.cutting.session'].with_user(cutter).create({'cutting_plan_id': self.cutting.id})
        session.line_ids[:1].actual_cut_qty = 5.0
        session.action_close()
        self.assertEqual(session.state, 'closed')
        self.assertEqual(session.cutter_id, cutter)
        with self.assertRaises(UserError):
            session.action_reopen()                    # only a manager reopens

    def test_no_session_on_a_draft_cutting_plan(self):
        with self.assertRaises(UserError):
            self.cutting.action_new_session()

    # ------------------------------------------------------------------
    # Requirement 2: dyeing at several mills, recorded wastage, challans
    # ------------------------------------------------------------------
    def _approve_dyeing(self):
        self.dyeing.dye_mill_id = self.dye_mill
        for line in self.dyeing.line_ids:
            line.lab_dip_id = self.lab_dip_black if line.colour_value_id == self.black else self.lab_dip_white
        white = self.dyeing.line_ids.filtered(lambda l: l.colour_value_id == self.white)
        white.dye_mill_id = self.other_mill
        self.dyeing.action_approve()
        return white

    def test_colours_can_go_to_different_dye_mills(self):
        black = self.dyeing.line_ids.filtered(lambda l: l.colour_value_id == self.black)
        self.dyeing.dye_mill_id = self.dye_mill
        self.assertEqual(black.dye_mill_id, self.dye_mill, "the colour follows the plan's dye mill")
        white = self._approve_dyeing()
        self.assertEqual(black.dye_mill_id, self.dye_mill)
        self.dyeing.action_create_po()
        orders = self.dyeing.purchase_order_ids
        self.assertEqual(orders.partner_id, self.dye_mill | self.other_mill, "one order per dye mill")
        self.assertEqual(orders.filtered(lambda o: o.partner_id == self.other_mill).order_line.garment_dyeing_line_id,
                         white)
        self.assertEqual(white.bom_id.subcontractor_ids, self.other_mill)
        self.assertEqual(black.bom_id.subcontractor_ids, self.dye_mill)
        self.dyeing.dye_mill_id = self.other_mill
        self.assertEqual(black.dye_mill_id, self.dye_mill, "an ordered colour keeps its mill")

    def test_dyeing_wastage_can_be_entered(self):
        self._approve_dyeing()
        black = self.dyeing.line_ids.filtered(lambda l: l.colour_value_id == self.black)
        black.wastage_entered_kg = 7.5
        self.assertEqual(black.wastage_kg, 7.5, "the recorded wastage replaces the calculated one")
        self.assertEqual(self.dyeing.wastage_kg, 7.5)
        with self.assertRaises(Exception):
            black.wastage_entered_kg = -1.0

    def test_grey_goes_out_on_the_knitter_challan_and_comes_back_on_the_mill_challan(self):
        self._approve_dyeing()
        self.dyeing.action_create_po()
        order = self.dyeing.purchase_order_ids.filtered(lambda o: o.partner_id == self.dye_mill)
        self.env['stock.quant']._update_available_quantity(self.grey, self.stock_location, 500.0)
        order.button_confirm()
        knit_receipt = self.env['stock.picking'].create({
            'partner_id': self.knitter.id, 'picking_type_id': self.env.ref('stock.picking_type_in').id,
            'garment_challan_no': 'KN-4471'})
        resupply = order._garment_subcontract_productions().move_raw_ids.move_orig_ids.picking_id
        resupply.garment_source_picking_id = knit_receipt
        self.assertEqual(resupply.garment_challan_no, 'KN-4471', "the grey fabric travels on the knitter's challan")
        receipt = order.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming')
        receipt.garment_challan_no = 'DM-208'
        self.assertEqual(receipt.garment_challan_no, 'DM-208', "the dyed fabric comes back on the mill's own challan")

    # ------------------------------------------------------------------
    # Requirement 1: GSM
    # ------------------------------------------------------------------
    def test_gsm_goes_from_the_order_to_the_plan_and_the_reports(self):
        self.order.order_line.garment_gsm = 220.0
        self.assertEqual(set(self.plan.line_ids.mapped('gsm')), {220.0})
        Report = self.env['ir.actions.report']
        quotation = Report._render_qweb_html('sale.action_report_saleorder', self.order.ids)[0].decode()
        self.assertIn('th_garment_gsm', quotation)
        self.assertIn('220', quotation)
        plan_pdf = Report._render_qweb_html('dotbd_garment_planning.action_report_garment_plan', self.plan.ids)[0].decode()
        self.assertIn('GSM', plan_pdf)
        self.order.order_line.garment_gsm = 0.0
        quotation = Report._render_qweb_html('sale.action_report_saleorder', self.order.ids)[0].decode()
        self.assertNotIn('th_garment_gsm', quotation, "no GSM column on an order without GSM")
