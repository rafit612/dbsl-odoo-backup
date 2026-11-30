# -*- coding: utf-8 -*-
"""One row per unit of asynchronous work: a webhook delivery or a missed
change the polling cron picked up. Processed by a cron worker in small
batches, with per-line retry — a failure on one record must never lose or
silently retry-forever a webhook, and must never block any other record.

No dependency on OCA's `queue_job`: this is a plain Odoo model + cron, so it
installs anywhere `dotbd_wordpress_connector` itself does (Odoo.sh included).
"""
import inspect
import logging
from datetime import timedelta

from odoo import _, api, fields, models

from ..tools.woocommerce_api import WooCommerceUnavailable

_logger = logging.getLogger(__name__)

# A line that has failed this many times stops retrying automatically and
# needs a human (Retry button) or a code fix.
MAX_ATTEMPTS = 3

# Back-off while the shop is unreachable: 1, 2, 4, 8 … minutes, capped. A
# line waiting for the shop never fails — it goes out when the shop is back.
WAIT_MAX_MINUTES = 60

# How many lines one cron run processes before committing and moving on —
# keeps one slow/stuck backend from starving every other backend's queue,
# and keeps a single cron tick bounded regardless of backlog size.
BATCH_SIZE = 20


class EcommerceQueueLine(models.Model):
    _name = 'dotbd.ecommerce.queue.line'
    _description = 'E-commerce Sync Queue Line'
    _order = 'id desc'  # newest on top in the list; the worker sorts oldest-first itself
    _rec_name = 'idempotency_key'

    backend_id = fields.Many2one(
        'dotbd.ecommerce.backend', string='Backend',
        required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(
        related='backend_id.company_id', store=True, index=True)
    topic = fields.Char(
        required=True,
        help="WooCommerce webhook topic, e.g. order.updated, or "
             "'<resource>.poll' for a line the polling cron created.")
    resource = fields.Selection([
        ('order', 'Order'),
        ('product', 'Product'),
        ('customer', 'Customer'),
        ('product_export', 'Product → shop'),
        ('product_delete', 'Product removed from shop'),
        ('order_note', 'Order note → shop'),
        ('order_status', 'Order status → shop'),
    ], required=True, index=True)
    resource_id = fields.Char(
        string='Shop Resource ID', required=True,
        help="Primary key of the record on the shop side.")
    idempotency_key = fields.Char(
        required=True, index=True,
        help="'{topic}:{resource_id}:{date_modified_gmt}' — a webhook "
             "delivered twice, or a change both a webhook and the polling "
             "cron pick up, produce the same key and collapse to one line.")
    payload = fields.Json(
        help="Raw webhook body, kept for troubleshooting. Never trusted as "
             "the source of truth — the handler always re-fetches the "
             "record from the API before acting on it.")
    state = fields.Selection([
        ('pending', 'Pending'),
        ('done', 'Done'),
        ('failed', 'Failed'),
        ('skipped', 'Skipped'),
    ], default='pending', required=True, index=True)
    attempts = fields.Integer(default=0)
    waits = fields.Integer(
        default=0, help="Times this line found the shop unreachable. These do "
                        "not count as failures: the line keeps waiting.")
    next_attempt_at = fields.Datetime(
        index=True, help="Not processed before this time (set while the shop "
                         "is unreachable).")
    error = fields.Text()
    date_done = fields.Datetime()

    _idempotency_uniq = models.Constraint(
        'unique(backend_id, idempotency_key)',
        'This change is already queued or has already been processed.',
    )

    # ------------------------------------------------------------- enqueue --
    @api.model
    def enqueue(self, backend, topic, resource, resource_id, idempotency_key, payload=None):
        """Create a pending line, or return the existing one for the same
        key — the unique constraint is the actual mechanism (a savepoint
        absorbs the race between a webhook and the polling cron landing on
        the same change at the same time), this is just the friendly API."""
        # The usual duplicate (WooCommerce delivering a webhook twice) is
        # found here, without a failed INSERT in the server log.
        existing = self.search([('backend_id', '=', backend.id),
                                ('idempotency_key', '=', idempotency_key)], limit=1)
        if existing:
            return existing
        try:
            # The exception must propagate OUT of the `with` block for the
            # savepoint to roll back correctly (Postgres marks the
            # subtransaction aborted on the failed INSERT; catching inside
            # the block skips the rollback and the following RELEASE
            # SAVEPOINT then fails too, breaking the whole transaction).
            with self.env.cr.savepoint():
                line = self.create({
                    'backend_id': backend.id,
                    'topic': topic,
                    'resource': resource,
                    'resource_id': str(resource_id),
                    'idempotency_key': idempotency_key,
                    'payload': payload,
                })
        except Exception as exc:  # noqa: BLE001 - only the unique violation is expected here
            if 'idempotency_uniq' not in str(exc):
                raise
        else:
            # Wake the worker now instead of waiting for its next scheduled
            # tick, so a webhook reaches Odoo in seconds. Odoo ignores an
            # immediate trigger on an inactive cron (ir_cron._trigger_list),
            # so a shop whose worker is switched off is unaffected.
            cron = self.env.ref(
                'dotbd_wordpress_connector.ir_cron_ecommerce_process_queue',
                raise_if_not_found=False)
            if cron:
                cron.sudo()._trigger()
            return line
        return self.search([
            ('backend_id', '=', backend.id),
            ('idempotency_key', '=', idempotency_key),
        ], limit=1)

    # -------------------------------------------------------------- worker --
    @api.model
    def _cron_process_queue(self):
        """Process pending lines in bounded batches across every backend, so
        one very active shop cannot starve the others. Runs until the queue
        is empty or the cron's own time limit stops it (the next tick picks
        up where this one left off).

        The periodic commit only happens when genuinely running under the
        real cron dispatcher (which stamps `ir_cron_progress_id` into the
        context before invoking this method) — a direct call (a test, or a
        manual trigger outside a cron) processes and commits each line's own
        state via its own savepoint in `_process_one()`, without forcing an
        extra mid-run commit that only matters for a very large backlog.
        """
        committing = bool(self.env.context.get('ir_cron_progress_id'))
        seen = self.browse()
        while True:
            now = fields.Datetime.now()
            lines = self.search([
                ('state', '=', 'pending'), ('id', 'not in', seen.ids),
                '|', ('next_attempt_at', '=', False), ('next_attempt_at', '<=', now),
            ], limit=BATCH_SIZE, order='id')
            if not lines:
                break
            seen |= lines
            for line in lines:
                line._process_one()
            if committing:
                self.env['ir.cron']._commit_progress(processed=len(lines))
            if len(lines) < BATCH_SIZE:
                break
        return True

    def _process_one(self):
        """Process exactly one line inside its own savepoint, so a failure
        here can never roll back another line's already-committed work."""
        self.ensure_one()
        # The job runs in its shop's company (see in_shop_company).
        backend = self.backend_id.with_company(self.backend_id.company_id)
        handler = backend._get_job_handlers().get(self.resource)
        try:
            with self.env.cr.savepoint():
                if handler is None:
                    raise ValueError(_('No handler registered for resource %s', self.resource))
                if 'queue_line' in inspect.signature(handler).parameters:
                    handler(self.resource_id, queue_line=self)
                else:
                    handler(self.resource_id)
            self.write({'state': 'done', 'date_done': fields.Datetime.now(),
                        'error': False, 'next_attempt_at': False})
        except WooCommerceUnavailable as exc:
            # The shop is down / unreachable: wait and try again later, with
            # no attempt limit — nothing is lost while a shop is offline.
            waits = self.waits + 1
            delay = min(2 ** (waits - 1), WAIT_MAX_MINUTES)
            retry_at = fields.Datetime.now() + timedelta(minutes=delay)
            self.write({
                'waits': waits, 'next_attempt_at': retry_at,
                'error': _('Shop unreachable, retrying at %(at)s (wait %(n)s): %(err)s',
                           at=fields.Datetime.to_string(retry_at), n=waits, err=exc),
            })
            cron = self.env.ref('dotbd_wordpress_connector.ir_cron_ecommerce_process_queue',
                                raise_if_not_found=False)
            if cron:
                cron.sudo()._trigger(retry_at)
            _logger.info('E-commerce queue line %s waits for the shop until %s: %s',
                         self.id, retry_at, exc)
        except Exception as exc:  # noqa: BLE001 - one bad line must not stop the batch
            attempts = self.attempts + 1
            values = {'attempts': attempts, 'error': '%s: %s' % (type(exc).__name__, exc)}
            if attempts >= MAX_ATTEMPTS:
                values['state'] = 'failed'
                _logger.error(
                    'E-commerce queue line %s (%s %s) failed permanently after '
                    '%s attempts: %s', self.id, self.topic, self.resource_id,
                    attempts, exc, exc_info=True)
                self.backend_id.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=(self.backend_id.responsible_user_id or self.env.user).id,
                    summary=_('E-commerce sync failed: %s %s', self.topic, self.resource_id),
                    note=values['error'])
            else:
                _logger.warning(
                    'E-commerce queue line %s (%s %s) failed attempt %s/%s: %s',
                    self.id, self.topic, self.resource_id, attempts, MAX_ATTEMPTS, exc)
            self.write(values)

    # ------------------------------------------------------------ cleanup --
    @api.autovacuum
    def _gc_finished_lines(self):
        """Delete done/skipped lines past each backend's retention period
        (F-01.4). Failed lines stay: they are a to-do list, not history."""
        now = fields.Datetime.now()
        backends = self.env['dotbd.ecommerce.backend'].with_context(active_test=False).search([
            ('queue_retention_days', '>', 0)])
        for backend in backends:
            old = self.search([
                ('backend_id', '=', backend.id),
                ('state', 'in', ('done', 'skipped')),
                ('create_date', '<', now - timedelta(days=backend.queue_retention_days)),
            ])
            old.unlink()

    # ------------------------------------------------------------- actions --
    def action_retry(self):
        for line in self:
            line.write({'state': 'pending', 'attempts': 0, 'waits': 0,
                        'next_attempt_at': False, 'error': False})
        return True

    def action_skip(self):
        self.write({'state': 'skipped'})
        return True
