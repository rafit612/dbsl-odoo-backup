from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestCuttingDetail(GarmentCommon):
    """Marker, cut piece inventory, stage locations and issue/return variance (points 33, 34, 35, 51, 78)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()
        cls.cutting = cls.plan.cutting_plan_ids
        cls.cutting.action_approve()

    def test_every_stage_has_its_own_location(self):
        self.env.company._garment_apply_setup()
        Location = self.env['stock.location']
        for code in ('cutting', 'embroidery', 'sewing', 'finishing', 'packing', 'leftover', 'waste'):
            location = Location.search([('garment_stage_code', '=', code),
                                        ('company_id', '=', self.env.company.id)])
            self.assertEqual(len(location), 1, f"exactly one {code} location")
            self.assertEqual(location.usage, 'internal')
        before = Location.search_count([('garment_stage_code', '!=', False)])
        self.env.company._garment_apply_setup()
        self.assertEqual(Location.search_count([('garment_stage_code', '!=', False)]), before,
                         "running the setup again does not duplicate locations")

    def test_marker_gives_the_pieces_and_the_kg_per_piece(self):
        marker = self.env['garment.cutting.marker'].create({
            'name': 'MK-01', 'cutting_plan_id': self.cutting.id, 'colour_value_id': self.black.id,
            'marker_length_m': 6.5, 'layers': 40, 'fabric_kg': 120.0,
            'ratio_line_ids': [
                (0, 0, {'size_value_id': self.size_s.id, 'pieces': 1}),
                (0, 0, {'size_value_id': self.size_m.id, 'pieces': 2}),
                (0, 0, {'size_value_id': self.size_l.id, 'pieces': 1}),
            ],
        })
        self.assertEqual(marker.pieces_per_layer, 4)
        self.assertEqual(marker.total_pieces, 160, "4 pieces per layer x 40 layers")
        self.assertAlmostEqual(marker.kg_per_piece, 0.75, places=3)
        self.assertEqual(self.cutting.marker_count, 1)
        with self.assertRaises(ValidationError):
            marker.marker_efficiency = 140.0

    def test_cut_pieces_are_registered_in_the_cutting_location(self):
        self.env.company._garment_apply_setup()
        for line in self.cutting.line_ids:
            line.actual_cut_qty = line.planned_cut_qty
        self.cutting.action_generate_cut_pieces()
        bundles = self.cutting.cut_piece_ids
        self.assertTrue(bundles, "bundles of cut panels are created")
        cutting_location = self.env['stock.location'].search([
            ('garment_stage_code', '=', 'cutting'), ('company_id', '=', self.env.company.id)], limit=1)
        self.assertEqual(set(bundles.mapped('location_id')), {cutting_location})
        self.assertAlmostEqual(self.cutting.cut_piece_qty, sum(self.cutting.line_ids.mapped('actual_cut_qty')),
                               places=2, msg="every cut piece is in a bundle")
        before = len(bundles)
        self.cutting.action_generate_cut_pieces()
        self.assertEqual(len(self.cutting.cut_piece_ids), before, "bundles are not created twice")

        bundle = bundles[0]
        bundle.action_to_sewing()
        sewing = self.env['stock.location'].search([
            ('garment_stage_code', '=', 'sewing'), ('company_id', '=', self.env.company.id)], limit=1)
        self.assertEqual(bundle.state, 'sewing')
        self.assertEqual(bundle.location_id, sewing, "the bundle moved to the sewing floor")
        with self.assertRaises(ValidationError):
            bundle.qty_returned = bundle.qty_pieces + 1

    def test_a_marker_without_a_size_ratio_says_so(self):
        """Users added the marker in the list row, where the size ratio cannot be typed, and it cut 0 pieces
        (reported from a live database, 17 September 2026)."""
        marker = self.env['garment.cutting.marker'].create({
            'name': 'MK-02', 'cutting_plan_id': self.cutting.id, 'layers': 40, 'fabric_kg': 24.0})
        self.assertTrue(marker.ratio_missing, "the form warns instead of silently showing zero")
        self.assertEqual(marker.total_pieces, 0)
        marker.ratio_line_ids = [(0, 0, {'size_value_id': self.size_m.id, 'pieces': 2})]
        self.assertFalse(marker.ratio_missing)
        self.assertEqual(marker.total_pieces, 80)

    def test_the_reconciliation_balances_when_the_numbers_are_right(self):
        """The demonstration numbers: opening + received = available, and issued = consumed + wastage +
        rejection + returned."""
        for line in self.cutting.line_ids:
            line.write({'actual_cut_qty': line.so_qty + 2, 'kg_per_piece': 0.20,
                        'rejected_qty': 1 if line.size_value_id == self.size_m else 0})
        consumed = sum(l.good_qty * 0.20 for l in self.cutting.line_ids)
        rejection = sum(l.rejected_qty * 0.20 for l in self.cutting.line_ids)
        self.cutting.write({'opening_kg': 6.40, 'wastage_kg': 2.40, 'returned_kg': 1.60,
                            'issued_kg': consumed + rejection + 2.40 + 1.60})
        self.assertAlmostEqual(self.cutting.available_kg, 6.40 + self.cutting.received_kg, places=2)
        self.assertAlmostEqual(self.cutting.consumed_kg, consumed, places=2)
        self.assertAlmostEqual(self.cutting.variance_kg, 0.0, places=2,
                               msg="issued equals consumed + wastage + rejection + returned")
        self.assertAlmostEqual(
            self.cutting.remaining_kg,
            self.cutting.available_kg - consumed - 2.40 - rejection, places=2,
            msg="remaining = available - consumed - wastage - rejection; negative means fabric is missing")

    def test_issued_returned_and_wastage_variance(self):
        for line in self.cutting.line_ids:
            line.write({'actual_cut_qty': line.so_qty, 'kg_per_piece': 0.2})
        self.cutting.write({'issued_kg': 500.0, 'wastage_kg': 30.0, 'returned_kg': 20.0})
        expected = 500.0 - self.cutting.consumed_kg - 30.0 - self.cutting.rejection_kg - 20.0
        self.assertAlmostEqual(self.cutting.variance_kg, expected, places=2,
                               msg="issued must equal consumed + wastage + rejection + returned")
        self.env['garment.wastage.rule'].create({'process': 'cutting', 'percentage': 4.0})
        # the allowed % is stored when the plan is made, so a new rule reaches it when the plan is saved again
        self.cutting.modified(['cutting_date'])
        self.assertEqual(round(self.cutting.allowed_wastage_pct, 2), 4.0)
        self.assertAlmostEqual(self.cutting.expected_wastage_kg, 20.0, places=2, msg="4% of 500 kg issued")
        self.assertAlmostEqual(self.cutting.wastage_variance_kg, 10.0, places=2,
                               msg="30 kg wasted against 20 kg allowed")
