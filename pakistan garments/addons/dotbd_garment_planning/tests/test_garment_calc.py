from datetime import date

from odoo.tests import BaseCase, tagged

from odoo.addons.dotbd_garment_planning.models import garment_calc as calc


@tagged('post_install', '-at_install')
class TestGarmentCalc(BaseCase):

    def test_required_kg(self):
        self.assertAlmostEqual(calc.required_kg(2.5, 100), 250.0)
        self.assertAlmostEqual(calc.required_kg(2.5, 100, 80), 312.5)
        with self.assertRaises(ValueError):
            calc.required_kg(2.5, 100, 0)
        with self.assertRaises(ValueError):
            calc.required_kg(-1, 100)

    def test_bags_round_up(self):
        self.assertEqual(calc.units_needed(250, 25), 10)
        self.assertEqual(calc.units_needed(208.3, 25), 9)
        self.assertEqual(calc.units_needed(415.17, 25), 17)
        self.assertEqual(calc.units_needed(0.1 * 3 * 1000 / 12, 25), 1)
        self.assertEqual(calc.units_needed(100, 0), 0)
        self.assertEqual(calc.units_needed(0, 25), 0)

    def test_gross_up_and_markup(self):
        self.assertAlmostEqual(calc.gross_up(390, 8), 423.913, places=3)
        self.assertAlmostEqual(calc.gross_up(423.913, 3), 437.024, places=3)
        self.assertAlmostEqual(calc.gross_up(100, 10, 'markup'), 110.0)
        self.assertAlmostEqual(calc.gross_up(100, 0), 100.0)
        with self.assertRaises(ValueError):
            calc.gross_up(100, 100)
        with self.assertRaises(ValueError):
            calc.gross_up(100, -1)

    def test_tna_days(self):
        self.assertEqual(calc.tna_days(1000, 250), 4)
        self.assertEqual(calc.tna_days(1001, 250), 5)
        self.assertEqual(calc.tna_days(1000, 0), 0)
        self.assertEqual(calc.tna_days(0, 250), 0)

    def test_cutting_split(self):
        self.assertEqual(calc.cutting_split(200, 204, 0), {'good': 204, 'excess': 4, 'short': 0})
        self.assertEqual(calc.cutting_split(200, 204, 4), {'good': 200, 'excess': 0, 'short': 0})
        self.assertEqual(calc.cutting_split(200, 198, 3), {'good': 195, 'excess': 0, 'short': 5})
        with self.assertRaises(ValueError):
            calc.cutting_split(200, 10, 11)

    def test_accessory_methods(self):
        self.assertEqual(calc.accessory_qty('per_piece', 3, 1000), 3000)
        self.assertEqual(calc.accessory_qty('per_piece', 1, 1000, pack_size=20), 50)
        self.assertEqual(calc.accessory_qty('per_piece', 1, 1010, pack_size=20), 51)
        self.assertAlmostEqual(calc.accessory_qty('per_dozen', 2, 1000), 166.6667, places=4)
        self.assertEqual(calc.accessory_qty('per_dozen', 2, 1000, rounding='up'), 167)
        self.assertEqual(calc.accessory_qty('percentage', 2, 1000), 20)
        self.assertEqual(calc.accessory_qty('fixed', 5, 1000), 5)
        self.assertEqual(calc.accessory_qty('fixed', 5, 0), 0)
        self.assertEqual(calc.accessory_qty('per_order', 1, 10), 1)
        self.assertEqual(calc.accessory_qty('per_colour', 2, 1000, colour_count=2), 4)
        self.assertEqual(calc.accessory_qty('per_size', 1, 1000, size_count=3), 3)
        self.assertEqual(calc.accessory_qty('consumption', 120, 1000, pack_size=5000), 24)
        with self.assertRaises(ValueError):
            calc.accessory_qty('unknown', 1, 1)

    def test_delay_days(self):
        self.assertEqual(calc.delay_days(date(2026, 11, 19), date(2026, 11, 21)), 2)
        self.assertEqual(calc.delay_days(date(2026, 11, 19), date(2026, 11, 18)), 0)
        self.assertEqual(calc.delay_days(date(2026, 11, 19), None, date(2026, 11, 25)), 6)
        self.assertEqual(calc.delay_days(False, None, date(2026, 11, 25)), 0)
