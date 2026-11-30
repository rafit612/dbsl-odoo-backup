# -*- coding: utf-8 -*-
"""WooCommerce catalogue import: variable-product attributes/variants,
categories, tags, and the image download's error handling.

No live shop or HTTP call is used — these exercise the pure mapping helpers
on `dotbd.ecommerce.backend` directly with fixture dicts, the same approach
as tests/test_woo_orders.py.
"""
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestWooCatalogueImport(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Catalogue Test Shop',
            'platform': 'woocommerce',
            'location': 'http://localhost:8090',
        })

    def _remote_variable_product(self, **overrides):
        remote = {
            'id': 601,
            'type': 'variable',
            'name': 'T-Shirt',
            'sku': 'TSHIRT',
            'status': 'publish',
            'regular_price': '20.00',
            'categories': [{'id': 11, 'name': 'Apparel', 'slug': 'apparel'}],
            'tags': [{'id': 21, 'name': 'summer'}],
            'attributes': [
                {
                    'id': 1, 'name': 'Size', 'variation': True,
                    'options': ['Small', 'Large'],
                },
                {
                    'id': 0, 'name': 'Care Instructions', 'variation': False,
                    'options': ['Hand wash'],
                },
            ],
            'images': [],
        }
        remote.update(overrides)
        return remote

    # ---------------------------------------------------------- attributes --
    def test_attribute_lines_built_on_first_import(self):
        remote = self._remote_variable_product()
        values = self.backend._woo_product_values(remote, template=None)
        template = self.env['product.template'].create(values)

        self.assertEqual(len(template.attribute_line_ids), 1)  # only the variation:true one
        line = template.attribute_line_ids
        self.assertEqual(line.attribute_id.name, 'Size')
        self.assertEqual(set(line.value_ids.mapped('name')), {'Small', 'Large'})
        # two attribute values, no other variation dimension -> 2 variants
        self.assertEqual(len(template.product_variant_ids), 2)

    def test_second_import_adds_missing_value_without_removing_existing(self):
        template = self.env['product.template'].create(
            self.backend._woo_product_values(self._remote_variable_product(), template=None))
        size_attr = self.env['product.attribute'].search([('name', '=', 'Size')])
        large_value = self.env['product.attribute.value'].search(
            [('attribute_id', '=', size_attr.id), ('name', '=', 'Large')])

        # A user has since customised the "Large" variant.
        large_variant = template.product_variant_ids.filtered(
            lambda p: large_value in p.product_template_attribute_value_ids.product_attribute_value_id)
        large_variant.default_code = 'TSHIRT-L-CUSTOM'

        # Re-import with a new option added ("Medium") — Small/Large must survive untouched.
        remote = self._remote_variable_product()
        remote['attributes'][0]['options'] = ['Small', 'Large', 'Medium']
        values = self.backend._woo_product_values(remote, template=template)
        template.write(values)

        self.assertEqual(
            set(template.attribute_line_ids.value_ids.mapped('name')),
            {'Small', 'Large', 'Medium'})
        self.assertEqual(large_variant.default_code, 'TSHIRT-L-CUSTOM',
                          "the existing variant's own data must survive a re-import")
        self.assertEqual(len(template.product_variant_ids), 3)

    def test_non_variation_attribute_is_not_used_to_generate_variants(self):
        remote = self._remote_variable_product()
        template = self.env['product.template'].create(
            self.backend._woo_product_values(remote, template=None))
        attribute_names = template.attribute_line_ids.attribute_id.mapped('name')
        self.assertNotIn('Care Instructions', attribute_names)

    # ----------------------------------------------------------- variations --
    def test_match_variation_finds_the_right_variant(self):
        template = self.env['product.template'].create(
            self.backend._woo_product_values(self._remote_variable_product(), template=None))
        variation = {'id': 6011, 'sku': 'TSHIRT-L',
                     'attributes': [{'name': 'Size', 'option': 'Large'}]}
        variant = self.backend._woo_match_variation(template, variation)
        self.assertTrue(variant)
        self.assertIn('Large', variant.product_template_attribute_value_ids.mapped('name'))

    def test_match_variation_returns_empty_when_nothing_fits(self):
        template = self.env['product.template'].create(
            self.backend._woo_product_values(self._remote_variable_product(), template=None))
        variation = {'id': 6099, 'attributes': [{'name': 'Size', 'option': 'Extra Large'}]}
        variant = self.backend._woo_match_variation(template, variation)
        self.assertFalse(variant)

    def test_variation_values_reads_sku_and_price(self):
        values = self.backend._woo_variation_values(
            {'sku': 'TSHIRT-S', 'regular_price': '18.50'})
        self.assertEqual(values['default_code'], 'TSHIRT-S')
        self.assertAlmostEqual(values['lst_price'], 18.5, places=2)

    # ------------------------------------------------------------- category --
    def test_category_created_under_backend_root_and_reused(self):
        remote = self._remote_variable_product()
        category = self.backend._woo_category(remote)
        self.assertEqual(category.name, 'Apparel')
        self.assertEqual(category.parent_id, self.backend.product_categ_id)

        same_category = self.backend._woo_category(remote)
        self.assertEqual(category, same_category, "a second import must not create a duplicate")

    def test_tags_created_and_reused(self):
        remote = self._remote_variable_product()
        tags = self.backend._woo_tags(remote)
        self.assertEqual(tags.mapped('name'), ['summer'])
        self.assertEqual(self.backend._woo_tags(remote), tags)

    # --------------------------------------------------------------- images --
    def test_download_image_never_raises_on_no_url(self):
        self.assertFalse(self.backend._woo_download_image(None))
        self.assertFalse(self.backend._woo_download_image(''))

    def test_download_image_never_raises_on_unreachable_url(self):
        # No network call ever reaches a real host here — this must return
        # False, not propagate a connection error into the product import.
        self.backend.timeout = 1
        result = self.backend._woo_download_image('http://127.0.0.1:9/no-such-image.jpg')
        self.assertFalse(result)

    # ------------------------------------------------- variation webhooks --
    def test_variation_webhook_imports_the_parent_not_a_new_product(self):
        """WooCommerce fires product.updated for each variation (a stock push
        touches every one). Found in a live test: each became a stray
        template "T-Shirt - Large". The parent must be imported instead."""
        parent = self._remote_variable_product()
        variations = [
            {'id': 611, 'type': 'variation', 'parent_id': 601, 'sku': 'TSHIRT-S',
             'regular_price': '20.00', 'attributes': [{'name': 'Size', 'option': 'Small'}]},
            {'id': 612, 'type': 'variation', 'parent_id': 601, 'sku': 'TSHIRT-L',
             'regular_price': '20.00', 'attributes': [{'name': 'Size', 'option': 'Large'}]},
        ]
        backend = self.backend

        class Client:
            def get(self, path, params=None):
                if path == 'products/601':
                    return parent
                if path == 'products/612':
                    return {**variations[1], 'name': 'T-Shirt - Large'}
                return None

            def get_all(self, path, params=None):
                return variations if path == 'products/601/variations' else []

        self.patch(type(backend), '_get_woo_client', lambda b: Client())
        templates_before = self.env['product.template'].search_count([])
        backend._woo_import_one_product(612)

        template = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            backend, 'product.template', 601)
        self.assertEqual(template.name, 'T-Shirt')
        self.assertEqual(self.env['product.template'].search_count([]), templates_before + 1)
        self.assertFalse(self.env['product.template'].search([('name', '=', 'T-Shirt - Large')]))
        large = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            backend, 'product.product', 612)
        self.assertEqual(large.default_code, 'TSHIRT-L')
        self.assertEqual(large.product_tmpl_id, template)
