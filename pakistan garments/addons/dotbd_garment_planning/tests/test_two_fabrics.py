from odoo import Command
from odoo.tests import tagged

from .common import GarmentCommon


@tagged('post_install', '-at_install')
class TestTwoFabrics(GarmentCommon):
    """DYE-04 / BOM-01: a polo with a main pique body and a secondary rib collar (same for every size)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Template = cls.env['product.template']
        cls.grey_rib = Template.create({
            'name': 'Grey Rib', 'garment_item_type': 'grey_fabric', 'uom_id': cls.uom_kg.id,
            'garment_yarn_composition_ids': [Command.create({'product_id': cls.cotton.id, 'share_pct': 100.0})],
        }).product_variant_id
        cls.rib_tmpl = Template.create({
            'name': 'Dyed Rib', 'garment_item_type': 'dyed_fabric', 'uom_id': cls.uom_kg.id,
            'garment_grey_fabric_id': cls.grey_rib.id,
            'attribute_line_ids': [Command.create({
                'attribute_id': cls.colour_attr.id, 'value_ids': [Command.set((cls.black | cls.white).ids)]})],
        })
        cls.rib_black = cls.rib_tmpl.product_variant_ids.filtered(
            lambda v: cls.black in v.product_template_attribute_value_ids.product_attribute_value_id)
        cls.env['garment.size.consumption'].create({
            'product_tmpl_id': cls.polo.id, 'fabric_tmpl_id': cls.rib_tmpl.id,
            'fabric_role': 'secondary', 'kg_per_piece': 0.05,
        })
        cls.order, cls.plan = cls.confirmed_plan()
        cls.plan.action_generate_stage_plans()

    def test_dyeing_lines_numbered_per_colour(self):
        lines = self.plan.dyeing_plan_ids.line_ids
        self.assertEqual(len(lines), 4)
        black = lines.filtered(lambda l: l.colour_value_id == self.black).sorted('fabric_seq')
        self.assertEqual(black.mapped('fabric_seq'), [1, 2])
        self.assertEqual(black.mapped('fabric_role'), ['main', 'secondary'])
        self.assertEqual(black[0].dyed_product_id, self.dyed_black)
        self.assertEqual(black[1].dyed_product_id, self.rib_black)
        self.assertAlmostEqual(black[1].required_kg, 500 * 0.05, places=4)
        self.assertEqual(black[1].grey_product_id, self.grey_rib)

    def test_one_fabric_plan_per_grey_fabric(self):
        plans = self.plan.fabric_plan_ids
        self.assertEqual(plans.grey_product_id, self.grey | self.grey_rib)
        rib = plans.filtered(lambda p: p.grey_product_id == self.grey_rib)
        self.assertAlmostEqual(rib.fabric_requirement_kg, 50.0 / 0.92, places=4)
        pique = plans.filtered(lambda p: p.grey_product_id == self.grey)
        self.assertAlmostEqual(pique.fabric_requirement_kg, 390.0 / 0.92, places=4)

    def test_final_bom_and_release_use_both_fabrics(self):
        final_bom = self.plan.final_bom_ids
        final_bom.action_generate_bom()
        rib_lines = final_bom.bom_id.bom_line_ids.filtered(lambda l: l.product_id.product_tmpl_id == self.rib_tmpl)
        self.assertEqual(len(rib_lines), 2, "one rib line per colour, no size split")
        final_bom.action_submit()
        final_bom.action_approve()
        final_bom.action_release()
        black_m = self.plan.production_ids.filtered(lambda p: p.product_id == self.polo_variant(self.black, self.size_m))
        rib = black_m.move_raw_ids.filtered(lambda m: m.product_id == self.rib_black)
        pique = black_m.move_raw_ids.filtered(lambda m: m.product_id == self.dyed_black)
        self.assertAlmostEqual(rib.product_uom_qty, 10.0, places=2)
        self.assertAlmostEqual(pique.product_uom_qty, 76.0, places=2)

    def test_cutting_kg_per_piece_sums_fabrics(self):
        line = self.plan.cutting_plan_ids.line_ids.filtered(
            lambda l: l.colour_value_id == self.black and l.size_value_id == self.size_m)
        self.assertAlmostEqual(line.kg_per_piece, 0.43, places=4)
