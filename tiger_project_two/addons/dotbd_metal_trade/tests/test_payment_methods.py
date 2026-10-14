from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestPaymentMethods(MetalTradeCommon):
    """Cash, cheque and mobile wallet payments: their own journals, their details, shown on the invoice."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['account.journal'].create({'name': 'Cash Box', 'type': 'cash', 'code': 'CSHT', 'company_id': cls.company.id})
        setup = cls.env['metal.payment.method.setup'].create({'wallet_names': 'WalletOne, Wallet Two'})
        setup.action_setup()
        cls.setup_result = setup.result
        Journal = cls.env['account.journal']
        cls.cheque = Journal.search([('mt_method_kind', '=', 'cheque'), ('company_id', '=', cls.company.id)])
        cls.wallet = Journal.search([('name', '=', 'WalletOne'), ('company_id', '=', cls.company.id)])
        cls.cash = Journal.search([('type', '=', 'cash'), ('company_id', '=', cls.company.id)], limit=1)

    def _register(self, invoice, journal, amount, **details):
        return self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids).create(dict({
                'journal_id': journal.id, 'amount': amount}, **details))

    def test_one_click_makes_a_journal_and_an_account_per_method(self):
        self.assertEqual((len(self.cheque), self.cheque.type), (1, 'bank'))
        self.assertEqual(self.wallet.mt_method_kind, 'wallet')
        two = self.env['account.journal'].search([('name', '=', 'Wallet Two')])
        self.assertTrue(two.default_account_id)
        self.assertNotEqual(two.default_account_id, self.wallet.default_account_id)  # each method posts apart
        self.assertEqual(self.cash.mt_method_kind, 'cash')
        again = self.env['metal.payment.method.setup'].create({'wallet_names': 'WalletOne'})
        again.action_setup()
        self.assertIn('already set up', again.result)
        self.assertEqual(self.env['account.journal'].search_count([('name', '=', 'WalletOne')]), 1)

    def test_a_cheque_needs_its_number_and_shows_on_the_invoice(self):
        invoice = self._other_invoice(5000.0)
        with self.assertRaisesRegex(UserError, 'cheque number'):
            self._register(invoice, self.cheque, 3000.0)._create_payments()
        payment = self._register(invoice, self.cheque, 3000.0, mt_cheque_number='004512',
                                 mt_cheque_date=fields.Date.today(), mt_cheque_bank='City Bank')._create_payments()
        self.assertEqual((payment.mt_method_kind, payment.mt_cheque_number, payment.mt_cheque_bank),
                         ('cheque', '004512', 'City Bank'))
        self.assertIn('Cheque 004512', payment.mt_payment_details)
        self.assertIn('004512', invoice.mt_payments_html)
        html = self.env['ir.actions.report']._render_qweb_html('account.account_invoices', invoice.ids)[0].decode()
        self.assertIn('Payments received', html)
        self.assertIn('City Bank', html)
        receipt = self.env['ir.actions.report']._render_qweb_html(
            'account.action_report_payment_receipt', payment.ids)[0].decode()
        self.assertIn('Cheque 004512', receipt)

    def test_a_mobile_wallet_payment_needs_the_sender_and_the_transaction(self):
        invoice = self._other_invoice(2000.0)
        with self.assertRaisesRegex(UserError, 'transaction ID'):
            self._register(invoice, self.wallet, 2000.0, mt_wallet_mobile='0170000111')._create_payments()
        payment = self._register(invoice, self.wallet, 2000.0, mt_wallet_mobile='0170000111',
                                 mt_wallet_sender='Karim', mt_wallet_txn='TX9A7B')._create_payments()
        self.assertEqual((payment.journal_id, payment.mt_wallet_txn), (self.wallet, 'TX9A7B'))
        self.assertIn('Txn TX9A7B', invoice.mt_payments_html)
        self.assertIn('WalletOne', invoice.mt_payments_html)

    def test_quick_invoice_takes_wallet_details(self):
        invoice = self._other_invoice(1000.0)
        quick = self.env['metal.quick.invoice']
        kinds = {j['id']: j['kind'] for j in quick.bootstrap()['journals']}
        self.assertEqual(kinds[self.wallet.id], 'wallet')
        rows = [{'invoice_id': invoice.id, 'amount': 1000.0}]
        with self.assertRaises(UserError):
            quick.register_payment(self.customer.id, 1000.0, self.wallet.id, rows)
        result = quick.register_payment(self.customer.id, 1000.0, self.wallet.id, rows, False, '',
                                        {'mt_wallet_mobile': '0180000222', 'mt_wallet_txn': 'QX1'})
        payment = self.env['account.payment'].browse(result['payment_ids'])
        self.assertEqual((payment.mt_wallet_mobile, payment.mt_wallet_txn), ('0180000222', 'QX1'))

    def test_delivery_charges_reach_the_invoice(self):
        self._add_stock(self.coil, 300.0, self.stock, lot_name='PM-1')
        order = self._sale([(self.coil, 100.0, 0, 50.0)])
        self._validate(order.picking_ids)
        order._mt_add_charges([{'kind': 'labour', 'name': 'Loading labour', 'amount': 300.0},
                               {'kind': 'transport', 'name': 'Truck', 'amount': 1200.0}])
        quick = self.env['metal.quick.invoice']
        due = {c['id']: c for c in quick.search_customers('')}[self.customer.commercial_partner_id.id]
        self.assertEqual(due['to_invoice'], 100.0 * 50.0 + 1500.0)
        result = quick.create_invoice(order.id)  # "delivered" basis: the charges are invoiced in full
        invoice = self.env['account.move'].browse(result['id'])
        names = ' | '.join(invoice.invoice_line_ids.mapped('name'))
        for text in ('Labour Charge', 'Loading labour', 'Transport Charge', 'Truck'):
            self.assertIn(text, names)
        self.assertNotIn('[CHG-', names)  # no internal code on the customer's invoice
        self.assertEqual(invoice.amount_untaxed, 6500.0)
        html = self.env['ir.actions.report']._render_qweb_html('account.account_invoices', invoice.ids)[0].decode()
        for text in ('Loading labour', 'Truck'):
            self.assertIn(text, html)


@tagged('post_install', '-at_install')
class TestAdvance(MetalTradeCommon):
    """Money paid in advance: in payment until recognised, then offered on the next invoice."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank = cls.env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', cls.company.id)], limit=1)
        cls.Quick = cls.env['metal.quick.invoice']

    def _overpay(self):
        invoice = self._other_invoice(1000.0)
        result = self.Quick.register_payment(self.customer.id, 1500.0, self.bank.id,
                                             [{'invoice_id': invoice.id, 'amount': 1000.0}])
        return invoice, self.env['account.payment'].browse(result['payment_ids'])

    def test_extra_money_is_in_payment_until_recognised_then_used_on_the_next_invoice(self):
        invoice, payments = self._overpay()
        extra = payments.filtered(lambda p: p.amount == 500.0)
        amounts = self.customer._mt_receivable_amounts(self.company)
        if extra.state == 'in_process':
            self.assertEqual((amounts['advance'], amounts['in_payment']), (0.0, 500.0))
            overview = self.Quick.customer_overview(self.customer.id)
            self.assertIn(extra.id, [p['id'] for p in overview['in_process_payments']])
            self.assertTrue(overview['can_recognise'])
            self.Quick.recognise_payment(extra.id)  # the accounting administrator confirms it
            self.assertEqual(extra.state, 'paid')
        amounts = self.customer._mt_receivable_amounts(self.company)
        self.assertEqual((amounts['advance'], amounts['in_payment']), (500.0, 0.0))
        row = {c['id']: c for c in self.Quick.search_customers(self.customer.name)}[self.customer.commercial_partner_id.id]
        self.assertTrue(row['advance_text'])
        # a new order: invoicing it offers the advance, and using it takes 500 off
        self._add_stock(self.coil, 100.0, self.stock, lot_name='ADV-1')
        order = self._sale([(self.coil, 40.0, 0, 50.0)])
        self._validate(order.picking_ids)
        self.assertEqual(order.mt_advance, 500.0)
        result = self.Quick.create_invoice(order.id)
        self.assertEqual(result['advance_available'], 500.0)
        new = self.env['account.move'].browse(result['id'])
        self.assertEqual(new.amount_residual, 2000.0)  # nothing used before the seller says yes
        self.Quick.apply_advance(new.id)
        self.assertEqual(new.amount_residual, 1500.0)
        self.assertEqual(self.customer._mt_receivable_amounts(self.company)['advance'], 0.0)
        self.assertTrue(new.message_ids.filtered(lambda m: 'Advance of the customer used' in (m.body or '')))

    def test_the_invoice_form_uses_the_advance_with_one_click(self):
        _invoice, payments = self._overpay()
        payments._mt_recognise()
        new = self._other_invoice(300.0)
        self.assertEqual((new.mt_advance, new.mt_in_payment), (500.0, 0.0))
        new.action_mt_apply_advance()
        self.assertEqual((new.payment_state in ('paid', 'in_payment'), new.amount_residual), (True, 0.0))
        self.assertEqual(self.customer._mt_receivable_amounts(self.company)['advance'], 200.0)

    def test_payment_methods_come_with_the_country_once(self):
        company = self.company
        company.write({'country_id': self.env.ref('base.bd').id, 'mt_payment_methods_ready': False})
        company._mt_setup_payment_methods()
        names = set(self.env['account.journal'].search([('company_id', '=', company.id),
                                                         ('mt_method_kind', '=', 'wallet')]).mapped('name'))
        self.assertTrue({'bKash', 'Nagad', 'Rocket', 'Upay'} <= names)
        self.assertTrue(company.mt_payment_methods_ready)
        self.env['account.journal'].search([('name', '=', 'Upay'), ('company_id', '=', company.id)]).action_archive()
        company._mt_setup_payment_methods()  # done once: a journal put away is not made again
        self.assertFalse(self.env['account.journal'].search([('name', '=', 'Upay'), ('company_id', '=', company.id)]))
