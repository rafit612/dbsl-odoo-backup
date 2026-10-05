from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..models.metal_access import require_feature


class MetalLcPayment(models.TransientModel):
    """The bank pays the LC once; the amount is shared over the vendor bills of the shipping lists under it.

    T038D and T043A under one LC: one LC payment, 71,455.41 on the bill of T038D and 169,833.69 on the bill of T043A
    (client 2026-10-05). Each share is a payment of its own bill, at the same rate, marked as an LC payment; when a bill is
    paid in full (the TT balance too) its goods get their cost.
    """
    _name = 'metal.lc.payment'
    _description = 'LC Payment'
    _check_company_auto = True

    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', required=True, readonly=True)
    company_id = fields.Many2one(related='lc_id.company_id')
    company_currency_id = fields.Many2one(related='company_id.currency_id', string='Company Currency')
    currency_id = fields.Many2one('res.currency', 'Currency', readonly=True,
                                  help="The currency of the supplier's invoices.")
    date = fields.Date(required=True, default=fields.Date.context_today)
    journal_id = fields.Many2one('account.journal', 'Paid From', required=True, check_company=True,
                                 domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]")
    rate = fields.Float('Rate', digits=(12, 6), compute='_compute_rate', store=True, readonly=False,
                        help="Company currency for one unit of the invoice currency: the rate of the payment date, "
                             "or the one on the bank's advice.")
    needs_rate = fields.Boolean(compute='_compute_needs_rate')
    reference = fields.Char('Reference', help="The bank advice of this LC payment.")
    amount = fields.Monetary('LC Amount Paid', currency_field='currency_id', required=True,
                             help="What the bank paid under the LC, in the currency of the invoices. It is shared over "
                                  "the bills below; change a share if the LC pays them differently.")
    line_ids = fields.One2many('metal.lc.payment.line', 'wizard_id', 'Bills')

    @api.depends('currency_id', 'company_currency_id')
    def _compute_needs_rate(self):
        for wizard in self:
            wizard.needs_rate = bool(wizard.currency_id) and wizard.currency_id != wizard.company_currency_id

    @api.depends('date', 'currency_id', 'company_currency_id')
    def _compute_rate(self):
        for wizard in self:
            if wizard.currency_id and wizard.currency_id != wizard.company_currency_id:
                wizard.rate = wizard.currency_id._get_conversion_rate(
                    wizard.currency_id, wizard.company_currency_id, wizard.company_id,
                    wizard.date or fields.Date.context_today(wizard))
            else:
                wizard.rate = 0.0

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        lc = self.env['metal.lc'].browse(self.env.context.get('active_id') or values.get('lc_id'))
        if not lc:
            return values
        packings = self.env['metal.packing.list'].sudo().search([('lc_id', '=', lc.id)])
        bills = packings.bill_id.filtered(lambda b: b.state == 'posted' and b.amount_residual > 0)
        if not bills:
            raise UserError(self.env._(
                "No posted vendor bill with something to pay under %s. Create the vendor bill of each shipping list "
                "(Invoice & Payments tab) and post it first.", lc.name))
        if len(bills.currency_id) > 1:
            raise UserError(self.env._("The bills under %s are in different currencies.", lc.name))
        journal = self.env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', lc.company_id.id)], limit=1)
        values.update({
            'lc_id': lc.id, 'currency_id': bills.currency_id.id, 'journal_id': journal.id,
            'line_ids': [Command.create({'bill_id': bill.id}) for bill in bills.sorted('id')],
        })
        return values

    def _mt_allocate(self):
        """Share the LC amount over the bills by what each still has to pay; the last takes the rounding."""
        self.ensure_one()
        lines = self.line_ids
        total_due = sum(lines.mapped('due'))
        if not lines or not total_due:
            return
        left = self.amount
        for line in lines[:-1]:
            share = self.currency_id.round(self.amount * line.due / total_due)
            line.amount = share
            left -= share
        lines[-1].amount = self.currency_id.round(left)

    @api.onchange('amount')
    def _onchange_amount(self):
        self._mt_allocate()

    @api.model_create_multi
    def create(self, vals_list):
        wizards = super().create(vals_list)
        for wizard in wizards:
            if wizard.amount and not any(wizard.line_ids.mapped('amount')):
                wizard._mt_allocate()
        return wizards

    def action_pay(self):
        self.ensure_one()
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        if not self.journal_id:
            raise UserError(self.env._("Choose the account the LC was paid from."))
        lines = self.line_ids.filtered(lambda l: l.amount)
        if not lines:
            raise UserError(self.env._("Type the LC amount paid."))
        if self.currency_id.compare_amounts(sum(lines.mapped('amount')), self.amount):
            raise UserError(self.env._(
                "The shares on the bills (%(shares)s) must add up to the LC amount paid (%(amount)s).",
                shares=self.currency_id.format(sum(lines.mapped('amount'))), amount=self.currency_id.format(self.amount)))
        for line in lines:
            if line.amount < 0 or self.currency_id.compare_amounts(line.amount, line.due) > 0:
                raise UserError(self.env._(
                    "%(bill)s has only %(due)s left to pay.", bill=line.bill_id.display_name,
                    due=self.currency_id.format(line.due)))
        if self.needs_rate and self.rate <= 0:
            raise UserError(self.env._("Type the rate of this LC payment."))
        payments = self.env['account.payment']
        for line in lines:
            register = self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=line.bill_id.ids).create({
                    'amount': line.amount, 'payment_date': self.date, 'journal_id': self.journal_id.id,
                    'communication': self.reference or self.lc_id.name, 'mt_payment_kind': 'lc'})
            if self.needs_rate:
                register.mt_rate = self.rate
            payments |= register._create_payments()
        payments.write({'mt_lc_id': self.lc_id.id})
        self.lc_id.message_post(body=self.env._(
            "LC payment %(amount)s at rate %(rate)s shared over: %(bills)s.",
            amount=self.currency_id.format(self.amount), rate=self.rate or 1.0,
            bills=', '.join('%s %s' % (l.packing_id.name, self.currency_id.format(l.amount)) for l in lines)))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('LC payment registered'),
                       'message': self.env._('%s bill(s) paid.', len(lines)),
                       'next': {'type': 'ir.actions.act_window_close'}},
        }


class MetalLcPaymentLine(models.TransientModel):
    _name = 'metal.lc.payment.line'
    _description = 'LC Payment Share'

    wizard_id = fields.Many2one('metal.lc.payment', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='wizard_id.currency_id')
    bill_id = fields.Many2one('account.move', 'Vendor Bill', required=True, readonly=True)
    packing_id = fields.Many2one(related='bill_id.mt_packing_id', string='Shipping List')
    invoice_amount = fields.Monetary(related='bill_id.amount_total', currency_field='currency_id', string='Invoice')
    due = fields.Monetary(related='bill_id.amount_residual', currency_field='currency_id', string='Still to Pay')
    amount = fields.Monetary('LC Share', currency_field='currency_id')
