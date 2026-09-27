from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_lc_costing import LcCostingCase


@tagged('post_install', '-at_install')
class TestLcExtra(LcCostingCase):
    """Client testing guide: amendments, cash part, Incoterms, shipment progress, expiry, LC rate."""

    def test_rate_and_company_amount(self):
        self.assertEqual(self.lc.exchange_rate, 1.0, 'same currency as the company')
        self.assertEqual(self.lc.amount_company, self.lc.amount)
        usd = self.env.ref('base.USD') if self.company.currency_id != self.env.ref('base.USD') else self.env.ref('base.EUR')
        usd.active = True
        lc = self.env['metal.lc'].create({'name': 'LC-FX-1', 'partner_id': self.vendor.id, 'currency_id': usd.id,
                                          'amount': 1000.0})
        lc.exchange_rate = 122.5  # the bank's rate
        self.assertAlmostEqual(lc.amount_company, 122500.0, places=2)

    def test_shipment_progress(self):
        self.lc.planned_shipment_count = 4
        first = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        first.state = 'received'
        self.env['metal.lc.shipment'].create({'lc_id': self.lc.id, 'bl_number': 'BL-2'})
        self.lc.invalidate_recordset()
        self.assertEqual(self.lc.shipment_received_count, 1)
        self.assertEqual(self.lc.shipment_progress, '1 / 4 received')

    def test_expiry_warning_once_per_step(self):
        today = fields.Date.context_today(self.lc)
        self.lc.expiry_date = today + timedelta(days=20)
        self.assertEqual(self.lc.expiry_status, 'soon')
        self.lc._cron_expiry_warning()
        self.assertEqual(self.lc.expiry_warned_days, 30)
        self.assertEqual(len(self.lc.activity_ids), 1)
        self.lc._cron_expiry_warning()
        self.assertEqual(len(self.lc.activity_ids), 1, 'not twice for the same step')
        self.lc.expiry_date = today + timedelta(days=5)
        self.assertEqual(self.lc.expiry_warned_days, 999, 'a new expiry date starts again')
        self.lc._cron_expiry_warning()
        self.assertEqual(self.lc.expiry_warned_days, 7)
        self.lc.expiry_date = today - timedelta(days=1)
        self.assertEqual(self.lc.expiry_status, 'expired')

    def test_amendment_keeps_history_and_books_the_charge(self):
        old_expiry = self.lc.expiry_date
        new_expiry = fields.Date.context_today(self.lc) + timedelta(days=90)
        action = self.lc.action_mt_amend()
        amendment = self.env['metal.lc.amendment'].with_context(action['context']).create({
            'reason': 'Second shipment delayed', 'new_amount': 2100000.0, 'new_expiry_date': new_expiry,
            'charge': 5000.0})
        self.assertIn('amount 2000000 → 2100000', amendment.summary)
        amendment.action_apply()
        self.assertEqual((self.lc.amount, self.lc.expiry_date), (2100000.0, new_expiry))
        self.assertEqual((amendment.old_amount, amendment.old_expiry_date), (2000000.0, old_expiry))
        self.assertEqual(amendment.name, 'LC-COST-001 / AMD-1')
        self.assertEqual(amendment.charge_line_id.cost_type_id, self.env.ref('dotbd_metal_trade.cost_type_amendment'))
        self.assertEqual((amendment.charge_line_id.amount, amendment.charge_line_id.state), (5000.0, 'confirmed'))
        self.assertIn('AMD-1', self.lc.message_ids[0].body)
        self.lc.state = 'closed'
        with self.assertRaises(UserError):
            self.env['metal.lc.amendment'].create({'lc_id': self.lc.id, 'reason': 'x', 'new_amount': 1.0}).action_apply()

    def test_cash_part_outside_the_lc(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id,
            'order_line': [Command.create({'product_id': self.mother.id, 'product_qty': 1000.0, 'price_unit': 2500.0,
                                           'taxes_id' if 'taxes_id' in self.env['purchase.order.line']._fields else 'tax_ids': [Command.clear()]})]})
        order.button_confirm()
        self.lc.invalidate_recordset()
        self.assertEqual(self.lc.po_value, 2500000.0)
        self.assertEqual(self.lc.non_lc_value, 500000.0, 'PO value minus the LC amount')
        Payment = self.env['metal.lc.cash.payment']
        Payment.create({'lc_id': self.lc.id, 'amount': 200000.0, 'date': '2026-01-10'})
        Payment.create({'lc_id': self.lc.id, 'amount': 150000.0, 'date': '2026-02-10'})
        self.lc.cash_adjust = -50000.0
        self.lc.invalidate_recordset()
        self.assertEqual(self.lc.cash_paid, 350000.0)
        self.assertEqual(self.lc.cash_due, 100000.0)
        self.assertEqual(self.lc.cash_payment_ids.sorted('date').mapped('tranche'), ['1st', '2nd'])

    def test_cif_freight_is_not_counted_twice(self):
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        shipment.incoterm_id = self.env.ref('account.incoterm_CIF')
        freight = self.env.ref('dotbd_metal_trade.cost_type_freight')
        line = self.env['metal.lc.cost.line'].create({
            'lc_id': self.lc.id, 'shipment_id': shipment.id, 'cost_type_id': freight.id, 'amount_fc': 8000.0})
        self.assertTrue(line.incoterm_conflict)
        self.assertIn('CIF', shipment.incoterm_warning)
        with self.assertRaises(UserError):
            line.action_confirm()
        line.incoterm_override = True
        line.action_confirm()
        self.assertEqual(line.state, 'confirmed')
        shipment.incoterm_id = self.env.ref('account.incoterm_FOB')
        self.assertFalse(line.incoterm_conflict, 'on FOB the buyer pays the freight')
        duty = self._charge(shipment, self.duty, 30000.0)
        self.assertEqual(duty.state, 'confirmed', 'charges that no Incoterm covers are free')

    def test_reconciliation_shows_the_new_parts(self):
        self.lc.planned_shipment_count = 3
        self.env['metal.lc.cash.payment'].create({'lc_id': self.lc.id, 'amount': 1000.0})
        self.lc.non_lc_value = 5000.0
        amendment = self.env['metal.lc.amendment'].create({'lc_id': self.lc.id, 'reason': 'Rate change',
                                                           'new_amount': 1900000.0})
        amendment.action_apply()
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_metal_trade.action_report_metal_lc_reconciliation', self.lc.ids)[0].decode()
        self.assertIn('Amendments', html)
        self.assertIn('AMD-1', html)
        self.assertIn('Paid outside the LC', html)
