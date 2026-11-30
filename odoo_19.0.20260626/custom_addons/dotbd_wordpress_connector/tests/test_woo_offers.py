# -*- coding: utf-8 -*-
"""Upsell and cross-sell offers: set in Odoo and sent with the product, the
shop's offers brought into Odoo (also when the offered product comes later in
the same import), a change queuing an update, and order lines bought from an
offer marked for the report."""
from odoo import Command
from odoo.tests.common import TransactionCase, tagged

from .test_woo_shop_options import FakeWooClient


@tagged('post_install', '-at_install')
class TestWooOffers(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dotbd.ecommerce.backend'].search([('state', '=', 'connected')]).write({'state': 'draft'})
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Offers Shop', 'platform': 'woocommerce', 'location': 'http://offers.example',
            'state': 'connected'})
        Product = cls.env['product.product']
        cls.mug = Product.create({'name': 'Offer Mug', 'type': 'consu', 'list_price': 12})
        cls.big_mug = Product.create({'name': 'Offer Big Mug', 'type': 'consu', 'list_price': 18})
        cls.coaster = Product.create({'name': 'Offer Coaster', 'type': 'consu', 'list_price': 4})
        cls.unbound = Product.create({'name': 'Offer Not On Shop', 'type': 'consu', 'list_price': 9})
        Binding = cls.env['dotbd.ecommerce.binding']
        Binding.bind(cls.backend, cls.mug.product_tmpl_id, 501)
        Binding.bind(cls.backend, cls.big_mug.product_tmpl_id, 502)
        Binding.bind(cls.backend, cls.coaster.product_tmpl_id, 503)

    def setUp(self):
        super().setUp()
        self.client = FakeWooClient()
        self.patch(type(self.backend), '_get_woo_client', lambda b: self.client)

    def _remote_product(self, product_id, name, upsells=(), cross_sells=()):
        return {'id': product_id, 'name': name, 'type': 'simple', 'status': 'publish', 'sku': '',
                'regular_price': '10', 'price': '10', 'categories': [], 'tags': [], 'images': [],
                'meta_data': [], 'upsell_ids': list(upsells), 'cross_sell_ids': list(cross_sells)}

    def test_offers_are_sent_with_the_product(self):
        self.mug.product_tmpl_id.write({
            'ecommerce_upsell_ids': [Command.set((self.big_mug | self.unbound).product_tmpl_id.ids)],
            'ecommerce_cross_sell_ids': [Command.set(self.coaster.product_tmpl_id.ids)]})
        payload = self.backend._woo_export_payload(self.mug.product_tmpl_id)
        self.assertEqual(payload['upsell_ids'], [502], 'a product not on the shop is left out')
        self.assertEqual(payload['cross_sell_ids'], [503])
        self.assertEqual(self.backend._woo_export_payload(self.coaster.product_tmpl_id)['upsell_ids'], [],
                         'no offers: cleared on the shop too')

    def test_changing_offers_queues_an_update(self):
        Queue = self.env['dotbd.ecommerce.queue.line']
        self.backend.auto_sync_products = True
        domain = [('backend_id', '=', self.backend.id), ('resource', '=', 'product_export'),
                  ('resource_id', '=', str(self.mug.product_tmpl_id.id))]
        Queue.search(domain).unlink()
        self.mug.product_tmpl_id.ecommerce_cross_sell_ids = self.coaster.product_tmpl_id
        self.assertEqual(Queue.search_count(domain), 1)

    def test_shop_offers_come_into_odoo(self):
        self.backend.with_context(ecommerce_force_import=True)._woo_import_product_record(
            self._remote_product(501, 'Offer Mug', upsells=[502], cross_sells=[503]))
        template = self.mug.product_tmpl_id
        self.assertEqual(template.ecommerce_upsell_ids, self.big_mug.product_tmpl_id)
        self.assertEqual(template.ecommerce_cross_sell_ids, self.coaster.product_tmpl_id)

    def test_offer_imported_later_in_the_same_run_is_linked_before_commit(self):
        Backend = self.backend.with_context(ecommerce_force_import=True)
        Backend._woo_import_product_record(self._remote_product(501, 'Offer Mug', upsells=[599]))
        self.assertFalse(self.mug.product_tmpl_id.ecommerce_upsell_ids)
        Backend._woo_import_product_record(self._remote_product(599, 'Offer Gift Box'))
        self.env.cr.precommit.run()
        gift = self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'product.template', 599)
        self.assertEqual(self.mug.product_tmpl_id.ecommerce_upsell_ids, gift)

    def test_order_lines_bought_from_an_offer_are_marked(self):
        self.mug.product_tmpl_id.write({
            'ecommerce_upsell_ids': [Command.set(self.big_mug.product_tmpl_id.ids)],
            'ecommerce_cross_sell_ids': [Command.set(self.coaster.product_tmpl_id.ids)]})
        remote = {
            'id': 8801, 'number': '8801', 'status': 'processing', 'currency': 'USD', 'customer_id': 0,
            'payment_method': 'cod', 'total': '0', 'meta_data': [], 'shipping': {},
            'billing': {'first_name': 'Offer', 'last_name': 'Buyer', 'email': 'offer.buyer@example.com',
                        'country': 'US'},
            'line_items': [
                {'id': 1, 'product_id': 501, 'variation_id': 0, 'name': 'Mug', 'quantity': 1, 'total': '12'},
                {'id': 2, 'product_id': 502, 'variation_id': 0, 'name': 'Big Mug', 'quantity': 1, 'total': '18'},
                {'id': 3, 'product_id': 503, 'variation_id': 0, 'name': 'Coaster', 'quantity': 2, 'total': '8'}],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': []}
        self.backend._woo_import_order_record(remote)
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(self.backend, 'sale.order', 8801)
        offers = {line.product_id: line.ecommerce_offer_type for line in order.order_line if line.product_id}
        self.assertEqual(offers[self.mug], False)
        self.assertEqual(offers[self.big_mug], 'upsell')
        self.assertEqual(offers[self.coaster], 'cross_sell')
        self.env.flush_all()
        report = self.env['sale.report'].search([('order_reference', '=', 'sale.order,%s' % order.id),
                                                 ('ecommerce_offer_type', '=', 'upsell')])
        self.assertEqual(report.product_id, self.big_mug)
        self.assertEqual(self.backend.action_view_offer_sales()['res_model'], 'sale.report')
