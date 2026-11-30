# -*- coding: utf-8 -*-
"""Refunds: WooCommerce -> Odoo credit note (full mirrors the invoice,
partial is one amount-only line), the Odoo -> WooCommerce export hook on
posting a credit note, idempotency, and the no-invoice fallback.
"""
from odoo import Command
from odoo.tests.common import tagged

from .common import WooAccountingCommon


class FakeWooClient:
    def __init__(self):
        self.calls = []
        self.notes = []
        self._next_id = 9001

    def post(self, path, payload, headers=None):
        if path.endswith('/notes'):
            # Order notes (Odoo's trail on the shop's order) are not refunds.
            self.notes.append((path, payload))
            return {'id': 1}
        self.calls.append(('POST', path, payload))
        response_id = self._next_id
        self._next_id += 1
        return {'id': response_id}


@tagged('post_install', '-at_install')
class TestWooRefunds(WooAccountingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Refund Test Shop', 'platform': 'woocommerce',
            'location': 'http://localhost:8090',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Refund Widget', 'type': 'consu', 'list_price': 100.0,
            'default_code': 'REFWIDGET', 'taxes_id': [Command.clear()],
        })
        cls.env['dotbd.ecommerce.binding'].bind(
            cls.backend, cls.product.product_tmpl_id, 801, external_ref='REFWIDGET')
        (cls.backend.shipping_product_id | cls.backend.fee_product_id
         | cls.backend.refund_product_id).write({'taxes_id': [Command.clear()]})

        cls.bank_journal = cls.env['account.journal'].search(
            [('type', '=', 'bank'), ('company_id', '=', cls.env.company.id)], limit=1)
        cls.env['dotbd.ecommerce.payment.map'].create({
            'backend_id': cls.backend.id, 'woo_gateway_id': 'bkash',
            'gateway_title': 'bKash', 'journal_id': cls.bank_journal.id,
            'policy': 'confirm_invoice_paid',
        })

    def _install_fake_client(self):
        client = FakeWooClient()
        self.patch(type(self.backend), '_get_woo_client', lambda b: client)
        return client

    def _paid_order(self, order_id, **overrides):
        remote = {
            'id': order_id, 'number': str(order_id), 'status': 'processing',
            'currency': 'USD', 'date_created_gmt': '2026-09-01T10:00:00',
            'date_paid_gmt': '2026-09-01T10:05:00', 'customer_id': 0,
            'payment_method': 'bkash', 'transaction_id': 'TXN-%s' % order_id,
            'billing': {'first_name': 'Jane', 'last_name': 'Doe',
                        'email': 'refund-%s@example.com' % order_id, 'country': 'US'},
            'line_items': [{'product_id': 801, 'variation_id': 0, 'sku': 'REFWIDGET',
                            'name': 'Refund Widget', 'quantity': 1, 'total': '100.00'}],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': [], 'total': '100.00',
            'refunds': [],
        }
        remote.update(overrides)
        self.backend._woo_import_order_record(remote)
        return self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'sale.order', order_id), remote

    # ------------------------------------------------------------ Woo -> Odoo
    def test_full_refund_creates_a_posted_credit_note(self):
        order, remote = self._paid_order(8001)
        invoice = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        # 'in_payment' with Enterprise accounting: paid, waiting for the bank statement.
        self.assertIn(invoice.payment_state, ('paid', 'in_payment'))  # sanity: workflow ran

        remote['refunds'] = [{'id': 501, 'total': '-100.00', 'reason': 'Customer request'}]
        self.backend._woo_import_order_record(remote)

        credit_note = order.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        self.assertEqual(len(credit_note), 1)
        self.assertEqual(credit_note.state, 'posted')
        self.assertAlmostEqual(abs(credit_note.amount_total), 100.0, places=2)
        self.assertAlmostEqual(order.ecommerce_refunded_amount, 100.0, places=2)
        binding = self.env['dotbd.ecommerce.binding'].search([
            ('model_name', '=', 'account.move'), ('res_id', '=', credit_note.id),
        ])
        self.assertTrue(binding, "the credit note must be bound to the refund id")

    def test_partial_refund_is_a_single_amount_only_line(self):
        order, remote = self._paid_order(8002)
        remote['refunds'] = [{'id': 502, 'total': '-30.00', 'reason': 'Partial'}]
        self.backend._woo_import_order_record(remote)

        credit_note = order.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        self.assertEqual(len(credit_note), 1)
        self.assertEqual(len(credit_note.invoice_line_ids), 1)
        self.assertEqual(credit_note.invoice_line_ids.product_id, self.backend.refund_product_id)
        self.assertAlmostEqual(abs(credit_note.amount_total), 30.0, places=2)

    def test_replaying_the_same_refund_does_not_duplicate_the_credit_note(self):
        order, remote = self._paid_order(8003)
        remote['refunds'] = [{'id': 503, 'total': '-100.00', 'reason': 'Replay test'}]
        self.backend._woo_import_order_record(remote)
        self.backend._woo_import_order_record(remote)  # webhook replay / cron overlap

        credit_notes = order.invoice_ids.filtered(lambda m: m.move_type == 'out_refund')
        self.assertEqual(len(credit_notes), 1)

    def test_refund_with_no_invoice_is_tracked_without_a_credit_note(self):
        remote = {
            'id': 8004, 'number': '8004', 'status': 'on-hold', 'currency': 'USD',
            'date_created_gmt': '2026-09-01T10:00:00', 'customer_id': 0,
            'payment_method': 'cod',
            'billing': {'first_name': 'No', 'last_name': 'Invoice',
                        'email': 'no-invoice@example.com', 'country': 'US'},
            'line_items': [{'product_id': 801, 'variation_id': 0, 'sku': 'REFWIDGET',
                            'name': 'Refund Widget', 'quantity': 1, 'total': '100.00'}],
            'shipping_lines': [], 'fee_lines': [], 'coupon_lines': [], 'total': '100.00',
            'refunds': [{'id': 504, 'total': '-100.00', 'reason': 'Cancelled before invoicing'}],
        }
        self.backend._woo_import_order_record(remote)
        order = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'sale.order', 8004)
        self.assertFalse(order.invoice_ids.filtered(lambda m: m.move_type == 'out_refund'))
        self.assertAlmostEqual(order.ecommerce_refunded_amount, 100.0, places=2)
        self.assertIn('504', (order.ecommerce_processed_refund_ids or '').split(','))

        # Re-import must not double-count.
        self.backend._woo_import_order_record(remote)
        self.assertAlmostEqual(order.ecommerce_refunded_amount, 100.0, places=2)

    # ------------------------------------------------------------ Odoo -> Woo
    def _post_manual_credit_note(self, order):
        invoice = order.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        reversal = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({
            'move_ids': [(6, 0, invoice.ids)],
            'journal_id': invoice.journal_id.id,
            'reason': 'Manual refund in Odoo',
        })
        reversal.refund_moves()
        credit_note = reversal.new_move_ids[:1]
        credit_note.action_post()
        return credit_note

    def _refund_queue_lines(self, credit_note):
        return self.env['dotbd.ecommerce.queue.line'].search([
            ('resource', '=', 'credit_note'), ('resource_id', '=', str(credit_note.id)),
        ])

    def test_odoo_created_credit_note_is_exported_once(self):
        order, remote = self._paid_order(8005)
        client = self._install_fake_client()
        credit_note = self._post_manual_credit_note(order)

        # Posting only queues the export — no HTTP call inside action_post.
        self.assertEqual(client.calls, [])
        line = self._refund_queue_lines(credit_note)
        self.assertEqual(len(line), 1)
        self.assertEqual(line.state, 'pending')

        self.env['dotbd.ecommerce.queue.line']._cron_process_queue()
        self.assertEqual(line.state, 'done')
        self.assertEqual(len(client.calls), 1)
        method, path, payload = client.calls[0]
        self.assertEqual(path, 'orders/%s/refunds' % order.ecommerce_external_id)
        self.assertEqual(payload['api_refund'], False)
        binding = self.env['dotbd.ecommerce.binding'].search([
            ('model_name', '=', 'account.move'), ('res_id', '=', credit_note.id),
        ])
        self.assertTrue(binding)

        # The binding is what prevents a second export, not action_post()'s
        # own refusal to re-post a posted move — call the sender directly.
        client.calls.clear()
        credit_note._woo_export_refund_if_needed()
        self.assertEqual(client.calls, [])

    def test_refund_export_survives_a_shop_outage(self):
        order, remote = self._paid_order(8007)
        failing = {'down': True}
        client = self._install_fake_client()
        real_post = client.post

        def post(path, payload):
            if failing['down']:
                raise ConnectionError('shop unreachable')
            return real_post(path, payload)
        client.post = post

        credit_note = self._post_manual_credit_note(order)
        self.assertEqual(credit_note.state, 'posted', "a shop outage must not block posting")
        line = self._refund_queue_lines(credit_note)
        self.env['dotbd.ecommerce.queue.line']._cron_process_queue()
        self.assertEqual(line.state, 'pending')
        self.assertEqual(line.attempts, 1)
        self.assertIn('shop unreachable', line.error)

        failing['down'] = False
        self.env['dotbd.ecommerce.queue.line']._cron_process_queue()
        self.assertEqual(line.state, 'done')
        self.assertEqual(len(client.calls), 1)

    def test_imported_credit_note_is_never_exported_back(self):
        """The exact loop F-06.4 exists to prevent: a credit note this
        connector itself created from a Woo refund must never be posted
        back to WooCommerce as if a user had created it in Odoo."""
        order, remote = self._paid_order(8006)
        remote['refunds'] = [{'id': 506, 'total': '-100.00', 'reason': 'Loop guard'}]
        client = self._install_fake_client()
        self.backend._woo_import_order_record(remote)

        # _woo_import_refunds already called action_post() internally via
        # _woo_create_credit_note; the loop-guard is that it queued nothing
        # and, even after the worker runs, made no export call.
        credit_note = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'account.move', 506)
        self.assertTrue(credit_note)
        self.assertFalse(self._refund_queue_lines(credit_note))
        self.env['dotbd.ecommerce.queue.line']._cron_process_queue()
        self.assertEqual(client.calls, [])

    def test_credit_note_export_handler_is_registered(self):
        self.assertIn('credit_note', self.backend._get_job_handlers())
