from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestRejection(GarmentCommon):
    """Rejected goods get a decision, and the decision moves stock (points 52 and 53)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company._garment_apply_setup()
        _order, cls.plan = cls.confirmed_plan()
        cls.defect = cls.env['garment.defect'].create({'name': 'Shade variation', 'category': 'dyeing'})

    def _rejection(self, **vals):
        return self.env['garment.rejection'].create(dict({
            'plan_id': self.plan.id, 'stage': 'grey', 'product_id': self.grey.id, 'qty': 25.0,
            'vendor_id': self.knitter.id, 'defect_ids': [(6, 0, self.defect.ids)],
            'location_id': self.stock_location.id,
        }, **vals))

    def test_a_rejection_needs_a_decision_before_it_closes(self):
        rejection = self._rejection()
        self.assertEqual(rejection.state, 'draft')
        with self.assertRaises(UserError):
            rejection.action_done()
        rejection.action_rework()
        self.assertEqual(rejection.decision, 'rework')
        self.assertEqual(rejection.state, 'decided')
        self.assertEqual(rejection.decided_by_id, self.env.user, "the decision is signed")
        self.assertTrue(rejection.decision_date)
        rejection.action_done()
        self.assertEqual(rejection.state, 'done')

    def test_scrapping_removes_the_goods_from_stock(self):
        self.env['stock.quant']._update_available_quantity(self.grey, self.stock_location, 100.0)
        rejection = self._rejection(qty=10.0)
        rejection.action_scrap()
        self.assertTrue(rejection.scrap_id, "a standard stock scrap is created")
        self.assertEqual(rejection.scrap_id.state, 'done', "and validated, so the value leaves stock")
        self.assertEqual(rejection.decision, 'scrap')

    def test_returning_to_the_supplier_creates_a_delivery(self):
        rejection = self._rejection()
        rejection.action_return_to_supplier()
        picking = rejection.picking_id
        self.assertTrue(picking)
        self.assertEqual(picking.partner_id, self.knitter)
        self.assertEqual(picking.move_ids.product_id, self.grey)
        self.assertEqual(picking.garment_plan_id, self.plan, "the return carries the plan")
        self.assertEqual(rejection.decision, 'return')

    def test_a_return_needs_a_supplier(self):
        rejection = self._rejection(vendor_id=False)
        with self.assertRaises(UserError):
            rejection.action_return_to_supplier()

    def test_quantities_must_be_positive(self):
        with self.assertRaises(ValidationError):
            self._rejection(qty=0.0)

    def test_quality_checks_can_be_passed_in_bulk_from_the_list(self):
        """Passing 12 inspections one dialog at a time is unusable in front of a client
        (asked from a live database, 17 September 2026)."""
        action = self.env.ref('dotbd_garment_planning.action_garment_quality_checks')
        self.assertEqual(action.res_model, 'quality.check')
        server_action = self.env.ref('dotbd_garment_planning.action_garment_quality_pass')
        self.assertEqual(server_action.binding_model_id.model, 'quality.check',
                         "the bulk action shows up in the list's Actions menu")
        self.assertIn('for check in records', server_action.code,
                      "it passes the checks one by one: do_pass() refuses a multi-record set")

        point = self.env['quality.point'].with_context(active_test=False).search([
            ('company_id', '=', self.env.company.id), ('garment_setup_code', '=', 'final_check')], limit=1)
        checks = self.env['quality.check'].create([{
            'point_id': point.id, 'product_id': self.polo.product_variant_ids[index].id,
            'team_id': point.team_id.id, 'company_id': self.env.company.id,
        } for index in range(3)])
        self.assertEqual(set(checks.mapped('quality_state')), {'none'})

        # exactly what "Actions → Pass selected checks" runs (quality_mrp_workorder makes do_pass singleton-only)
        for check in checks.filtered(lambda check: check.quality_state == 'none'):
            check.do_pass()
        self.assertEqual(set(checks.mapped('quality_state')), {'pass'})
        self.assertTrue(all(check.user_id == self.env.user and check.control_date for check in checks),
                        "each check records who passed it and when")

    def test_duplicate_checkpoints_are_healed_by_the_setup(self):
        """One client database ended up with the nine checkpoints three times (27 control points), from an
        older install whose operation types had been replaced. Running the setup must clean that up."""
        Point = self.env['quality.point'].with_context(active_test=False)
        original = Point.search([('company_id', '=', self.env.company.id), ('garment_setup_code', '=', 'yarn_receipt')])
        self.assertEqual(len(original), 1)
        copies = original.copy({'garment_setup_code': 'yarn_receipt'}) | original.copy({'garment_setup_code': 'yarn_receipt'})
        self.assertEqual(len(Point.search([('company_id', '=', self.env.company.id),
                                           ('garment_setup_code', '=', 'yarn_receipt')])), 3)
        self.env.company._garment_apply_setup()
        active = self.env['quality.point'].search([('company_id', '=', self.env.company.id),
                                                   ('garment_setup_code', '=', 'yarn_receipt')])
        self.assertEqual(len(active), 1, "only one checkpoint stays active")
        self.assertEqual(active, original, "the oldest one is kept, the copies are archived")
        self.assertFalse(any(copy.active for copy in copies.with_context(active_test=False)))

    def test_the_inspections_of_one_order_open_as_a_list(self):
        """Clicking through a dialog per check is unusable; the order has a smart button opening the list."""
        _order, plan = self.confirmed_plan()
        production = self.env['mrp.production'].create({
            'product_id': self.polo.product_variant_ids[0].id, 'product_qty': 10.0,
            'garment_plan_id': plan.id,
        })
        action = production.action_garment_quality_checks()
        self.assertEqual(action['res_model'], 'quality.check')
        self.assertEqual(action['view_mode'], 'list,form')
        self.assertEqual(action['views'][0][0],
                         self.env.ref('dotbd_garment_planning.quality_check_view_list_garment').id,
                         "it opens the list with the pass and fail buttons")

    def test_the_nine_quality_checkpoints_exist(self):
        codes = set(self.env['quality.point'].with_context(active_test=False).search([
            ('company_id', '=', self.env.company.id), ('garment_setup_code', '!=', False),
        ]).mapped('garment_setup_code'))
        for code in ('yarn_receipt', 'grey_receipt', 'dyed_receipt', 'cutting_check', 'embroidery_check',
                     'printing_check', 'sewing_check', 'final_check', 'packing_check'):
            self.assertIn(code, codes, f"{code} checkpoint is missing")
        before = self.env['quality.point'].search_count([('garment_setup_code', '!=', False)])
        self.env.company._garment_apply_setup()
        self.assertEqual(self.env['quality.point'].search_count([('garment_setup_code', '!=', False)]), before,
                         "the setup does not duplicate quality points")
