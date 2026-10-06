from odoo import api, fields, models
from odoo.exceptions import UserError


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    mt_payment_kind = fields.Selection(
        [('lc', 'LC payment (bank)'), ('tt', 'TT (paid directly)')], 'Paid By', copy=False,
        help="How the supplier of a shipping list was paid: by the LC (the bank pays) or by TT (the company pays).")
    mt_lc_id = fields.Many2one('metal.lc', 'Letter of Credit', copy=False, index='btree_not_null',
                               help="The LC whose payment this is (made from the LC: Register LC Payment).")
    mt_rate = fields.Float(
        'Rate', digits=(12, 6), copy=False,
        help="Company currency for one unit of the payment currency, as the bank gave it for this payment. Odoo "
             "keeps one rate per currency per day, so an LC and a TT on the same day need their own.")

    mt_cost_amount = fields.Monetary('Cost', currency_field='company_currency_id', compute='_compute_mt_cost',
                                     help="What this payment cost, in company currency.")
    mt_effective_rate = fields.Float('Real Rate', digits=(12, 6), compute='_compute_mt_cost',
                                     help="Company currency for one unit of the payment currency, as it really was.")

    @api.depends('amount', 'amount_company_currency_signed')
    def _compute_mt_cost(self):
        for payment in self:
            payment.mt_cost_amount = abs(payment.amount_company_currency_signed)
            payment.mt_effective_rate = payment.mt_cost_amount / payment.amount if payment.amount else 0.0

    def _prepare_move_lines_per_type(self, write_off_line_vals=None, force_balance=None):
        """The journal entry of the payment is booked at the rate typed on it, not at the daily rate."""
        self.ensure_one()
        if (self.mt_rate and force_balance is None and not write_off_line_vals
                and self.currency_id != self.company_id.currency_id):
            force_balance = self.company_id.currency_id.round(self.amount * self.mt_rate)
        return super()._prepare_move_lines_per_type(write_off_line_vals=write_off_line_vals, force_balance=force_balance)


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    mt_is_shipping_bill = fields.Boolean(compute='_compute_mt_is_shipping_bill')
    mt_needs_rate = fields.Boolean(compute='_compute_mt_is_shipping_bill')
    mt_payment_kind = fields.Selection([('lc', 'LC payment (bank)'), ('tt', 'TT (paid directly)')], 'Paid By',
                                       default='lc')
    mt_rate = fields.Float('Rate', digits=(12, 6), compute='_compute_mt_rate', store=True, readonly=False,
                           help="Company currency for one unit of the payment currency. An LC brings the rate of the "
                                "payment date; a TT is asked for: type the rate of that transfer.")

    @api.depends('line_ids', 'currency_id', 'company_currency_id')
    def _compute_mt_is_shipping_bill(self):
        for wizard in self:
            moves = wizard.line_ids.move_id
            wizard.mt_is_shipping_bill = bool(moves) and all(move.mt_packing_id for move in moves)
            wizard.mt_needs_rate = wizard.mt_is_shipping_bill and wizard.currency_id != wizard.company_currency_id

    @api.depends('mt_payment_kind', 'payment_date', 'currency_id', 'company_currency_id', 'mt_is_shipping_bill')
    def _compute_mt_rate(self):
        for wizard in self:
            if not wizard.mt_needs_rate:
                wizard.mt_rate = 0.0
            elif wizard.mt_payment_kind == 'lc':
                wizard.mt_rate = wizard.currency_id._get_conversion_rate(
                    wizard.currency_id, wizard.company_currency_id, wizard.company_id,
                    wizard.payment_date or fields.Date.context_today(wizard))
            else:
                wizard.mt_rate = 0.0  # a TT is paid at its own rate: the user types it

    def _create_payment_vals_from_wizard(self, batch_result):
        vals = super()._create_payment_vals_from_wizard(batch_result)
        if self.mt_is_shipping_bill:
            if self.mt_needs_rate and self.mt_rate <= 0:
                raise UserError(self.env._("Type the rate of this %s payment.",
                                           dict(self._fields['mt_payment_kind'].selection)[self.mt_payment_kind]))
            vals.update(mt_payment_kind=self.mt_payment_kind, mt_rate=self.mt_rate if self.mt_needs_rate else 0.0)
        return vals
