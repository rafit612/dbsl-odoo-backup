# -*- coding: utf-8 -*-
"""Product export Odoo -> WooCommerce: create vs update, the payload sent,
refusing a variable product, and the binding-level publish/unpublish/
re-export actions. A fake WooCommerce client records calls instead of
making an HTTP request, same approach as dotbd_ecommerce_stock's tests.
"""
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


class FakeWooClient:
    def __init__(self, get_response=None):
        self.calls = []
        self._get_response = get_response or {}
        self._next_create_id = 5001

    def post(self, path, payload):
        self.calls.append(('POST', path, payload))
        response_id = self._next_create_id
        self._next_create_id += 1
        return {'id': response_id, 'sku': payload.get('sku')}

    def put(self, path, payload):
        self.calls.append(('PUT', path, payload))
        return {'id': int(path.rsplit('/', 1)[-1])}

    def get(self, path):
        self.calls.append(('GET', path, None))
        return self._get_response


@tagged('post_install', '-at_install')
class TestWooProductExport(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Export Test Shop',
            'platform': 'woocommerce',
            'location': 'http://localhost:8090',
            'state': 'connected',
        })

    def _install_fake_client(self, get_response=None):
        client = FakeWooClient(get_response=get_response)
        self.patch(type(self.backend), '_get_woo_client', lambda b: client)
        return client

    def _product(self, name='Export Widget', price=25.0):
        return self.env['product.template'].create({
            'name': name, 'type': 'consu', 'list_price': price,
            'default_code': 'EXPWIDGET',
        })

    # ------------------------------------------------------------- payload --
    def test_export_payload_has_the_basics(self):
        template = self._product()
        payload = self.backend._woo_export_payload(template, status='draft')
        self.assertEqual(payload['name'], 'Export Widget')
        self.assertEqual(payload['type'], 'simple')
        self.assertEqual(payload['status'], 'draft')
        self.assertEqual(payload['regular_price'], '25.00')
        self.assertEqual(payload['sku'], 'EXPWIDGET')

    def test_category_and_tags_are_sent_by_name(self):
        template = self._product()
        template.categ_id = self.env['product.category'].create({'name': 'Test Category'})
        tag = self.env['product.tag'].create({'name': 'Test Tag'})
        template.product_tag_ids = [(6, 0, [tag.id])]
        payload = self.backend._woo_export_payload(template)
        self.assertEqual(payload['categories'], [{'name': 'Test Category'}])
        self.assertEqual(payload['tags'], [{'name': 'Test Tag'}])

    # --------------------------------------------------------- create/update --
    def test_first_export_creates_and_binds(self):
        template = self._product()
        client = self._install_fake_client()
        binding = self.backend._woo_export_product(template, status='draft')

        self.assertEqual(binding.sync_direction, 'export')
        self.assertEqual(binding.model_name, 'product.template')
        self.assertEqual(binding.res_id, template.id)
        self.assertEqual(len(client.calls), 1)
        method, path, payload = client.calls[0]
        self.assertEqual((method, path), ('POST', 'products'))
        self.assertEqual(payload['status'], 'draft')

    def test_second_export_updates_the_same_binding(self):
        template = self._product()
        client = self._install_fake_client()
        first = self.backend._woo_export_product(template, status='draft')
        template.list_price = 30.0
        second = self.backend._woo_export_product(template, status='draft')

        self.assertEqual(first.id, second.id, "a re-export must reuse the binding, not create a second one")
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(client.calls[1][0], 'PUT')
        self.assertEqual(client.calls[1][1], 'products/%s' % first.external_id)
        self.assertEqual(client.calls[1][2]['regular_price'], '30.00')

    def test_variable_product_export_is_refused(self):
        template = self._product()
        attribute = self.env['product.attribute'].create({
            'name': 'Export Colour', 'create_variant': 'always'})
        value = self.env['product.attribute.value'].create(
            {'name': 'Blue', 'attribute_id': attribute.id})
        template.attribute_line_ids = [(0, 0, {
            'attribute_id': attribute.id, 'value_ids': [(6, 0, [value.id])],
        })]
        self._install_fake_client()
        with self.assertRaises(UserError):
            self.backend._woo_export_product(template)

    # --------------------------------------------------- binding actions -----
    def test_publish_and_unpublish_via_binding(self):
        template = self._product()
        client = self._install_fake_client()
        binding = self.backend._woo_export_product(template, status='draft')

        binding.action_publish()
        self.assertEqual(client.calls[-1][2]['status'], 'publish')

        binding.action_unpublish()
        self.assertEqual(client.calls[-1][2]['status'], 'draft')

    def test_export_now_preserves_the_shops_current_status(self):
        """A plain re-export (not an explicit publish/unpublish) must not
        silently unpublish a product the shop already has live."""
        template = self._product()
        client = self._install_fake_client(get_response={'status': 'publish'})
        binding = self.backend._woo_export_product(template, status='draft')

        binding.action_export_now()
        get_calls = [c for c in client.calls if c[0] == 'GET']
        self.assertEqual(len(get_calls), 1)
        self.assertEqual(client.calls[-1][2]['status'], 'publish')

    def test_binding_actions_refuse_wrong_kind_of_binding(self):
        partner = self.env['res.partner'].create({'name': 'Not a product'})
        binding = self.env['dotbd.ecommerce.binding'].bind(self.backend, partner, 42)
        with self.assertRaises(UserError):
            binding.action_publish()
