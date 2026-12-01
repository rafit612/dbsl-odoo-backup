# -*- coding: utf-8 -*-
"""Real-time stock push, push for selected products, excluded products,
importing the shop's stock into a warehouse, the stock of all companies,
choosing the warehouse by ZIP code and stock, and tracking numbers both ways."""
from odoo.tests.common import TransactionCase, tagged


class FakeWooClient:
    def __init__(self):
        self.calls, self.records = [], {}

    def get(self, path, params=None):
        return self.records.get(path)

    def get_all(self, path, params=None):
        items = self.records.get(path) or []
        include = (params or {}).get('include')
        if include:
            wanted = {int(i) for i in str(include).split(',')}
            items = [i for i in items if i['id'] in wanted]
        return items

    def post(self, path, payload, headers=None):
        self.calls.append(('POST', path, payload))
        return {'id': 1}

    def put(self, path, payload, headers=None):
        self.calls.append(('PUT', path, payload))
        return {'id': 1, 'status': payload.get('status')}


@tagged('post_install', '-at_install')
class TestWooStockOps(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dotbd.ecommerce.backend'].search([('state', '=', 'connected')]).write({'state': 'draft'})
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Stock Ops Shop', 'platform': 'woocommerce', 'location': 'http://s.example',
            'state': 'connected'})
        cls.company = cls.backend.company_id
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.Quant = cls.env['stock.quant']

    def setUp(self):
        super().setUp()
        self.client = FakeWooClient()
        self.patch(type(self.backend), '_get_woo_client', lambda b: self.client)

    def _product(self, name, qty=0, external_id=801, warehouse=None):
        product = self.env['product.product'].create({'name': name, 'type': 'consu', 'is_storable': True})
        if qty:
            self.Quant._update_available_quantity(product, (warehouse or self.warehouse).lot_stock_id, qty)
        self.env['dotbd.ecommerce.binding'].bind(self.backend, product.product_tmpl_id, external_id)
        return product

    def _batch_items(self):
        return [item for method, path, payload in self.client.calls
                if path == 'products/batch' for item in payload['update']]

    def _set_qty(self, product, qty, location=None):
        self.Quant.with_context(inventory_mode=True).create({
            'product_id': product.id, 'location_id': (location or self.warehouse.lot_stock_id).id,
            'inventory_quantity': qty}).action_apply_inventory()

    # ------------------------------------------------------------- real time --
    def test_a_stock_movement_queues_one_push_that_sends_the_change(self):
        product = self._product('Realtime Mug', qty=5)
        self.backend._woo_push_stock()          # what the shop shows now
        self.client.calls.clear()
        Queue = self.env['dotbd.ecommerce.queue.line']
        self._set_qty(product, 12)
        lines = Queue.search([('backend_id', '=', self.backend.id), ('resource', '=', 'stock_push'),
                              ('state', '=', 'pending')])
        self.assertEqual(len(lines), 1)
        self._set_qty(product, 13)
        self.assertEqual(len(Queue.search([('backend_id', '=', self.backend.id),
                                           ('resource', '=', 'stock_push'), ('state', '=', 'pending')])), 1,
                         'a second movement reuses the waiting job')
        lines._process_one()
        self.assertEqual(self._batch_items(), [{'id': 801, 'manage_stock': True, 'stock_quantity': 13}],
                         'only the changed product is sent')

    def test_realtime_can_be_switched_off(self):
        product = self._product('Quiet Mug', qty=5)
        self.backend.stock_realtime = False
        self._set_qty(product, 9)
        self.assertFalse(self.env['dotbd.ecommerce.queue.line'].search(
            [('backend_id', '=', self.backend.id), ('resource', '=', 'stock_push')]))

    def test_push_selected_products_only_and_never_excluded_ones(self):
        mug = self._product('Selected Mug', qty=3, external_id=811)
        cup = self._product('Other Cup', qty=4, external_id=812)
        self.backend._woo_push_stock(templates=mug.product_tmpl_id)
        self.assertEqual([i['id'] for i in self._batch_items()], [811])
        self.client.calls.clear()
        cup.product_tmpl_id.ecommerce_exclude = True
        self.backend._woo_push_stock()
        self.assertEqual([i['id'] for i in self._batch_items()], [811])
        self.client.calls.clear()
        (mug | cup).product_tmpl_id.action_ecommerce_push_stock()
        self.assertEqual([i['id'] for i in self._batch_items()], [811])

    # ------------------------------------------------------ nightly check --
    def test_nightly_check_corrects_only_what_differs_on_the_shop(self):
        mug = self._product('Drifted Mug', qty=5, external_id=841)
        cup = self._product('Steady Cup', qty=4, external_id=842)
        self.backend._woo_push_stock()
        self.client.calls.clear()
        # Someone set the mug to 3 in WordPress; the cup is still right.
        self.client.records['products'] = [{'id': 841, 'manage_stock': True, 'stock_quantity': 3},
                                           {'id': 842, 'manage_stock': True, 'stock_quantity': 4}]
        counters = self.backend._woo_reconcile_stock()
        self.assertEqual(self._batch_items(), [{'id': 841, 'manage_stock': True, 'stock_quantity': 5}])
        self.assertIn('1 of 2', counters['message'])
        self.client.calls.clear()
        self.client.records['products'][0]['stock_quantity'] = 5
        self.backend._woo_reconcile_stock()
        self.assertEqual(self._batch_items(), [], 'nothing to correct, nothing sent')
        self.assertTrue(self.env.ref('dotbd_wordpress_connector.ir_cron_ecommerce_reconcile_stock')
                        in self.backend._auto_sync_crons())

    # ---------------------------------------------------------- import stock --
    def test_import_stock_from_the_shop_into_a_warehouse(self):
        product = self._product('Imported Stock Mug', qty=2, external_id=821)
        self.client.records['products'] = [{'id': 821, 'manage_stock': True, 'stock_quantity': 7}]
        self.backend.stock_import_warehouse_id = self.warehouse
        self.backend.action_import_stock()
        self.assertEqual(product.with_context(warehouse_id=self.warehouse.id).qty_available, 7)
        binding = self.env['dotbd.ecommerce.binding'].search([('backend_id', '=', self.backend.id),
                                                              ('external_id', '=', '821')])
        self.assertEqual(binding.last_pushed_qty, 7, 'not sent straight back')
        self.assertFalse(self.env['dotbd.ecommerce.queue.line'].search(
            [('backend_id', '=', self.backend.id), ('resource', '=', 'stock_push')]))

    # ---------------------------------------------------------- all companies --
    def test_stock_of_all_companies(self):
        other = self.env['res.company'].create({'name': 'Second Stock Co'})
        other_wh = self.env['stock.warehouse'].sudo().search([('company_id', '=', other.id)], limit=1) \
            or self.env['stock.warehouse'].sudo().create({'name': 'Second WH', 'code': 'SCW', 'company_id': other.id})
        product = self._product('Group Mug', qty=3)
        self.Quant.sudo()._update_available_quantity(product, other_wh.lot_stock_id, 5)
        self.assertEqual(self.backend._woo_stock_quantity(product), 3)
        self.backend.stock_all_companies = True
        self.assertEqual(self.backend._woo_stock_quantity(product), 8)

    # -------------------------------------------------------- smart warehouse --
    def _order_remote(self, order_id, postcode, product_ext=831, qty=2):
        return {
            'id': order_id, 'number': str(order_id), 'status': 'processing', 'currency': 'USD',
            'customer_id': 0, 'payment_method': 'cod', 'total': '0', 'meta_data': [],
            'billing': {'first_name': 'Zip', 'last_name': 'Buyer', 'email': 'zip.%s@example.com' % order_id,
                        'country': 'US'},
            'shipping': {'first_name': 'Zip', 'last_name': 'Buyer', 'address_1': '1 Road', 'city': 'Town',
                         'postcode': postcode, 'country': 'US'},
            'line_items': [{'id': 1, 'product_id': product_ext, 'variation_id': 0, 'name': 'x',
                            'quantity': qty, 'total': '10'}],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': [],
        }

    def _import(self, remote):
        self.backend._woo_import_order_record(remote)
        return self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'sale.order', remote['id'])

    def test_warehouse_by_zip_range_and_by_stock(self):
        west = self.env['stock.warehouse'].create({'name': 'West WH', 'code': 'WWH', 'company_id': self.company.id})
        self._product('Zip Mug', qty=5, external_id=831)          # stock only in the main warehouse
        self.env['dotbd.ecommerce.warehouse.rule'].create({
            'backend_id': self.backend.id, 'zip_from': '90000', 'zip_to': '96199', 'warehouse_id': west.id})
        self.assertEqual(self._import(self._order_remote(9101, '94601')).warehouse_id, west)
        self.assertNotEqual(self._import(self._order_remote(9102, '10001')).warehouse_id, west)
        self.backend.warehouse_by_stock = True
        self.assertEqual(self._import(self._order_remote(9103, '94601')).warehouse_id, self.warehouse,
                         'west has none in stock: ship from the warehouse that has it')

    def test_alphanumeric_postcodes(self):
        rule = self.env['dotbd.ecommerce.warehouse.rule'].new({'zip_from': 'SW1', 'zip_to': 'SW9'})
        self.assertTrue(rule._matches(None, 'SW1A 1AA'))
        self.assertTrue(rule._matches(None, 'sw9 9zz'))
        self.assertFalse(rule._matches(None, 'W1A 0AX'))

    # ---------------------------------------------------------------- tracking --
    def test_tracking_number_from_the_shop_and_completed_validates(self):
        self._product('Tracked Mug', qty=5, external_id=831)
        order = self._import(self._order_remote(9201, '10001'))
        picking = order.picking_ids
        meta = [{'key': '_wc_shipment_tracking_items',
                 'value': [{'tracking_provider': 'ups', 'tracking_number': '1Z999AA10123456784'}]}]
        self._import(dict(self._order_remote(9201, '10001'), meta_data=meta))
        self.assertEqual(order.ecommerce_tracking_ref, '1Z999AA10123456784')
        if 'carrier_tracking_ref' in picking._fields:
            self.assertEqual(picking.carrier_tracking_ref, '1Z999AA10123456784')
        self.backend.shop_completed_validates = True
        self._import(dict(self._order_remote(9201, '10001'), meta_data=meta, status='completed'))
        self.assertEqual(picking.state, 'done')
        self.assertFalse(self.env['dotbd.ecommerce.queue.line'].search(
            [('resource', '=', 'order_status'), ('resource_id', '=', str(order.id))]),
            'completed on the shop is not sent back to the shop')

    def test_tracking_from_odoo_is_kept_on_the_order(self):
        self._product('Shipped Mug', qty=5, external_id=831)
        order = self._import(self._order_remote(9301, '10001'))
        picking = order.picking_ids
        if 'carrier_tracking_ref' not in picking._fields:
            return
        picking.carrier_tracking_ref = 'TRK-555'
        picking.move_ids.quantity = 2
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(order.ecommerce_tracking_ref, 'TRK-555')
        self.assertFalse(self.env['sale.order'].search(
            [('id', '=', order.id), ('ecommerce_tracking_ref', '=', False)]))
