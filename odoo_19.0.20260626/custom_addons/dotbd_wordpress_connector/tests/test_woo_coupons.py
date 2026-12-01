# -*- coding: utf-8 -*-
"""Coupons both ways: shop coupon → Odoo promo code (create, update, trash),
Odoo promo code → shop coupon (create, update), no loop."""
from odoo.tests.common import TransactionCase, tagged


class FakeWooClient:
    def __init__(self):
        self.calls, self._next = [], 300
        self.remote = {}

    def get(self, path, params=None):
        self.calls.append(('GET', path, params))
        return self.remote.get(path)

    def post(self, path, payload, headers=None):
        self.calls.append(('POST', path, payload))
        self._next += 1
        return {'id': self._next}

    def put(self, path, payload, headers=None):
        self.calls.append(('PUT', path, payload))
        return {'id': int(path.rsplit('/', 1)[-1])}


@tagged('post_install', '-at_install')
class TestWooCoupons(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dotbd.ecommerce.backend'].search([('state', '=', 'connected')]).write({'state': 'draft'})
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Coupon Shop', 'platform': 'woocommerce',
            'location': 'http://localhost:8090', 'state': 'connected',
        })

    def setUp(self):
        super().setUp()
        self.client = FakeWooClient()
        self.patch(type(self.backend), '_get_woo_client', lambda b: self.client)

    def _remote(self, **values):
        return dict({'id': 51, 'code': 'summer10', 'amount': '10.00', 'discount_type': 'percent',
                     'description': 'Summer sale', 'date_expires_gmt': '2026-12-31T00:00:00',
                     'usage_limit': 100, 'minimum_amount': '25.00', 'status': 'publish'}, **values)

    def _program(self, ext_id=51):
        return self.env['dotbd.ecommerce.binding'].with_context(active_test=False).find_odoo_record(
            self.backend, 'loyalty.program', ext_id)

    # ---------------------------------------------------------- shop → Odoo --
    def test_shop_coupon_becomes_an_odoo_promo_code(self):
        self.assertEqual(self.backend._woo_import_coupon_record(self._remote()), 'created')
        program = self._program()
        self.assertEqual(program.program_type, 'promo_code')
        self.assertEqual(program.rule_ids.code, 'summer10')
        self.assertEqual(program.rule_ids.minimum_amount, 25.0)
        self.assertEqual(program.reward_ids.discount, 10.0)
        self.assertEqual(program.reward_ids.discount_mode, 'percent')
        self.assertEqual(str(program.date_to), '2026-12-31')
        self.assertTrue(program.limit_usage)
        self.assertEqual(program.max_usage, 100)
        self.assertFalse(self.env['dotbd.ecommerce.queue.line'].search([
            ('resource', '=', 'coupon_export'), ('backend_id', '=', self.backend.id)]),
            'a coupon that came from the shop is not sent back')

    def test_edit_on_the_shop_updates_the_same_program(self):
        self.backend._woo_import_coupon_record(self._remote())
        self.backend._woo_import_coupon_record(self._remote(amount='5.00', discount_type='fixed_cart'))
        program = self._program()
        self.assertEqual(len(program.rule_ids), 1)
        self.assertEqual(program.reward_ids.discount, 5.0)
        self.assertEqual(program.reward_ids.discount_mode, 'per_order')

    def test_trashed_or_deleted_on_the_shop_archives_in_odoo(self):
        self.backend._woo_import_coupon_record(self._remote())
        self.backend._woo_import_coupon_record(self._remote(status='trash'))
        self.assertFalse(self._program().active)

    # ---------------------------------------------------------- Odoo → shop --
    def _odoo_program(self):
        return self.env['loyalty.program'].create({
            'name': 'Odoo Black Friday', 'program_type': 'promo_code', 'trigger': 'with_code',
            'applies_on': 'current',
            'rule_ids': [(5, 0, 0), (0, 0, {'mode': 'with_code', 'code': 'BF20', 'minimum_qty': 0})],
            'reward_ids': [(5, 0, 0), (0, 0, {'reward_type': 'discount', 'discount': 20,
                                              'discount_mode': 'percent',
                                              'discount_applicability': 'order'})],
        })

    def test_odoo_promo_code_becomes_a_shop_coupon(self):
        program = self._odoo_program()
        self.env['dotbd.ecommerce.queue.line']._cron_process_queue()
        method, path, payload = [c for c in self.client.calls if c[1].startswith('coupons')][-1]
        self.assertEqual((method, path), ('POST', 'coupons'))
        self.assertEqual(payload['code'], 'BF20')
        self.assertEqual(payload['discount_type'], 'percent')
        self.assertEqual(payload['amount'], '20.00')

        program.reward_ids.write({'discount': 25})
        self.env['dotbd.ecommerce.queue.line']._cron_process_queue()
        method, path, payload = [c for c in self.client.calls if c[1].startswith('coupons')][-1]
        self.assertEqual(method, 'PUT')
        self.assertEqual(payload['amount'], '25.00')

    def test_webhook_topics_and_resource(self):
        self.assertIn('coupon.updated', self.backend._woo_webhook_topics())
        self.assertEqual(self.backend._woo_topic_resource('coupon'), 'coupon')
        self.assertIn('coupon', self.backend._get_job_handlers())
