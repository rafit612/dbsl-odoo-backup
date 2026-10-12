from unittest.mock import patch

from odoo import Command
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestReports(MetalTradeCommon):
    """Printed documents: count under quantities, previous unpaid invoices, LC on purchase documents."""

    def _html(self, xmlid, records):
        # picking reports draw barcodes; the renderer's system library is not needed to check our content
        with patch.object(type(self.env['ir.actions.report']), 'barcode', lambda *args, **kwargs: b''):
            return self.env['ir.actions.report']._render_qweb_html(xmlid, records.ids)[0].decode()

    def test_customer_documents(self):
        old = self._other_invoice(25000.0)
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=old.ids).create(
            {'amount': 5000.0})._create_payments()
        self._add_stock(self.coil, 330.0, self.stock, count=4)
        order = self._sale([(self.coil, 330.0, 4, 330.0)], confirm=False)

        quotation = self._html('sale.action_report_saleorder', order)
        proforma = self._html('sale.action_report_pro_forma_invoice', order)
        for html in (quotation, proforma):
            self.assertIn('(4 Coil)', html)
            self.assertIn('Previous unpaid invoices', html)
            self.assertIn(old.name, html)
            self.assertIn('Partially Paid', html)
            self.assertIn('Total Due', html)
        self.assertIn('This Quotation', quotation)
        self.assertIn('This Pro-Forma Invoice', proforma)
        self.assertEqual(order.mt_open_invoice_ids, old)
        self.assertAlmostEqual(order.mt_total_due, 20000.0 + 108900.0)

        order.action_confirm()
        delivery = order.picking_ids
        delivery.action_assign()
        self.assertIn('(4 Coil)', self._html('stock.action_report_picking', delivery))
        self.assertIn('(4 Coil)', self._html('stock.action_report_delivery', delivery))
        self._validate(delivery)
        self.assertIn('(4 Coil)', self._html('stock.action_report_delivery', delivery), "done delivery slip")

        invoice = self._invoice(order)
        html = self._html('account.account_invoices', invoice)
        self.assertIn('(4 Coil)', html)
        self.assertIn(old.name, html)
        self.assertIn('This Invoice', html)
        self.assertNotIn(invoice, invoice.mt_open_invoice_ids, "an invoice never lists itself")
        self.assertIn('This Order', self._html('sale.action_report_saleorder', order))

    def test_the_size_asked_goes_to_the_delivery_the_invoice_and_every_pdf(self):
        self._add_stock(self.coil, 330.0, self.stock, count=4)
        order = self._sale([(self.coil, 330.0, 4, 330.0)], confirm=False)
        order.order_line.mt_size = '1220 x 2440 mm'
        self.assertIn('1220 x 2440 mm', self._html('sale.action_report_saleorder', order))
        self.assertIn('1220 x 2440 mm', self._html('sale.action_report_pro_forma_invoice', order))
        order.action_confirm()
        delivery = order.picking_ids
        self.assertEqual(delivery.move_ids.mt_size, '1220 x 2440 mm')
        delivery.action_assign()
        self.assertIn('1220 x 2440 mm', self._html('stock.action_report_picking', delivery))
        self.assertIn('1220 x 2440 mm', self._html('stock.action_report_delivery', delivery))
        self._validate(delivery)
        self.assertIn('1220 x 2440 mm', self._html('stock.action_report_delivery', delivery), "done delivery slip")
        invoice = self._invoice(order)
        self.assertEqual(invoice.invoice_line_ids.filtered('product_id').mt_size, '1220 x 2440 mm')
        self.assertIn('1220 x 2440 mm', self._html('account.account_invoices', invoice))

    def test_no_due_block_without_due_or_when_disabled(self):
        order = self._sale([(self.sheet, 10.0, 2, 370.0)], confirm=False)
        self.assertNotIn('Previous Due', self._html('sale.action_report_saleorder', order))
        self._other_invoice(1000.0)
        order.invalidate_recordset()
        self.assertIn('Previous Due', self._html('sale.action_report_saleorder', order))
        self.company.mt_invoice_show_previous_due = False
        order.invalidate_recordset()
        self.assertNotIn('Previous Due', self._html('sale.action_report_saleorder', order))

    def test_purchase_documents(self):
        lc = self.env['metal.lc'].create({'name': 'LC-PRINT-01', 'partner_id': self.vendor.id})
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'mt_lc_id': lc.id,
            'order_line': [Command.create({'product_id': self.mother.id, 'product_qty': 2000.0, 'mt_count_qty': 2,
                                           'price_unit': 300.0})],
        })
        rfq = self._html('purchase.report_purchase_quotation', order)
        self.assertIn('(2 Mother Coil)', rfq)
        self.assertIn('LC-PRINT-01', rfq)
        order.button_confirm()
        po = self._html('purchase.action_report_purchase_order', order)
        self.assertIn('(2 Mother Coil)', po)
        self.assertIn('LC-PRINT-01', po)
        receipt = order.picking_ids
        self.assertIn('(2 Mother Coil)', self._html('stock.action_report_picking', receipt))
