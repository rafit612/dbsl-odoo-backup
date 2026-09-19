# -*- coding: utf-8 -*-
"""Odoo credit note → WooCommerce refund (the other direction of F-06.3/06.4:
_woo_import_refunds in ecommerce_backend.py handles Woo → Odoo)."""
import logging

from odoo import models

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_post(self):
        result = super().action_post()
        for move in self:
            if move.move_type == 'out_refund':
                move._woo_export_refund_if_needed()
        return result

    def _woo_export_refund_if_needed(self):
        """Push this credit note to WooCommerce as a refund on its origin
        order — but only if it doesn't already have a binding. A credit
        note this connector itself created from a WooCommerce refund
        (_woo_create_credit_note) is bound the moment it's created,
        specifically so this method never sends it back and loops.
        """
        self.ensure_one()
        binding_model = self.env['dotbd.ecommerce.binding']
        if binding_model.search([
            ('model_name', '=', 'account.move'), ('res_id', '=', self.id),
        ], limit=1):
            return

        origin_invoice = self.reversed_entry_id
        if not origin_invoice:
            return
        order = origin_invoice.line_ids.sale_line_ids.order_id[:1]
        if not order or not order.ecommerce_backend_id:
            return
        backend = order.ecommerce_backend_id
        if backend.platform != 'woocommerce' or not order.ecommerce_external_id:
            return

        payload = {
            'amount': '%.2f' % abs(self.amount_total),
            'reason': self.ref or '',
            # Always false: WooCommerce would otherwise ask the payment
            # gateway itself to move money. The refund already happened in
            # Odoo (or the gateway directly); this call only records it on
            # the shop side, never triggers a second, real refund.
            'api_refund': False,
        }
        try:
            response = backend._get_woo_client().post(
                'orders/%s/refunds' % order.ecommerce_external_id, payload)
        except Exception:  # noqa: BLE001 - posting a credit note must not fail on a network error
            _logger.exception(
                'E-commerce backend %s: could not record credit note %s as '
                'a refund on WooCommerce order %s.',
                backend.name, self.name, order.ecommerce_external_id)
            return
        if response and response.get('id'):
            binding_model.bind(backend, self, response['id'], direction='export')
