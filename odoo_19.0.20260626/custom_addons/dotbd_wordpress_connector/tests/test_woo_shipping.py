# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


class Client:
    def get(self, path, params=None):
        if path == 'shipping/zones':
            return [{'id': 0, 'name': 'Rest of the world'}, {'id': 1, 'name': 'Everywhere'}]
        if path == 'shipping/zones/1/methods':
            return [{'instance_id': 3, 'method_id': 'flat_rate', 'title': 'Flat rate'},
                    {'instance_id': 4, 'method_id': 'free_shipping', 'title': 'Free shipping'}]
        return []


@tagged('post_install', '-at_install')
class TestWooShipping(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dotbd.ecommerce.backend'].search([('state', '=', 'connected')]).write({'state': 'draft'})
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Ship Shop', 'platform': 'woocommerce', 'location': 'http://s.example', 'state': 'connected'})
        cls.product = cls.env['product.product'].create({'name': 'Ship Lamp', 'type': 'consu'})
        cls.env['dotbd.ecommerce.binding'].bind(cls.backend, cls.product.product_tmpl_id, 401)
        delivery_product = cls.env['product.product'].create({'name': 'DHL Express', 'type': 'service'})
        cls.carrier = cls.env['delivery.carrier'].create({
            'name': 'DHL Express', 'product_id': delivery_product.id, 'delivery_type': 'fixed'})

    def test_load_methods_then_order_gets_the_carrier(self):
        self.patch(type(self.backend), '_get_woo_client', lambda b: Client())
        self.backend.action_load_shipping_methods()
        flat = self.backend.shipping_map_ids.filtered(lambda m: m.woo_method_id == 'flat_rate')
        self.assertEqual(flat.zone_name, 'Everywhere')
        self.assertEqual(len(self.backend.shipping_map_ids), 2)
        flat.carrier_id = self.carrier
        self.backend._woo_import_order_record({
            'id': 9501, 'number': '9501', 'status': 'processing', 'currency': 'USD',
            'date_created_gmt': '2026-11-30T10:00:00', 'customer_id': 0,
            'billing': {'first_name': 'Ship', 'last_name': 'Buyer', 'email': 'ship@example.com'},
            'line_items': [{'product_id': 401, 'variation_id': 0, 'name': 'Ship Lamp', 'quantity': 1, 'total': '20.00'}],
            'shipping_lines': [{'method_id': 'flat_rate', 'instance_id': '3', 'method_title': 'Flat rate', 'total': '5.00'}],
            'fee_lines': [], 'coupon_lines': [], 'total': '25.00'})
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'sale.order', 9501)
        self.assertEqual(order.carrier_id, self.carrier)
        line = order.order_line.filtered('is_delivery')
        self.assertEqual(line.product_id, self.carrier.product_id)
        self.assertEqual(line.price_unit, 5.0, 'the price the shop charged, not the carrier rate')
