from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestMasters(GarmentCommon):
    """Masters of the detailed blueprint: wastage rules, fabric quality, defects, styles, cartons."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Rule = cls.env['garment.wastage.rule']
        cls.formula.write({'knitting_loss_pct': 3.0, 'dyeing_loss_pct': 8.0, 'cutting_allowance_pct': 2.0})

    def _rule(self, process, percentage, **vals):
        return self.Rule.create(dict({'process': process, 'percentage': percentage}, **vals))

    def test_wastage_rule_falls_back_to_the_loss_formula(self):
        self.assertEqual(self.formula.garment_loss_pct('knitting'), 3.0)
        self.assertEqual(self.formula.garment_loss_pct('dyeing'), 8.0)
        self.assertEqual(self.formula.garment_loss_pct('cutting'), 2.0)

    def test_wastage_rule_wins_and_the_most_specific_rule_wins(self):
        self._rule('knitting', 4.0)
        self.assertEqual(self.formula.garment_loss_pct('knitting'), 4.0, "a general rule overrides the formula")
        fabric_type = self.env['garment.fabric.type'].create({'name': 'Interlock'})
        self._rule('knitting', 5.0, fabric_type_id=fabric_type.id)
        self.assertEqual(self.formula.garment_loss_pct('knitting', fabric_type=fabric_type), 5.0)
        self._rule('knitting', 6.5, partner_id=self.knitter.id)
        self.assertEqual(self.formula.garment_loss_pct('knitting', fabric_type=fabric_type, partner=self.knitter), 6.5,
                         "the vendor rule is the most specific")
        self.assertEqual(self.formula.garment_loss_pct('knitting', partner=self.dye_mill), 4.0,
                         "another vendor keeps the general rule")

    def test_wastage_rule_respects_its_dates(self):
        self._rule('dyeing', 12.0, date_from='2000-01-01', date_to='2000-12-31')
        self.assertEqual(self.formula.garment_loss_pct('dyeing'), 8.0, "an expired rule is ignored")
        self._rule('dyeing', 9.5, date_from='2000-01-01')
        self.assertEqual(self.formula.garment_loss_pct('dyeing'), 9.5)

    def test_wastage_rule_checks_the_percentage(self):
        with self.assertRaises(ValidationError):
            self._rule('cutting', 120.0)

    def test_knitting_rule_changes_the_yarn_requirement(self):
        _order, plan = self.confirmed_plan()
        plan.action_generate_stage_plans()
        fabric = plan.fabric_plan_ids
        fabric.write({'is_subcontracted': True, 'knitter_id': self.knitter.id})
        self.assertEqual(round(fabric.knitting_loss_pct, 2), 3.0)
        before = fabric.yarn_required_kg
        self._rule('knitting', 10.0, partner_id=self.knitter.id)
        # the loss used is stored on the plan, so the analysis keeps the rule that was agreed when the plan was
        # made; a new rule reaches an existing plan when the plan is saved again
        fabric.invalidate_recordset()
        self.assertEqual(round(fabric.knitting_loss_pct, 2), 3.0, "an existing plan keeps the rule it was planned with")
        fabric.modified(['knitter_id'])
        self.assertEqual(round(fabric.knitting_loss_pct, 2), 10.0, "after the plan is saved again, the knitter's own rule is used")
        self.assertEqual(fabric.yarn_required_kg, before,
                         "yarn lines already created keep their quantities until they are recalculated")
        fabric.action_generate_yarn_lines()
        self.assertGreater(fabric.yarn_required_kg, before, "after Recalculate, a bigger loss needs more yarn")

    def test_fabric_quality_tolerances(self):
        quality = self.env['garment.fabric.quality'].create({
            'name': '40s Single Jersey 180', 'gsm': 180.0, 'width_inch': 72.0,
            'tolerance_gsm': 5.0, 'tolerance_width': 1.0,
        })
        self.assertTrue(quality.garment_in_tolerance(gsm=183.0, width=72.5))
        self.assertFalse(quality.garment_in_tolerance(gsm=190.0, width=72.0), "GSM outside tolerance")
        self.assertFalse(quality.garment_in_tolerance(gsm=180.0, width=69.0), "width outside tolerance")

    def test_carton_type_cbm(self):
        carton = self.env['garment.carton.type'].create({
            'name': 'Export 5-ply', 'length_cm': 60.0, 'width_cm': 40.0, 'height_cm': 30.0, 'max_pieces': 20,
        })
        self.assertAlmostEqual(carton.cbm, 0.072, places=4)

    def test_style_season_and_brand_reach_the_plan(self):
        season = self.env['garment.season'].create({'name': 'Summer 2027'})
        brand = self.env['garment.brand'].create({'name': 'ABC Brand', 'partner_id': self.customer.id})
        style = self.env['garment.style'].create({
            'name': 'Polo PS-101', 'code': 'PS-101', 'season_id': season.id, 'brand_id': brand.id})
        self.polo.garment_style_id = style
        _order, plan = self.confirmed_plan()
        self.assertEqual(plan.style_id, style)
        self.assertEqual(plan.season_id, season)
        self.assertEqual(plan.brand_id, brand)
        self.assertEqual(plan.customer_po, plan.sale_order_id.client_order_ref)

    def test_defect_master(self):
        defect = self.env['garment.defect'].create({'name': 'Shade Variation', 'category': 'dyeing', 'is_critical': True})
        self.assertEqual(defect.category, 'dyeing')
        with self.assertRaises(Exception):
            self.env['garment.defect'].create({'name': 'Shade Variation', 'category': 'dyeing'})
