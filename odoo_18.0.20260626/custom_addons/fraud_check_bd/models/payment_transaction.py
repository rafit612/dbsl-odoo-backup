import logging

from odoo import models

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _set_pending(self, state_message=None, extra_allowed_states=()):
        """Trigger the fraud check as soon as a Cash on Delivery transaction is placed.

        For manual/COD providers (see `payment_custom`), the transaction goes straight to
        'pending' at checkout and the sales order stays a quotation ('sent') until staff
        manually confirm it later via `action_confirm`. Waiting for that confirmation would
        be too late: the whole point of the fraud check is to inform that exact decision.
        So we also check right here, at the earliest point a COD order is actually placed.
        """
        txs = super()._set_pending(state_message=state_message, extra_allowed_states=extra_allowed_states)
        cod_txs = txs.filtered(lambda t: t.provider_id.is_cash_on_delivery)
        for tx in cod_txs:
            for order in tx.sale_order_ids:
                if order.fraud_check_ids:
                    continue  # already checked (e.g. a retried/duplicate transaction)
                try:
                    owner = order._get_fraud_check_config_owner()
                    if owner._get_fraud_check_config().get('enabled'):
                        order._run_fraud_check(triggered_by='auto')
                except Exception:
                    _logger.exception(
                        "Automatic fraud check failed for order %s on COD transaction %s",
                        order.name, tx.id,
                    )
        return txs
