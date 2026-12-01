# -*- coding: utf-8 -*-
"""Orders with all details (addresses, note, payment, shop status), customer
addresses and states, cancelling in Odoo → shop, metadata mapping and
customer-role pricelists."""
from odoo.tests.common import TransactionCase, tagged


class FakeWooClient:
    def __init__(self):
        self.calls, self._next = [], 600

    def get(self, path, params=None):
        return []

    def post(self, path, payload, headers=None):
        self.calls.append(('POST', path, payload))
        self._next += 1
        return {'id': self._next, 'status': payload.get('status', 'draft')}

    def put(self, path, payload, headers=None):
        self.calls.append(('PUT', path, payload))
        return {'id': int(path.rsplit('/', 1)[-1]), 'status': payload.get('status')}


@tagged('post_install', '-at_install')
class TestWooOrderDetails(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dotbd.ecommerce.backend'].search([('state', '=', 'connected')]).write({'state': 'draft'})
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Details Shop', 'platform': 'woocommerce', 'location': 'http://d.example',
            'state': 'connected'})
        cls.product = cls.env['product.product'].create({'name': 'Detail Lamp', 'type': 'consu'})
        cls.env['dotbd.ecommerce.binding'].bind(cls.backend, cls.product.product_tmpl_id, 301)
        cls.Queue = cls.env['dotbd.ecommerce.queue.line']

    def setUp(self):
        super().setUp()
        self.client = FakeWooClient()
        self.patch(type(self.backend), '_get_woo_client', lambda b: self.client)

    def _remote(self, order_id=9001, **values):
        remote = {
            'id': order_id, 'number': str(order_id), 'status': 'processing', 'currency': 'USD',
            'date_created_gmt': '2026-11-30T10:00:00', 'customer_id': 0,
            'payment_method': 'cod', 'payment_method_title': 'Cash on delivery', 'transaction_id': '',
            'customer_note': 'Please ring the bell twice.',
            'billing': {'first_name': 'Ana', 'last_name': 'Silva', 'email': 'ana.detail@example.com',
                        'address_1': '1 Bill St', 'city': 'Austin', 'state': 'TX', 'postcode': '73301',
                        'country': 'US', 'phone': '+1 512 555 0100'},
            'shipping': {'first_name': 'Ana', 'last_name': 'Silva', 'address_1': '9 Ship Ave',
                         'city': 'Denver', 'state': 'CO', 'postcode': '80202', 'country': 'US'},
            'line_items': [{'product_id': 301, 'variation_id': 0, 'name': 'Detail Lamp', 'quantity': 1,
                            'total': '30.00'}],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': [], 'total': '30.00',
            'meta_data': [{'key': '_gift_message', 'value': 'Happy birthday!'}],
        }
        remote.update(values)
        return remote

    def _import(self, remote):
        self.backend._woo_import_order_record(remote)
        return self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'sale.order', remote['id'])

    def test_order_has_all_the_details(self):
        order = self._import(self._remote())
        self.assertEqual(order.partner_id.state_id.code, 'TX', 'billing state')
        self.assertNotEqual(order.partner_shipping_id, order.partner_id)
        self.assertEqual(order.partner_shipping_id.type, 'delivery')
        self.assertEqual(order.partner_shipping_id.street, '9 Ship Ave')
        self.assertEqual(order.partner_shipping_id.state_id.code, 'CO')
        self.assertEqual(order.ecommerce_customer_note, 'Please ring the bell twice.')
        self.assertEqual(order.ecommerce_payment_method, 'Cash on delivery')
        self.assertEqual(order.ecommerce_shop_status, 'processing')
        # Same address again: the delivery contact is reused, not duplicated.
        again = self._import(self._remote(9002))
        self.assertEqual(again.partner_shipping_id, order.partner_shipping_id)

    def test_shop_status_follows_the_shop(self):
        order = self._import(self._remote())
        self._import(self._remote(status='on-hold'))
        self.assertEqual(order.ecommerce_shop_status, 'on-hold')

    def test_cancel_in_odoo_sets_cancelled_on_the_shop(self):
        order = self._import(self._remote())
        order._action_cancel()
        line = self.Queue.search([('resource', '=', 'order_status'), ('resource_id', '=', str(order.id))])
        self.assertEqual(line.payload['status'], 'cancelled')
        self.Queue._cron_process_queue()
        self.assertIn(('PUT', 'orders/9001', {'status': 'cancelled'}), self.client.calls)
        self.assertEqual(order.ecommerce_shop_status, 'cancelled')

    def test_cancel_coming_from_the_shop_is_not_sent_back(self):
        order = self._import(self._remote())
        self._import(self._remote(status='cancelled'))
        self.assertEqual(order.state, 'cancel')
        self.assertFalse(self.Queue.search([('resource', '=', 'order_status'),
                                            ('resource_id', '=', str(order.id))]))

    def test_customer_gets_billing_state_shipping_address_and_role_pricelist(self):
        pricelist = self.env['product.pricelist'].create({'name': 'Wholesale'})
        self.env['dotbd.ecommerce.role.pricelist'].create(
            {'backend_id': self.backend.id, 'role': 'wholesale_customer', 'pricelist_id': pricelist.id})
        self.backend._woo_import_customer_record({
            'id': 71, 'email': 'shopkeeper@example.com', 'first_name': 'Big', 'last_name': 'Buyer',
            'role': 'wholesale_customer',
            'billing': {'address_1': '1 Main', 'city': 'Austin', 'state': 'TX', 'country': 'US'},
            'shipping': {'address_1': '2 Dock Rd', 'city': 'Austin', 'state': 'TX', 'country': 'US'},
        })
        partner = self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'res.partner', 71)
        self.assertEqual(partner.state_id.code, 'TX')
        self.assertEqual(partner.ecommerce_role, 'wholesale_customer')
        self.assertEqual(partner.property_product_pricelist, pricelist)
        self.assertEqual(partner.child_ids.filtered(lambda c: c.type == 'delivery').street, '2 Dock Rd')
        order = self._import(self._remote(9003, customer_id=71))
        self.assertEqual(order.pricelist_id, pricelist, "the role's pricelist on the customer's orders")

    def test_metadata_mapping_both_ways(self):
        Fields = self.env['ir.model.fields']
        Meta = self.env['dotbd.ecommerce.meta.map']
        Meta.create({'backend_id': self.backend.id, 'applies_to': 'order', 'meta_key': '_gift_message',
                     'field_id': Fields._get('sale.order', 'client_order_ref').id, 'direction': 'import'})
        Meta.create({'backend_id': self.backend.id, 'applies_to': 'product', 'meta_key': '_gtin',
                     'field_id': Fields._get('product.template', 'barcode').id, 'direction': 'both'})
        order = self._import(self._remote(9004))
        self.assertEqual(order.client_order_ref, 'Happy birthday!')
        template = self.product.product_tmpl_id
        Queue = self.env['dotbd.ecommerce.queue.line']
        domain = [('resource', '=', 'product_export'), ('resource_id', '=', str(template.id))]
        Queue.search(domain).unlink()
        template.barcode = '4006381333931'
        self.assertTrue(Queue.search(domain), 'a mapped field change is sent to the shop')
        payload = self.backend._woo_export_payload(template)
        self.assertIn({'key': '_gtin', 'value': '4006381333931'}, payload['meta_data'])
        self.backend._woo_import_product_record({
            'id': 301, 'type': 'simple', 'name': 'Detail Lamp', 'status': 'publish', 'regular_price': '30',
            'categories': [], 'tags': [], 'images': [], 'meta_data': [{'key': '_gtin', 'value': '5012345678900'}]})
        self.assertEqual(template.barcode, '5012345678900')
