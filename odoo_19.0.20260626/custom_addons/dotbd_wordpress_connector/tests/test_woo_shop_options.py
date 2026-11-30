# -*- coding: utf-8 -*-
"""Shop options: which order statuses to import, following item and
shipping-address changes, customer matching (email / phone / name and city),
companies as company contacts, the VAT meta key, the mismatch activity,
excluding products, Import by Date / ID, Run Automatic Setup, and pausing a
webhook."""
from datetime import datetime

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


class FakeWooClient:
    def __init__(self, records=None):
        self.calls, self.records = [], records or {}

    def get(self, path, params=None):
        return self.records.get(path)

    def get_all(self, path, params=None):
        self.calls.append(('GET_ALL', path, dict(params or {})))
        items = self.records.get(path) or []
        include = (params or {}).get('include')
        if include:
            wanted = {int(i) for i in str(include).split(',')}
            items = [i for i in items if i['id'] in wanted]
        return items

    def post(self, path, payload, headers=None):
        self.calls.append(('POST', path, payload))
        return {'id': 1, 'status': payload.get('status', 'active')}

    def put(self, path, payload, headers=None):
        self.calls.append(('PUT', path, payload))
        return {'id': int(path.rsplit('/', 1)[-1]), 'status': payload.get('status')}


@tagged('post_install', '-at_install')
class TestWooShopOptions(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dotbd.ecommerce.backend'].search([('state', '=', 'connected')]).write({'state': 'draft'})
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Options Shop', 'platform': 'woocommerce', 'location': 'http://o.example',
            'state': 'connected'})
        cls.lamp = cls.env['product.product'].create({'name': 'Option Lamp', 'type': 'consu', 'list_price': 30})
        cls.bulb = cls.env['product.product'].create({'name': 'Option Bulb', 'type': 'consu', 'list_price': 5})
        Binding = cls.env['dotbd.ecommerce.binding']
        Binding.bind(cls.backend, cls.lamp.product_tmpl_id, 401)
        Binding.bind(cls.backend, cls.bulb.product_tmpl_id, 402)

    def setUp(self):
        super().setUp()
        self.client = FakeWooClient()
        self.patch(type(self.backend), '_get_woo_client', lambda b: self.client)

    def _remote(self, order_id=7001, items=None, **values):
        remote = {
            'id': order_id, 'number': str(order_id), 'status': 'processing', 'currency': 'USD',
            'date_created_gmt': '2026-11-30T10:00:00', 'customer_id': 0, 'payment_method': 'cod',
            'billing': {'first_name': 'Ana', 'last_name': 'Silva', 'email': 'ana.options@example.com',
                        'address_1': '1 Bill St', 'city': 'Austin', 'country': 'US'},
            'shipping': {},
            'line_items': items if items is not None else [
                {'id': 11, 'product_id': 401, 'variation_id': 0, 'name': 'Option Lamp',
                 'quantity': 1, 'total': '30.00'}],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': [], 'total': '0', 'meta_data': [],
        }
        remote.update(values)
        return remote

    def _import(self, remote):
        self.backend._woo_import_order_record(remote)
        return self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'sale.order', remote['id'])

    # ----------------------------------------------------------- statuses --
    def test_only_chosen_statuses_are_imported(self):
        self.backend.order_status_ids = self.env.ref('dotbd_wordpress_connector.order_status_processing')
        self.assertEqual(self.backend._woo_import_order_record(self._remote(status='pending')), 'skipped')
        order = self._import(self._remote(7002))
        self.assertTrue(order)
        # Already in Odoo: it follows the shop whatever the status becomes.
        self.assertEqual(self.backend._woo_import_order_record(self._remote(7002, status='on-hold')), 'updated')
        self.assertEqual(order.ecommerce_shop_status, 'on-hold')

    # ------------------------------------------------------- order updates --
    def test_items_added_changed_and_removed_on_the_shop(self):
        order = self._import(self._remote())
        self.assertEqual(order.order_line.ecommerce_line_id, '11')
        # Upsell: one more lamp and a bulb.
        self._import(self._remote(items=[
            {'id': 11, 'product_id': 401, 'variation_id': 0, 'name': 'Option Lamp', 'quantity': 2, 'total': '60.00'},
            {'id': 12, 'product_id': 402, 'variation_id': 0, 'name': 'Option Bulb', 'quantity': 3, 'total': '15.00'},
        ]))
        lines = {l.product_id: l.product_uom_qty for l in order.order_line}
        self.assertEqual(lines, {self.lamp: 2.0, self.bulb: 3.0})
        self.assertIn('Items changed on the shop', order.message_ids[0].body)
        # The bulb removed again: the confirmed order's line goes to zero.
        self._import(self._remote(items=[
            {'id': 11, 'product_id': 401, 'variation_id': 0, 'name': 'Option Lamp', 'quantity': 2, 'total': '60.00'}]))
        self.assertEqual(order.order_line.filtered(lambda l: l.product_id == self.bulb).product_uom_qty, 0.0)

    def test_item_changes_can_be_switched_off(self):
        self.backend.order_update_lines = False
        order = self._import(self._remote())
        self._import(self._remote(items=[
            {'id': 11, 'product_id': 401, 'variation_id': 0, 'name': 'Option Lamp', 'quantity': 5, 'total': '150'}]))
        self.assertEqual(order.order_line.product_uom_qty, 1.0)

    def test_shipping_address_change_follows_the_shop(self):
        order = self._import(self._remote())
        self.assertEqual(order.partner_shipping_id, order.partner_id)
        self._import(self._remote(shipping={'first_name': 'Ana', 'last_name': 'Silva',
                                             'address_1': '5 New Road', 'city': 'Dallas', 'country': 'US'}))
        self.assertEqual(order.partner_shipping_id.street, '5 New Road')
        self.assertEqual(order.partner_shipping_id.type, 'delivery')

    def test_mismatch_gets_an_activity_for_the_responsible(self):
        user = self.env['res.users'].create({'name': 'Shop Keeper', 'login': 'shop.keeper.options'})
        self.backend.responsible_user_id = user
        order = self._import(self._remote(total='999.00'))
        self.assertTrue(order.ecommerce_total_mismatch)
        activity = order.activity_ids.filtered(lambda a: a.summary == 'Shop total does not match')
        self.assertEqual(activity.user_id, user)

    # ------------------------------------------------------------ customers --
    def test_name_and_city_matching(self):
        existing = self.env['res.partner'].create({'name': 'Ana Silva', 'city': 'Austin'})
        self.backend.customer_match = 'email_phone'
        dallas = dict(self._remote()['billing'], city='Dallas')
        self.assertNotEqual(self._import(self._remote(7010, billing=dallas)).partner_id, existing)
        self.backend.customer_match = 'email_phone_name'
        billing = dict(self._remote()['billing'], email='other.ana@example.com')
        self.assertEqual(self._import(self._remote(7011, billing=billing)).partner_id, existing)

    def test_company_customer_becomes_a_person_under_the_company(self):
        billing = dict(self._remote()['billing'], company='Acme Trading Ltd', email='buyer@acme.example')
        partner = self._import(self._remote(7020, billing=billing)).partner_id
        self.assertEqual(partner.parent_id.name, 'Acme Trading Ltd')
        self.assertEqual(partner.commercial_partner_id, partner.parent_id, 'invoiced to the company')
        billing['email'] = 'second@acme.example'
        billing['first_name'] = 'Bo'
        other = self._import(self._remote(7021, billing=billing)).partner_id
        self.assertEqual(other.parent_id, partner.parent_id, 'one company contact, reused')

    def test_vat_from_the_meta_key(self):
        self.backend.vat_meta_key = '_billing_vat'
        billing = dict(self._remote()['billing'], email='vat.buyer@example.com')
        order = self._import(self._remote(7030, billing=billing,
                                          meta_data=[{'key': '_billing_vat', 'value': 'US123456789'}]))
        self.assertEqual(order.partner_id.commercial_partner_id.vat, 'US123456789')

    def test_shop_customer_is_bound_to_the_existing_guest_contact(self):
        guest = self._import(self._remote(7040)).partner_id
        self.backend._woo_import_customer_record({
            'id': 88, 'email': 'ana.options@example.com', 'first_name': 'Ana', 'last_name': 'Silva',
            'billing': {'city': 'Austin', 'country': 'US'}, 'shipping': {}})
        self.assertEqual(self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'res.partner', 88), guest)

    # ------------------------------------------------------------- products --
    def test_excluded_product_is_left_alone_both_ways(self):
        template = self.lamp.product_tmpl_id
        template.ecommerce_exclude = True
        Queue = self.env['dotbd.ecommerce.queue.line']
        domain = [('resource', '=', 'product_export'), ('resource_id', '=', str(template.id))]
        before = Queue.search_count(domain)
        self.backend.auto_sync_products = True
        template.name = 'Renamed Lamp'
        self.assertEqual(Queue.search_count(domain), before, 'no export queued')
        outcome = self.backend._woo_import_product_record({
            'id': 401, 'type': 'simple', 'name': 'Shop Name', 'status': 'publish', 'regular_price': '1',
            'categories': [], 'tags': [], 'images': []})
        self.assertEqual(outcome, ('skipped', 0))
        self.assertEqual(template.name, 'Renamed Lamp')
        with self.assertRaises(UserError):
            self.backend._woo_export_product(template)

    # -------------------------------------------------------- import wizard --
    def test_import_specific_orders_and_customers_by_date(self):
        self.client.records = {
            'orders': [self._remote(7050), self._remote(7051), self._remote(7052)],
            'customers': [
                {'id': 61, 'email': 'old@example.com', 'first_name': 'Old', 'billing': {}, 'shipping': {},
                 'date_modified_gmt': '2026-01-05T00:00:00'},
                {'id': 62, 'email': 'new@example.com', 'first_name': 'New', 'billing': {}, 'shipping': {},
                 'date_modified_gmt': '2026-11-20T00:00:00'}],
        }
        wizard = self.env['dotbd.ecommerce.import.wizard'].create({
            'backend_id': self.backend.id, 'what': 'order', 'mode': 'ids', 'external_ids': '7050, 7052'})
        wizard.action_import()
        Binding = self.env['dotbd.ecommerce.binding']
        self.assertTrue(Binding.find_odoo_record(self.backend, 'sale.order', 7050))
        self.assertFalse(Binding.find_odoo_record(self.backend, 'sale.order', 7051))
        self.assertTrue(Binding.find_odoo_record(self.backend, 'sale.order', 7052))
        self.assertIn(('GET_ALL', 'orders', {'include': '7050,7052', 'status': 'any'}), self.client.calls)
        self.env['dotbd.ecommerce.import.wizard'].create({
            'backend_id': self.backend.id, 'what': 'customer', 'mode': 'date',
            'date_from': datetime(2026, 11, 1)}).action_import()
        self.assertIn(('GET_ALL', 'customers', {'modified_after': '2026-11-01T00:00:00', 'role': 'all'}),
                      self.client.calls,
                      'every role, not only "customer"')
        self.assertFalse(Binding.find_odoo_record(self.backend, 'res.partner', 61))
        self.assertTrue(Binding.find_odoo_record(self.backend, 'res.partner', 62))

    def test_a_record_lost_to_a_concurrent_import_does_not_stop_the_run(self):
        self.client.records['orders'] = [self._remote(7070), self._remote(7071)]
        original = type(self.backend)._woo_import_order_record

        def racing(backend, remote):
            if remote['id'] == 7070:   # a real duplicate key, as when the queue created it meanwhile
                backend.env.cr.execute(
                    "INSERT INTO dotbd_ecommerce_order_status (name, code, sequence) "
                    "VALUES ('{\"en_US\": \"x\"}', 'processing', 1)")
            return original(backend, remote)
        self.patch(type(self.backend), '_woo_import_order_record', racing)
        counters = self.backend._woo_import_orders()
        self.assertEqual((counters['created_count'], counters['skipped_count']), (1, 1))
        self.assertTrue(self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'sale.order', 7071))

    # ---------------------------------------------------- setup / webhooks --
    def test_automatic_setup_runs_every_step_even_when_one_fails(self):
        backend = self.backend
        self.patch(type(backend), 'action_test_connection', lambda b: b.write({'state': 'connected'}))

        def broken(b):
            raise UserError('shop said no')
        self.patch(type(backend), 'action_register_webhooks', broken)
        backend.webhook_base_url = 'http://odoo.example'
        backend._auto_sync_crons().write({'active': False})
        result = backend.action_auto_setup()
        self.assertEqual(result['params']['type'], 'warning')
        self.assertIn('Register webhooks', result['params']['message'])
        self.assertTrue(all(backend._auto_sync_crons().mapped('active')), 'later steps still ran')

    def test_pause_and_activate_a_webhook(self):
        webhook = self.env['dotbd.ecommerce.webhook'].create({
            'backend_id': self.backend.id, 'topic': 'order.updated', 'external_id': '31'})
        webhook.action_pause()
        self.assertEqual(webhook.status, 'paused')
        self.assertIn(('PUT', 'webhooks/31', {'status': 'paused'}), self.client.calls)
        webhook.action_activate()
        self.assertEqual(webhook.status, 'active')

    def test_sales_by_shop_report(self):
        self._import(self._remote(7060))
        self.env.flush_all()
        groups = self.env['sale.report']._read_group(
            [('ecommerce_backend_id', '=', self.backend.id)], ['ecommerce_backend_id'], ['price_subtotal:sum'])
        self.assertEqual(groups[0][0], self.backend)
        self.assertEqual(groups[0][1], 30.0)
