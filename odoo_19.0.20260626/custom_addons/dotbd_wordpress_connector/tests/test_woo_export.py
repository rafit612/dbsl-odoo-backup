# -*- coding: utf-8 -*-
"""Product export Odoo -> WooCommerce: create vs update, the payload sent,
refusing a variable product, and the binding-level publish/unpublish/
re-export actions. A fake WooCommerce client records calls instead of
making an HTTP request, same approach as dotbd_wordpress_connector's tests.
"""
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


class FakeWooClient:
    def __init__(self, get_response=None, shop_categories=None):
        self.calls = []
        self._get_response = get_response or {}
        self._shop_categories = shop_categories or []
        self._next_create_id = 5001

    def post(self, path, payload, headers=None):
        self.calls.append(('POST', path, payload))
        self.headers = headers
        response_id = self._next_create_id
        self._next_create_id += 1
        return {'id': response_id, 'sku': payload.get('sku')}

    def put(self, path, payload, headers=None):
        self.calls.append(('PUT', path, payload))
        return {'id': int(path.rsplit('/', 1)[-1])}

    def get(self, path, params=None):
        self.calls.append(('GET', path, params))
        if path == 'products/categories':
            return self._shop_categories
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

    def _install_fake_client(self, get_response=None, shop_categories=None):
        client = FakeWooClient(get_response=get_response, shop_categories=shop_categories)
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

    def test_tags_are_sent_by_name(self):
        template = self._product()
        tag = self.env['product.tag'].create({'name': 'Test Tag'})
        template.product_tag_ids = [(6, 0, [tag.id])]
        payload = self.backend._woo_export_payload(template)
        self.assertEqual(payload['tags'], [{'name': 'Test Tag'}])

    def test_payload_preview_without_a_client_sends_no_category(self):
        """WooCommerce drops a name-only category, so a payload built
        without a client (no way to resolve the id) must not send one."""
        template = self._product()
        template.categ_id = self.env['product.category'].create({'name': 'Preview Category'})
        payload = self.backend._woo_export_payload(template)
        self.assertNotIn('categories', payload)

    def test_new_category_is_created_on_the_shop_and_sent_by_id(self):
        template = self._product()
        category = self.env['product.category'].create({'name': 'Garden Tools'})
        template.categ_id = category
        client = self._install_fake_client(shop_categories=[])
        self.backend._woo_export_product(template)

        self.assertEqual(client.calls[0][:2], ('GET', 'products/categories'))
        self.assertEqual(client.calls[1], ('POST', 'products/categories', {'name': 'Garden Tools'}))
        category_id = 5001
        method, path, payload = client.calls[2]
        self.assertEqual((method, path), ('POST', 'products'))
        self.assertEqual(payload['categories'], [{'id': category_id}])
        binding = self.env['dotbd.ecommerce.binding'].search([
            ('backend_id', '=', self.backend.id), ('model_name', '=', 'product.category'),
            ('res_id', '=', category.id)])
        self.assertEqual(binding.external_id, str(category_id))

    def test_existing_shop_category_is_matched_by_name_not_duplicated(self):
        template = self._product()
        template.categ_id = self.env['product.category'].create({'name': 'Garden Tools'})
        client = self._install_fake_client(shop_categories=[
            {'id': 41, 'name': 'Garden Tools Deluxe'}, {'id': 42, 'name': 'garden tools'}])
        self.backend._woo_export_product(template)

        self.assertFalse([c for c in client.calls if c[:2] == ('POST', 'products/categories')])
        self.assertEqual(client.calls[-1][2]['categories'], [{'id': 42}])

    def test_bound_category_is_not_looked_up_again(self):
        category = self.env['product.category'].create({'name': 'Kitchen'})
        first, second = self._product('Pan'), self._product('Pot')
        (first | second).categ_id = category
        client = self._install_fake_client(shop_categories=[{'id': 77, 'name': 'Kitchen'}])
        self.backend._woo_export_product(first)
        self.backend._woo_export_product(second)

        lookups = [c for c in client.calls if c[:2] == ('GET', 'products/categories')]
        self.assertEqual(len(lookups), 1)
        self.assertEqual(client.calls[-1][2]['categories'], [{'id': 77}])

    def test_backend_import_root_is_not_exported_as_a_category(self):
        root = self.env['product.category'].create({'name': 'Shop Imports'})
        self.backend.product_categ_id = root
        template = self._product()
        template.categ_id = root
        client = self._install_fake_client()
        self.backend._woo_export_product(template)
        self.assertEqual(len(client.calls), 1)
        self.assertNotIn('categories', client.calls[0][2])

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
        silently unpublish a product the shop already has live: an update
        simply sends no status, so the shop keeps its own."""
        template = self._product()
        client = self._install_fake_client(get_response={'status': 'publish'})
        binding = self.backend._woo_export_product(template, status='draft')

        binding.action_export_now()
        self.assertEqual(client.calls[-1][0], 'PUT')
        self.assertNotIn('status', client.calls[-1][2])

    def test_binding_actions_refuse_wrong_kind_of_binding(self):
        partner = self.env['res.partner'].create({'name': 'Not a product'})
        binding = self.env['dotbd.ecommerce.binding'].bind(self.backend, partner, 42)
        with self.assertRaises(UserError):
            binding.action_publish()


    # ------------------------------------------------------------- wizard --
    def test_wizard_preselects_the_only_connected_shop(self):
        Backend = self.env['dotbd.ecommerce.backend']
        others = Backend.search([('id', '!=', self.backend.id), ('state', '=', 'connected')])
        others.write({'state': 'draft'})
        wizard = self.env['dotbd.ecommerce.product.export.wizard'].create({})
        self.assertEqual(wizard.backend_id, self.backend)

    def test_wizard_leaves_shop_empty_when_there_are_several(self):
        self.env['dotbd.ecommerce.backend'].create({
            'name': 'Second Shop', 'platform': 'woocommerce',
            'location': 'http://localhost:8091', 'state': 'connected'})
        Wizard = self.env['dotbd.ecommerce.product.export.wizard']
        self.assertFalse(Wizard._default_backend())
