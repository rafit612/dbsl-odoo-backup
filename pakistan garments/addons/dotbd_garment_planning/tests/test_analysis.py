from ast import literal_eval

from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestAnalysisReports(GarmentCommon):
    """Production tracking, wastage analysis and vendor performance (points 58, 59, 61, 62, 63)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()

    def test_tracking_report_has_one_row_per_stage(self):
        self.env.flush_all()
        rows = self.env['garment.tracking.report'].search([('plan_id', '=', self.plan.id)])
        stages = rows.mapped('stage')
        for stage in ('yarn', 'fabric', 'dyeing', 'bom', 'cutting', 'embroidery', 'production',
                      'packing', 'delivery'):
            self.assertIn(stage, stages, f"the tracking sheet is missing the {stage} row")
        self.assertEqual(len(rows), 9, "nine stage rows per order")
        self.assertTrue(all(r.sale_order_id == self.plan.sale_order_id for r in rows))
        statuses = set(dict(self.env['garment.plan']._fields['yarn_status'].selection))
        self.assertTrue(all(r.status in statuses for r in rows))

    def test_wastage_report_compares_allowed_with_actual(self):
        fabric = self.plan.fabric_plan_ids
        fabric.write({'is_subcontracted': True, 'knitter_id': self.knitter.id, 'wastage_qty': 40.0})
        self.env.flush_all()        # the analysis is a SQL view: it reads what is written, not the cache
        rows = self.env['garment.wastage.report'].search([
            ('plan_id', '=', self.plan.id), ('process', '=', 'knitting')])
        self.assertTrue(rows, "knitting appears in the wastage analysis")
        row = rows[0]
        self.assertAlmostEqual(row.allowed_pct, 3.0, places=2, msg="the knitting loss of the formula")
        self.assertAlmostEqual(row.expected_kg, fabric.fabric_requirement_kg * 0.03, places=2)
        self.assertAlmostEqual(row.actual_kg, 40.0, places=2)
        self.assertAlmostEqual(row.variance_kg, row.actual_kg - row.expected_kg, places=2)

        cutting = self.plan.cutting_plan_ids
        cutting.write({'issued_kg': 200.0, 'wastage_kg': 12.0})
        self.formula.cutting_allowance_pct = 5.0
        cutting.modified(['cutting_date'])      # the plan picks up the new allowance when it is saved again
        self.env.flush_all()
        cut_rows = self.env['garment.wastage.report'].search([
            ('plan_id', '=', self.plan.id), ('process', '=', 'cutting')])
        self.assertAlmostEqual(cut_rows[0].expected_kg, 10.0, places=2, msg="5% of 200 kg issued")
        self.assertAlmostEqual(cut_rows[0].variance_kg, 2.0, places=2, msg="2 kg above the rule")

    def test_vendor_performance_counts_every_garment_purchase(self):
        fabric = self.plan.fabric_plan_ids
        fabric.action_submit()
        fabric.action_approve()
        orders = self.plan.purchase_order_ids
        self.env.flush_all()
        self.assertTrue(orders, "approving the yarn plan creates the purchases")
        rows = self.env['garment.vendor.performance'].search([('plan_id', '=', self.plan.id)])
        self.assertTrue(rows)
        self.assertEqual(set(rows.mapped('purchase_id')), set(orders))
        self.assertAlmostEqual(sum(rows.mapped('qty_ordered')),
                               sum(orders.order_line.mapped('product_qty')), places=2)
        self.assertEqual(sum(rows.mapped('line_count')), len(orders.order_line))
        self.assertTrue(all(r.qty_pending >= 0 for r in rows))

    def test_the_dashboard_action_opens_running_orders(self):
        action = self.env.ref('dotbd_garment_planning.action_garment_dashboard')
        plans = self.env['garment.plan'].search(literal_eval(action.domain))
        self.assertIn(self.plan, plans, "a running order is on the dashboard")
        self.assertIn('kanban', action.view_mode)
        self.assertIn('graph', action.view_mode)
