from odoo import Command
from odoo.exceptions import UserError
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


@tagged('post_install', '-at_install')
class TestDailyDeliveryReport(MetalTradeCommon):
    """The store's daily report: per warehouse, date > invoice no. > product > customer > total kg (client 2026-10-26)."""

    def test_today_per_warehouse_with_the_invoice_number(self):
        self._add_stock(self.piece, 200.0, self.stock, count=40, uom=self.uom_piece)
        self._add_stock(self.piece, 100.0, self.stock2, count=20, uom=self.uom_piece)
        first = self._sale([(self.piece, 50.0, 10, 340.0, self.uom_piece)])
        second = self._sale([(self.piece, 30.0, 6, 340.0, self.uom_piece)], warehouse=self.wh2)
        self._validate(first.picking_ids)
        self._validate(second.picking_ids)
        invoice = self._invoice(first)

        report = self.env['metal.delivery.day.report'].create({})  # today, every warehouse
        data = report._report_data()
        sections = {s['warehouse']: s for s in data['sections']}
        self.assertEqual(set(sections), {self.wh.name, self.wh2.name})
        row = sections[self.wh.name]['rows'][0]
        self.assertEqual((row['invoice'], row['product'], row['customer'], row['kg']),
                         (invoice.name, self.piece.display_name, self.customer.display_name, 50.0))
        self.assertEqual(row['counts'], '10 Piece')
        self.assertEqual(sections[self.wh2.name]['rows'][0]['invoice'], 'Not invoiced')
        self.assertEqual((sections[self.wh2.name]['kg'], data['kg_text']), (30.0, '80'))

        # one warehouse only, and the PDF
        report.warehouse_ids = self.wh2
        self.assertEqual([s['warehouse'] for s in report._report_data()['sections']], [self.wh2.name])
        report.warehouse_ids = False
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_metal_trade.action_report_metal_delivery_day', report.ids)[0].decode()
        for text in ('DELIVERY REPORT', invoice.name, self.wh.name, self.wh2.name, 'GRAND TOTAL'):
            self.assertIn(text, html)
        self.company.external_report_layout_id = self.env.ref('web.external_layout_standard')  # else Odoo asks first
        self.assertEqual(report.action_print()['type'], 'ir.actions.report')
        rows = self.env['metal.delivery.report'].search(report.action_view()['domain'])
        self.assertEqual(sum(rows.mapped('weight_qty')), 80.0)
        # yesterday nothing left
        report.write({'date_from': '2000-01-01', 'date_to': '2000-01-01'})
        self.assertFalse(report._report_data()['sections'])

    def test_bill_to_create_lists_what_left_without_a_bill(self):
        self._add_stock(self.piece, 300.0, self.stock, count=60, uom=self.uom_piece)
        billed = self._sale([(self.piece, 50.0, 10, 340.0, self.uom_piece)])
        open_order = self._sale([(self.piece, 30.0, 6, 340.0, self.uom_piece)])
        self._validate(billed.picking_ids)
        self._validate(open_order.picking_ids)
        self._invoice(billed)

        # the delivery report shows both, each with its bill status
        delivery = self.env['metal.delivery.day.report'].create({})
        rows = {r['order']: r for r in delivery._report_data()['sections'][0]['rows']}
        self.assertEqual((rows[billed.name]['status'], rows[open_order.name]['status']), ('Billed', 'Bill to create'))
        self.assertEqual(delivery._report_data()['to_bill_text'], '30')

        # the bill report keeps only the open one, with what it is worth
        to_bill = self.env['metal.delivery.day.report'].with_context(default_kind='to_bill').create({})
        self.assertFalse(to_bill.date_from)  # everything still open, not only today
        data = to_bill._report_data()
        [row] = data['sections'][0]['rows']
        self.assertEqual((row['order'], row['to_bill_kg']), (open_order.name, 30.0))
        self.assertAlmostEqual(row['amount'], 30.0 * 340.0)
        self.company.external_report_layout_id = self.env.ref('web.external_layout_standard')
        html = self.env['ir.actions.report']._render_qweb_html(
            'dotbd_metal_trade.action_report_metal_delivery_day', to_bill.ids)[0].decode()
        self.assertIn('BILL TO CREATE', html)
        self.assertNotIn(billed.name, html)
        rows = self.env['metal.delivery.report'].search(to_bill.action_view()['domain'])
        self.assertEqual(rows.order_id, open_order)
        self._invoice(open_order)
        with self.assertRaises(UserError):
            to_bill.action_print()  # every delivery has its bill now

    def test_a_partly_billed_order_leaves_the_newest_delivery_to_bill(self):
        self._add_stock(self.piece, 300.0, self.stock, count=60, uom=self.uom_piece)
        order = self._sale([(self.piece, 100.0, 20, 340.0, self.uom_piece)])
        first = self._validate(order.picking_ids, {self.piece: 60.0})
        self._invoice(order)  # 60 kg billed
        second = order.picking_ids - first
        self._validate(second)
        data = self.env['metal.delivery.day.report'].with_context(default_kind='to_bill').create({})._report_data()
        [row] = data['sections'][0]['rows']
        self.assertEqual((row['delivery'], row['to_bill_kg']), (second.name, 40.0))


@tagged('post_install', '-at_install')
class TestTransferTotalWeight(MetalTradeCommon):
    """Inventory transfers show their total kg while posting and after (client 2026-11-14)."""

    def test_internal_transfer_total(self):
        self._add_stock(self.piece, 100.0, self.stock, count=20, uom=self.uom_piece)
        self._add_stock(self.coil, 200.0, self.stock, lot_name='TW-1')
        transfer = self.env['stock.picking'].create({
            'picking_type_id': self.wh.int_type_id.id, 'location_id': self.stock.id,
            'location_dest_id': self.stock2.id,
            'move_ids': [Command.create({'product_id': self.piece.id, 'product_uom_qty': 60.0,
                                         'location_id': self.stock.id, 'location_dest_id': self.stock2.id}),
                         Command.create({'product_id': self.coil.id, 'product_uom_qty': 82.5,
                                         'location_id': self.stock.id, 'location_dest_id': self.stock2.id})]})
        self.assertEqual(transfer.mt_total_weight, 142.5)
        transfer.action_confirm()
        transfer.action_assign()
        self.assertEqual(transfer.mt_done_weight, 142.5)
        arch = self.env['stock.picking'].get_view(self.env.ref('stock.view_picking_form').id)['arch']
        self.assertIn('mt_total_weight', arch)
        self.assertIn('sum="Total"', arch)
