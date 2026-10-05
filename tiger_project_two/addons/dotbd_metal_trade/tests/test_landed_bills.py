from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_lc_costing import LcCostingCase


@tagged('post_install', '-at_install')
class TestLandedCostBills(LcCostingCase):
    """C&F agent, transport, labour, toll, travel, a token of appreciation: vendor bills that land in the goods (client 2026-10-05)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for product in (cls.mother, cls.coil):
            product.lot_valuated = True  # the cost stays on the coils of this delivery
        cls.agent = cls.env['res.partner'].create({'name': 'C&F Agent Ltd', 'is_company': True})
        cls.hauler = cls.env['res.partner'].create({'name': 'Hauler & Crew', 'is_company': True})
        ref = cls.env.ref
        cls.cnf = ref('dotbd_metal_trade.cost_type_cnf_agent')
        cls.carriage = ref('dotbd_metal_trade.cost_type_carriage')
        cls.labour = ref('dotbd_metal_trade.cost_type_labour')
        cls.toll = ref('dotbd_metal_trade.cost_type_toll')
        cls.travel = ref('dotbd_metal_trade.cost_type_travel')
        cls.token = ref('dotbd_metal_trade.cost_type_token')

    def _draft(self, shipment, cost_type, amount, partner):
        return self.env['metal.lc.cost.line'].create({
            'lc_id': self.lc.id, 'shipment_id': shipment.id, 'cost_type_id': cost_type.id, 'amount_fc': amount,
            'partner_id': partner.id, 'reference': 'INV-%s' % cost_type.id})

    def _goods(self):
        return self._shipment_with_goods([(self.mother, 3000.0, 162.0), (self.coil, 4000.0, 176.25)])

    def test_the_charges_of_a_delivery_are_starter_types(self):
        for cost_type in (self.cnf, self.toll, self.travel, self.token):
            self.assertTrue(cost_type.capitalize and not cost_type.is_deposit)
            self.assertEqual(cost_type.split_method, 'mt_by_invoice_value')

    def test_charges_become_vendor_bills_per_supplier(self):
        shipment = self._goods()
        lines = (self._draft(shipment, self.cnf, 150000.0, self.agent) | self._draft(shipment, self.toll, 8000.0, self.agent)
                 | self._draft(shipment, self.token, 5000.0, self.agent)
                 | self._draft(shipment, self.carriage, 60000.0, self.hauler)
                 | self._draft(shipment, self.labour, 20000.0, self.hauler))
        lines.action_create_vendor_bill()
        bills = lines.bill_id
        self.assertEqual(len(bills), 2)  # one per supplier
        by_partner = {bill.partner_id: bill for bill in bills}
        self.assertEqual(by_partner[self.agent].amount_total, 163000.0)
        self.assertEqual(by_partner[self.hauler].amount_total, 80000.0)
        self.assertEqual(sorted(by_partner[self.agent].invoice_line_ids.mt_cost_line_id.ids), sorted(lines[:3].ids))
        self.assertEqual(by_partner[self.agent].mt_lc_id, self.lc)
        with self.assertRaises(UserError):  # already billed
            lines.action_create_vendor_bill()

    def test_a_charge_needs_a_supplier_to_be_billed(self):
        shipment = self._goods()
        line = self.env['metal.lc.cost.line'].create({
            'lc_id': self.lc.id, 'shipment_id': shipment.id, 'cost_type_id': self.cnf.id, 'amount_fc': 1000.0})
        with self.assertRaises(UserError):
            line.action_create_vendor_bill()

    def test_posting_the_bill_puts_the_charges_into_the_goods_by_value(self):
        shipment = self._goods()
        lines = (self._draft(shipment, self.cnf, 150000.0, self.agent) | self._draft(shipment, self.travel, 12000.0, self.agent)
                 | self._draft(shipment, self.carriage, 60000.0, self.hauler))
        lines.action_create_vendor_bill()
        self.assertEqual(set(lines.mapped('state')), {'draft'})
        lines.bill_id.action_post()
        self.assertEqual(set(lines.mapped('state')), {'capitalized'})  # confirmed and landed by themselves
        landed = shipment.landed_cost_ids
        self.assertEqual(landed.state, 'done')
        by_product = {}
        for adj in landed.valuation_adjustment_lines:
            by_product[adj.product_id] = by_product.get(adj.product_id, 0.0) + adj.additional_landed_cost
        # 486,000 / 1,191,000 and 705,000 / 1,191,000 of 222,000: the share of each product's invoice value
        self.assertAlmostEqual(by_product[self.mother], 222000.0 * 486000.0 / 1191000.0, places=0)
        self.assertAlmostEqual(by_product[self.coil], 222000.0 * 705000.0 / 1191000.0, places=0)
        # and the stock carries it, product by product
        self.assertAlmostEqual(self.mother.standard_price, (486000.0 + by_product[self.mother]) / 3000.0, places=1)

    def test_the_real_bill_amount_is_the_charge(self):
        shipment = self._goods()
        line = self._draft(shipment, self.cnf, 100000.0, self.agent)
        line.action_create_vendor_bill()
        line.bill_id.invoice_line_ids.price_unit = 110000.0  # the agent billed more than the estimate
        line.bill_id.action_post()
        self.assertEqual((line.amount_fc, line.state), (110000.0, 'capitalized'))
        self.assertAlmostEqual(shipment.landed_cost_ids.amount_total, 110000.0)

    def test_a_bill_posted_before_the_goods_arrive_waits_and_lands_with_the_delivery(self):
        shipment = self.env['metal.lc.shipment'].create({
            'lc_id': self.lc.id, 'bl_number': 'BL-EARLY',
            'line_ids': [Command.create({'product_id': self.mother.id, 'qty': 3000.0, 'price_unit': 162.0})]})
        line = self._draft(shipment, self.cnf, 90000.0, self.agent)
        line.action_create_vendor_bill()
        line.bill_id.action_post()
        self.assertEqual(line.state, 'confirmed')  # the goods are not here
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id,
            'order_line': [Command.create({'product_id': self.mother.id, 'product_qty': 3000.0, 'price_unit': 162.0})]})
        order.button_confirm()
        order.picking_ids.mt_shipment_id = shipment.id
        self._validate(order.picking_ids)
        shipment._mt_try_auto_landed()  # what the delivery does when it is validated
        self.assertEqual(line.state, 'capitalized')

    def test_without_valuation_by_lot_the_bill_does_not_change_the_whole_product(self):
        self.mother.lot_valuated = False
        shipment = self._goods()
        line = self._draft(shipment, self.cnf, 100000.0, self.agent)
        line.action_create_vendor_bill()
        line.bill_id.action_post()
        self.assertEqual(line.state, 'confirmed')  # not landed
        self.assertIn('Valuation by Lot', ' '.join(shipment.message_ids.mapped('body')))
        self.mother.lot_valuated = True
        shipment.action_generate_landed_cost()  # the manual button still works once fixed
        self.assertTrue(shipment.landed_cost_ids)

    def test_the_report_follows_every_charge_to_its_product(self):
        shipment = self._goods()
        lines = (self._draft(shipment, self.cnf, 150000.0, self.agent) | self._draft(shipment, self.token, 6000.0, self.agent)
                 | self._draft(shipment, self.toll, 9000.0, self.hauler))
        lines.action_create_vendor_bill()
        lines.bill_id.action_post()
        rows = self.env['metal.landed.cost.report'].search([('lc_id', '=', self.lc.id)])
        self.assertAlmostEqual(sum(rows.mapped('additional_cost')), 165000.0, places=0)
        self.assertEqual(set(rows.mapped('product_id')), {self.mother, self.coil})
        self.assertEqual(rows.cost_type_id, self.cnf | self.token | self.toll)
        mother_cnf = rows.filtered(lambda r: r.product_id == self.mother and r.cost_type_id == self.cnf)
        self.assertAlmostEqual(mother_cnf.additional_cost, 150000.0 * 486000.0 / 1191000.0, places=0)
        self.assertAlmostEqual(mother_cnf.per_unit, mother_cnf.additional_cost / 3000.0, places=2)


@tagged('post_install', '-at_install')
class TestLandedCostBillsAutomaticValuation(TestLandedCostBills):
    """With stock valued automatically in accounting: the stock carries the charges, the bill nets out of profit."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.category.property_valuation = 'real_time'

    def _balance(self, account):
        lines = self.env['account.move.line'].search([('account_id', '=', account.id), ('parent_state', '=', 'posted')])
        return sum(lines.mapped('balance'))

    def test_the_bill_nets_out_of_profit_and_the_stock_carries_the_charge(self):
        valuation = self.category.property_stock_valuation_account_id
        expense = self.cnf._mt_product().with_company(self.company)._get_product_accounts()['expense']
        shipment = self._goods()
        before = (self._balance(valuation), self._balance(expense))
        line = self._draft(shipment, self.cnf, 150000.0, self.agent)
        line.action_create_vendor_bill()
        line.bill_id.action_post()
        self.assertEqual(line.state, 'capitalized')
        self.assertAlmostEqual(self._balance(valuation) - before[0], 150000.0, places=0)  # the stock carries it
        self.assertAlmostEqual(self._balance(expense) - before[1], 0.0, places=0)  # the bill debit and the landed credit offset
