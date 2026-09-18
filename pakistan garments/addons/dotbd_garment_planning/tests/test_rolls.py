from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestFabricRolls(GarmentCommon):
    """Roll register, roll QC and lot tracking (client blueprint 12, 20, 23, 24, 30, 79)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.quality = cls.env['garment.fabric.quality'].create({
            'name': 'Single Jersey 180', 'construction': '30s single jersey', 'yarn_count': '30/1',
            'gsm': 180.0, 'width_inch': 60.0, 'tolerance_gsm': 5.0, 'tolerance_width': 1.0,
        })
        cls.grey.product_tmpl_id.garment_fabric_quality_id = cls.quality
        _order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.fabric = cls.plan.fabric_plan_ids
        cls.fabric.write({'is_subcontracted': True, 'knitter_id': cls.knitter.id})

    def test_roll_register_is_opened_for_the_fabric_received(self):
        self.env.company.garment_roll_weight_kg = 25.0
        action = self.fabric.action_generate_rolls()
        self.assertEqual(action['res_model'], 'garment.fabric.roll')
        rolls = self.fabric.roll_ids
        expected = -(-self.fabric.fabric_requirement_kg // 25.0)
        self.assertEqual(len(rolls), expected, "one row per expected roll of 25 kg")
        self.assertEqual(set(rolls.mapped('stage')), {'grey'})
        self.assertEqual(rolls.mapped('product_id'), self.grey)
        self.assertEqual(self.fabric.roll_count, len(rolls))
        self.fabric.action_generate_rolls()
        self.assertEqual(len(self.fabric.roll_ids), len(rolls), "opening it again does not duplicate rolls")

    def test_roll_measurements_are_checked_against_the_fabric_quality(self):
        self.fabric.action_generate_rolls()
        roll = self.fabric.roll_ids[0]
        self.assertEqual(roll.fabric_quality_id, self.quality, "the quality master of the fabric is used")
        roll.write({'gsm': 182.0, 'width_inch': 60.5})
        self.assertTrue(roll.in_tolerance, "2 GSM off is inside the 5 GSM tolerance")
        roll.gsm = 200.0
        self.assertFalse(roll.in_tolerance, "20 GSM off is outside the tolerance")
        roll.action_fail()
        self.assertEqual(roll.result, 'fail')
        self.assertEqual(self.fabric.roll_rejected_kg, roll.net_kg)
        roll.action_pass()
        self.assertEqual(self.fabric.roll_passed_kg, roll.net_kg)
        with self.assertRaises(ValidationError):
            roll.net_kg = -1.0

    def test_rolls_are_approved_with_one_click_from_the_list(self):
        """Users measured the rolls but left Result on 'To Inspect', so dyeing stayed blocked and the message
        was confusing (reported from a live database, 17 September 2026)."""
        self.fabric.action_generate_rolls()
        rolls = self.fabric.roll_ids
        self.assertEqual(set(rolls.mapped('result')), {'pending'}, "a new roll is always to inspect")
        rolls[:-1].action_pass()          # the ✓ button of the list
        rolls[-1].action_fail()
        self.assertAlmostEqual(self.fabric.roll_passed_kg, sum(rolls[:-1].mapped('net_kg')), places=2)
        self.assertAlmostEqual(self.fabric.roll_rejected_kg, rolls[-1].net_kg, places=2)

    def test_dyeing_is_blocked_until_a_roll_is_approved(self):
        self.fabric.action_generate_rolls()
        dyeing = self.plan.dyeing_plan_ids[:1]
        dyeing.write({'dye_mill_id': self.dye_mill.id})
        for line in dyeing.line_ids:                      # the lab dip the dyeing plan asks for
            dip = self.env['garment.lab.dip'].create({
                'name': 'LD-%s' % line.colour_value_id.name, 'colour_value_id': line.colour_value_id.id,
                'dye_mill_id': self.dye_mill.id})
            dip.action_approve()
            line.lab_dip_id = dip
        dyeing.action_approve()
        with self.assertRaises(UserError) as error:
            dyeing._garment_create_dye_orders()
        self.assertIn('Grey Fabric Rolls', str(error.exception), "the message says where to go")
        self.fabric.roll_ids[0].action_pass()
        dyeing._garment_check_grey_approved()      # no longer raises

    def test_roll_numbers_are_unique_and_defects_can_be_listed(self):
        defect = self.env['garment.defect'].create({'name': 'Hole', 'category': 'fabric'})
        self.fabric.action_generate_rolls()
        roll = self.fabric.roll_ids[0]
        roll.defect_ids = defect
        self.assertEqual(roll.defect_ids, defect)
        with self.assertRaises(Exception):
            self.env['garment.fabric.roll'].create({
                'plan_id': self.plan.id, 'stage': 'grey', 'product_id': self.grey.id, 'roll_no': roll.roll_no,
            })
            self.env.flush_all()

    def test_dyeing_plan_keeps_its_own_dyed_rolls(self):
        dyeing = self.plan.dyeing_plan_ids[:1]
        dyeing.action_generate_rolls()
        rolls = dyeing.roll_ids
        self.assertTrue(rolls, "a roll register per colour of the dyeing plan")
        self.assertEqual(set(rolls.mapped('stage')), {'dyed'})
        self.assertTrue(all(r.colour_value_id for r in rolls), "every dyed roll carries its colour")
        self.assertFalse(rolls & self.fabric.roll_ids, "grey and dyed registers stay separate")

    def test_lot_tracking_can_be_switched_on_for_yarn_and_fabric(self):
        self.assertEqual(self.cotton.tracking, 'none')
        self.env.company.garment_lot_tracking = True
        self.assertEqual(self.cotton.tracking, 'lot', "yarn is received with a lot")
        self.assertEqual(self.grey.tracking, 'lot')
        self.assertEqual(self.dyed_black.tracking, 'lot')
        self.assertEqual(self.polo.product_variant_ids[0].tracking, 'none',
                         "garments keep their own setting")

    def test_fabric_purchase_order_shows_construction_gsm_and_width(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.knitter.id,
            'order_line': [(0, 0, {'product_id': self.grey.id, 'product_qty': 100.0})],
        })
        line = order.order_line
        self.assertEqual(line.garment_fabric_quality_id, self.quality)
        self.assertEqual(line.garment_construction, '30s single jersey')
        self.assertEqual(line.garment_gsm, 180.0)
        self.assertEqual(line.garment_width_inch, 60.0)
