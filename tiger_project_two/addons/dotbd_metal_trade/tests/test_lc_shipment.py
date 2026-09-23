from odoo import Command
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestLcShipment(MetalTradeCommon):
    """One LC, several partial shipments: each keeps its own lot, its own costs and its own cost per kg."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lc = cls.env['metal.lc'].create({
            'name': 'LC-SHIP-001', 'partner_id': cls.vendor.id, 'company_id': cls.company.id,
            'currency_id': cls.company.currency_id.id, 'amount': 500000.0,
        })
        cls.lc.action_open()
        cls.landed_product = cls.env['product.product'].create({
            'name': 'LC Clearing Cost', 'type': 'service', 'landed_cost_ok': True,
            'split_method_landed_cost': 'by_current_cost_price',
        })

    def _shipment(self, bl, amount, rate=1.0):
        return self.env['metal.lc.shipment'].create({
            'lc_id': self.lc.id, 'bl_number': bl, 'bl_date': '2026-09-01',
            'amount': amount, 'exchange_rate': rate,
        })

    def _receive(self, shipment, product, qty, price, count=0, form=None):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'mt_lc_id': self.lc.id,
            'order_line': [Command.create({
                'product_id': product.id, 'product_qty': qty, 'price_unit': price,
                'mt_count_uom_id': (form or self.uom_mother).id, 'mt_count_qty': count or 1})],
        })
        order.button_confirm()
        receipt = order.picking_ids
        receipt.mt_shipment_id = shipment.id
        self._validate(receipt)
        return receipt

    def test_each_shipment_keeps_its_own_lot(self):
        first = self._shipment('BL-001', 100000.0)
        self._receive(first, self.mother, 1000.0, 300.0)
        self.assertEqual(first.lot_ids.mapped('name'), ['LC-SHIP-001'],
                         'with one shipment the lot keeps the plain LC name')

        second = self._shipment('BL-002', 120000.0)
        self._receive(second, self.mother, 1200.0, 310.0)
        self.assertEqual(second.lot_ids.mapped('name'), ['LC-SHIP-001/S2'],
                         'the second shipment gets its own lot, so costs never average together')
        self.assertNotEqual(first.lot_ids, second.lot_ids)

    def test_figures_are_per_shipment(self):
        first = self._shipment('BL-010', 300000.0)
        self._receive(first, self.mother, 1000.0, 300.0)
        second = self._shipment('BL-011', 620000.0)
        self._receive(second, self.mother, 2000.0, 310.0)
        self.assertAlmostEqual(first.received_qty, 1000.0, places=2)
        self.assertAlmostEqual(second.received_qty, 2000.0, places=2)
        self.assertAlmostEqual(first.receipt_value, 300000.0, places=0)
        self.assertAlmostEqual(second.receipt_value, 620000.0, places=0)
        self.assertEqual(self.lc.shipment_count, 2)

    def test_cost_is_shared_by_value_like_the_costing_sheet(self):
        """Their sheet: share = product value / total value, allocated = share x direct cost."""
        shipment = self._shipment('BL-020', 0.0)
        shipment.write({'line_ids': [
            Command.create({'product_id': self.mother.id, 'qty': 3000.0, 'price_unit': 162.0}),
            Command.create({'product_id': self.coil.id, 'qty': 4000.0, 'price_unit': 176.25}),
        ]})
        # 486,000 and 705,000 -> total 1,191,000
        self.assertAlmostEqual(shipment.line_ids[0].amount_company, 486000.0, places=2)
        self.assertAlmostEqual(shipment.line_ids[1].amount_company, 705000.0, places=2)

        self._receive(shipment, self.mother, 3000.0, 162.0)
        cost = self.env['stock.landed.cost'].create({
            'mt_lc_id': self.lc.id, 'mt_shipment_id': shipment.id,
            'picking_ids': [Command.set(shipment.picking_ids.ids)],
            'cost_lines': [Command.create({
                'name': 'Duty and freight', 'product_id': self.landed_product.id,
                'price_unit': 200000.0, 'split_method': 'by_current_cost_price'})],
        })
        cost.button_validate()
        shipment.invalidate_recordset()
        shipment.action_compute_shares()

        first, second = shipment.line_ids
        self.assertAlmostEqual(first.value_share, 486000.0 / 1191000.0, places=6)
        self.assertAlmostEqual(first.allocated_cost, 486000.0 / 1191000.0 * 200000.0, places=0)
        self.assertAlmostEqual(second.allocated_cost, 705000.0 / 1191000.0 * 200000.0, places=0)
        self.assertGreater(second.landed_unit_cost, 0.0)
        # the expensive product carries more than the cheap one, and the two add up to the direct cost
        self.assertAlmostEqual(first.allocated_cost + second.allocated_cost, 200000.0, places=0)

    def test_costs_of_one_shipment_do_not_touch_the_other(self):
        first = self._shipment('BL-030', 300000.0)
        self._receive(first, self.mother, 1000.0, 300.0)
        second = self._shipment('BL-031', 300000.0)
        self._receive(second, self.mother, 1000.0, 300.0)
        cost = self.env['stock.landed.cost'].create({
            'mt_lc_id': self.lc.id, 'mt_shipment_id': first.id,
            'picking_ids': [Command.set(first.picking_ids.ids)],
            'cost_lines': [Command.create({
                'name': 'Clearing of the first container', 'product_id': self.landed_product.id,
                'price_unit': 50000.0, 'split_method': 'by_current_cost_price'})],
        })
        cost.button_validate()
        first.invalidate_recordset()
        second.invalidate_recordset()
        self.assertAlmostEqual(first.direct_cost_total, 50000.0, places=0)
        self.assertAlmostEqual(second.direct_cost_total, 0.0, places=0,
                               msg='the second container pays nothing for the first one')
        self.assertGreater(first.cost_per_kg, second.cost_per_kg)
