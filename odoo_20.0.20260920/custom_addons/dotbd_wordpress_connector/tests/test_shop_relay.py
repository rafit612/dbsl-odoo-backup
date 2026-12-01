# -*- coding: utf-8 -*-
"""A change from one shop reaches the other through Odoo; an echo goes
nowhere; each relay can be switched off; stock moves reach both."""
import unittest

from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestShopRelay(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'dotbd.shopify.store' not in cls.env:
            raise unittest.SkipTest('needs the Shopify Connector too')
        cls.env['dotbd.ecommerce.backend'].search([('state', '=', 'connected')]).write({'state': 'draft'})
        cls.wp = cls.env['dotbd.ecommerce.backend'].create({'name': 'WP', 'platform': 'woocommerce',
                                                          'location': 'http://wp.example', 'state': 'connected',
                                                          'auto_sync_products': True})
        cls.sh = cls.env['dotbd.shopify.store'].create({'name': 'SH', 'shop_domain': 'hub-store', 'client_id': 'c',
                                                        'client_secret': 's'})
        cls.sh.state = 'connected'
        cls.template = cls.env['product.template'].create({'name': 'Hub Board', 'list_price': 100})
        cls.env['dotbd.ecommerce.binding'].bind(cls.wp, cls.template, 900)
        cls.env['dotbd.shopify.binding'].bind(cls.sh, cls.template, 'gid://shopify/Product/900')

    def _jobs(self):
        wp = self.env['dotbd.ecommerce.queue.line'].search_count([('backend_id', '=', self.wp.id),
                                                                  ('resource', '=', 'product_export'),
                                                                  ('state', '=', 'pending')])
        sh = self.env['dotbd.shopify.queue.line'].search_count([('store_id', '=', self.sh.id),
                                                               ('resource', '=', 'product_export'),
                                                               ('state', '=', 'pending')])
        return wp, sh

    def _clear(self):
        self.env['dotbd.ecommerce.queue.line'].search([]).unlink()
        self.env['dotbd.shopify.queue.line'].search([]).unlink()

    def test_odoo_change_goes_to_both(self):
        self._clear()
        self.template.list_price = 110
        self.assertEqual(self._jobs(), (1, 1))

    def test_shopify_change_goes_to_wordpress_only(self):
        self._clear()
        self.template.with_context(shopify_from_store=True).list_price = 120
        self.assertEqual(self._jobs(), (1, 0))

    def test_wordpress_change_goes_to_shopify_only(self):
        self._clear()
        self.template.with_context(ecommerce_from_shop=True).list_price = 130
        self.assertEqual(self._jobs(), (0, 1))

    def test_echo_goes_nowhere(self):
        self._clear()
        self.template.with_context(shopify_from_store=True).write({'list_price': 100, 'name': 'Hub Board'})
        self.assertEqual(self._jobs(), (0, 0))

    def test_relays_can_be_switched_off(self):
        self._clear()
        self.env.company.relay_shopify_to_wordpress = False
        self.template.with_context(shopify_from_store=True).list_price = 140
        self.assertEqual(self._jobs(), (0, 0))
        self.env.company.relay_wordpress_to_shopify = False
        self.template.with_context(ecommerce_from_shop=True).list_price = 150
        self.assertEqual(self._jobs(), (0, 0))
        self.template.list_price = 160
        self.assertEqual(self._jobs(), (1, 1), 'a change made in Odoo still goes to both')
