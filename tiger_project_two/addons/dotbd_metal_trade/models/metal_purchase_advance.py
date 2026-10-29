from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature


class PurchaseOrder(models.Model):
    """The supplier's Proforma Invoice (PI) and the TT advance paid against it, before any LC: a mother purchase order
    is confirmed with a PI, part of it is paid by TT, and its goods then come under one or several LCs, each with its
    own shipments (client 2026-10-29). The advance waits as money with the supplier and pays the vendor bills of the
    order's shipping lists, as TT."""
    _inherit = 'purchase.order'

    mt_pi_number = fields.Char('PI No.', tracking=True, copy=False, help="The supplier's Proforma Invoice number.")
    mt_pi_date = fields.Date('PI Date', copy=False)
    mt_pi_amount = fields.Monetary('PI Amount', currency_field='currency_id', copy=False, tracking=True,
                                   help="The value on the Proforma Invoice; empty = the order total.")
    mt_advance_payment_ids = fields.One2many('account.payment', 'mt_purchase_id', 'TT Advances')
    mt_advance_paid = fields.Monetary('TT Advance Paid', currency_field='currency_id', compute='_compute_mt_advance')
    mt_advance_used = fields.Monetary('Advance Used on Bills', currency_field='currency_id',
                                      compute='_compute_mt_advance')
    mt_advance_left = fields.Monetary('Advance Not Used Yet', currency_field='currency_id',
                                      compute='_compute_mt_advance')
    mt_advance_count = fields.Integer('TT Advance Count', compute='_compute_mt_advance')

    @api.depends('mt_advance_payment_ids.state', 'mt_advance_payment_ids.amount',
                 'mt_advance_payment_ids.move_id.line_ids.amount_residual_currency')
    def _compute_mt_advance(self):
        for order in self:
            payments = order.mt_advance_payment_ids.filtered(lambda p: p.state not in ('draft', 'canceled', 'rejected'))
            paid = sum(p.currency_id._convert(p.amount, order.currency_id, order.company_id, p.date)
                       if p.currency_id != order.currency_id else p.amount for p in payments)
            left = sum(abs(line.amount_residual_currency) for line in payments._mt_advance_lines())
            order.mt_advance_paid = paid
            order.mt_advance_left = min(left, paid)
            order.mt_advance_used = paid - order.mt_advance_left
            order.mt_advance_count = len(order.mt_advance_payment_ids)

    def action_mt_pay_tt_advance(self):
        """Pay the supplier by TT against the PI, before the goods: a payment of this order, kept as advance."""
        self.ensure_one()
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        if self.state not in ('purchase', 'done'):
            raise UserError(self.env._('Confirm the purchase order first.'))
        due = (self.mt_pi_amount or self.amount_total) - self.mt_advance_paid
        return {
            'type': 'ir.actions.act_window', 'res_model': 'account.payment', 'view_mode': 'form',
            'views': [(False, 'form')], 'target': 'new', 'name': self.env._('TT Advance'),
            'context': {
                'default_payment_type': 'outbound', 'default_partner_type': 'supplier',
                'default_partner_id': self.partner_id.commercial_partner_id.id,
                'default_amount': max(due, 0.0), 'default_currency_id': self.currency_id.id,
                'default_mt_payment_kind': 'tt', 'default_mt_purchase_id': self.id,
                'default_memo': self.env._('TT advance %(order)s%(pi)s', order=self.name,
                                           pi=' / PI %s' % self.mt_pi_number if self.mt_pi_number else ''),
            },
        }

    def action_mt_view_advances(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'account.payment', 'name': self.env._('TT Advances'),
                'view_mode': 'list,form', 'views': [(False, 'list'), (False, 'form')],
                'domain': [('mt_purchase_id', '=', self.id)], 'context': {'create': False}}


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    mt_purchase_id = fields.Many2one('purchase.order', 'Advance for Order', copy=False, index='btree_not_null',
                                     help="A TT paid against this order's Proforma Invoice before the goods: it pays "
                                          "the vendor bills of the order's shipping lists.")

    def _mt_advance_lines(self):
        """The payable lines of these advances still open (not used on a bill yet)."""
        return self.move_id.line_ids.filtered(
            lambda l: l.account_id.account_type == 'liability_payable' and not l.reconciled
            and l.parent_state == 'posted')

    def action_post(self):
        result = super().action_post()
        for payment in self.filtered('mt_purchase_id'):
            order = payment.mt_purchase_id
            order.message_post(body=self.env._('TT advance of %(amount)s paid by %(user)s (%(payment)s).',
                                               amount=payment.currency_id.format(payment.amount),
                                               user=self.env.user.name, payment=payment.name))
            # bills already posted for this order's shipping lists take it at once
            bills = self.env['account.move'].search([
                ('mt_packing_id.goods_ids.purchase_id', '=', order.id), ('state', '=', 'posted'),
                ('move_type', '=', 'in_invoice'), ('payment_state', 'in', ('not_paid', 'partial'))], order='invoice_date, id')
            bills._mt_use_purchase_advances()
        return result


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        posted.filtered(lambda m: m.move_type == 'in_invoice' and m.mt_packing_id)._mt_use_purchase_advances()
        return posted

    def _mt_use_purchase_advances(self):
        """A shipping list's bill is paid first by the TT advances of its purchase orders, oldest first."""
        for bill in self:
            orders = bill.mt_packing_id.goods_ids.purchase_id
            payments = self.env['account.payment'].sudo().search(
                [('mt_purchase_id', 'in', orders.ids), ('state', 'not in', ('draft', 'canceled', 'rejected'))],
                order='date, id')
            used = []
            for line in payments._mt_advance_lines():
                if bill.currency_id.is_zero(bill.amount_residual) or bill.payment_state not in ('not_paid', 'partial'):
                    break
                if line.currency_id != bill.currency_id:
                    continue
                before = bill.amount_residual
                bill.js_assign_outstanding_line(line.id)
                if bill.currency_id.compare_amounts(before, bill.amount_residual):
                    used.append(Markup('<li>%s: %s</li>') % (line.payment_id.name or line.move_id.name,
                                                            bill.currency_id.format(before - bill.amount_residual)))
            if used:
                bill.message_post(body=Markup('<p><b>%s</b></p><ul>%s</ul>') % (
                    self.env._('TT advance of the purchase order used on this bill:'), Markup('').join(used)))
