# -*- coding: utf-8 -*-
"""Several companies, each with its own WooCommerce shop: every shop works in
its own company, whichever company the user or the cron has active."""
from odoo.tests.common import TransactionCase, tagged


class FakeWooClient:
    def __init__(self, orders=None):
        self.orders, self.calls, self._next = orders or {}, [], 900

    def get(self, path, params=None):
        self.calls.append(('GET', path))
        return self.orders.get(path)

    def post(self, path, payload, headers=None):
        self.calls.append(('POST', path))
        self._next += 1
        return {'id': self._next, 'status': payload.get('status', 'draft')}

    def put(self, path, payload, headers=None):
        self.calls.append(('PUT', path))
        return {'id': int(path.rsplit('/', 1)[-1])}


@tagged('post_install', '-at_install')
class TestWooMultiCompany(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dotbd.ecommerce.backend'].search([('state', '=', 'connected')]).write({'state': 'draft'})
        cls.company_a = cls.env.company
        cls.company_b = cls.env['res.company'].create({'name': 'Green Leaf Ltd'})
        cls.env.user.company_ids |= cls.company_b
        Backend = cls.env['dotbd.ecommerce.backend']
        cls.shop_a = Backend.create({'name': 'Shop A', 'platform': 'woocommerce', 'state': 'connected',
                                     'location': 'http://a.example', 'company_id': cls.company_a.id})
        cls.shop_b = Backend.create({'name': 'Shop B', 'platform': 'woocommerce', 'state': 'connected',
                                     'location': 'http://b.example', 'company_id': cls.company_b.id})

    def test_actions_run_in_the_shops_company(self):
        seen = {}

        def spy(backend):
            seen[backend.name] = backend.env.company
            return {'record_count': 0, 'created_count': 0, 'updated_count': 0, 'skipped_count': 0}
        self.patch(type(self.shop_b), '_woo_import_orders', spy)
        self.assertEqual(self.env.company, self.company_a)
        self.shop_b.action_import_orders()
        self.assertEqual(seen['Shop B'], self.company_b, 'run in shop B\'s company, not the active one')

    def test_order_from_shop_b_lands_in_company_b(self):
        product = self.env['product.product'].create({'name': 'Leaf Pot', 'type': 'consu'})
        self.env['dotbd.ecommerce.binding'].bind(self.shop_b, product.product_tmpl_id, 501)
        client = FakeWooClient({'orders/7001': {
            'id': 7001, 'number': '7001', 'status': 'processing', 'currency': self.company_b.currency_id.name,
            'date_created_gmt': '2026-11-29T10:00:00', 'customer_id': 0,
            'billing': {'first_name': 'Leaf', 'last_name': 'Buyer', 'email': 'leaf@example.com'},
            'line_items': [{'product_id': 501, 'variation_id': 0, 'name': 'Leaf Pot', 'quantity': 1, 'total': '10.00'}],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': [], 'total': '10.00'}})
        self.patch(type(self.shop_b), '_get_woo_client', lambda b: client)
        line = self.env['dotbd.ecommerce.queue.line'].enqueue(self.shop_b, 'order.created', 'order', 7001, 'mc:7001')
        line._process_one()        # processed while company A is the active company
        self.assertEqual(line.state, 'done', line.error)
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(self.shop_b, 'sale.order', 7001)
        self.assertEqual(order.company_id, self.company_b)
        if 'warehouse_id' in order._fields:
            self.assertEqual(order.warehouse_id.company_id, self.company_b)

    def test_new_product_goes_only_to_its_companys_shops(self):
        Queue = self.env['dotbd.ecommerce.queue.line']
        a_product = self.env['product.template'].create({'name': 'Made in A', 'type': 'consu'})
        b_product = self.env['product.template'].with_company(self.company_b).create(
            {'name': 'Made in B', 'type': 'consu'})

        def shops(template):
            return Queue.search([('resource', '=', 'product_export'),
                                 ('resource_id', '=', str(template.id))]).backend_id
        self.assertEqual(shops(a_product), self.shop_a)
        self.assertEqual(shops(b_product), self.shop_b)

    def test_products_company_only_setting(self):
        remote = {'id': 8101, 'type': 'simple', 'name': 'B only', 'sku': 'BONLY', 'status': 'publish',
                  'regular_price': '3.00', 'categories': [], 'tags': [], 'images': []}
        self.shop_b.products_company_only = True
        self.shop_b._woo_import_product_record(remote)
        template = self.env['dotbd.ecommerce.binding'].find_odoo_record(self.shop_b, 'product.template', 8101)
        self.assertEqual(template.company_id, self.company_b)
