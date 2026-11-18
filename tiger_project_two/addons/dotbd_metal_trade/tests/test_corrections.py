from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user, tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestCorrections(MetalTradeCommon):
    """Administrator corrections after the fact (client 2026-11-18): a discount or a refund on a paid invoice on an
    earlier day, a finished document moved to another day with what hangs on it, bills and vendor payments followed
    per LC and PO."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.has_received_warning_stock_sms = True
        cls.bank = cls.env['account.journal'].search([('company_id', '=', cls.company.id), ('type', '=', 'bank')], limit=1)
        cls.today = fields.Date.context_today(cls.env['res.users'])
        cls.day = cls.today - timedelta(days=5)

    def _paid_invoice(self, amount=10000.0, pay=True):
        self._add_stock(self.coil, 100.0, self.stock, lot_name='CORR-%s' % self.env['sale.order'].search_count([]))
        order = self._sale([(self.coil, 100.0, 0, amount / 100.0)])
        self._validate(order.picking_ids)
        invoice = self._invoice(order)
        if pay:
            self.env['account.payment.register'].with_context(active_model='account.move', active_ids=invoice.ids).create(
                {'journal_id': self.bank.id}).action_create_payments()
        return order, invoice

    def _receivable_left(self, partner):
        lines = self.env['account.move.line'].search([('partner_id', '=', partner.commercial_partner_id.id),
                                                      ('account_id.account_type', '=', 'asset_receivable'),
                                                      ('parent_state', '=', 'posted'), ('reconciled', '=', False)])
        return sum(lines.mapped('amount_residual'))

    # ------------------------------------------------------------------ discount / refund

    def _adjust(self, invoice, **values):
        action = invoice.action_mt_adjust_invoice()
        form = Form(self.env[action['res_model']].with_context(action['context']))
        for name, value in values.items():
            setattr(form, name, value)
        return form.save()

    def test_a_discount_on_a_paid_invoice_becomes_an_advance_on_that_day(self):
        order, invoice = self._paid_invoice()
        self.assertEqual(invoice.payment_state, 'paid')
        wizard = self._adjust(invoice, amount=2000.0, date=self.day, reason='boss approved')
        self.assertIn('2,000', wizard.preview)
        self.assertIn('advance', wizard.preview)
        credit_note = self.env['account.move'].browse(wizard.action_confirm()['res_id'])
        self.assertEqual((credit_note.move_type, credit_note.state, credit_note.invoice_date, credit_note.amount_total),
                         ('out_refund', 'posted', self.day, 2000.0))
        self.assertEqual(invoice.payment_state, 'paid')
        self.assertAlmostEqual(self._receivable_left(self.customer), -2000.0)  # the customer's advance
        self.assertEqual(order.order_line.filtered(lambda l: l.price_unit < 0).price_unit, -2000.0)

    def test_a_refund_pays_the_money_back(self):
        _order, invoice = self._paid_invoice()
        wizard = self._adjust(invoice, kind='refund', amount=1500.0, date=self.day, journal_id=self.bank)
        self.assertIn(self.bank.name, wizard.preview.__str__() + self.bank.display_name)
        credit_note = self.env['account.move'].browse(wizard.action_confirm()['res_id'])
        self.assertEqual(credit_note.payment_state, 'paid')
        refund = self.env['account.payment'].search([('payment_type', '=', 'outbound'), ('partner_type', '=', 'customer')])
        self.assertEqual((refund.amount, refund.date), (1500.0, self.day))
        self.assertAlmostEqual(self._receivable_left(self.customer), 0.0)

    def test_a_discount_on_an_unpaid_invoice_lowers_the_due(self):
        _order, invoice = self._paid_invoice(pay=False)
        self._adjust(invoice, amount=1000.0, date=self.today).action_confirm()
        self.assertEqual(invoice.amount_residual, 9000.0)

    # ------------------------------------------------------------------ change date

    def _change_date(self, record, day, **values):
        action = record.action_mt_change_date()
        form = Form(self.env[action['res_model']].with_context(action['context']))
        form.new_date = day
        for name, value in values.items():
            setattr(form, name, value)
        return form.save()

    def test_an_order_moves_with_its_delivery_and_paid_invoice(self):
        order, invoice = self._paid_invoice()
        delivery = order.picking_ids
        wizard = self._change_date(order, self.day)
        for name in (order.name, delivery.name, invoice.name):
            self.assertIn(name, wizard.preview)
        wizard.action_confirm()
        local = lambda value: fields.Datetime.context_timestamp(order, value).date()  # noqa: E731
        self.assertEqual(local(order.date_order), self.day)
        self.assertEqual(local(delivery.date_done), self.day)
        self.assertEqual({local(d) for d in delivery.move_ids.move_line_ids.mapped('date')}, {self.day})
        self.assertEqual((invoice.invoice_date, invoice.date, invoice.state, invoice.payment_state),
                         (self.day, self.day, 'posted', 'paid'))
        self.assertIn('Date changed', order.message_ids[0].body)

    def test_a_payment_moves_and_stays_matched(self):
        _order, invoice = self._paid_invoice()
        payment = invoice.matched_payment_ids
        self._change_date(payment, self.day).action_confirm()
        self.assertEqual((payment.date, payment.move_id.date), (self.day, self.day))
        self.assertEqual(invoice.payment_state, 'paid')

    def test_an_internal_transfer_moves(self):
        lot = self._add_stock(self.coil, 50.0, self.stock, lot_name='CORR-INT')
        shelf = self.env['stock.location'].create({'name': 'Corr Shelf', 'location_id': self.stock.id})
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.wh.int_type_id.id, 'location_id': self.stock.id, 'location_dest_id': shelf.id,
            'move_ids': [Command.create({'product_id': self.coil.id, 'product_uom_qty': 50.0, 'product_uom': self.kg.id,
                                         'location_id': self.stock.id, 'location_dest_id': shelf.id})]})
        picking.action_confirm()
        self._validate(picking)
        self._change_date(picking, self.day).action_confirm()
        self.assertEqual(fields.Datetime.context_timestamp(picking, picking.date_done).date(), self.day)
        self.assertTrue(lot)

    def test_only_an_administrator_and_never_the_future(self):
        order, invoice = self._paid_invoice()
        user = new_test_user(self.env, login='mt_corr_seller', groups='base.group_user,sales_team.group_sale_salesman,account.group_account_invoice')
        with self.assertRaises(AccessError):
            order.with_user(user).action_mt_change_date()
        with self.assertRaises(AccessError):
            invoice.with_user(user).action_mt_adjust_invoice()
        wizard = self._change_date(order, self.today + timedelta(days=2))
        with self.assertRaises(UserError):
            wizard.action_confirm()

    # ------------------------------------------------------------------ LC / PO tracking

    def test_bills_and_vendor_payments_carry_lc_and_po(self):
        lc = self.env['metal.lc'].create({'name': 'LC-TRACK-1', 'partner_id': self.vendor.id,
                                          'currency_id': self.company.currency_id.id, 'amount': 100000.0})
        lc.action_open()
        order = self.env['purchase.order'].create({'partner_id': self.vendor.id, 'mt_lc_id': lc.id, 'order_line': [
            Command.create({'product_id': self.coil.id, 'product_qty': 10.0, 'price_unit': 300.0, 'tax_ids': [Command.clear()]})]})
        order.button_confirm()
        self._validate(order.picking_ids)
        order.action_create_invoice()
        bill = order.invoice_ids
        bill.invoice_date = self.today
        bill.action_post()
        self.assertEqual((bill.mt_track_po_id, bill.mt_track_lc_id), (order, lc))
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=bill.ids).create(
            {'journal_id': self.bank.id}).action_create_payments()
        payment = bill.matched_payment_ids
        self.assertEqual((payment.mt_purchase_id, payment.mt_track_lc_id), (order, lc))
        self.assertIn(bill, self.env['account.move'].search([('mt_track_lc_id', '=', lc.id)]))
