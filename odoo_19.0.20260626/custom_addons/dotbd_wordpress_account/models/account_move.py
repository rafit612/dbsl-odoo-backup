# -*- coding: utf-8 -*-
"""Odoo credit note → WooCommerce refund (the other direction of F-06.3/06.4:
_woo_import_refunds in ecommerce_backend.py handles Woo → Odoo).

Posting a credit note never calls WooCommerce itself. It records a queue
line (INTEGRATION_PLAN.md §4: "no network I/O inside ORM hooks", "record the
queue line before the POST"); the sync-queue worker sends it, retries a
network failure up to 3 times, then raises an activity on the shop. That way
a shop that is down can never lose a refund, and a posting that rolls back
can never leave a refund on the shop that Odoo does not have.
"""
from odoo import models

REFUND_EXPORT_TOPIC = 'refund.export'


class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_post(self):
        result = super().action_post()
        for move in self:
            if move.move_type == 'out_refund':
                move._woo_enqueue_refund_export()
        return result

    def _woo_refund_export_target(self):
        """(backend, order) this credit note should be exported to, or
        (None, None) when it must not be: already bound (a credit note this
        connector created FROM a WooCommerce refund is bound before it is
        posted — see _woo_create_credit_note — precisely so it never loops
        back), not a reversal of a shop order's invoice, or not WooCommerce.
        """
        self.ensure_one()
        none = (None, None)
        if self.env['dotbd.ecommerce.binding'].search_count([
            ('model_name', '=', 'account.move'), ('res_id', '=', self.id),
        ], limit=1):
            return none
        origin_invoice = self.reversed_entry_id
        if not origin_invoice:
            return none
        order = origin_invoice.line_ids.sale_line_ids.order_id[:1]
        if not order or not order.ecommerce_backend_id:
            return none
        backend = order.ecommerce_backend_id
        if backend.platform != 'woocommerce' or not order.ecommerce_external_id:
            return none
        return backend, order

    def _woo_enqueue_refund_export(self):
        self.ensure_one()
        backend, _order = self._woo_refund_export_target()
        if not backend:
            return False
        return self.env['dotbd.ecommerce.queue.line'].enqueue(
            backend, REFUND_EXPORT_TOPIC, 'credit_note', self.id,
            '%s:%s' % (REFUND_EXPORT_TOPIC, self.id))

    def _woo_export_refund_if_needed(self):
        """Send this credit note to WooCommerce as a refund on its origin
        order. Called by the queue worker. Raises on any API error so the
        queue line is retried instead of the refund being silently lost;
        does nothing when the credit note is already bound (exported, or
        created from a WooCommerce refund in the first place).
        """
        self.ensure_one()
        backend, order = self._woo_refund_export_target()
        if not backend:
            return None
        payload = {
            'amount': '%.2f' % abs(self.amount_total),
            'reason': self.ref or '',
            # Always false: WooCommerce would otherwise ask the payment
            # gateway itself to move money. The refund already happened in
            # Odoo (or the gateway directly); this call only records it on
            # the shop side, never triggers a second, real refund.
            'api_refund': False,
        }
        response = backend._get_woo_client().post(
            'orders/%s/refunds' % order.ecommerce_external_id, payload)
        if not (response and response.get('id')):
            raise ValueError('WooCommerce returned no refund id for credit note %s' % self.name)
        return self.env['dotbd.ecommerce.binding'].bind(
            backend, self, response['id'], direction='export')
