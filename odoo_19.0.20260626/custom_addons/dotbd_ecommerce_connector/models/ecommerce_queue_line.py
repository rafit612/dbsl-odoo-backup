# -*- coding: utf-8 -*-
"""One row per unit of asynchronous work: a webhook delivery or a missed
change the polling cron picked up. Processed by a cron worker in small
batches, with per-line retry — a failure on one record must never lose or
silently retry-forever a webhook, and must never block any other record.

No dependency on OCA's `queue_job`: this is a plain Odoo model + cron, so it
installs anywhere `dotbd_ecommerce_connector` itself does (Odoo.sh included).
"""
import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)

# A line that has failed this many times stops retrying automatically and
# needs a human (Retry button) or a code fix.
MAX_ATTEMPTS = 3

# How many lines one cron run processes before committing and moving on —
# keeps one slow/stuck backend from starving every other backend's queue,
# and keeps a single cron tick bounded regardless of backlog size.
BATCH_SIZE = 20


class EcommerceQueueLine(models.Model):
    _name = 'dotbd.ecommerce.queue.line'
    _description = 'E-commerce Sync Queue Line'
    _order = 'create_date, id'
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
        try:
            # The exception must propagate OUT of the `with` block for the
            # savepoint to roll back correctly (Postgres marks the
            # subtransaction aborted on the failed INSERT; catching inside
            # the block skips the rollback and the following RELEASE
            # SAVEPOINT then fails too, breaking the whole transaction).
            with self.env.cr.savepoint():
                return self.create({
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
        while True:
            lines = self.search([('state', '=', 'pending')], limit=BATCH_SIZE)
            if not lines:
                break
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
        handler = self.backend_id._get_job_handlers().get(self.resource)
        try:
            with self.env.cr.savepoint():
                if handler is None:
                    raise ValueError(_('No handler registered for resource %s', self.resource))
                handler(self.resource_id)
            self.write({'state': 'done', 'date_done': fields.Datetime.now(), 'error': False})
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
                    summary=_('E-commerce sync failed: %s %s', self.topic, self.resource_id),
                    note=values['error'])
            else:
                _logger.warning(
                    'E-commerce queue line %s (%s %s) failed attempt %s/%s: %s',
                    self.id, self.topic, self.resource_id, attempts, MAX_ATTEMPTS, exc)
            self.write(values)

    # ------------------------------------------------------------- actions --
    def action_retry(self):
        for line in self:
            line.write({'state': 'pending', 'attempts': 0, 'error': False})
        return True

    def action_skip(self):
        self.write({'state': 'skipped'})
        return True
