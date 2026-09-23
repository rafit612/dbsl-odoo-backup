from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import MetalTradeCommon


class LcCostingCase(MetalTradeCommon):
    """One open LC and the helpers to receive a shipment, charge it and land the cost."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lc = cls.env['metal.lc'].create({
            'name': 'LC-COST-001', 'partner_id': cls.vendor.id,
            'currency_id': cls.company.currency_id.id, 'amount': 2000000.0,
        })
        cls.lc.action_open()
        cls.duty = cls.env.ref('dotbd_metal_trade.cost_type_customs_duty')
        cls.vat = cls.env.ref('dotbd_metal_trade.cost_type_import_vat')
        cls.margin = cls.env.ref('dotbd_metal_trade.cost_type_lc_margin')

    def _shipment_with_goods(self, lines):
        """lines: [(product, qty, price)] -> a received shipment whose sheet lines match."""
        shipment = self.env['metal.lc.shipment'].create({
            'lc_id': self.lc.id, 'bl_number': 'BL-C1', 'bl_date': '2026-09-01',
            'line_ids': [Command.create({'product_id': p.id, 'qty': q, 'price_unit': price}) for p, q, price in lines],
        })
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id,
            'order_line': [Command.create({'product_id': p.id, 'product_qty': q, 'price_unit': price})
                           for p, q, price in lines],
        })
        order.button_confirm()
        order.picking_ids.mt_shipment_id = shipment.id
        self._validate(order.picking_ids)
        return shipment

    def _charge(self, shipment, cost_type, amount, **extra):
        values = {'lc_id': self.lc.id, 'shipment_id': shipment.id, 'cost_type_id': cost_type.id,
                  'amount_fc': amount}
        values.update(extra)
        line = self.env['metal.lc.cost.line'].create(values)
        line.action_confirm()
        return line

    def _landed(self, shipment):
        action = shipment.action_generate_landed_cost()
        cost = self.env['stock.landed.cost'].browse(action['res_id'])
        cost.button_validate()
        return cost



@tagged('post_install', '-at_install')
class TestLcCosting(LcCostingCase):
    """Charges entered once, spread over the goods the way the client's costing sheet does."""

    def test_charges_are_spread_by_invoice_value(self):
        shipment = self._shipment_with_goods([(self.mother, 3000.0, 162.0), (self.coil, 4000.0, 176.25)])
        self._charge(shipment, self.duty, 200000.0)
        cost = self._landed(shipment)
        by_product = {}
        for line in cost.valuation_adjustment_lines:
            by_product[line.product_id] = by_product.get(line.product_id, 0.0) + line.additional_landed_cost
        # 486,000 / 1,191,000 and 705,000 / 1,191,000 of 200,000 - the costing sheet's columns M x N
        self.assertAlmostEqual(by_product[self.mother], 81612.09, places=0)
        self.assertAlmostEqual(by_product[self.coil], 118387.91, places=0)
        self.assertAlmostEqual(sum(by_product.values()), 200000.0, places=2)

    def test_sheet_value_wins_when_the_receipt_value_is_different(self):
        """Receipt valued at a stale price; the sheet (invoice) says otherwise - the sheet decides."""
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 100.0), (self.coil, 1000.0, 100.0)])
        # the real invoice: the coil was three times dearer than the price the receipt used
        shipment.line_ids.filtered(lambda l: l.product_id == self.coil).price_unit = 300.0
        self._charge(shipment, self.duty, 40000.0)
        cost = self._landed(shipment)
        coil_part = sum(cost.valuation_adjustment_lines.filtered(
            lambda l: l.product_id == self.coil).mapped('additional_landed_cost'))
        self.assertAlmostEqual(coil_part, 30000.0, places=0,
                               msg='three quarters of the invoice value, although the receipt said half')

    def test_recoverable_vat_and_margin_never_enter_the_goods(self):
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        self._charge(shipment, self.duty, 30000.0)
        self._charge(shipment, self.vat, 45000.0)
        self._charge(shipment, self.margin, 100000.0)
        cost = self._landed(shipment)
        self.assertAlmostEqual(cost.amount_total, 30000.0, places=2, msg='only the duty raises the cost per kg')
        shipment.invalidate_recordset()
        self.assertAlmostEqual(shipment.cost_committed, 30000.0, places=2)
        self.assertAlmostEqual(shipment.cost_pending, 0.0, places=2)
        self.lc.invalidate_recordset()
        self.assertAlmostEqual(self.lc.deposit_total, 100000.0, places=2)

    def test_charge_state_follows_the_landed_cost(self):
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        line = self._charge(shipment, self.duty, 30000.0)
        self.assertEqual(line.state, 'confirmed')
        shipment.invalidate_recordset()
        self.assertAlmostEqual(shipment.cost_pending, 30000.0, places=2, msg='entered but not yet in the goods')
        self._landed(shipment)
        self.assertEqual(line.state, 'capitalized')

    def test_nothing_to_generate_is_refused(self):
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        with self.assertRaises(UserError):
            shipment.action_generate_landed_cost()

    def test_cost_type_gets_its_product_once(self):
        product = self.duty._mt_product()
        self.assertTrue(product.landed_cost_ok)
        self.assertEqual(self.duty._mt_product(), product, 'created once, then reused')
