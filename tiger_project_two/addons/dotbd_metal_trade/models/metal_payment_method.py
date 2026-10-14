import re

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

PAYMENT_KINDS = [
    ('cash', 'Cash'),
    ('cheque', 'Cheque'),
    ('wallet', 'Mobile Wallet'),
    ('bank', 'Bank Transfer'),
]
# what each kind asks for when money comes in
CHEQUE_FIELDS = ('mt_cheque_number', 'mt_cheque_date', 'mt_cheque_bank')
WALLET_FIELDS = ('mt_wallet_mobile', 'mt_wallet_sender', 'mt_wallet_txn')
DETAIL_FIELDS = CHEQUE_FIELDS + WALLET_FIELDS


def check_payment_details(env, kind, values):
    """A cheque needs its number; a mobile wallet payment needs the sender's mobile and the transaction ID."""
    if kind == 'cheque' and not (values.get('mt_cheque_number') or '').strip():
        raise UserError(env._('Type the cheque number.'))
    if kind == 'wallet':
        if not (values.get('mt_wallet_mobile') or '').strip():
            raise UserError(env._("Type the sender's mobile number."))
        if not (values.get('mt_wallet_txn') or '').strip():
            raise UserError(env._('Type the transaction ID.'))


# Well-known mobile wallets per country, offered when the module sets up payment methods by itself (on install,
# upgrade or when a chart of accounts is installed). Other countries get cash, bank and cheques only; any wallet can
# be added with "Set Up Payment Methods".
WALLETS_BY_COUNTRY = {
    'BD': ['bKash', 'Nagad', 'Rocket', 'Upay'],
    'PK': ['JazzCash', 'Easypaisa'],
    'IN': ['Paytm', 'PhonePe'],
    'NP': ['eSewa', 'Khalti'],
    'KE': ['M-Pesa'],
}


class ResCompany(models.Model):
    _inherit = 'res.company'

    mt_payment_methods_ready = fields.Boolean(
        'Payment Methods Set Up', help="Cash, bank, cheque and mobile wallet journals were prepared once for this "
                                       "company; journals removed afterwards are not made again.")

    def _mt_setup_payment_methods(self):
        """Once per company, as soon as it has a chart of accounts: mark cash and bank journals, make the Cheques
        journal and the country's usual mobile wallets."""
        for company in self.filtered(lambda c: not c.mt_payment_methods_ready):
            if not company.sudo().chart_template:
                continue
            wallets = WALLETS_BY_COUNTRY.get(company.country_id.code or '', [])
            setup = self.env['metal.payment.method.setup'].sudo().create({
                'company_id': company.id, 'make_cheque': True, 'wallet_names': ', '.join(wallets)})
            setup.with_company(company)._mt_run()
            company.sudo().mt_payment_methods_ready = True


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    def _load(self, template_code, company, install_demo, force_create=True):
        result = super()._load(template_code, company, install_demo, force_create=force_create)
        company._mt_setup_payment_methods()
        return result


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    mt_method_kind = fields.Selection(
        PAYMENT_KINDS, 'Payment Method Kind',
        help="What this journal receives. Cheque and mobile wallet payments then ask for their details "
             "(cheque number, date, bank; sender mobile, name, transaction ID), shown on the invoice.")


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    mt_method_kind = fields.Selection(related='journal_id.mt_method_kind', string='Payment Method Kind', store=True)
    mt_cheque_number = fields.Char('Cheque Number', tracking=True, copy=False)
    mt_cheque_date = fields.Date('Cheque Date', tracking=True, copy=False)
    mt_cheque_bank = fields.Char('Cheque Bank', tracking=True, copy=False)
    mt_wallet_mobile = fields.Char('Sender Mobile', tracking=True, copy=False)
    mt_wallet_sender = fields.Char('Sender Name', tracking=True, copy=False)
    mt_wallet_txn = fields.Char('Transaction ID', tracking=True, copy=False, index='btree_not_null')
    mt_payment_details = fields.Char('Payment Details', compute='_compute_mt_payment_details')

    def _mt_recognise(self):
        """Confirm payments received but still In Process (Odoo's own Validate), with a note of who did it."""
        for payment in self.filtered(lambda p: p.state == 'in_process'):
            payment.action_validate()
            payment.message_post(body=self.env._('Recognised by %s.', self.env.user.name))

    @api.depends('journal_id', *DETAIL_FIELDS)
    def _compute_mt_payment_details(self):
        for payment in self:
            parts = []
            if payment.mt_cheque_number:
                parts.append(self.env._('Cheque %s', payment.mt_cheque_number))
            if payment.mt_cheque_bank:
                parts.append(payment.mt_cheque_bank)
            if payment.mt_cheque_date:
                parts.append(fields.Date.to_string(payment.mt_cheque_date))
            if payment.mt_wallet_mobile:
                parts.append(payment.mt_wallet_mobile)
            if payment.mt_wallet_sender:
                parts.append(payment.mt_wallet_sender)
            if payment.mt_wallet_txn:
                parts.append(self.env._('Txn %s', payment.mt_wallet_txn))
            payment.mt_payment_details = ' · '.join(parts)


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    mt_method_kind = fields.Selection(related='journal_id.mt_method_kind', string='Payment Method Kind')
    mt_cheque_number = fields.Char('Cheque Number')
    mt_cheque_date = fields.Date('Cheque Date')
    mt_cheque_bank = fields.Char('Cheque Bank')
    mt_wallet_mobile = fields.Char('Sender Mobile')
    mt_wallet_sender = fields.Char('Sender Name')
    mt_wallet_txn = fields.Char('Transaction ID')

    def _mt_detail_values(self):
        return {name: self[name] for name in DETAIL_FIELDS if self[name]}

    def _create_payment_vals_from_wizard(self, batch_result):
        values = super()._create_payment_vals_from_wizard(batch_result)
        values.update(self._mt_detail_values())
        return values

    def _create_payment_vals_from_batch(self, batch_result):
        values = super()._create_payment_vals_from_batch(batch_result)
        values.update(self._mt_detail_values())
        return values

    def _create_payments(self):
        for wizard in self:
            check_payment_details(self.env, wizard.mt_method_kind,
                                  {name: wizard[name] for name in DETAIL_FIELDS})
        return super()._create_payments()


