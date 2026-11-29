# -*- coding: utf-8 -*-
"""Odoo → shop without pressing a button: product create/update queued and
sent, never looping back from the shop; the shop being offline makes a job
wait (with back-off, no attempt limit) instead of failing; the manual
Export / Update / Delete buttons; order notes on the shop's order.
"""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.tests.common import TransactionCase, tagged

from ..tools.woocommerce_api import WooCommerceUnavailable


class FakeWooClient:
    def __init__(self):
        self.calls, self.down, self._next = [], False, 7001

    def _maybe_down(self, method, path):
        if self.down:
            raise WooCommerceUnavailable('%s %s failed: connection refused' % (method, path))

    def post(self, path, payload, headers=None):
        self._maybe_down('POST', path)
        self.calls.append(('POST', path, payload, headers))
        if path.endswith('/variations/batch'):
            created = []
            for item in payload.get('create') or []:
                self._next += 1
                created.append({'id': self._next, 'sku': item.get('sku')})
            return {'create': created, 'update': payload.get('update') or []}
        self._next += 1
        response = {'id': self._next, 'sku': payload.get('sku'), 'status': payload.get('status', 'publish')}
        if payload.get('images'):
            response['images'] = [{'id': 9900 + self._next, 'src': payload['images'][0]['src']}]
        return response

    def put(self, path, payload, headers=None):
        self._maybe_down('PUT', path)
        self.calls.append(('PUT', path, payload, headers))
        response = {'id': int(path.rsplit('/', 1)[-1]), 'status': payload.get('status', 'publish')}
        if payload.get('images'):
            response['images'] = [{'id': 9800, 'src': payload['images'][0]['src']}]
        return response

    def delete(self, path, params=None):
        self._maybe_down('DELETE', path)
        self.calls.append(('DELETE', path, None, None))
        return {'id': int(path.rsplit('/', 1)[-1]), 'status': 'trash'}

    def get(self, path, params=None):
        self.calls.append(('GET', path, params, None))
        return []


class AutoSyncCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Other connected shops in the database must not interfere.
        cls.env['dotbd.ecommerce.backend'].search([('state', '=', 'connected')]).write({'state': 'draft'})
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Auto Sync Shop', 'platform': 'woocommerce',
            'location': 'http://localhost:8090', 'state': 'connected',
        })
        cls.Queue = cls.env['dotbd.ecommerce.queue.line']

    def setUp(self):
        super().setUp()
        self.client = FakeWooClient()
        self.patch(type(self.backend), '_get_woo_client', lambda b: self.client)

    def _lines(self, resource='product_export', **extra):
        domain = [('backend_id', '=', self.backend.id), ('resource', '=', resource)]
        domain += [(k, '=', v) for k, v in extra.items()]
        return self.Queue.search(domain)

    def _product(self, **values):
        return self.env['product.template'].create(dict(
            {'name': 'Auto Lamp', 'list_price': 30.0, 'type': 'consu', 'default_code': 'LAMP-1'}, **values))

    def _run_queue(self):
        self.Queue._cron_process_queue()


