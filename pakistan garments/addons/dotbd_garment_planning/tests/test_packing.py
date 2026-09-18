from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestPacking(GarmentCommon):
    """Packing plan, carton numbering and the export packing list (points 48, 49, 50)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.carton_type = cls.env['garment.carton.type'].create({
            'name': 'Export 5-ply', 'length_cm': 60.0, 'width_cm': 40.0, 'height_cm': 30.0,
            'tare_weight_kg': 0.8, 'max_pieces': 60,
        })
        _order, cls.plan = cls.confirmed_plan()
        cls.packing = cls.env['garment.packing.plan'].create({
            'plan_id': cls.plan.id, 'carton_type_id': cls.carton_type.id,
        })

    def test_carton_type_gives_the_cbm(self):
        self.assertAlmostEqual(self.carton_type.cbm, 0.072, places=4, msg="60 x 40 x 30 cm is 0.072 CBM")

    def test_cartons_are_numbered_for_the_whole_order(self):
        with self.assertRaises(UserError):
            self.env['garment.packing.plan'].create({'plan_id': self.plan.id}).action_generate_cartons()
        self.packing.action_generate_cartons()
        cartons = self.packing.carton_ids
        self.assertTrue(cartons)
        self.assertAlmostEqual(self.packing.qty_packed, self.packing.qty_ordered, places=2,
                               msg="every ordered piece is in a carton")
        self.assertEqual(self.packing.qty_balance, 0.0)
        self.assertTrue(all(c.qty_pieces <= self.carton_type.max_pieces for c in cartons),
                        "no carton holds more than its maximum")
        self.assertEqual(len(set(cartons.mapped('carton_no'))), len(cartons), "carton numbers are unique")
        self.assertAlmostEqual(self.packing.cbm, len(cartons) * 0.072, places=3)
        before = len(cartons)
        self.packing.action_generate_cartons()
        self.assertEqual(len(self.packing.carton_ids), before, "numbering twice does not add cartons")

    def test_weights_can_be_estimated_from_the_garment_weight(self):
        """Typing the net weight of a dozen cartons by hand is the slowest part of the demonstration
        (asked from a live database, 18 September 2026)."""
        self.polo.product_variant_ids.weight = 0.20   # Odoo keeps the weight per colour/size variant
        self.packing.action_generate_cartons()
        self.assertTrue(self.packing.has_cartons_to_weigh)
        self.packing.action_estimate_weights()
        for carton in self.packing.carton_ids:
            self.assertAlmostEqual(carton.net_kg, carton.qty_pieces * 0.20, places=3,
                                   msg="net = pieces x the garment weight")
            self.assertAlmostEqual(carton.gross_kg, carton.net_kg + 0.8, places=3, msg="gross = net + the carton")
        self.assertAlmostEqual(self.packing.net_kg, self.packing.qty_packed * 0.20, places=2)
        self.assertFalse(self.packing.has_cartons_to_weigh, "the button disappears once they are weighed")

        # the plan's own weight answers for garments whose variants carry none
        self.polo.product_variant_ids.weight = 0.0
        other = self.env['garment.packing.plan'].create({
            'plan_id': self.plan.id, 'carton_type_id': self.carton_type.id, 'piece_weight_kg': 0.25,
        })
        other.action_generate_cartons()
        other.action_estimate_weights()
        self.assertAlmostEqual(other.net_kg, other.qty_packed * 0.25, places=2,
                               msg="one number on the plan weighs the whole shipment")

        # a carton weighed on the real scale is never overwritten
        first = self.packing.carton_ids[0]
        first.net_kg = 11.5
        self.packing.action_estimate_weights()
        self.assertEqual(first.net_kg, 11.5, "what the store weighed stays")

    def test_weights_drive_the_packing_list(self):
        self.packing.action_generate_cartons()
        with self.assertRaises(UserError):
            self.packing.action_packed()        # nothing weighed yet
        for carton in self.packing.carton_ids:
            carton.net_kg = 12.0
        self.assertAlmostEqual(self.packing.carton_ids[0].gross_kg, 12.8, places=2,
                               msg="gross = net + the empty carton")
        self.assertAlmostEqual(self.packing.net_kg, 12.0 * len(self.packing.carton_ids), places=2)
        self.assertAlmostEqual(self.packing.gross_kg, 12.8 * len(self.packing.carton_ids), places=2)
        self.packing.action_packed()
        self.assertEqual(self.packing.state, 'packed')
        self.assertEqual(self.plan.packing_status, 'done')
        with self.assertRaises(ValidationError):
            self.packing.carton_ids[0].gross_kg = 1.0      # below the net weight

    def test_the_packing_list_can_be_attached_to_the_delivery(self):
        self.packing.action_generate_cartons()
        delivery = self.plan.sale_order_id.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')[:1]
        if not delivery:
            self.skipTest("no delivery created for this order")
        delivery.garment_plan_id = self.plan
        self.packing.picking_id = delivery
        self.assertIn(self.packing, delivery.garment_packing_plan_ids,
                      "the delivery shows its packing list")

    def test_the_plan_cannot_be_approved_without_cartons(self):
        empty = self.env['garment.packing.plan'].create({'plan_id': self.plan.id})
        with self.assertRaises(UserError):
            empty.action_approve()
