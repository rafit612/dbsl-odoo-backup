from odoo.tests import Form, tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestQuantities(MetalTradeCommon):
    """QTY-01..06: coils / pieces next to kg from order to invoice, ledger per warehouse."""

    def test_count_prefills_weight_on_quotation(self):
        with Form(self.env['sale.order']) as order_form:
            order_form.partner_id = self.customer
            with order_form.order_line.new() as line:
                line.product_id = self.coil
                self.assertEqual(line.mt_count_uom_id, self.uom_coil, "first form is the default")
                line.mt_count_qty = 4
                self.assertAlmostEqual(line.product_uom_qty, 330.0)
                line.product_uom_qty = 331.2  # real weight typed by the salesperson
            with order_form.order_line.new() as line:
                line.product_id = self.sheet
                self.assertEqual(line.mt_count_uom_id, self.uom_piece)
                line.mt_count_uom_id = self.uom_coil
                line.mt_count_qty = 2
                self.assertAlmostEqual(line.product_uom_qty, 200.0, msg="nominal weight of the chosen form")
        order = order_form.save()
        self.assertAlmostEqual(order.order_line[0].product_uom_qty, 331.2)
        self.assertEqual(order.mt_count_summary, '6 Coil')

    def test_count_flows_to_delivery_and_invoice(self):
        self._add_stock(self.coil, 330.0, self.stock, count=4)
        order = self._sale([(self.coil, 330.0, 4, 330.0)])
        delivery = order.picking_ids
        self.assertEqual((delivery.move_ids.mt_count_qty, delivery.move_ids.mt_count_uom_id), (4, self.uom_coil))
        self._validate(delivery)
        line = delivery.move_ids.move_line_ids
        self.assertEqual((line.mt_count_qty, line.mt_count_uom_id), (4, self.uom_coil), "count spread to the move line")
        self.assertEqual(order.order_line.mt_count_delivered, 4)
        invoice = self._invoice(order)
        self.assertEqual((invoice.invoice_line_ids.mt_count_qty, invoice.invoice_line_ids.mt_count_uom_id), (4, self.uom_coil))
        self.assertAlmostEqual(invoice.invoice_line_ids.quantity, 330.0)

    def test_short_delivery_splits_count_into_backorder(self):
        self._add_stock(self.coil, 330.0, self.stock, count=4)
        order = self._sale([(self.coil, 330.0, 4, 330.0)])
        delivery = order.picking_ids
        self._validate(delivery, {self.coil: 165.0}, backorder=True)
        self.assertEqual(delivery.move_ids.mt_count_qty, 2)
        backorder = order.picking_ids - delivery
        self.assertEqual((backorder.move_ids.mt_count_qty, backorder.move_ids.mt_count_uom_id), (2, self.uom_coil))
        self.assertTrue(order.mt_has_backorder)
        self.assertIn(order, self.env['sale.order'].search([('mt_has_backorder', '=', True)]))

    def test_typed_count_wins_over_spread(self):
        self._add_stock(self.coil, 330.0, self.stock, count=4)
        order = self._sale([(self.coil, 330.0, 4, 330.0)])
        delivery = order.picking_ids
        delivery.action_assign()
        delivery.move_ids.move_line_ids.mt_count_qty = 3
        self._validate(delivery)
        self.assertEqual(delivery.move_ids.mt_count_qty, 3)
        self.assertEqual(order.order_line.mt_count_delivered, 3)

    def test_count_report_per_warehouse_and_quants(self):
        self._add_stock(self.sheet, 300.0, self.stock, count=60)
        self._add_stock(self.sheet, 50.0, self.stock2, count=10)
        rows = self.env['metal.stock.count.report'].search([('product_id', '=', self.sheet.id)])
        by_wh = {row.warehouse_id: (row.weight_qty, row.count_qty, row.count_uom_id) for row in rows}
        self.assertEqual(by_wh[self.wh], (300.0, 60.0, self.uom_piece))
        self.assertEqual(by_wh[self.wh2], (50.0, 10.0, self.uom_piece))
        quant = self.env['stock.quant'].search([('product_id', '=', self.sheet.id), ('location_id', '=', self.stock2.id)])
        self.assertEqual(quant.mt_count_text, '10 Piece')
        self.assertEqual(self.sheet.product_tmpl_id.mt_stock_forms_text, '70 Piece')
        hint = self.sheet._mt_stock_hint(self.company, self.wh2)
        self.assertTrue(hint.startswith('SEC: 50 kg (10 Piece)'), hint)
        self.assertIn('300 kg (60 Piece)', hint)

    def test_count_adjustment(self):
        lot = self._add_stock(self.sheet, 100.0, self.stock, count=0)
        adjustment = self.env['metal.count.adjustment'].create({
            'product_id': self.sheet.id, 'location_id': self.stock.id, 'lot_id': lot.id, 'new_count': 21})
        self.assertEqual(adjustment.count_uom_id, self.uom_piece)
        self.assertEqual(adjustment.current_count, 0)
        adjustment.action_apply()
        self.assertEqual(adjustment.count_qty, 21)
        self.assertEqual(lot.mt_count_text, '21 Piece')

    def test_sale_line_hints(self):
        lc = self.env['metal.lc'].create({'name': 'LC-HINT', 'partner_id': self.vendor.id})
        lot = self.env['stock.lot'].create({'name': 'LC-HINT', 'product_id': self.sheet.id, 'mt_lc_id': lc.id})
        self._add_stock(self.sheet, 100.0, self.stock, count=20, lot=lot)
        self._add_stock(self.sheet, 50.0, self.stock2, count=10, lot_name='OLD')
        order = self._sale([(self.sheet, 100.0, 20, 370.0)], confirm=False)
        line = order.order_line
        self.assertIn('SEC: 50 kg (10 Piece)', line.mt_stock_hint)
        self.assertIn('LC-HINT: 100 kg', line.mt_lc_hint)
        self.assertIn('No LC: 50 kg', line.mt_lc_hint)

    def test_purchase_count_to_receipt(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id,
            'order_line': [(0, 0, {'product_id': self.mother.id, 'product_qty': 2000.0, 'mt_count_qty': 2, 'price_unit': 300.0})],
        })
        order.button_confirm()
        receipt = order.picking_ids
        self.assertEqual((receipt.move_ids.mt_count_qty, receipt.move_ids.mt_count_uom_id), (2, self.uom_mother))
        self.assertEqual(self.mother.with_context(warehouse_id=self.wh.id).mt_stock_incoming_text, '2 Mother Coil')
        receipt.move_ids.move_line_ids.lot_name = 'NO-LC-LOT'
        self._validate(receipt)
        self.assertEqual(self.mother.product_tmpl_id.mt_stock_forms_text, '2 Mother Coil')
