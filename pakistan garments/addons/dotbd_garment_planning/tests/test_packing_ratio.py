from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestPackingRatio(GarmentCommon):
    """Client, 21 October: assorted cartons by a size and colour ratio, one weight for every carton,
    and a size and colour ratio packing list."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.carton_type = cls.env['garment.carton.type'].create({
            'name': 'Export 5-ply', 'length_cm': 60.0, 'width_cm': 40.0, 'height_cm': 30.0,
            'tare_weight_kg': 0.8, 'max_pieces': 90,
        })
        _order, cls.plan = cls.confirmed_plan()
        cls.packing = cls.env['garment.packing.plan'].create({
            'plan_id': cls.plan.id, 'carton_type_id': cls.carton_type.id, 'packing_method': 'ratio',
            'ratio_mix': 'mixed',     # every colour in one carton; One colour per carton is in test_requirements_27_october
        })
        cls.ratio = {(cls.black, cls.size_s): 10, (cls.black, cls.size_m): 20, (cls.black, cls.size_l): 20,
                     (cls.white, cls.size_s): 10, (cls.white, cls.size_m): 20, (cls.white, cls.size_l): 10}

    def _set_ratio(self):
        self.packing.action_load_ratio_lines()
        self.assertEqual(len(self.packing.ratio_line_ids), 6, "one row per colour and size of the order")
        for row in self.packing.ratio_line_ids:
            row.qty_pieces = self.ratio[(row.colour_value_id, row.size_value_id)]

    def test_ratio_cartons_hold_the_mix_and_the_rest_is_packed_solid(self):
        with self.assertRaises(UserError):
            self.packing.action_generate_cartons()          # no ratio typed yet
        self._set_ratio()
        self.assertEqual(self.packing.ratio_pieces, 90.0)
        self.assertEqual(self.packing.ratio_carton_count, 10)
        self.packing.action_generate_cartons()
        ratio_cartons = self.packing.carton_ids.filtered('from_ratio')
        self.assertEqual(len(ratio_cartons), 10)
        for carton in ratio_cartons:
            self.assertEqual(carton.qty_pieces, 90.0)
            self.assertEqual(len(carton.line_ids), 6, "every colour and size in every carton")
        solid = self.packing.carton_ids - ratio_cartons
        self.assertEqual(sorted(solid.mapped('qty_pieces')), [10.0, 90.0], "the 100 white L left over")
        self.assertAlmostEqual(self.packing.qty_packed, 1000.0, 2)
        self.assertFalse(ratio_cartons.filtered('ratio_edited'))

    def test_one_net_weight_for_all_cartons_and_one_carton_changed_by_hand(self):
        self._set_ratio()
        self.packing.carton_net_kg = 20.0
        self.packing.action_generate_cartons()
        self.assertEqual(set(self.packing.carton_ids.filtered('from_ratio').mapped('net_kg')), {20.0})
        part = self.packing.carton_ids.filtered(lambda c: c.qty_pieces == 10.0)
        self.assertAlmostEqual(part.net_kg, round(20.0 * 10 / 90, 3), 3, msg="a part carton gets its share by pieces")
        odd = self.packing.carton_ids[0]
        odd.net_kg = 18.5                                    # weighed on the scale
        self.packing.carton_net_kg = 21.0
        others = self.packing.carton_ids - odd
        self.assertEqual(set(others.filtered('from_ratio').mapped('net_kg')), {21.0},
                         "the common weight goes to every carton")
        self.assertAlmostEqual(part.net_kg, round(21.0 * 10 / 90, 3), 3)
        self.assertEqual(odd.net_kg, 18.5, "a carton weighed by hand keeps its weight")
        self.assertAlmostEqual(odd.gross_kg, 18.5 + 0.8, 3)

    def test_a_carton_changed_by_hand_keeps_its_contents_when_the_ratio_changes(self):
        self._set_ratio()
        self.packing.action_generate_cartons()
        cartons = self.packing.carton_ids.filtered('from_ratio')
        edited = cartons[0]
        action = edited.action_open_contents()
        self.assertEqual((action['res_model'], action['res_id'], action['target']),
                         ('garment.packing.carton', edited.id, 'new'), "the carton opens on its own")
        black_s = edited.line_ids.filtered(lambda l: (l.colour_value_id, l.size_value_id) == (self.black, self.size_s))
        black_s.qty_pieces = 12.0
        self.assertTrue(edited.ratio_edited)
        row = self.packing.ratio_line_ids.filtered(
            lambda r: (r.colour_value_id, r.size_value_id) == (self.black, self.size_m))
        row.qty_pieces = 15.0
        self.packing.action_apply_ratio()
        self.assertEqual(cartons[1].qty_pieces, 85.0, "the new ratio is in the other cartons")
        self.assertEqual(edited.qty_pieces, 92.0, "the carton changed by hand is left alone")
        self.assertFalse(cartons[1].ratio_edited)

    def test_ratio_packing_list_pdf(self):
        self._set_ratio()
        self.packing.carton_net_kg = 20.0
        self.packing.action_generate_cartons()
        data = self.packing._garment_ratio_report()
        self.assertEqual(data['ranges'][0]['from'], '0001')
        self.assertEqual(data['ranges'][0]['to'], '0010', "identical cartons make one range")
        self.assertEqual(data['ranges'][0]['count'], 10)
        self.assertEqual(len(data['ranges'][0]['rows']), 2, "one row per article and colour")
        black = [r for r in data['ranges'][0]['rows'] if r['colour'] == self.black.name][0]
        self.assertEqual(black['sizes'][self.size_m], 20.0)
        self.assertEqual(sum(r['total'] for r in data['summary']), 1000.0)
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_garment_planning.action_report_garment_packing_ratio', self.packing.ids)[0].decode()
        self.assertIn('SIZE & COLOUR RATIO', html)
        self.assertIn('0001 - 0010', html)
        action = self.packing.action_print_ratio_pdf()     # the button, like Packing List PDF
        self.assertIn(action['type'], ('ir.actions.report', 'ir.actions.act_window'))

    def test_carton_wise_packing_list(self):
        """Client, 21 October: every carton on its own row, article once, sizes as columns."""
        self._set_ratio()
        self.packing.carton_net_kg = 20.0
        self.packing.action_generate_cartons()
        data = self.packing._garment_carton_report()
        self.assertEqual(len(data['cartons']), len(self.packing.carton_ids), "one entry per carton, no ranges")
        first = data['cartons'][0]
        self.assertEqual(first['carton'].carton_no, '0001')
        self.assertEqual(len(first['rows']), 2, "one row per article and colour in the carton")
        self.assertEqual(sum(r['total'] for r in first['rows']), 90.0)
        self.assertEqual([s.name for s in data['sizes']], ['S', 'M', 'L'])
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_garment_planning.action_report_garment_packing_cartons', self.packing.ids)[0].decode()
        self.assertIn('CARTON-WISE', html)
        for carton in self.packing.carton_ids:
            self.assertIn('>%s<' % carton.carton_no, html, "every carton number is printed")
        action = self.packing.action_print_carton_pdf()
        self.assertIn(action['type'], ('ir.actions.report', 'ir.actions.act_window'))

    def test_all_packing_reports_in_excel(self):
        """Client, 22 October: the packing reports in Excel too, to adjust small things by hand."""
        import base64, io
        import openpyxl
        self._set_ratio()
        self.packing.carton_net_kg = 20.0
        self.packing.action_generate_cartons()
        action = self.packing.action_export_excel()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        attachment = self.env['ir.attachment'].browse(int(action['url'].split('/')[3].split('?')[0]))
        book = openpyxl.load_workbook(io.BytesIO(base64.b64decode(attachment.datas)))
        self.assertEqual(book.sheetnames, ['Packing List', 'Size & Colour Ratio', 'Carton-wise'])
        cells = [str(c.value) for row in book['Carton-wise'].iter_rows() for c in row if c.value is not None]
        for carton in self.packing.carton_ids:
            self.assertIn(carton.carton_no, cells, "every carton in the carton-wise sheet")
        self.assertTrue(any(v.startswith('=SUM(') for v in cells), "totals are formulas")
        ratio = [str(c.value) for row in book['Size & Colour Ratio'].iter_rows() for c in row if c.value is not None]
        self.assertIn('0001 - 0010', ratio)
