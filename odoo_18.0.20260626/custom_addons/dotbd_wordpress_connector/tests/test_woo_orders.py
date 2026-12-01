# -*- coding: utf-8 -*-
"""WooCommerce order mapping: shipping/fee/coupon lines, the total-mismatch
guard, coupon-discounted line prices, phone-based customer matching, and
variation-aware line product lookup.

These exercise the pure mapping methods on `dotbd.ecommerce.backend` directly
with fixture dicts shaped like real WooCommerce REST v3 payloads — no HTTP
call, no live shop needed. A live round trip against the local WooCommerce
dev shop (./wp-bootstrap.sh) is a separate, later check (see
doc/INTEGRATION_PLAN.md §6), not a substitute for these.
"""
from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestWooOrderImport(TransactionCase):
    """Tax mapping is out of scope here (it ships with dotbd_wordpress_connector,
    a later bridge module — see doc/features/04_orders.md §F-04.2), so every
    product used below is created tax-exempt. Otherwise these totals would
    depend on whatever default sale tax the test company happens to have
    configured, which is not what this change set is fixing or testing."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Test Shop',
            'platform': 'woocommerce',
            'location': 'http://localhost:8090',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Widget',
            'type': 'consu',
            'list_price': 100.0,
            'default_code': 'WIDGET',
            'taxes_id': [Command.clear()],
        })
        cls.env['dotbd.ecommerce.binding'].bind(
            cls.backend, cls.product.product_tmpl_id, 501, external_ref='WIDGET')
        # The default shipping/fee products (data/product_data.xml) may carry
        # the company's default sale tax like any other product; clear it for
        # the same tax-out-of-scope reason as above.
        (cls.backend.shipping_product_id | cls.backend.fee_product_id).write(
            {'taxes_id': [Command.clear()]})

    def _remote_order(self, **overrides):
        remote = {
            'id': 9001,
            'number': '9001',
            'status': 'processing',
            'currency': 'USD',
            'date_created_gmt': '2026-09-01T10:00:00',
            'customer_id': 0,
            'billing': {
                'first_name': 'Jane', 'last_name': 'Doe',
                'email': 'jane@example.com', 'phone': '+1 202-555-0100',
                'country': 'US',
            },
            'line_items': [{
                'product_id': 501, 'variation_id': 0, 'sku': 'WIDGET',
                'name': 'Widget', 'quantity': 2,
                'subtotal': '200.00',  # before the coupon
                'total': '180.00',     # after the coupon — what was charged
            }],
            'shipping_lines': [{'method_title': 'Flat rate', 'total': '15.00'}],
            'fee_lines': [{'name': 'Gift wrap', 'total': '5.00'}],
            'coupon_lines': [{'code': 'SAVE10'}],
            'total': '200.00',  # 180 (discounted lines) + 15 shipping + 5 fee
        }
        remote.update(overrides)
        return remote

    def test_order_totals_include_shipping_fee_and_coupon(self):
        remote = self._remote_order()
        order = self.env['sale.order'].create(self.backend._woo_order_values(remote))

        self.assertEqual(order.ecommerce_coupon_codes, 'SAVE10')
        self.assertEqual(len(order.order_line), 3)  # product + shipping + fee
        self.assertAlmostEqual(order.amount_total, 200.0, places=2)

        self.backend._woo_check_order_total(order, remote)
        self.assertFalse(
            order.ecommerce_total_mismatch,
            "shipping + fee + the coupon-discounted line should add up exactly")

    def test_coupon_discount_is_read_from_line_total_not_subtotal(self):
        """The real bug this whole change set exists to fix: using `subtotal`
        (pre-discount) instead of `total` (post-discount) silently drops
        every per-line coupon discount from the imported price."""
        remote = self._remote_order()
        order = self.env['sale.order'].create(self.backend._woo_order_values(remote))
        product_line = order.order_line.filtered(lambda l: l.product_id == self.product)
        self.assertEqual(len(product_line), 1)
        # total 180.00 / qty 2 = 90.00 per unit, NOT subtotal 200.00 / 2 = 100.00
        self.assertAlmostEqual(product_line.price_unit, 90.0, places=2)

    def test_total_mismatch_is_flagged(self):
        remote = self._remote_order(total='999.00')
        order = self.env['sale.order'].create(self.backend._woo_order_values(remote))
        self.backend._woo_check_order_total(order, remote)
        self.assertTrue(order.ecommerce_total_mismatch)

    def test_negative_fee_becomes_a_discount_line(self):
        # Default fixture: product 180.00 + shipping 15.00 - fee 10.00 = 185.00
        remote = self._remote_order(
            fee_lines=[{'name': 'Loyalty discount', 'total': '-10.00'}],
            total='185.00')
        order = self.env['sale.order'].create(self.backend._woo_order_values(remote))
        fee_line = order.order_line.filtered(
            lambda l: l.product_id == self.backend.fee_product_id)
        self.assertEqual(len(fee_line), 1)
        self.assertEqual(fee_line.price_unit, -10.0)
        self.backend._woo_check_order_total(order, remote)
        self.assertFalse(order.ecommerce_total_mismatch)

    def test_missing_shipping_product_drops_the_line_not_the_order(self):
        """Losing configuration must not silently under-total the order
        forever — the line is dropped (logged) and the mismatch guard below
        is what surfaces it, rather than a wrong total nobody notices."""
        self.backend.shipping_product_id = False
        remote = self._remote_order()
        values = self.backend._woo_order_values(remote)
        self.assertEqual(len(values['order_line']), 2)  # product + fee only
        order = self.env['sale.order'].create(values)
        self.backend._woo_check_order_total(order, remote)
        self.assertTrue(order.ecommerce_total_mismatch)

    def test_customer_matched_by_phone_when_email_is_new(self):
        """A guest checkout with a throwaway/new email but a known phone must
        not create a duplicate contact.

        The number has to be a valid NANP one (area code + 7 digits): Odoo 20's
        phone validation rejects "+1 555-0100", leaving phone_sanitized empty on
        both sides, so the match silently cannot happen and the test would fail
        on the assert rather than on the format.
        """
        existing = self.env['res.partner'].create({
            'name': 'Jane Doe',
            'phone': '+1 202-555-0100',
            'country_id': self.env.ref('base.us').id,
        })
        remote = self._remote_order()
        remote['billing']['email'] = 'brand-new-address@example.com'
        partner = self.backend._woo_order_partner(remote)
        self.assertEqual(partner, existing)

    def test_variation_binding_is_preferred_over_parent_product(self):
        """A bound variant must win over the parent template lookup, so an
        order line for a specific variation is never silently attributed to
        the parent product once variant-level bindings exist (Phase 2)."""
        variant = self.env['product.product'].create({
            'name': 'Widget - Red', 'type': 'consu', 'list_price': 100.0,
        })
        self.env['dotbd.ecommerce.binding'].bind(
            self.backend, variant, 777, external_ref='WIDGET-RED')
        line = {
            'product_id': 501, 'variation_id': 777, 'sku': 'WIDGET-RED',
            'name': 'Widget - Red', 'quantity': 1, 'total': '100.00',
        }
        product = self.backend._woo_line_product(line)
        self.assertEqual(product, variant)

    def test_simple_product_without_variation_id_still_binds_to_parent(self):
        """A simple (non-variable) product line has variation_id == 0 and
        must keep resolving through the product.template binding as before."""
        line = {
            'product_id': 501, 'variation_id': 0, 'sku': 'WIDGET',
            'name': 'Widget', 'quantity': 1, 'total': '100.00',
        }
        product = self.backend._woo_line_product(line)
        self.assertEqual(product, self.product)
