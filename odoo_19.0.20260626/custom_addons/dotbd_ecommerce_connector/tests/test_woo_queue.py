# -*- coding: utf-8 -*-
"""The sync queue: enqueue dedup, batch processing, retry/failure counting,
and the job-handler registry — using a fake WooCommerce client so no HTTP
call is made.
"""
from datetime import datetime, timedelta

from freezegun import freeze_time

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
        # Bridge modules add their own (e.g. dotbd_ecommerce_account's
        # 'credit_note'), so check core's are there rather than an exact set.
        self.assertLessEqual({'order', 'product', 'customer'}, set(handlers))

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

    # ------------------------------------------------------------- cleanup --
    def _aged_line(self, key, state, days_old):
        line = self.env['dotbd.ecommerce.queue.line'].enqueue(
            self.backend, 'order.updated', 'order', key, 'gc:%s' % key)
        line.state = state
        self.env.cr.execute(
            "UPDATE dotbd_ecommerce_queue_line SET create_date = now() - interval '%s days' "
            "WHERE id = %s", (days_old, line.id))
        line.invalidate_recordset(['create_date'])
        return line

    def test_autovacuum_removes_old_finished_lines_only(self):
        self.backend.queue_retention_days = 30
        old_done = self._aged_line(1, 'done', 40)
        old_skipped = self._aged_line(2, 'skipped', 40)
        old_failed = self._aged_line(3, 'failed', 40)
        recent_done = self._aged_line(4, 'done', 5)
        self.env['dotbd.ecommerce.queue.line']._gc_finished_lines()
        self.assertFalse(old_done.exists())
        self.assertFalse(old_skipped.exists())
        self.assertTrue(old_failed.exists(), "failed lines are a to-do list, never vacuumed")
        self.assertTrue(recent_done.exists())

    def test_retention_zero_keeps_everything(self):
        self.backend.queue_retention_days = 0
        line = self._aged_line(5, 'done', 400)
        self.env['dotbd.ecommerce.queue.line']._gc_finished_lines()
        self.assertTrue(line.exists())

    # ----------------------------------------------------- incremental sync --
    def test_sync_window_is_stamped_from_the_start_of_the_run(self):
        """A record modified while the sync is running must fall inside the
        next run's window, so the stamp is taken before the imports, not after."""
        backend = self.backend
        backend.write({'sync_products': False, 'sync_customers': False, 'sync_orders': True})
        with freeze_time('2026-11-01 10:00:00') as clock:
            def slow_import_orders(record):
                clock.tick(timedelta(minutes=5))  # the import takes five minutes
                return True
            self.patch(type(backend), 'action_import_orders', slow_import_orders)
            backend.action_sync_all()
        self.assertEqual(backend.import_from_date, datetime(2026, 11, 1, 10, 0, 0))
        self.assertEqual(backend.last_sync_date, datetime(2026, 11, 1, 10, 5, 0))

    def test_enqueue_wakes_the_worker_when_it_is_active(self):
        cron = self.env.ref('dotbd_ecommerce_connector.ir_cron_ecommerce_process_queue')
        Trigger = self.env['ir.cron.trigger']
        cron.active = True
        before = Trigger.search_count([('cron_id', '=', cron.id)])
        self.env['dotbd.ecommerce.queue.line'].enqueue(
            self.backend, 'order.created', 'order', 9101, 'wake:9101')
        self.assertEqual(Trigger.search_count([('cron_id', '=', cron.id)]), before + 1)
        # A duplicate delivery does not trigger again.
        self.env['dotbd.ecommerce.queue.line'].enqueue(
            self.backend, 'order.created', 'order', 9101, 'wake:9101')
        self.assertEqual(Trigger.search_count([('cron_id', '=', cron.id)]), before + 1)

    def test_enqueue_does_not_wake_an_inactive_worker(self):
        cron = self.env.ref('dotbd_ecommerce_connector.ir_cron_ecommerce_process_queue')
        cron.active = False
        before = self.env['ir.cron.trigger'].search_count([('cron_id', '=', cron.id)])
        self.env['dotbd.ecommerce.queue.line'].enqueue(
            self.backend, 'order.created', 'order', 9102, 'wake:9102')
        self.assertEqual(self.env['ir.cron.trigger'].search_count([('cron_id', '=', cron.id)]), before)


    def test_turn_on_automatic_sync_button(self):
        crons = self.backend._auto_sync_crons()
        self.assertTrue(crons)
        crons.write({'active': False})
        self.backend.invalidate_recordset(['auto_sync_active'])
        self.assertFalse(self.backend.auto_sync_active)
        self.backend.action_enable_auto_sync()
        self.assertTrue(all(crons.mapped('active')))
        self.backend.invalidate_recordset(['auto_sync_active'])
        self.assertTrue(self.backend.auto_sync_active)