@tagged('post_install', '-at_install')
class TestWooAutoSync(AutoSyncCase):

    # ------------------------------------------------------------ create --
    def test_new_sellable_product_is_queued_and_created_as_draft(self):
        template = self._product()
        line = self._lines(resource_id=str(template.id))
        self.assertEqual(len(line), 1)
        self._run_queue()
        self.assertEqual(line.state, 'done')
        method, path, payload, headers = self.client.calls[-1]
        self.assertEqual((method, path), ('POST', 'products'))
        self.assertEqual(payload['status'], 'draft', 'never published by accident')
        self.assertEqual(headers, {'X-DBSL-Auto': '1'}, 'lets the shop plugin apply its own setting')
        self.assertEqual(template.ecommerce_binding_count, 1)

    def test_not_created_when_switched_off_or_not_sellable(self):
        self.backend.auto_export_new_products = False
        self._product(name='Off')
        self.backend.auto_export_new_products = True
        self._product(name='Internal', sale_ok=False)
        self._product(name='Sellable')
        attribute = self.env['product.attribute'].create({'name': 'AutoSize'})
        value = self.env['product.attribute.value'].create({'name': 'S', 'attribute_id': attribute.id})
        self._product(name='Variable', attribute_line_ids=[(0, 0, {
            'attribute_id': attribute.id, 'value_ids': [(6, 0, value.ids)]})])
        names = self.env['product.template'].browse(
            [int(l.resource_id) for l in self._lines()]).mapped('name')
        self.assertEqual(sorted(names), ['Sellable', 'Variable'], 'variable products are sent too')

    def test_connector_service_products_are_never_exported(self):
        self.assertTrue(self.backend._woo_is_connector_product(
            self.backend.shipping_product_id.product_tmpl_id))

    # ------------------------------------------------------------ update --
    def test_change_on_a_bound_product_is_sent_without_touching_status(self):
        template = self._product()
        self._run_queue()
        self.client.calls.clear()
        template.write({'list_price': 35.0})
        template.write({'name': 'Auto Lamp XL'})      # two quick edits ...
        self.assertEqual(len(self._lines(state='pending')), 1, '... one job, latest values')
        self._run_queue()
        method, path, payload, _h = self.client.calls[-1]
        self.assertEqual(method, 'PUT')
        self.assertEqual(payload['regular_price'], '35.00')
        self.assertEqual(payload['name'], 'Auto Lamp XL')
        self.assertNotIn('status', payload, 'an edit never unpublishes a live product')

    def test_irrelevant_change_is_not_sent(self):
        template = self._product()
        self._run_queue()
        template.write({'barcode': '999000111'})
        self.assertFalse(self._lines(state='pending'))

    def test_archiving_hides_the_product_on_the_shop(self):
        template = self._product()
        self._run_queue()
        template.action_archive()
        self._run_queue()
        self.assertEqual(self.client.calls[-1][2]['status'], 'draft')

    def test_changes_coming_from_the_shop_are_never_sent_back(self):
        template = self._product()
        self._run_queue()
        template.with_context(ecommerce_from_shop=True).write({'name': 'Renamed on the shop'})
        self.assertFalse(self._lines(state='pending'))
        # The real import path carries that context by itself.
        self.backend._woo_import_product_record({
            'id': self.client._next, 'type': 'simple', 'name': 'Renamed on the shop 2',
            'sku': 'LAMP-1', 'status': 'publish', 'regular_price': '30.00',
            'categories': [], 'tags': [], 'images': [],
        })
        self.assertEqual(template.name, 'Renamed on the shop 2')
        self.assertFalse(self._lines(state='pending'), 'no loop: shop → Odoo → shop')

    def test_variable_product_on_the_shop_keeps_its_type(self):
        attribute = self.env['product.attribute'].create({'name': 'AutoColour'})
        value = self.env['product.attribute.value'].create({'name': 'Red', 'attribute_id': attribute.id})
        template = self._product(name='Shirt', attribute_line_ids=[(0, 0, {
            'attribute_id': attribute.id, 'value_ids': [(6, 0, value.ids)]})])
        self.env['dotbd.ecommerce.binding'].bind(self.backend, template, 8801)
        template.write({'description_sale': 'Now in organic cotton'})
        self._run_queue()
        method, path, payload, _h = [c for c in self.client.calls if c[0] == 'PUT'][-1]
        self.assertEqual((method, path), ('PUT', 'products/8801'))
        self.assertEqual(payload['type'], 'variable', 'a variable product must never become simple')
        self.assertNotIn('regular_price', payload)

    # ------------------------------------------------------ shop offline --
    def test_offline_shop_makes_the_job_wait_not_fail(self):
        self.client.down = True
        with freeze_time('2026-11-29 10:00:00'):
            template = self._product()
            line = self._lines(resource_id=str(template.id))
            for _ in range(6):                      # many tries while down
                line.next_attempt_at = False
                self._run_queue()
        self.assertEqual(line.state, 'pending', 'never failed because the shop was down')
        self.assertEqual(line.attempts, 0)
        self.assertEqual(line.waits, 6)
        self.assertIn('Shop unreachable', line.error)
        self.assertFalse(self.backend.activity_ids)

        # Back-off: not retried before its time ...
        with freeze_time('2026-11-29 10:00:10'):
            line.next_attempt_at = fields.Datetime.now() + timedelta(minutes=30)
            self.client.down = False
            self._run_queue()
            self.assertEqual(line.state, 'pending')
        # ... and sent once the shop is back and the time has come.
        with freeze_time('2026-11-29 10:31:00'):
            self._run_queue()
        self.assertEqual(line.state, 'done')
        self.assertEqual(self.client.calls[-1][1], 'products')

    def test_backoff_doubles_and_caps(self):
        self.client.down = True
        with freeze_time('2026-11-29 10:00:00'):
            template = self._product()
            line = self._lines(resource_id=str(template.id))
            delays = []
            for _ in range(9):
                line.next_attempt_at = False
                line._process_one()
                delays.append(round((line.next_attempt_at - fields.Datetime.now()).total_seconds() / 60))
        self.assertEqual(delays, [1, 2, 4, 8, 16, 32, 60, 60, 60])

    # ----------------------------------------------------------- buttons --
    def test_update_button_sends_now_or_queues_when_offline(self):
        template = self._product()
        self._run_queue()
        result = template.action_ecommerce_update()
        self.assertEqual(result['params']['type'], 'success')
        self.assertEqual(self.client.calls[-1][0], 'PUT')

        self.client.down = True
        result = template.action_ecommerce_update()
        self.assertEqual(result['params']['type'], 'warning')
        self.assertTrue(self._lines(state='pending', resource_id=str(template.id)))

    def test_delete_button_trashes_on_the_shop_and_unlinks(self):
        template = self._product()
        self._run_queue()
        external_id = template.ecommerce_binding_ids.external_id
        template.action_ecommerce_delete()
        self.assertEqual(self.client.calls[-1][:2], ('DELETE', 'products/%s' % external_id))
        self.assertEqual(template.ecommerce_binding_count, 0, 'Export to Shop is offered again')
        self.assertTrue(template.active, 'the product stays in Odoo')

    def test_delete_while_offline_is_queued(self):
        template = self._product()
        self._run_queue()
        external_id = template.ecommerce_binding_ids.external_id
        self.client.down = True
        template.action_ecommerce_delete()
        line = self._lines('product_delete', resource_id=external_id)
        self.assertEqual(len(line), 1)
        self.client.down = False
        self._run_queue()
        self.assertEqual(line.state, 'done')
        self.assertEqual(self.client.calls[-1][:2], ('DELETE', 'products/%s' % external_id))

    def test_trashed_product_is_not_imported_back(self):
        self.patch(type(self.client), 'get', lambda c, path, params=None: {
            'id': 99, 'type': 'simple', 'status': 'trash', 'name': 'Gone'})
        before = self.env['product.template'].with_context(active_test=False).search_count([])
        self.backend._woo_import_one_product(99)
        self.assertEqual(self.env['product.template'].with_context(active_test=False).search_count([]), before)

    def test_export_button_opens_the_wizard_for_this_product(self):
        template = self._product()
        action = template.action_ecommerce_export()
        self.assertEqual(action['res_model'], 'dotbd.ecommerce.product.export.wizard')
        self.assertEqual(action['context']['active_ids'], template.ids)

    # ------------------------------------------------------- order notes --
    def test_new_order_gets_a_note_on_the_shop(self):
        product = self._product(name='Note Mug', default_code='NOTE-1')
        self._run_queue()
        self.backend._woo_import_order_record({
            'id': 4401, 'number': '4401', 'status': 'processing', 'currency': 'USD',
            'date_created_gmt': '2026-11-29T10:00:00', 'customer_id': 0,
            'billing': {'first_name': 'Note', 'last_name': 'Buyer', 'email': 'note@example.com'},
            'line_items': [{'product_id': int(product.ecommerce_binding_ids.external_id),
                            'variation_id': 0, 'sku': 'NOTE-1', 'name': 'Note Mug',
                            'quantity': 1, 'total': '30.00'}],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': [], 'total': '30.00',
        })
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'sale.order', 4401)
        line = self._lines('order_note', resource_id=str(order.id)).filtered(
            lambda l: 'Received in Odoo' in l.payload['note'])
        self.assertEqual(len(line), 1)
        self.assertIn(order.name, line.payload['note'])
        self._run_queue()
        method, path, payload, _h = [c for c in self.client.calls if 'notes' in c[1]][-1]
        self.assertEqual(path, 'orders/4401/notes')
        self.assertFalse(payload['customer_note'], 'an internal note, not e-mailed to the customer')


