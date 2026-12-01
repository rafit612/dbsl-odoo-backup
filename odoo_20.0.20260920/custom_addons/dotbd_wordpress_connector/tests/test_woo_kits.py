# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


class FakeWooClient:
    def __init__(self):
        self.calls = []

    def post(self, path, payload, headers=None):
        self.calls.append((path, payload))
        return {'id': 4400, 'status': payload.get('status', 'draft')}

    def put(self, path, payload, headers=None):
        self.calls.append((path, payload))
        return {'id': 4400}

    def get(self, path, params=None):
        return []


@tagged('post_install', '-at_install')
class TestWooKits(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dotbd.ecommerce.backend'].search([('state', '=', 'connected')]).write({'state': 'draft'})
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Kit Shop', 'platform': 'woocommerce', 'location': 'http://kit.example', 'state': 'connected'})
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        Product = cls.env['product.product']
        cls.mug = Product.create({'name': 'Kit Mug', 'is_storable': True, 'type': 'consu'})
        cls.coaster = Product.create({'name': 'Kit Coaster', 'is_storable': True, 'type': 'consu'})
        cls.kit = Product.create({'name': 'Gift Box (2 mugs + 4 coasters)', 'type': 'consu'})
        cls.env['mrp.bom'].create({
            'product_tmpl_id': cls.kit.product_tmpl_id.id, 'type': 'phantom', 'product_qty': 1,
            'bom_line_ids': [(0, 0, {'product_id': cls.mug.id, 'product_qty': 2}),
                             (0, 0, {'product_id': cls.coaster.id, 'product_qty': 4})]})
        Quant = cls.env['stock.quant']
        Quant._update_available_quantity(cls.mug, cls.warehouse.lot_stock_id, 10)
        Quant._update_available_quantity(cls.coaster, cls.warehouse.lot_stock_id, 12)

    def setUp(self):
        super().setUp()
        self.client = FakeWooClient()
        self.patch(type(self.backend), '_get_woo_client', lambda b: self.client)

    def test_kit_stock_is_what_the_components_can_make(self):
        # 10 mugs / 2 = 5, 12 coasters / 4 = 3 -> 3 gift boxes
        self.assertEqual(self.backend._woo_stock_quantity(self.kit), 3)

    def test_kit_is_created_on_the_shop_as_stock_managed(self):
        self.backend._woo_export_product(self.kit.product_tmpl_id)
        payload = next(p for path, p in self.client.calls if path == 'products')
        self.assertTrue(payload['manage_stock'])
        self.assertEqual(payload['stock_quantity'], 3)

    def test_selling_a_component_lowers_the_kit_on_the_shop(self):
        self.env['dotbd.ecommerce.binding'].bind(self.backend, self.kit.product_tmpl_id, 4400)
        self.env['dotbd.ecommerce.backend']._cron_push_stock()
        self.client.calls.clear()
        self.env['stock.quant']._update_available_quantity(self.coaster, self.warehouse.lot_stock_id, -4)
        self.env.invalidate_all()
        self.env['dotbd.ecommerce.backend']._cron_push_stock()
        sent = {u['id']: u['stock_quantity'] for _p, payload in self.client.calls for u in payload.get('update', [])}
        self.assertEqual(sent.get(4400), 2, '8 coasters left: 2 gift boxes')
