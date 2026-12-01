# -*- coding: utf-8 -*-
"""Stock and price push: quantity computation (mode, warehouse filter,
buffer, never negative), grouping bound products into WooCommerce's
products/batch vs products/<parent>/variations/batch calls, and the actual
payloads sent — using a fake WooCommerce client so no HTTP call is made.
"""
from odoo.tests.common import TransactionCase, tagged


class FakeWooClient:
    """Records every .post() call instead of making an HTTP request."""

    def __init__(self):
        self.calls = []

    def post(self, path, payload):
        self.calls.append((path, payload))
        return None


@tagged('post_install', '-at_install')
class TestWooStockPush(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Stock Test Shop',
            'platform': 'woocommerce',
            'location': 'http://localhost:8090',
        })
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.backend.company_id.id)], limit=1)

    def _install_fake_client(self):
        # Recordsets don't allow arbitrary instance attributes, so the fake
        # client is captured by the closure below rather than stored on the
        # record itself.
        client = FakeWooClient()
        self.patch(type(self.backend), '_get_woo_client', lambda b: client)
        return client

    def _simple_product(self, name, qty, list_price=50.0, external_id=701):
        product = self.env['product.product'].create({
            'name': name, 'type': 'consu', 'is_storable': True, 'list_price': list_price,
        })
        if qty:
            self.env['stock.quant']._update_available_quantity(
                product, self.warehouse.lot_stock_id, qty)
        self.env['dotbd.ecommerce.binding'].bind(
            self.backend, product.product_tmpl_id, external_id)
        return product

    # -------------------------------------------------------- quantity calc --
    def test_free_qty_never_goes_negative_after_buffer(self):
        product = self._simple_product('Widget', qty=2)
        self.backend.stock_buffer = 5
        qty = self.backend._woo_stock_quantity(product)
        self.assertEqual(qty, 0.0)

    def test_buffer_is_subtracted(self):
        product = self._simple_product('Widget', qty=10)
        self.backend.stock_buffer = 3
        qty = self.backend._woo_stock_quantity(product)
        self.assertEqual(qty, 7.0)

    def test_warehouse_filter_restricts_the_computed_quantity(self):
        other_warehouse = self.env['stock.warehouse'].create({
            'name': 'Other WH', 'code': 'OWH', 'company_id': self.backend.company_id.id,
        })
        product = self.env['product.product'].create(
            {'name': 'Multi-WH Widget', 'type': 'consu', 'is_storable': True})
        self.env['stock.quant']._update_available_quantity(
            product, self.warehouse.lot_stock_id, 4)
        self.env['stock.quant']._update_available_quantity(
            product, other_warehouse.lot_stock_id, 6)

        self.backend.stock_warehouse_ids = self.warehouse
        self.assertEqual(self.backend._woo_stock_quantity(product), 4.0)

        self.backend.stock_warehouse_ids = other_warehouse
        self.assertEqual(self.backend._woo_stock_quantity(product), 6.0)

        self.backend.stock_warehouse_ids = False
        self.assertEqual(self.backend._woo_stock_quantity(product), 10.0)

    # ------------------------------------------------------------ grouping --
    def test_simple_product_goes_through_products_batch(self):
        self._simple_product('Widget', qty=5, external_id=801)
        client = self._install_fake_client()
        self.backend._woo_push_stock()

        self.assertEqual(len(client.calls), 1)
        path, payload = client.calls[0]
        self.assertEqual(path, 'products/batch')
        self.assertEqual(payload['update'], [
            {'id': 801, 'manage_stock': True, 'stock_quantity': 5.0},
        ])

    def test_variation_goes_through_nested_variations_batch(self):
        template = self.env['product.template'].create({
            'name': 'Variant Widget', 'type': 'consu', 'is_storable': True,
        })
        attribute = self.env['product.attribute'].create({
            'name': 'Colour Stock Test', 'create_variant': 'always'})
        red = self.env['product.attribute.value'].create(
            {'name': 'Red', 'attribute_id': attribute.id})
        template.attribute_line_ids = [(0, 0, {
            'attribute_id': attribute.id, 'value_ids': [(6, 0, [red.id])],
        })]
        variant = template.product_variant_ids[:1]
        self.env['stock.quant']._update_available_quantity(
            variant, self.warehouse.lot_stock_id, 3)

        self.env['dotbd.ecommerce.binding'].bind(self.backend, template, 901)
        self.env['dotbd.ecommerce.binding'].bind(self.backend, variant, 9011)

        client = self._install_fake_client()
        self.backend._woo_push_stock()

        self.assertEqual(len(client.calls), 1)
        path, payload = client.calls[0]
        self.assertEqual(path, 'products/901/variations/batch')
        self.assertEqual(payload['update'], [
            {'id': 9011, 'manage_stock': True, 'stock_quantity': 3.0},
        ])

    def test_unbound_parent_skips_the_variation_push(self):
        """A variant bound without its parent template being bound has no
        WooCommerce parent id to nest the push under — it must be skipped,
        not sent to a made-up endpoint."""
        template = self.env['product.template'].create({'name': 'Orphan Widget', 'type': 'consu'})
        variant = template.product_variant_id
        self.env['dotbd.ecommerce.binding'].bind(self.backend, variant, 9099)

        client = self._install_fake_client()
        self.backend._woo_push_stock()
        self.assertEqual(client.calls, [])

    def test_batches_are_chunked_at_100(self):
        for i in range(150):
            self._simple_product('Widget %s' % i, qty=1, external_id=2000 + i)
        client = self._install_fake_client()
        self.backend._woo_push_stock()

        self.assertEqual(len(client.calls), 2)
        self.assertEqual(len(client.calls[0][1]['update']), 100)
        self.assertEqual(len(client.calls[1][1]['update']), 50)

    # -------------------------------------------------------------- prices --
    def test_price_push_uses_list_price_with_no_pricelist_configured(self):
        product = self._simple_product('Widget', qty=1, list_price=42.5, external_id=1001)
        client = self._install_fake_client()
        self.backend._woo_push_prices()

        path, payload = client.calls[0]
        self.assertEqual(path, 'products/batch')
        self.assertEqual(payload['update'], [
            {'id': 1001, 'regular_price': '42.50', 'sale_price': ''},
        ])

    def test_sale_price_only_sent_when_lower_than_regular(self):
        product = self._simple_product('Widget', qty=1, list_price=100.0, external_id=1002)
        higher_pricelist = self.env['product.pricelist'].create({
            'name': 'Higher (not a real sale)',
            'item_ids': [(0, 0, {
                'compute_price': 'fixed', 'fixed_price': 120.0,
                'applied_on': '3_global',
            })],
        })
        self.backend.price_sale_pricelist_id = higher_pricelist
        client = self._install_fake_client()
        self.backend._woo_push_prices()

        payload = client.calls[0][1]
        self.assertEqual(payload['update'][0]['sale_price'], '',
                          "a 'sale' price that isn't actually lower must not be sent")

    # ------------------------------------------------------- is_storable ----
    def test_catalogue_import_marks_products_storable(self):
        """Regression: since Odoo 17, `type='consu'` (set by the core module)
        no longer makes a product stock-tracked — `is_storable` does, and it
        defaults to False. Without this bridge's override of
        _woo_product_values, every imported product would have
        `free_qty`/`qty_available` stuck at 0 and a stock push would
        silently send zero for everything."""
        remote = {
            'id': 701, 'type': 'simple', 'name': 'Storable Test Widget',
            'sku': 'STORABLE-TEST', 'status': 'publish', 'regular_price': '10.00',
        }
        values = self.backend._woo_product_values(remote, template=None)
        self.assertTrue(values.get('is_storable'))
        template = self.env['product.template'].create(values)
        self.assertTrue(template.is_storable)

    def test_is_storable_fixed_on_re_import_too(self):
        """A product created before this bridge existed (or by any other
        path that forgot is_storable) must be corrected on its next sync,
        not just on first creation."""
        template = self.env['product.template'].create({
            'name': 'Pre-existing Widget', 'type': 'consu', 'is_storable': False,
        })
        remote = {
            'id': 702, 'type': 'simple', 'name': 'Pre-existing Widget',
            'sku': 'PREEXIST', 'status': 'publish', 'regular_price': '10.00',
        }
        values = self.backend._woo_product_values(remote, template=template)
        template.write(values)
        self.assertTrue(template.is_storable)


    # ------------------------------------------------------------ cron ----
    def test_cron_pushes_connected_shops_only(self):
        product = self.env['product.product'].create({
            'name': 'Cron Widget', 'is_storable': True, 'type': 'consu'})
        self.env['dotbd.ecommerce.binding'].bind(self.backend, product.product_tmpl_id, 7101)
        self.env['stock.quant']._update_available_quantity(
            product, self.warehouse.lot_stock_id, 7)
        client = self._install_fake_client()

        self.backend.state = 'draft'
        self.env['dotbd.ecommerce.backend']._cron_push_stock()
        self.assertEqual(client.calls, [], 'a shop that is not connected is never pushed')

        self.backend.state = 'connected'
        self.env['dotbd.ecommerce.backend']._cron_push_stock()
        pushed = [u for path, payload in client.calls for u in payload['update'] if u['id'] == 7101]
        self.assertEqual(pushed[0]['stock_quantity'], 7)

    def test_cron_survives_a_failing_shop(self):
        self.backend.state = 'connected'

        def boom(record):
            raise ConnectionError('shop down')
        self.patch(type(self.backend), '_woo_push_stock', boom)
        self.assertTrue(self.env['dotbd.ecommerce.backend']._cron_push_stock())

    def test_scheduled_push_sends_only_what_changed(self):
        quiet = self.env['product.product'].create({'name': 'Quiet', 'is_storable': True, 'type': 'consu'})
        busy = self.env['product.product'].create({'name': 'Busy', 'is_storable': True, 'type': 'consu'})
        self.env['dotbd.ecommerce.binding'].bind(self.backend, quiet.product_tmpl_id, 7201)
        self.env['dotbd.ecommerce.binding'].bind(self.backend, busy.product_tmpl_id, 7202)
        Quant = self.env['stock.quant']
        Quant._update_available_quantity(quiet, self.warehouse.lot_stock_id, 4)
        Quant._update_available_quantity(busy, self.warehouse.lot_stock_id, 9)
        self.backend.state = 'connected'
        client = self._install_fake_client()

        def sent_ids():
            return {u['id'] for _p, payload in client.calls for u in payload['update']} & {7201, 7202}

        self.env['dotbd.ecommerce.backend']._cron_push_stock()
        self.assertEqual(sent_ids(), {7201, 7202}, 'first push: everything')
        client.calls.clear()
        self.env['dotbd.ecommerce.backend']._cron_push_stock()
        self.assertEqual(sent_ids(), set(), 'nothing changed: nothing sent')
        Quant._update_available_quantity(busy, self.warehouse.lot_stock_id, -2)
        self.env.invalidate_all()  # a real cron run starts with fresh quantities
        self.env['dotbd.ecommerce.backend']._cron_push_stock()
        self.assertEqual(sent_ids(), {7202}, 'only the product whose stock moved')
        client.calls.clear()
        self.backend.action_push_stock()
        self.assertEqual(sent_ids(), {7201, 7202}, 'Push Stock Now still sends everything')

    def test_each_shop_counts_only_its_own_companys_stock(self):
        company_b = self.env['res.company'].create({'name': 'Stock B Ltd'})
        self.env.user.company_ids |= company_b
        warehouse_b = self.env['stock.warehouse'].search([('company_id', '=', company_b.id)], limit=1)
        product = self.env['product.product'].create({'name': 'Two Company Pot', 'is_storable': True,
                                                      'type': 'consu'})
        Quant = self.env['stock.quant'].sudo()
        Quant._update_available_quantity(product, self.warehouse.lot_stock_id, 7)
        Quant.with_company(company_b)._update_available_quantity(product, warehouse_b.lot_stock_id, 3)
        shop_b = self.env['dotbd.ecommerce.backend'].create({
            'name': 'Stock Shop B', 'platform': 'woocommerce', 'location': 'http://b.example',
            'company_id': company_b.id})
        self.env.invalidate_all()
        self.assertEqual(self.backend._woo_stock_quantity(product), 7)
        self.assertEqual(shop_b.with_company(company_b)._woo_stock_quantity(product), 3)

    def test_last_delivery_marks_the_shop_order_completed(self):
        Queue = self.env['dotbd.ecommerce.queue.line']
        product = self.env['product.product'].create({'name': 'Ship Me', 'is_storable': True, 'type': 'consu'})
        self.env['stock.quant']._update_available_quantity(product, self.warehouse.lot_stock_id, 5)
        partner = self.env['res.partner'].create({'name': 'Shipping Buyer'})
        order = self.env['sale.order'].create({
            'partner_id': partner.id, 'order_line': [(0, 0, {'product_id': product.id, 'product_uom_qty': 2})]})
        self.env['dotbd.ecommerce.binding'].bind(self.backend, order, 7701)
        order.action_confirm()
        picking = order.picking_ids
        picking.move_ids.quantity = 2
        if 'carrier_tracking_ref' in picking._fields:
            picking.carrier_tracking_ref = 'TRACK-123'
        picking.button_validate()
        line = Queue.search([('resource', '=', 'order_status'), ('resource_id', '=', str(order.id))])
        self.assertEqual(line.payload['status'], 'completed')
        self.assertTrue(line.payload['customer_note'], 'the customer is told')
        self.assertIn(picking.name, line.payload['note'])

    def test_shipped_status_can_be_left_alone(self):
        self.backend.shipped_status = 'none'
        Queue = self.env['dotbd.ecommerce.queue.line']
        product = self.env['product.product'].create({'name': 'Ship Me 2', 'is_storable': True, 'type': 'consu'})
        self.env['stock.quant']._update_available_quantity(product, self.warehouse.lot_stock_id, 5)
        order = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'B2'}).id,
            'order_line': [(0, 0, {'product_id': product.id, 'product_uom_qty': 1})]})
        self.env['dotbd.ecommerce.binding'].bind(self.backend, order, 7702)
        order.action_confirm()
        order.picking_ids.move_ids.quantity = 1
        order.picking_ids.button_validate()
        self.assertFalse(Queue.search([('resource', '=', 'order_status'), ('resource_id', '=', str(order.id))]))
        self.assertTrue(Queue.search([('resource', '=', 'order_note'), ('resource_id', '=', str(order.id))]))