@tagged('post_install', '-at_install')
class TestWooCatalogueBothWays(AutoSyncCase):
    """Variants, attributes and terms, images, publish status, deletion and
    the shop → Odoo setting — the parts of the catalogue that sync both ways."""

    def _variable(self):
        Attribute = self.env['product.attribute']
        colour = Attribute.create({'name': 'Both Colour'})
        size = Attribute.create({'name': 'Both Size'})
        red, blue = self.env['product.attribute.value'].create([
            {'name': 'Red', 'attribute_id': colour.id}, {'name': 'Blue', 'attribute_id': colour.id}])
        small = self.env['product.attribute.value'].create({'name': 'S', 'attribute_id': size.id})
        return self._product(name='Both Shirt', default_code=False, attribute_line_ids=[
            (0, 0, {'attribute_id': colour.id, 'value_ids': [(6, 0, (red | blue).ids)]}),
            (0, 0, {'attribute_id': size.id, 'value_ids': [(6, 0, small.ids)]}),
        ])

    def test_variable_product_goes_to_the_shop_with_attributes_terms_and_variations(self):
        template = self._variable()
        self._run_queue()
        paths = [(c[0], c[1]) for c in self.client.calls]
        self.assertIn(('POST', 'products/attributes'), paths, 'global attribute created')
        self.assertTrue(any(p[1].endswith('/terms') and p[0] == 'POST' for p in paths), 'terms created')
        product_call = next(c for c in self.client.calls if c[:2] == ('POST', 'products'))
        self.assertEqual(product_call[2]['type'], 'variable')
        self.assertEqual({a['options'] and len(a['options']) for a in product_call[2]['attributes']}, {1, 2})
        batch = next(c for c in self.client.calls if c[1].endswith('/variations/batch'))
        self.assertEqual(len(batch[2]['create']), 2)
        self.assertEqual(sum(template.product_variant_ids.mapped('ecommerce_binding_count')), 2)

        # A variant archived in Odoo is removed from the shop.
        template.product_variant_ids[0].action_archive()
        self._run_queue()
        batch = [c for c in self.client.calls if c[1].endswith('/variations/batch')][-1]
        self.assertEqual(len(batch[2]['delete']), 1)

    def test_image_is_sent_once_and_again_only_when_changed(self):
        png = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
        template = self._product(image_1920=png)
        self._run_queue()
        first = next(c for c in self.client.calls if c[:2] == ('POST', 'products'))
        self.assertIn('/dotbd_ecommerce/image/', first[2]['images'][0]['src'])
        template.write({'name': 'Renamed lamp'})
        self._run_queue()
        self.assertNotIn('images', self.client.calls[-1][2], 'unchanged image is not re-sent')
        binding = template.ecommerce_binding_ids
        self.assertTrue(binding.image_ref)
        # The signed URL serves the image; a wrong token does not.
        url = first[2]['images'][0]['src']
        token = url.rsplit('/', 1)[-1].split('.')[0]
        self.assertEqual(token, self.backend._woo_image_token(template.id, binding.image_checksum))

    def test_shop_setting_controls_new_products_from_the_shop(self):
        remote = {'id': 6101, 'type': 'simple', 'name': 'From shop', 'sku': 'SHOP-1',
                  'status': 'publish', 'regular_price': '9.00', 'categories': [], 'tags': [], 'images': []}
        self.backend.shop_product_sync = 'update'
        self.assertEqual(self.backend._woo_import_product_record(remote)[0], 'skipped')
        self.backend.shop_product_sync = 'off'
        self.assertEqual(self.backend._woo_import_product_record(remote)[0], 'skipped')
        self.assertEqual(self.backend.with_context(ecommerce_force_import=True)
                         ._woo_import_product_record(remote)[0], 'created', 'Import Products always imports')
        self.backend.shop_product_sync = 'create_update'
        self.assertEqual(self.backend._woo_import_product_record(dict(remote, name='Edited'))[0], 'updated')

    def test_status_is_tracked_and_publish_buttons_work(self):
        template = self._product()
        self._run_queue()
        self.assertEqual(template.ecommerce_shop_status, 'draft')
        template.action_ecommerce_publish()
        self.assertEqual(self.client.calls[-1][2]['status'], 'publish')
        self.assertEqual(template.ecommerce_shop_status, 'publish')
        template.action_ecommerce_unpublish()
        self.assertEqual(template.ecommerce_shop_status, 'draft')

    def test_deleted_on_the_shop_archives_in_odoo(self):
        template = self._product()
        self._run_queue()
        external_id = template.ecommerce_binding_ids.external_id
        self.patch(type(self.client), 'get', lambda c, path, params=None: {
            'id': int(external_id), 'type': 'simple', 'status': 'trash', 'name': 'Auto Lamp'})
        self.backend._woo_import_one_product(external_id)
        self.assertFalse(template.active)
        self.assertEqual(template.with_context(active_test=False).ecommerce_shop_status, 'trash')

    def test_shop_image_is_downloaded_and_only_again_when_it_changes(self):
        png = b'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
        downloads = []

        def fake_download(backend, url):
            downloads.append(url)
            return png        # base64 bytes, exactly what _woo_download_image returns
        self.patch(type(self.backend), '_woo_download_image', fake_download)
        remote = {'id': 6201, 'type': 'simple', 'name': 'Pictured', 'sku': 'PIC-1', 'status': 'publish',
                  'regular_price': '5.00', 'categories': [], 'tags': [],
                  'images': [{'id': 77, 'src': 'http://shop/img-77.png'}]}
        self.backend._woo_import_product_record(remote)
        template = self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'product.template', 6201)
        self.assertTrue(self.backend._image_checksum(template), 'image stored (Odoo 19 and 20 alike)')
        self.backend._woo_import_product_record(dict(remote, name='Pictured 2'))
        self.assertEqual(len(downloads), 1, 'same shop image: not downloaded again')
        self.backend._woo_import_product_record(dict(remote, images=[{'id': 78, 'src': 'http://shop/img-78.png'}]))
        self.assertEqual(len(downloads), 2, 'new shop image: downloaded')
        self.assertFalse(self._lines(state='pending', resource_id=str(template.id)),
                         'an image that came from the shop is not sent back')


    def test_html_escaped_names_from_wordpress(self):
        """WordPress returns term names HTML-escaped. Found live: a category
        "Home & Table" came back as "Home &amp; Table", was not matched, and
        creating it again failed with term_exists."""
        category = self.env['product.category'].create({'name': 'Home & Table'})
        self.patch(type(self.client), 'get', lambda c, path, params=None:
                   [{'id': 26, 'name': 'Home &amp; Table'}] if path == 'products/categories' else [])
        self.assertEqual(self.backend._woo_category_id(self.client, category), 26)
        # And the other way: an escaped shop category name is unescaped in Odoo.
        found = self.backend._woo_category({'categories': [{'id': 27, 'name': 'Bath &amp; Body'}]})
        self.assertEqual(found.name, 'Bath & Body')

    def test_existing_term_is_reused_when_wordpress_says_term_exists(self):
        from ..tools.woocommerce_api import WooCommerceError

        def refuse(c, path, payload, headers=None):
            raise WooCommerceError('POST %s -> HTTP 400: {"code":"term_exists","message":"exists",'
                                   '"data":{"status":400,"resource_id":31}}' % path, status=400)
        self.patch(type(self.client), 'post', refuse)
        self.assertEqual(self.backend._woo_create_term(self.client, 'products/categories', 'X'), {'id': 31})
