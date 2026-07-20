"""
shurjoPay-specific smart button on sales orders/quotations.

Unlike `account.move`, core `sale` does not ship a "Payment Transaction" smart button even
though `sale.order.transaction_ids` already exists. This adds one, filtered to shurjoPay.
"""

from odoo import fields, models, api, _


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    shurjopay_transaction_ids = fields.Many2many(
        'payment.transaction',
        string="shurjoPay Transactions",
        compute='_compute_shurjopay_transaction_ids',
    )
    shurjopay_transaction_count = fields.Integer(
        string="shurjoPay Transaction Count",
        compute='_compute_shurjopay_transaction_ids',
    )

    @api.depends('transaction_ids', 'transaction_ids.provider_code')
    def _compute_shurjopay_transaction_ids(self):
        for order in self:
            txs = order.transaction_ids.filtered(lambda tx: tx.provider_code == 'shurjopay')
            order.shurjopay_transaction_ids = txs
            order.shurjopay_transaction_count = len(txs)

    def action_view_shurjopay_transactions(self):
        """Open the shurjoPay transaction(s) linked to this sales order."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('payment.action_payment_transaction')
        txs = self.shurjopay_transaction_ids
        if len(txs) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = txs.id
            action['views'] = []
        else:
            action['domain'] = [('id', 'in', txs.ids)]
        return action
