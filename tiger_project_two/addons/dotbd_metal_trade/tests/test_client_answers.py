from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .test_lc_costing import LcCostingCase


@tagged('post_install', '-at_install')
class TestClientAnswers(LcCostingCase):
    """The accountant's answers of 2026-09-24: margin per shipment, estimate then final bill, sold share to COGS,
    bank fees as expenses, labels unique for ever, normal and abnormal wastage."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env['account.account']
        cls.clearing = Account.create({'name': 'LC Clearing T', 'code': 'MT2901', 'account_type': 'asset_current'})
        cls.deposit = Account.create({'name': 'LC Margin Deposit T', 'code': 'MT2902', 'account_type': 'asset_current'})
        cls.bank = Account.create({'name': 'Main Bank T', 'code': 'MT2903', 'account_type': 'asset_cash'})
        cls.stock_account = Account.create({'name': 'Stock T', 'code': 'MT2904', 'account_type': 'asset_current'})
        cls.cogs = Account.create({'name': 'COGS T', 'code': 'MT5901', 'account_type': 'expense_direct_cost'})
        cls.journal = cls.env['account.journal'].create({'name': 'LC Entries T', 'code': 'MTLT', 'type': 'general'})
        cls.margin.account_id = cls.deposit

    def _switch_on(self):
        self.company.write({'mt_lc_post_entries': True, 'mt_lc_journal_id': self.journal.id,
                            'mt_lc_clearing_account_id': self.clearing.id, 'mt_lc_bank_account_id': self.bank.id})

    def _balance(self, account):
        lines = self.env['account.move.line'].search([('account_id', '=', account.id), ('parent_state', '=', 'posted')])
        return sum(lines.mapped('balance'))

    def test_bank_fees_are_expenses(self):
        for xmlid in ('cost_type_bank_charge', 'cost_type_amendment', 'cost_type_premium'):
            self.assertFalse(self.env.ref('dotbd_metal_trade.%s' % xmlid).capitalize, xmlid)
        for xmlid in ('cost_type_customs_duty', 'cost_type_clearing_agent', 'cost_type_port_charges',
                      'cost_type_carriage', 'cost_type_insurance', 'cost_type_freight'):
            self.assertTrue(self.env.ref('dotbd_metal_trade.%s' % xmlid).capitalize, xmlid)

    def test_margin_is_released_per_shipment_by_value(self):
        self._switch_on()
        self.env['metal.lc.cost.line'].create({
            'lc_id': self.lc.id, 'cost_type_id': self.margin.id, 'amount_fc': 100000.0}).action_confirm()
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 500.0)])
        shipment.amount = 500000.0  # a quarter of the 2,000,000 LC
        self.assertAlmostEqual(shipment.margin_share, 25000.0, places=2)
        shipment.action_mt_release_margin()
        self.lc.invalidate_recordset()
        self.assertAlmostEqual(shipment.margin_released, 25000.0, places=2)
        self.assertAlmostEqual(self.lc.margin_settled, 25000.0, places=2)
        self.assertAlmostEqual(self.lc.refund_amount, 75000.0, places=2, msg='still held by the bank')
        self.assertAlmostEqual(self._balance(self.deposit), 75000.0, places=2)
        self.assertAlmostEqual(self._balance(self.bank), -75000.0, places=2)
        with self.assertRaises(UserError):
            shipment.action_mt_release_margin()

    def test_final_bill_corrects_the_estimate_in_the_goods(self):
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        estimate = self._charge(shipment, self.duty, 30000.0, provisional=True)
        self._landed(shipment)
        self.assertEqual(estimate.state, 'capitalized')
        self.env.invalidate_all()
        value_before = self.lc.remaining_value
        estimate.final_amount_fc = 34000.0
        estimate.action_mt_final_bill()
        self.assertFalse(estimate.provisional)
        variance = estimate.variance_line_ids
        self.assertEqual((variance.amount, variance.state), (4000.0, 'capitalized'))
        self.assertEqual(variance.landed_cost_id.state, 'done')
        self.env.invalidate_all()  # quant values are cached computes
        self.assertAlmostEqual(self.lc.remaining_value - value_before, 4000.0, places=0)
        lower = self._charge(shipment, self.vat.copy({'name': 'Port Estimate', 'capitalize': True}), 8000.0,
                             provisional=True)
        self._landed(shipment)
        lower.final_amount_fc = 6000.0
        lower.action_mt_final_bill()
        self.assertEqual(lower.variance_line_ids.amount, -2000.0, 'a lower bill takes value back out of the goods')

    def test_final_bill_before_the_goods_just_takes_the_real_amount(self):
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        estimate = self._charge(shipment, self.duty, 30000.0, provisional=True)
        estimate.final_amount_fc = 31500.0
        estimate.action_mt_final_bill()
        self.assertEqual((estimate.amount, estimate.provisional, estimate.state), (31500.0, False, 'confirmed'))
        self.assertFalse(estimate.variance_line_ids)

    def test_sold_share_of_a_late_cost_goes_to_cogs(self):
        self._switch_on()
        self.category.write({'property_valuation': 'real_time',
                             'property_stock_valuation_account_id': self.stock_account.id,
                             'property_account_expense_categ_id': self.cogs.id})
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        order = self._sale([(self.mother, 400.0, 0, 350.0)])
        self._validate(order.picking_ids)
        self._charge(shipment, self.duty, 10000.0)
        self._landed(shipment)
        self.assertAlmostEqual(self._balance(self.clearing), 0.0, places=2, msg='nothing left on the clearing account')
        self.assertAlmostEqual(self._balance(self.cogs), 4000.0, places=2, msg='400 of 1,000 kg were already sold')

    def test_coil_label_is_unique_for_ever(self):
        packing = self.env['metal.packing.list'].create({'name': 'PL-U1', 'lc_id': self.lc.id, 'line_ids': [
            Command.create({'product_id': self.mother.id, 'net_weight': 1000.0, 'label_no': 'LBL-001'})]})
        with self.assertRaises(ValidationError):
            self.env['metal.packing.list'].create({'name': 'PL-U2', 'lc_id': self.lc.id, 'line_ids': [
                Command.create({'product_id': self.coil.id, 'net_weight': 900.0, 'label_no': 'LBL-001'})]})
        self.env['stock.lot'].create({'name': 'LBL-002', 'product_id': self.coil.id, 'company_id': self.company.id})
        packing.line_ids.label_no = 'LBL-002'
        order = self.env['purchase.order'].create({'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id,
            'order_line': [Command.create({'product_id': self.mother.id, 'product_qty': 1000.0, 'price_unit': 300.0})]})
        order.button_confirm()
        packing.line_ids.purchase_line_id = order.order_line
        with self.assertRaisesRegex(UserError, 'LBL-002'):
            packing.line_ids.action_receive()  # a lot of another product already carries it

    def test_abnormal_wastage_goes_to_its_own_scrap_location(self):
        normal = self.env['stock.location'].create({'name': 'Normal Wastage', 'usage': 'inventory',
                                                    'company_id': self.company.id})
        abnormal = self.env['stock.location'].create({'name': 'Abnormal Wastage', 'usage': 'inventory',
                                                      'company_id': self.company.id})
        self.company.write({'mt_scrap_normal_location_id': normal.id, 'mt_scrap_abnormal_location_id': abnormal.id})
        for kind, location in (('normal', normal), ('abnormal', abnormal)):
            lot = self._add_stock(self.mother, 1000.0, self.stock, count=1, lot_name='COIL-%s' % kind)
            process = self.env['metal.process.order'].create({
                'warehouse_id': self.wh.id, 'product_id': self.mother.id, 'lot_id': lot.id,
                'wastage_qty': 10.0, 'wastage_mode': 'scrap', 'wastage_kind': kind,
                'output_ids': [Command.create({'product_id': self.coil.id, 'count_qty': 12, 'weight_qty': 990.0})],
            })
            process.action_process()
            self.assertEqual(process.scrap_ids.scrap_location_id, location, kind)
