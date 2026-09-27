# -*- coding: utf-8 -*-
"""The sync queue: enqueue dedup, batch processing, retry/failure counting,
and the job-handler registry — using a fake WooCommerce client so no HTTP
call is made.
"""
from odoo.tests.common import TransactionCase, tagged


class FakeWooClient:
    def __init__(self, responses=None, fail_ids=()):
        self.calls = []
        self._responses = responses or {}
        self._fail_ids = set(str(i) for i in fail_ids)

    def get(self, path):
        self.calls.append(('GET', path))
        resource_id = path.rsplit('/', 1)[-1]
        if resource_id in self._fail_ids:
            raise RuntimeError('simulated API failure for %s' % resource_id)
        return self._responses.get(resource_id)


@tagged('post_install', '-at_install')
class TestEcommerceQueue(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.backend = cls.env['dotbd.ecommerce.backend'].create({
            'name': 'Queue Test Shop',
            'platform': 'woocommerce',
            'location': 'http://localhost:8090',
        })

    def _install_fake_client(self, **kwargs):
        client = FakeWooClient(**kwargs)
        self.patch(type(self.backend), '_get_woo_client', lambda b: client)
        return client

    # ------------------------------------------------------------- enqueue --
    def test_enqueue_creates_a_pending_line(self):
        Queue = self.env['dotbd.ecommerce.queue.line']
        line = Queue.enqueue(
            self.backend, 'order.updated', 'order', 501, 'order.updated:501:2026-01-01T00:00:00')
        self.assertEqual(line.state, 'pending')
        self.assertEqual(line.resource_id, '501')

    def test_enqueue_is_idempotent_on_the_same_key(self):
        """A webhook delivered twice, or a webhook and the polling cron
        landing on the same change, must collapse to one queue line."""
        Queue = self.env['dotbd.ecommerce.queue.line']
        key = 'order.updated:501:2026-01-01T00:00:00'
        first = Queue.enqueue(self.backend, 'order.updated', 'order', 501, key)
        second = Queue.enqueue(self.backend, 'order.updated', 'order', 501, key)
        self.assertEqual(first.id, second.id)
        self.assertEqual(Queue.search_count([
            ('backend_id', '=', self.backend.id), ('idempotency_key', '=', key),
        ]), 1)

    def test_different_date_modified_is_a_different_key(self):
        """The same order updated twice at different times must enqueue as
        two separate lines — each represents a distinct change to process."""
        Queue = self.env['dotbd.ecommerce.queue.line']
        Queue.enqueue(self.backend, 'order.updated', 'order', 501,
                      'order.updated:501:2026-01-01T00:00:00')
        Queue.enqueue(self.backend, 'order.updated', 'order', 501,
                      'order.updated:501:2026-01-02T00:00:00')
        self.assertEqual(Queue.search_count([
            ('backend_id', '=', self.backend.id), ('resource_id', '=', '501'),
        ]), 2)

    # ----------------------------------------------------------- handlers ---
    def test_job_handlers_registered_for_woocommerce(self):
        handlers = self.backend._get_job_handlers()
        self.assertEqual(set(handlers), {'order', 'product', 'customer'})

    def test_no_handlers_for_shopify(self):
        shopify_backend = self.env['dotbd.ecommerce.backend'].create({
            'name': 'Shopify Shop', 'platform': 'shopify',
            'location': 'https://example.myshopify.com',
            'shopify_access_token': 'shpat_test',
        })
        self.assertEqual(shopify_backend._get_job_handlers(), {})

    # ----------------------------------------------------------- processing -
    def test_processing_a_line_imports_the_customer(self):
        self._install_fake_client(responses={
            '900': {'id': 900, 'email': 'queue-customer@example.com',
                    'first_name': 'Queue', 'last_name': 'Customer', 'billing': {}},
        })
        line = self.env['dotbd.ecommerce.queue.line'].enqueue(
            self.backend, 'customer.created', 'customer', 900,
            'customer.created:900:2026-01-01T00:00:00')
        line._process_one()

        self.assertEqual(line.state, 'done')
        partner = self.env['dotbd.ecommerce.binding'].find_odoo_record(
            self.backend, 'res.partner', 900)
        self.assertTrue(partner)
        self.assertEqual(partner.email, 'queue-customer@example.com')

    def test_failed_line_retries_then_gives_up_and_notifies(self):
        self._install_fake_client(fail_ids=[901])
        line = self.env['dotbd.ecommerce.queue.line'].enqueue(
            self.backend, 'customer.updated', 'customer', 901,
            'customer.updated:901:2026-01-01T00:00:00')

        line._process_one()
        self.assertEqual(line.state, 'pending')
        self.assertEqual(line.attempts, 1)

        line._process_one()
        line._process_one()
        self.assertEqual(line.state, 'failed')
        self.assertEqual(line.attempts, 3)
        self.assertIn('simulated API failure', line.error)
        self.assertTrue(
            self.backend.activity_ids,
            "a permanently failed line must raise an activity, not fail silently")

    def test_cron_processes_pending_lines_in_batches(self):
        client = self._install_fake_client(responses={
            str(i): {'id': i, 'email': 'c%s@example.com' % i, 'billing': {}}
            for i in range(1000, 1005)
        })
        Queue = self.env['dotbd.ecommerce.queue.line']
        for i in range(1000, 1005):
            Queue.enqueue(self.backend, 'customer.created', 'customer', i,
                          'customer.created:%s:2026-01-01T00:00:00' % i)

        Queue._cron_process_queue()
        # Scoped to this backend: an unscoped count also sees queue lines a
        # real shop left in the database, so the assertion only held on a
        # pristine one.
        self.assertEqual(Queue.search_count([
            ('backend_id', '=', self.backend.id), ('state', '=', 'done'),
        ]), 5)
        # _cron_process_queue() is deliberately global, and _install_fake_client
        # patches the class, so on a database with other shops' pending lines the
        # fake client sees their calls too. Count only the ids this test queued.
        own_calls = [
            path for _method, path in client.calls
            if path.rsplit('/', 1)[-1] in {str(i) for i in range(1000, 1005)}
        ]
        self.assertEqual(len(own_calls), 5)

    def test_retry_action_resets_a_failed_line(self):
        self._install_fake_client(fail_ids=[902])
        line = self.env['dotbd.ecommerce.queue.line'].enqueue(
            self.backend, 'customer.updated', 'customer', 902,
            'customer.updated:902:2026-01-01T00:00:00')
        for _ in range(3):
            line._process_one()
        self.assertEqual(line.state, 'failed')

        line.action_retry()
        self.assertEqual(line.state, 'pending')
        self.assertEqual(line.attempts, 0)

    def test_skip_action_marks_a_line_skipped(self):
        line = self.env['dotbd.ecommerce.queue.line'].enqueue(
            self.backend, 'customer.updated', 'customer', 903,
            'customer.updated:903:2026-01-01T00:00:00')
        line.action_skip()
        self.assertEqual(line.state, 'skipped')

    def test_duplicate_idempotency_key_raises_at_the_database_level(self):
        """The unique constraint is the real mechanism enqueue() relies on
        (a savepoint absorbs the race, per enqueue()'s own docstring) — this
        confirms the constraint actually exists and is enforced, the same
        discipline applied to dotbd.ecommerce.binding's constraints."""
        from psycopg2.errors import UniqueViolation
        from odoo.tools import mute_logger
        Queue = self.env['dotbd.ecommerce.queue.line']
        key = 'order.updated:777:2026-01-01T00:00:00'
        Queue.enqueue(self.backend, 'order.updated', 'order', 777, key)
        with self.assertRaises(UniqueViolation), mute_logger('odoo.sql_db'):
            with self.env.cr.savepoint():
                Queue.create({
                    'backend_id': self.backend.id,
                    'topic': 'order.updated',
                    'resource': 'order',
                    'resource_id': '777',
                    'idempotency_key': key,
                })
