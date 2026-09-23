from odoo.tests import Form, tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestDeliveryAndReturns(MetalTradeCommon):
    """DLV-02..05 and RET-01..03."""

    def _wizard(self, delivery, mode):
        wizard = self.env['metal.source.wizard'].with_context(default_picking_id=delivery.id).create({'mode': mode})
        return wizard

    def test_bring_stock_from_other_warehouse(self):
        self._add_stock(self.sheet, 50.0, self.stock, count=10, lot_name='A')
        self._add_stock(self.sheet, 100.0, self.stock2, count=20, lot_name='B')
        order = self._sale([(self.sheet, 100.0, 20, 370.0)])
        delivery = order.picking_ids
        delivery.action_assign()
        self.assertTrue(delivery.mt_has_shortage)
        wizard = self._wizard(delivery, 'transfer')
        self.assertEqual(wizard.line_ids.source_warehouse_id, self.wh2)
        self.assertEqual(wizard.line_ids.qty, 50.0)
        self.assertEqual(wizard.line_ids.count_qty, 10)
        result = wizard.action_confirm()
        self.assertEqual(result['params']['type'], 'success')
        transfer = delivery.mt_supply_picking_ids
        self.assertEqual(transfer.picking_type_id, self.wh2.int_type_id)
        self.assertEqual(transfer.location_dest_id, delivery.location_id)
        self._validate(transfer)
        self.assertEqual(delivery.state, 'assigned', "delivery is reserved again when the transfer is validated")
        self.assertFalse(delivery.mt_has_shortage)
        self.assertEqual(order.delivery_status, 'pending')

    def test_ship_directly_from_other_warehouse(self):
        self._add_stock(self.sheet, 50.0, self.stock, count=10, lot_name='A')
        self._add_stock(self.sheet, 100.0, self.stock2, count=20, lot_name='B')
        order = self._sale([(self.sheet, 100.0, 20, 370.0)])
        delivery = order.picking_ids
        delivery.action_assign()
        self._wizard(delivery, 'direct').action_confirm()
        direct = order.picking_ids - delivery
        self.assertEqual(len(direct), 1)
        self.assertEqual(direct.picking_type_id, self.wh2.out_type_id)
        self.assertEqual(direct.sale_id, order)
        self.assertEqual(delivery.move_ids.product_uom_qty, 50.0)
        self.assertEqual(delivery.move_ids.mt_count_qty, 10)
        self._validate(delivery)
        self._validate(direct)
        self.assertEqual(order.order_line.qty_delivered, 100.0)
        self.assertEqual(order.order_line.mt_count_delivered, 20)
        self.assertEqual(order.delivery_status, 'full')

    def test_exchange_after_direct_shipment(self):
        """Regression: a return from a delivery shipped directly from another warehouse must only re-deliver the return."""
        self._add_stock(self.coil, 660.0, self.stock, count=8)
        order = self._sale([(self.coil, 330.0, 4, 330.0)], warehouse=self.wh2)
        delivery = order.picking_ids
        delivery.action_assign()
        self._wizard(delivery, 'direct').action_confirm()
        direct = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        self.assertEqual(direct.picking_type_id, self.wh.out_type_id)
        self.assertEqual(delivery.move_ids.state, 'cancel')
        self._validate(direct)
        self.assertEqual(order.order_line.qty_delivered, 330.0)
        self._return(direct, {self.coil: 82.5})
        self.env['metal.return.adjust.wizard'].with_context(default_sale_order_id=order.id).create(
            {'decision': 'exchange'}).action_confirm()
        replacement = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel'))
        self.assertAlmostEqual(sum(replacement.move_ids.mapped('product_uom_qty')), 82.5)
        self.assertEqual(sum(replacement.move_ids.mapped('mt_count_qty')), 1)
        # a second procurement run changes nothing
        order.order_line._action_launch_stock_rule()
        replacement = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel'))
        self.assertAlmostEqual(sum(replacement.move_ids.mapped('product_uom_qty')), 82.5)

    def test_return_then_exchange(self):
        self._add_stock(self.coil, 500.0, self.stock, count=6)
        order = self._sale([(self.coil, 330.0, 4, 330.0)])
        delivery = order.picking_ids
        self._validate(delivery)
        returned = self._return(delivery, {self.coil: 82.5})
        self.assertEqual(returned.move_ids.mt_count_qty, 1)
        self.assertEqual(returned.mt_adjust_state, 'pending')
        self.assertTrue(order.mt_return_pending)
        self.assertIn(order, self.env['sale.order'].search([('mt_return_pending', '=', True)]))
        wizard = Form(self.env['metal.return.adjust.wizard'].with_context(default_sale_order_id=order.id))
        wizard.decision = 'exchange'
        wizard = wizard.save()
        self.assertAlmostEqual(wizard.amount_total, 82.5 * 330.0)
        wizard.action_confirm()
        self.assertEqual(returned.mt_adjust_state, 'exchange')
        new_delivery = order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel'))
        self.assertEqual(len(new_delivery), 1)
        self.assertAlmostEqual(new_delivery.move_ids.product_uom_qty, 82.5)
        self.assertEqual(new_delivery.move_ids.mt_count_qty, 1)
        self.assertFalse(order.mt_return_pending)

    def test_return_after_invoice_gives_credit_note(self):
        self._add_stock(self.coil, 330.0, self.stock, count=4)
        order = self._sale([(self.coil, 330.0, 4, 320.0)])  # below the 330 list price
        self._validate(order.picking_ids)
        self._invoice(order)
        self._return(order.picking_ids, {self.coil: 82.5})
        wizard = self.env['metal.return.adjust.wizard'].with_context(default_sale_order_id=order.id).create({'decision': 'credit'})
        action = wizard.action_confirm()
        line = order.order_line
        self.assertAlmostEqual(line.product_uom_qty, 247.5)
        self.assertEqual(line.mt_count_qty, 3)
        refund = self.env['account.move'].browse(action['res_id'])
        self.assertEqual(refund.move_type, 'out_refund')
        self.assertAlmostEqual(refund.invoice_line_ids.quantity, 82.5)
        self.assertEqual(refund.invoice_line_ids.mt_count_qty, 1)
        self.assertAlmostEqual(refund.amount_total, 82.5 * 320.0)
        self.assertEqual(line.price_unit, 320.0, "agreed price is kept")
        self.assertEqual(refund.invoice_line_ids.sale_line_ids, line)
        refund.action_post()
        self.assertAlmostEqual(line.qty_invoiced, 247.5)
        self.assertEqual(order.invoice_status, 'invoiced')
