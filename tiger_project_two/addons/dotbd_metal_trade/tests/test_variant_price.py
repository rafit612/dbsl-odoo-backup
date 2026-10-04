from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestVariantSellingPrice(MetalTradeCommon):
    """A price typed on one variant replaces its Sales Price and works out its extra price."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        attribute = cls.env['product.attribute'].create({
            'name': 'Thickness', 'create_variant': 'always',
            'value_ids': [Command.create({'name': '1.0 mm'}), Command.create({'name': '2.0 mm'})]})
        cls.template = cls.env['product.template'].create({
            'name': 'SS Sheet (variants)', 'type': 'consu', 'list_price': 100.0, 'uom_id': cls.kg.id,
            'categ_id': cls.category.id,
            'attribute_line_ids': [Command.create({
                'attribute_id': attribute.id, 'value_ids': [Command.set(attribute.value_ids.ids)]})]})
        thin, thick = cls.template.product_variant_ids.sorted('id')
        cls.thin, cls.thick = thin, thick
        # the old way: 2.0 mm carries a 15 extra price on its attribute value
        thick.product_template_attribute_value_ids.price_extra = 15.0

    def test_without_a_variant_price_nothing_changes(self):
        self.assertEqual((self.thin.lst_price, self.thin.price_extra), (100.0, 0.0))
        self.assertEqual((self.thick.lst_price, self.thick.price_extra), (115.0, 15.0))

    def test_variant_price_replaces_the_sales_price_and_works_out_the_extra(self):
        self.thick.mt_variant_price = 130.0
        self.assertEqual(self.thick.lst_price, 130.0)
        self.assertEqual(self.thick.price_extra, 30.0)  # no longer the 15 of the attribute value
        # the other variant and the template keep their own price
        self.assertEqual(self.thin.lst_price, 100.0)
        self.assertEqual(self.template.list_price, 100.0)

    def test_the_extra_follows_the_base_price_while_the_variant_price_stays(self):
        self.thick.mt_variant_price = 130.0
        self.template.list_price = 110.0
        self.assertEqual((self.thick.lst_price, self.thick.price_extra), (130.0, 20.0))
        self.assertEqual(self.thin.lst_price, 110.0)

    def test_clearing_the_variant_price_goes_back_to_the_attribute_extra(self):
        self.thick.mt_variant_price = 130.0
        self.thick.mt_variant_price = 0.0
        self.assertEqual((self.thick.lst_price, self.thick.price_extra), (115.0, 15.0))

    def test_quotation_line_and_pricelist_use_the_variant_price(self):
        self.thick.mt_variant_price = 130.0
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [Command.create({'product_id': self.thick.id, 'product_uom_qty': 10.0}),
                           Command.create({'product_id': self.thin.id, 'product_uom_qty': 10.0})]})
        thick_line, thin_line = order.order_line
        self.assertEqual((thick_line.price_unit, thin_line.price_unit), (130.0, 100.0))
        price = order.pricelist_id._get_product_price(self.thick, 1.0)
        self.assertEqual(price, 130.0)

    def test_typing_a_sales_price_edits_the_variant_price_not_the_template(self):
        self.thick.mt_variant_price = 130.0
        self.thick.lst_price = 140.0
        self.assertEqual(self.thick.mt_variant_price, 140.0)
        self.assertEqual(self.template.list_price, 100.0)
        self.assertEqual(self.thin.lst_price, 100.0)

    def test_a_negative_variant_price_is_refused(self):
        with self.assertRaises(ValidationError):
            self.thick.mt_variant_price = -1.0

    def test_variant_form_shows_the_price_and_the_extra(self):
        with Form(self.thick) as form:
            form.mt_variant_price = 125.0
        self.assertEqual((self.thick.lst_price, self.thick.price_extra), (125.0, 25.0))
        arch = self.env['product.product'].get_view(self.env.ref('product.product_normal_form_view').id)['arch']
        self.assertIn('mt_variant_price', arch)
        self.assertIn('price_extra', arch)
        list_arch = self.env['product.product'].get_view(self.env.ref('product.product_product_tree_view').id)['arch']
        self.assertIn('mt_variant_price', list_arch)
