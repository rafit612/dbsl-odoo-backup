# -*- coding: utf-8 -*-
"""Stock to Shopify per location (several warehouses, share, fixed rule,
only what changed, activation of an unstocked item), import from Shopify,
real-time job, fulfilment with tracking, tracking from Shopify, warehouse
by ZIP and by stock."""
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.dotbd_shopify_connector.tests.test_shopify_sync import FakeShopify
from odoo.addons.dotbd_shopify_connector.tools.shopify_api import ShopifyError

LOC_A, LOC_B = 'gid://shopify/Location/1', 'gid://shopify/Location/2'


class FakeStockShopify(FakeShopify):
    def __init__(self):
        super().__init__()
        self.unstocked = set()
        self.levels = {}
        self.fulfillment_orders = {}

    def paginate(self, query, path, variables=None, page_size=100, limit=None):
        if path == ['locations']:
            return iter([{'id': LOC_A, 'name': 'Main', 'isActive': True, 'fulfillsOnlineOrders': True},
                         {'id': LOC_B, 'name': 'Outlet', 'isActive': True, 'fulfillsOnlineOrders': False}])
        if path == ['location', 'inventoryLevels']:
            return iter(self.levels.get(variables['id'], []))
        return super().paginate(query, path, variables, page_size, limit)

    def query(self, query, variables=None):
        if 'returnReasonDefinitions' in query:
            return {'returnReasonDefinitions': {'nodes': [{'id': 'gid://shopify/ReturnReasonDefinition/7',
                                                           'handle': 'other-reason'}]}}
        if 'fulfillmentLineItems' in query:
            return {'order': {'fulfillments': [{'fulfillmentLineItems': {'nodes': [
                {'id': 'gid://shopify/FulfillmentLineItem/1', 'quantity': 2,
                 'lineItem': {'id': 'gid://shopify/LineItem/9'}}]}}]}}
        if 'fulfillmentOrders' in query:
            return {'order': {'fulfillmentOrders': {'nodes': self.fulfillment_orders.get(variables['id'], [])}}}
        return super().query(query, variables)

    def mutate(self, mutation, variables, key):
        if key == 'inventorySetQuantities':
            quantities = variables['input']['quantities']
            bad = [i for i, q in enumerate(quantities) if (q['inventoryItemId'], q['locationId']) in self.unstocked]
            if bad:
                raise ShopifyError('not stocked', errors=[{'field': ['input', 'quantities', str(i), 'locationId'],
                                                           'message': 'not stocked'} for i in bad])
        if key == 'inventoryActivate':
            self.unstocked.discard((variables['item'], variables['location']))
        self.calls.append((key, variables))
        if key in ('inventorySetQuantities', 'inventoryActivate', 'fulfillmentCreate'):
            return {}
        if key == 'returnCreate':
            return {'return': {'id': 'gid://shopify/Return/3', 'name': '#R3', 'status': 'OPEN'}}
        return super().mutate(mutation, variables, key)

    def sent(self):
        return [q for key, v in self.calls if key == 'inventorySetQuantities' for q in v['input']['quantities']]


