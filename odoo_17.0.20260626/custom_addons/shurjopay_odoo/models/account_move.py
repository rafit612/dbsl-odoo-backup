"""
shurjoPay-specific smart button on customer invoices.

Core `account_payment` already adds a generic "Payment Transaction" smart button and posts
chatter messages for any provider. This adds a shurjoPay-filtered equivalent so users can
see at a glance, among possibly several providers, which invoices were paid via shurjoPay.
"""

from odoo import fields, models, api, _


class AccountMove(models.Model):
    _inherit = 'account.move'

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
        for move in self:
            txs = move.transaction_ids.filtered(lambda tx: tx.provider_code == 'shurjopay')
            move.shurjopay_transaction_ids = txs
            move.shurjopay_transaction_count = len(txs)

    def action_view_shurjopay_transactions(self):
        """Open the shurjoPay transaction(s) linked to this invoice."""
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
