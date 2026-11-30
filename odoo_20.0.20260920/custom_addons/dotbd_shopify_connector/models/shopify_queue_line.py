# -*- coding: utf-8 -*-
"""One row per unit of asynchronous work: a webhook delivery, a change the
scheduled sync picked up, or a change to send to Shopify. Processed by a cron
worker in small batches with per-line retry: one bad record never blocks the
others, and nothing is lost while Shopify is unreachable.

A plain Odoo model + cron (no OCA queue_job), so it installs anywhere,
Odoo.sh included.
"""
import inspect
import logging
from datetime import timedelta

from odoo import _, api, fields, models

from ..tools.shopify_api import ShopifyUnavailable

_logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
WAIT_MAX_MINUTES = 60
BATCH_SIZE = 20
CRON_XMLID = 'dotbd_shopify_connector.ir_cron_shopify_process_queue'


class ShopifyQueueLine(models.Model):
    _name = 'dotbd.shopify.queue.line'
    _description = 'Shopify Sync Queue Line'
    _order = 'id desc'
    _rec_name = 'idempotency_key'

    store_id = fields.Many2one('dotbd.shopify.store', string='Store', required=True,
                               ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True, index=True)
    topic = fields.Char(required=True, help="Shopify webhook topic (e.g. orders/create), or "
                                            "'<resource>.poll' / '<resource>.export'.")
    resource = fields.Selection([
        ('product', 'Product'),
        ('customer', 'Customer'),
        ('order', 'Order'),
        ('product_delete', 'Product deleted on Shopify'),
        ('product_export', 'Product → Shopify'),
        ('order_cancel', 'Order cancel → Shopify'),
        ('order_fulfill', 'Order fulfilment → Shopify'),
        ('order_edit', 'Order edit → Shopify'),
        ('order_export', 'Order → Shopify'),
        ('customer_export', 'Customer → Shopify'),
    ], required=True, index=True)
    resource_id = fields.Char(string='Record', required=True,
                              help="A Shopify GID, or an Odoo id for an outgoing job.")
    idempotency_key = fields.Char(required=True, index=True,
                                  help="Webhook id, or topic + resource + updated_at: the same "
                                       "change delivered twice collapses to one line.")
    payload = fields.Json(help="Raw webhook body, for troubleshooting only: the handler always "
                               "reads the record from Shopify again before acting.")
    state = fields.Selection([('pending', 'Pending'), ('done', 'Done'), ('failed', 'Failed'),
                              ('skipped', 'Skipped')], default='pending', required=True, index=True)
    attempts = fields.Integer(default=0)
    waits = fields.Integer(default=0, help="Times Shopify was unreachable (not failures).")
    next_attempt_at = fields.Datetime(index=True)
    error = fields.Text()
    date_done = fields.Datetime()

    _idempotency_uniq = models.Constraint(
        'unique(store_id, idempotency_key)', 'This change is already queued or processed.')

    @api.model
    def enqueue(self, store, topic, resource, resource_id, idempotency_key, payload=None):
        existing = self.search([('store_id', '=', store.id), ('idempotency_key', '=', idempotency_key)],
                               limit=1)
        if existing:
            return existing
        try:
            with self.env.cr.savepoint():
                line = self.create({'store_id': store.id, 'topic': topic, 'resource': resource,
                                    'resource_id': str(resource_id), 'idempotency_key': idempotency_key,
                                    'payload': payload})
        except Exception as exc:  # noqa: BLE001 - only the unique violation is expected
            if 'idempotency_uniq' not in str(exc):
                raise
            return self.search([('store_id', '=', store.id), ('idempotency_key', '=', idempotency_key)],
                               limit=1)
        cron = self.env.ref(CRON_XMLID, raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()
        return line

    @api.model
    def _cron_process_queue(self):
        committing = bool(self.env.context.get('ir_cron_progress_id'))
        seen = self.browse()
        while True:
            now = fields.Datetime.now()
            lines = self.search([('state', '=', 'pending'), ('id', 'not in', seen.ids),
                                 '|', ('next_attempt_at', '=', False), ('next_attempt_at', '<=', now)],
                                limit=BATCH_SIZE, order='id')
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
        self.ensure_one()
        store = self.store_id.with_company(self.store_id.company_id)
        handler = store._get_job_handlers().get(self.resource)
        try:
            with self.env.cr.savepoint():
                if handler is None:
                    raise ValueError(_('No handler for %s', self.resource))
                if 'queue_line' in inspect.signature(handler).parameters:
                    handler(self.resource_id, queue_line=self)
                else:
                    handler(self.resource_id)
            self.write({'state': 'done', 'date_done': fields.Datetime.now(), 'error': False,
                        'next_attempt_at': False})
        except ShopifyUnavailable as exc:
            waits = self.waits + 1
            retry_at = fields.Datetime.now() + timedelta(minutes=min(2 ** (waits - 1), WAIT_MAX_MINUTES))
            self.write({'waits': waits, 'next_attempt_at': retry_at,
                        'error': _('Shopify unreachable, retrying at %(at)s: %(err)s',
                                   at=fields.Datetime.to_string(retry_at), err=exc)})
            cron = self.env.ref(CRON_XMLID, raise_if_not_found=False)
            if cron:
                cron.sudo()._trigger(retry_at)
        except Exception as exc:  # noqa: BLE001 - one bad line must not stop the batch
            attempts = self.attempts + 1
            values = {'attempts': attempts, 'error': '%s: %s' % (type(exc).__name__, exc)}
            if attempts >= MAX_ATTEMPTS:
                values['state'] = 'failed'
                _logger.error('Shopify queue line %s (%s %s) failed: %s', self.id, self.topic,
                              self.resource_id, exc, exc_info=True)
                self.store_id.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=(self.store_id.responsible_user_id or self.env.user).id,
                    summary=_('Shopify sync failed: %s %s', self.topic, self.resource_id),
                    note=values['error'])
            self.write(values)

    @api.autovacuum
    def _gc_finished_lines(self):
        now = fields.Datetime.now()
        for store in self.env['dotbd.shopify.store'].with_context(active_test=False).search(
                [('queue_retention_days', '>', 0)]):
            self.search([('store_id', '=', store.id), ('state', 'in', ('done', 'skipped')),
                         ('create_date', '<', now - timedelta(days=store.queue_retention_days))]).unlink()

    def action_retry(self):
        self.write({'state': 'pending', 'attempts': 0, 'waits': 0, 'next_attempt_at': False,
                    'error': False})
        cron = self.env.ref(CRON_XMLID, raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()
        return True

    def action_skip(self):
        self.write({'state': 'skipped'})
        return True