@tagged('post_install', '-at_install')
class TestShopifyStock(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.store = cls.env['dotbd.shopify.store'].create({
            'name': 'Stock Store', 'shop_domain': 'stock-store', 'client_id': 'c', 'client_secret': 's'})
        cls.store.state = 'connected'
        cls.wh = cls.env['stock.warehouse'].search([('company_id', '=', cls.store.company_id.id)], limit=1)
        cls.wh2 = cls.env['stock.warehouse'].create({'name': 'Second WH', 'code': 'SHW2'})
        cls.product = cls.env['product.product'].create({'name': 'Stock Board', 'is_storable': True,
                                                         'type': 'consu'})
        cls.binding = cls.env['dotbd.shopify.binding'].bind(cls.store, cls.product, 'gid://shopify/ProductVariant/5')
        cls.binding.inventory_item_gid = 'gid://shopify/InventoryItem/5'

    def setUp(self):
        super().setUp()
        self.fake = FakeStockShopify()
        self.patch(type(self.store), '_client', lambda s: self.fake)
        self.store._load_locations()
        self.main = self.store.location_ids.filtered(lambda l: l.location_gid == LOC_A)

    def _qty(self, warehouse, qty):
        self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': self.product.id, 'location_id': warehouse.lot_stock_id.id,
            'inventory_quantity': qty}).action_apply_inventory()

    def test_locations_loaded_first_one_fed_by_main_warehouse(self):
        self.assertEqual(len(self.store.location_ids), 2)
        self.assertEqual(self.main.warehouse_ids, self.wh)
        self.assertTrue(self.main.sync_stock)
        self.assertFalse(self.store.location_ids.filtered(lambda l: l.location_gid == LOC_B).sync_stock)

    def test_two_warehouses_one_location_share_and_only_changes(self):
        self._qty(self.wh, 7)
        self._qty(self.wh2, 3)
        self.main.warehouse_ids = self.wh | self.wh2
        self.store._push_stock()
        self.assertEqual(self.fake.sent(), [{'inventoryItemId': 'gid://shopify/InventoryItem/5',
                                             'locationId': LOC_A, 'quantity': 10, 'changeFromQuantity': None}])
        self.assertTrue(self.fake.calls[0][1]['key'], 'an idempotency key per call')
        self.fake.calls.clear()
        self.store._push_stock(only_changed=True)
        self.assertEqual(self.fake.sent(), [], 'nothing changed')
        self.store.stock_percentage = 50
        self.store._push_stock(only_changed=True)
        self.assertEqual(self.fake.sent()[0]['quantity'], 5)

    def test_location_without_warehouse_never_sends_zero(self):
        self.main.warehouse_ids = False
        result = self.store._push_stock()
        self.assertEqual(self.fake.sent(), [])
        self.assertIn('Main', result['message'])

    def test_fixed_rule_and_activation(self):
        self.product.product_tmpl_id.write({'shopify_stock_rule': 'fixed', 'shopify_stock_value': 99})
        self.fake.unstocked.add(('gid://shopify/InventoryItem/5', LOC_A))
        self.store._push_stock()
        self.assertIn('inventoryActivate', [k for k, _v in self.fake.calls])
        self.assertEqual(self.fake.sent()[-1]['quantity'], 99)

    def test_movement_queues_one_job_with_the_product(self):
        Queue = self.env['dotbd.shopify.queue.line']
        self._qty(self.wh, 4)
        self._qty(self.wh, 6)
        lines = Queue.search([('store_id', '=', self.store.id), ('resource', '=', 'stock_push'),
                              ('state', '=', 'pending')])
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines.payload['product_ids'], [self.product.id])
        lines._process_one()
        self.assertEqual(self.fake.sent()[-1]['quantity'], 6)

    def test_import_stock_from_shopify(self):
        self.fake.levels[LOC_A] = [{'item': {'id': 'gid://shopify/InventoryItem/5'},
                                    'quantities': [{'name': 'available', 'quantity': 12}]}]
        self.store._import_stock()
        self.assertEqual(self.product.with_context(warehouse_id=self.wh.id).qty_available, 12)
        self.assertEqual(self.binding.pushed_levels[LOC_A], 12, 'not sent straight back')

    def _order(self, zip_code='73301'):
        order = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Ship To'}).id,
            'shopify_store_id': self.store.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 2,
                                   'shopify_line_gid': 'gid://shopify/LineItem/9'})]})
        self.env['dotbd.shopify.binding'].bind(self.store, order, 'gid://shopify/Order/%s' % order.id)
        return order

    def test_delivery_fulfils_on_shopify_with_tracking(self):
        self._qty(self.wh, 5)
        order = self._order()
        order.action_confirm()
        self.fake.fulfillment_orders['gid://shopify/Order/%s' % order.id] = [{
            'id': 'gid://shopify/FulfillmentOrder/1', 'status': 'OPEN', 'lineItems': {'nodes': [{
                'id': 'gid://shopify/FulfillmentOrderLineItem/1', 'remainingQuantity': 2,
                'lineItem': {'id': 'gid://shopify/LineItem/9'}}]}}]
        picking = order.picking_ids
        picking.shopify_tracking_ref = 'TRK-123'
        picking.move_ids.quantity = 2
        picking.move_ids.picked = True
        picking.button_validate()
        line = self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'order_fulfill')])
        line._process_one()
        key, variables = self.fake.calls[-1]
        self.assertEqual(key, 'fulfillmentCreate')
        self.assertEqual(variables['f']['trackingInfo']['number'], 'TRK-123')
        self.assertEqual(variables['f']['lineItemsByFulfillmentOrder'][0]['fulfillmentOrderLineItems'],
                         [{'id': 'gid://shopify/FulfillmentOrderLineItem/1', 'quantity': 2}])
        self.assertEqual(order.shopify_tracking_ref, 'TRK-123')

    def test_tracking_from_shopify_validates_delivery(self):
        self._qty(self.wh, 5)
        order = self._order()
        order.action_confirm()
        self.store.shopify_fulfilled_validates = True
        self.store._order_tracking(order, {'displayFulfillmentStatus': 'FULFILLED', 'fulfillments': [
            {'trackingInfo': [{'number': '1Z999', 'company': 'UPS'}]}]})
        self.assertEqual(order.shopify_tracking_ref, '1Z999')
        self.assertEqual(order.picking_ids.state, 'done')
        self.assertFalse(self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'order_fulfill')]),
                         'fulfilled on Shopify is not sent back')

    def test_warehouse_by_zip_and_by_stock(self):
        self.env['dotbd.shopify.warehouse.rule'].create({'store_id': self.store.id, 'zip_from': '90000',
                                                         'zip_to': '96199', 'warehouse_id': self.wh2.id})
        values = {'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 1})]}
        west = {'shippingAddress': {'zip': '94601', 'countryCodeV2': 'US'}}
        self.assertEqual(self.store._pick_warehouse(west, values), self.wh2)
        self.assertFalse(self.store._pick_warehouse({'shippingAddress': {'zip': '10001'}}, values))
        self._qty(self.wh, 3)
        self.store.warehouse_by_stock = True
        self.assertEqual(self.store._pick_warehouse({'shippingAddress': {'zip': '10001'}}, values), self.wh)
        rule = self.env['dotbd.shopify.warehouse.rule'].new({'zip_from': 'SW1', 'zip_to': 'SW9'})
        self.assertTrue(rule._matches(None, 'SW1A 1AA'))
        self.assertFalse(rule._matches(None, 'W1A 0AX'))

    def _delivered_order(self):
        self._qty(self.wh, 5)
        order = self._order()
        order.action_confirm()
        picking = order.picking_ids
        picking.move_ids.quantity = 2
        picking.move_ids.picked = True
        picking.with_context(shopify_from_store=True).button_validate()
        return order

    def test_shopify_return_becomes_odoo_return_once(self):
        order = self._delivered_order()
        node = {'returns': {'nodes': [{'id': 'gid://shopify/Return/1', 'name': '#R1', 'status': 'OPEN',
                                       'returnLineItems': {'nodes': [{'quantity': 1, 'fulfillmentLineItem': {
                                           'lineItem': {'id': 'gid://shopify/LineItem/9'}}}]}}]}}
        self.store._import_returns(order, node)
        self.store._import_returns(order, node)
        returns = order.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming')
        self.assertEqual(len(returns), 1)
        self.assertEqual(returns.move_ids.product_uom_qty, 1)

    def test_odoo_return_goes_to_shopify(self):
        order = self._delivered_order()
        delivery = order.picking_ids
        returned = self.store._make_return(delivery, {move: 2 for move in delivery.move_ids})
        returned.move_ids.quantity = 2
        returned.move_ids.picked = True
        returned.button_validate()
        job = self.env['dotbd.shopify.queue.line'].search([('resource', '=', 'return_export')])
        job._process_one()
        key, variables = self.fake.calls[-1]
        self.assertEqual(key, 'returnCreate')
        self.assertEqual(variables['input']['returnLineItems'][0]['fulfillmentLineItemId'],
                         'gid://shopify/FulfillmentLineItem/1')
        self.assertEqual(variables['input']['returnLineItems'][0]['quantity'], 2)
        self.assertEqual(variables['input']['returnLineItems'][0]['returnReasonDefinitionId'],
                         'gid://shopify/ReturnReasonDefinition/7')
