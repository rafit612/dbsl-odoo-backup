from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestDeliveryReport(MetalTradeCommon):

    def _totals(self, groupby):
        report = self.env['metal.delivery.report']
        report.flush_model()
        return {key: (weight, count) for key, weight, count in report._read_group(
            [('product_id', '=', self.piece.id)], [groupby], ['weight_qty:sum', 'count_qty:sum'])}

    def test_per_warehouse_and_store(self):
        self._add_stock(self.piece, 200.0, self.stock, count=40, uom=self.uom_piece)
        self._add_stock(self.piece, 100.0, self.stock2, count=20, uom=self.uom_piece)
        first = self._sale([(self.piece, 50.0, 10, 340.0, self.uom_piece)])
        second = self._sale([(self.piece, 30.0, 6, 340.0, self.uom_piece)], warehouse=self.wh2)
        self._validate(first.picking_ids)
        self._validate(second.picking_ids)

        by_warehouse = self._totals('warehouse_id')
        self.assertEqual(by_warehouse[self.wh], (50.0, 10.0))
        self.assertEqual(by_warehouse[self.wh2], (30.0, 6.0))
        by_store = self._totals('location_id')
        self.assertEqual(by_store[self.stock], (50.0, 10.0))
        self.assertEqual(by_store[self.stock2], (30.0, 6.0))

        report = self.env['metal.delivery.report'].search([('picking_id', '=', first.picking_ids.id)])
        self.assertEqual(report.order_id, first)
        self.assertEqual(report.partner_id, self.customer)
        self.assertEqual(report.count_uom_id, self.uom_piece)

    def test_returns_count_negative(self):
        self._add_stock(self.piece, 200.0, self.stock, count=40, uom=self.uom_piece)
        order = self._sale([(self.piece, 50.0, 10, 340.0, self.uom_piece)])
        delivery = self._validate(order.picking_ids)
        self._return(delivery, {self.piece: 10.0})
        self.assertEqual(self._totals('warehouse_id')[self.wh][0], 40.0, "50 kg delivered, 10 kg came back")
        kinds = self.env['metal.delivery.report'].search([('product_id', '=', self.piece.id)]).mapped('kind')
        self.assertCountEqual(kinds, ['delivery', 'return'])