class AccountMove(models.Model):
    _inherit = 'account.move'

    mt_payments_html = fields.Html('Payments Received', compute='_compute_mt_payments_html', sanitize=False)

    def _mt_received_payments(self):
        self.ensure_one()
        payments = (self.matched_payment_ids | self.reconciled_payment_ids).filtered(
            lambda p: p.state in ('in_process', 'paid'))
        return payments.sorted(lambda p: (p.date, p.id))

    def _compute_mt_payments_html(self):
        for move in self:
            if move.move_type not in ('out_invoice', 'out_refund') or move.state != 'posted':
                move.mt_payments_html = False
                continue
            payments = move._mt_received_payments()
            if not payments:
                move.mt_payments_html = False
                continue
            rows = Markup('').join(Markup(
                '<tr><td>%s</td><td>%s</td><td>%s</td><td class="text-end">%s</td></tr>') % (
                fields.Date.to_string(p.date), p.journal_id.name, p.mt_payment_details or '',
                p.currency_id.format(p.amount)) for p in payments)
            move.mt_payments_html = Markup(
                '<table class="table table-sm o_mt_payments"><thead><tr><th>%s</th><th>%s</th><th>%s</th>'
                '<th class="text-end">%s</th></tr></thead><tbody>%s</tbody></table>') % (
                self.env._('Date'), self.env._('Paid By'), self.env._('Details'), self.env._('Amount'), rows)


class MetalPaymentMethodSetup(models.TransientModel):
    """One click: journals for each way customers pay — cash, cheque, and each mobile wallet — each with its own
    account, so every method is posted and reconciled on its own."""
    _name = 'metal.payment.method.setup'
    _description = 'Set Up Payment Methods'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    make_cheque = fields.Boolean('A journal for cheques', default=True)
    wallet_names = fields.Char('Mobile Wallets', default=lambda self: ', '.join(
        WALLETS_BY_COUNTRY.get(self.env.company.country_id.code or '', [])),
        help="The mobile wallets customers pay with, separated by commas. Each gets its own journal and account.")
    result = fields.Html(readonly=True)

    def _code(self, name):
        Journal = self.env['account.journal'].sudo()
        base = (re.sub(r'[^A-Za-z0-9]', '', name).upper() or 'PAY')[:4]
        code, number = base, 1
        while Journal.search_count([('code', '=', code), ('company_id', '=', self.company_id.id)]):
            number += 1
            code = '%s%d' % (base[:3], number)
        return code

    def _journal(self, name, kind, done):
        Journal = self.env['account.journal'].sudo()
        journal = Journal.search([('company_id', '=', self.company_id.id), ('name', '=ilike', name),
                                  ('type', 'in', ('bank', 'cash'))], limit=1)
        if journal:
            if journal.mt_method_kind != kind:
                journal.mt_method_kind = kind
                done.append(self.env._('%(journal)s marked as %(kind)s', journal=journal.name,
                                       kind=dict(PAYMENT_KINDS)[kind]))
            return journal
        journal = Journal.create({'name': name, 'type': 'bank', 'code': self._code(name),
                                  'company_id': self.company_id.id, 'mt_method_kind': kind})
        done.append(self.env._('Journal created: %(journal)s (%(kind)s), account %(account)s', journal=journal.name,
                               kind=dict(PAYMENT_KINDS)[kind], account=journal.default_account_id.display_name or '-'))
        return journal

    def action_setup(self):
        self.ensure_one()
        if not self.env.user.has_group('account.group_account_manager'):
            raise UserError(self.env._('Only an accounting administrator can set up payment journals.'))
        self._mt_run()
        self.company_id.sudo().mt_payment_methods_ready = True
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'views': [(False, 'form')], 'target': 'new'}

    def _mt_run(self):
        self.ensure_one()
        done = []
        Journal = self.env['account.journal'].sudo()
        for journal in Journal.search([('company_id', '=', self.company_id.id), ('type', '=', 'cash'),
                                       ('mt_method_kind', '=', False)]):
            journal.mt_method_kind = 'cash'
            done.append(self.env._('%s marked as Cash', journal.name))
        for journal in Journal.search([('company_id', '=', self.company_id.id), ('type', '=', 'bank'),
                                       ('mt_method_kind', '=', False)]):
            journal.mt_method_kind = 'bank'
            done.append(self.env._('%s marked as Bank Transfer', journal.name))
        if self.make_cheque and not Journal.search_count([('company_id', '=', self.company_id.id),
                                                          ('mt_method_kind', '=', 'cheque')]):
            self._journal(self.env._('Cheques'), 'cheque', done)
        for name in [n.strip() for n in (self.wallet_names or '').split(',') if n.strip()]:
            self._journal(name, 'wallet', done)
        items = Markup('').join(Markup('<li>%s</li>') % line for line in done)
        self.result = Markup('<p><b>%s</b></p><ul>%s</ul>') % (
            self.env._('Payment methods are ready.') if done else self.env._('Everything was already set up.'), items)
        return done
