import re

from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from .common import MetalTradeCommon
from .test_ui_flow import PRELUDE


@tagged('post_install', '-at_install')
class TestQuickInvoice(MetalTradeCommon):
    """Quick Invoice: find the customer, invoice what was delivered, take a payment shared over the open invoices."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Quick = cls.env['metal.quick.invoice']
        cls.customer.phone = '+8801755000111'
        cls.cash = cls.env['account.journal'].search(
            [('company_id', '=', cls.company.id), ('type', 'in', ('cash', 'bank'))], limit=1)

    def _delivered_order(self, ordered=100.0, delivered=100.0, price=50.0):
        self._add_stock(self.coil, ordered, self.stock, lot_name='QI-%s' % self.env['sale.order'].search_count([]))
        order = self._sale([(self.coil, ordered, 0, price)])
        self._validate(order.picking_ids, {self.coil: delivered}, backorder=False)
        return order

    def test_the_seller_invoices_what_was_delivered(self):
        order = self._delivered_order(ordered=100.0, delivered=80.0, price=50.0)
        found = self.Quick.search_customers(order.name)
        self.assertIn(self.customer.commercial_partner_id.id, [c['id'] for c in found])
        self.assertIn(self.customer.commercial_partner_id.id, [c['id'] for c in self.Quick.search_customers('755000')])
        overview = self.Quick.customer_overview(self.customer.id)
        row = next(r for r in overview['to_invoice'] if r['id'] == order.id)
        self.assertEqual((row['delivered_amount'], row['ordered_amount']), (4000.0, 5000.0))
        result = self.Quick.create_invoice(order.id)  # delivered by default
        invoice = self.env['account.move'].browse(result['id'])
        self.assertEqual((invoice.state, invoice.amount_untaxed, invoice.invoice_line_ids.quantity), ('posted', 4000.0, 80.0))
        with self.assertRaises(UserError):
            self.Quick.create_invoice(order.id)  # nothing more was delivered

    def test_delivered_orders_waiting_for_an_invoice_show_before_any_search(self):
        order = self._delivered_order(ordered=100.0, delivered=60.0, price=50.0)
        pending = {row['id']: row for row in self.Quick.pending_orders()}
        self.assertEqual((pending[order.id]['amount'], pending[order.id]['partner']['id']),
                         (3000.0, self.customer.commercial_partner_id.id))
        # the customer has no due yet, but is listed with what waits for an invoice
        listed = {c['id']: c for c in self.Quick.search_customers('')}
        row = listed[self.customer.commercial_partner_id.id]
        self.assertEqual((row['due'], row['to_invoice'], row['to_invoice_count']), (0.0, 3000.0, 1))
        self.assertEqual(next(c for c in self.Quick.search_customers('755000')
                              if c['id'] == self.customer.commercial_partner_id.id)['to_invoice'], 3000.0)
        self.Quick.create_invoice(order.id)
        self.assertNotIn(order.id, [row['id'] for row in self.Quick.pending_orders()])
        after = {c['id']: c for c in self.Quick.search_customers('')}
        self.assertEqual(after[self.customer.commercial_partner_id.id]['to_invoice'], 0.0)

    def test_a_payment_is_shared_over_the_open_invoices(self):
        invoices = self.env['account.move']
        for _ in range(4):
            order = self._delivered_order()
            invoices |= self.env['account.move'].browse(self.Quick.create_invoice(order.id)['id'])
        due = sum(invoices.mapped('amount_residual'))
        overview = self.Quick.customer_overview(self.customer.id)
        self.assertAlmostEqual(overview['due'], due)
        self.assertEqual([r['name'] for r in overview['invoices']], invoices.sorted(lambda m: (m.invoice_date, m.id)).mapped('name'))
        # 15,000 of 20,000: oldest first
        each = invoices[0].amount_residual
        proposal = self.Quick.propose_allocation(self.customer.id, 3 * each)
        self.assertEqual([r['amount'] for r in proposal['rows']], [each, each, each, 0.0])
        # the seller changes it: a bit on every invoice
        rows = [{'invoice_id': r['invoice_id'], 'amount': each * 0.75} for r in proposal['rows']]
        result = self.Quick.register_payment(self.customer.id, 3 * each, self.cash.id, rows, memo='Cash at the counter')
        self.assertEqual(len(result['payment_ids']), 4)
        invoices.invalidate_recordset()
        self.assertEqual(set(invoices.mapped('payment_state')), {'partial'})
        self.assertAlmostEqual(sum(invoices.mapped('amount_residual')), due - 3 * each)
        # more than allocated stays as an advance
        result = self.Quick.register_payment(self.customer.id, 2000.0, self.cash.id, [])
        payment = self.env['account.payment'].browse(result['payment_ids'])
        self.assertEqual((payment.amount, payment.state in ('in_process', 'paid')), (2000.0, True))
        overview = self.Quick.customer_overview(self.customer.id)
        if overview['in_process_payments']:
            # received but not confirmed by accounting: in payment, used only once recognised
            self.assertEqual((overview['advance'], overview['in_payment']), (0.0, 2000.0))
            self.env['account.payment'].browse([p['id'] for p in overview['in_process_payments']])._mt_recognise()
        self.assertAlmostEqual(self.Quick.customer_overview(self.customer.id)['advance'], 2000.0)
        # an open invoice shows what was already paid on it
        open_rows = {row['id']: row for row in self.Quick.customer_overview(self.customer.id)['invoices']}
        self.assertTrue(open_rows[invoices[0].id]['paid_text'])
        # paid in full, it moves to the paid invoices, with what was paid, when and how
        self.Quick.register_payment(self.customer.id, invoices[0].amount_residual, self.cash.id,
                                    [{'invoice_id': invoices[0].id, 'amount': invoices[0].amount_residual}])
        paid = {row['id']: row for row in self.Quick.customer_overview(self.customer.id)['paid_invoices']}
        row = paid[invoices[0].id]
        self.assertEqual(row['total_text'], row['paid_text'])
        self.assertTrue(row['paid_by'] and row['paid_on'])
        self.assertNotIn(invoices[0].id, [r['id'] for r in self.Quick.customer_overview(self.customer.id)['invoices']])
        # a share above what is left, or shares above the payment, are refused
        with self.assertRaises(UserError):
            self.Quick.register_payment(self.customer.id, 99999.0, self.cash.id,
                                        [{'invoice_id': invoices[1].id, 'amount': 99999.0}])
        with self.assertRaises(UserError):
            self.Quick.register_payment(self.customer.id, 10.0, self.cash.id,
                                        [{'invoice_id': invoices[1].id, 'amount': 20.0}])
        # the PDFs
        statement = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_metal_trade.action_report_metal_due_statement', self.customer.commercial_partner_id.ids)[0].decode()
        text = ' '.join(re.sub(r'<[^>]+>', ' ', statement).split())
        for word in ('CUSTOMER DUE STATEMENT', 'TOTAL DUE', invoices[1].name, 'LAST PAYMENTS'):
            self.assertIn(word, text)
        quick = self.Quick.with_context(discard_logo_check=True)
        self.assertEqual(quick.document_action('print_invoice', invoices[0].id)['report_name'], 'account.report_invoice_with_payments')
        self.assertEqual(quick.document_action('print_receipt', result['payment_ids'])['report_name'],
                         'account.report_payment_receipt')
        self.assertEqual(quick.document_action('print_statement', self.customer.id)['report_name'],
                         'dotbd_metal_trade.report_metal_due_statement')


@tagged('post_install', '-at_install')
class TestQuickInvoiceScreen(HttpCase, MetalTradeCommon):
    """The screen as the seller uses it: find by order number, invoice the delivery, take a shared payment."""

    def test_a_seller_invoices_and_takes_a_payment(self):
        orders = self.env['sale.order']
        for qty in (100.0, 100.0, 60.0):
            self._add_stock(self.coil, qty, self.stock, lot_name='QIS-%s' % len(orders))
            order = self._sale([(self.coil, qty, 0, 50.0)])
            self._validate(order.picking_ids)
            orders |= order
        quick = self.env['metal.quick.invoice']
        for order in orders[:2]:
            quick.create_invoice(order.id)  # 5,000 + 5,000 due; the third order waits for its invoice
        code = """
            const row = (selector, text) => [...document.querySelectorAll(selector)].find((el) => el.innerText.includes(text));
            setValue(await wait('customer box', () => document.querySelector('#qi_customer')), '%(order)s');
            click(await wait('customer row', () => document.querySelector('.o_qi_customer_row')));
            await wait('overview', () => document.querySelectorAll('.o_qi_invoice_row').length === 2);
            click((await wait('the order to invoice', () => row('.o_qi_order_row', '%(order)s'))).querySelector('.o_qi_invoice_btn'));
            await wait('three invoices', () => document.querySelectorAll('.o_qi_invoice_row').length === 3);
            setValue(document.querySelector('input[aria-label="Amount received"]'), '10000');
            click(document.querySelector('.o_qi_pay_btn'));
            const inputs = await wait('the split', () => {
                const found = document.querySelectorAll('.o_qi_alloc input');
                return found.length === 3 && found;
            });
            if (inputs[0].value !== '5000' || inputs[1].value !== '5000' || inputs[2].value !== '0') {
                throw new Error('not oldest first: ' + [...inputs].map((i) => i.value).join(','));
            }
            setValue(inputs[1], '2000'); setValue(inputs[2], '3000');
            await sleep(200);
            click(document.querySelector('.o_qi_confirm'));
            await wait('paid', () => document.querySelector('.o_qi_success'));
        """ % {'order': orders[2].name}
        self.browser_js('/odoo/action-dotbd_metal_trade.action_metal_quick_invoice',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('#qi_customer')", login='admin')
        invoices = orders.invoice_ids.sorted('id')
        self.assertEqual(len(invoices), 3)
        self.assertEqual(invoices.mapped('amount_residual'), [0.0, 3000.0, 0.0])

    def test_the_seller_is_asked_to_use_the_advance(self):
        self._add_stock(self.coil, 100.0, self.stock, lot_name='QIA-1')
        order = self._sale([(self.coil, 100.0, 0, 50.0)])  # 5,000 to invoice
        self._validate(order.picking_ids)
        bank = self.env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', self.company.id)], limit=1)
        advance = self.env['account.payment'].create({
            'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': self.customer.id,
            'amount': 1200.0, 'journal_id': bank.id})
        advance.action_post()
        advance._mt_recognise()
        code = """
            setValue(await wait('customer box', () => document.querySelector('#qi_customer')), '%(order)s');
            click(await wait('customer row', () => document.querySelector('.o_qi_customer_row')));
            const button = await wait('the order to invoice', () => document.querySelector('.o_qi_order_row .o_qi_invoice_btn'));
            click(button);
            const dialog = await wait('the question', () => [...document.querySelectorAll('.modal')].find((m) => m.innerText.includes('advance')));
            click([...dialog.querySelectorAll('button')].find((b) => b.innerText.includes('Yes')));
            await wait('used', () => document.querySelector('.o_notification') && document.body.innerText.includes('of the advance used'));
        """ % {'order': order.name}
        self.browser_js('/odoo/action-dotbd_metal_trade.action_metal_quick_invoice',
                        "(async () => { %s })();" % (PRELUDE + "await run(async () => {" + code + "});"),
                        ready="!!document.querySelector('#qi_customer')", login='admin')
        self.assertEqual(order.invoice_ids.amount_residual, 3800.0)
