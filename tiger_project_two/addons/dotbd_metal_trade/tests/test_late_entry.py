from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import MetalTradeCommon


@tagged('post_install', '-at_install')
class TestLateEntry(MetalTradeCommon):
    """Work entered days later carries the day it happened, not today: the delivery, its stock moves, the invoice
    and the return (client 2026-11-15: "the invoice of the 7th becomes today's invoice")."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Delivery = cls.env['metal.quick.delivery']
        cls.Invoice = cls.env['metal.quick.invoice']
        cls.today = fields.Date.context_today(cls.Delivery)
        cls.day = cls.today - timedelta(days=8)

    def _local_day(self, moment):
        return fields.Datetime.context_timestamp(self.Delivery, moment).date()

    def test_a_late_delivery_and_its_invoice_carry_the_day_it_happened(self):
        self._add_stock(self.coil, 300.0, self.stock, lot_name='LATE-1')
        order = self._sale([(self.coil, 200.0, 0, 50.0)])
        delivery = order.picking_ids
        result = self.Delivery.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 200.0}],
                                                 True, True, None, str(self.day))
        self.assertEqual(self._local_day(delivery.date_done), self.day)
        self.assertEqual({self._local_day(d) for d in delivery.move_ids.mapped('date')}, {self.day})
        self.assertEqual({self._local_day(d) for d in delivery.move_ids.move_line_ids.mapped('date')}, {self.day})
        invoice = self.env['account.move'].browse(result['invoice']['id'])
        self.assertEqual((invoice.state, invoice.invoice_date, invoice.date), ('posted', self.day, self.day))
        self.assertIn('Entered late', delivery.message_ids[:3].mapped('body').__str__())
        # the daily delivery report finds it on that day
        rows = self.env['metal.delivery.report'].search([('picking_id', '=', delivery.id)])
        self.assertEqual({self._local_day(r.date) for r in rows}, {self.day})

    def test_quick_invoice_dates_the_invoice_on_the_chosen_day(self):
        self._add_stock(self.coil, 100.0, self.stock, lot_name='LATE-2')
        order = self._sale([(self.coil, 100.0, 0, 50.0)])
        self._validate(order.picking_ids)
        invoice = self.env['account.move'].browse(self.Invoice.create_invoice(order.id, 'delivered', [], str(self.day))['id'])
        self.assertEqual((invoice.invoice_date, invoice.date), (self.day, self.day))

    def test_today_and_no_date_stay_as_before(self):
        self._add_stock(self.coil, 100.0, self.stock, lot_name='LATE-3')
        order = self._sale([(self.coil, 100.0, 0, 50.0)])
        delivery = order.picking_ids
        result = self.Delivery.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 100.0}], True, True)
        self.assertEqual(self._local_day(delivery.date_done), self.today)
        self.assertEqual(self.env['account.move'].browse(result['invoice']['id']).invoice_date, self.today)
        self.assertNotIn('Entered late', delivery.message_ids.mapped('body').__str__())

    def test_a_future_day_is_refused(self):
        self._add_stock(self.coil, 100.0, self.stock, lot_name='LATE-4')
        order = self._sale([(self.coil, 100.0, 0, 50.0)])
        delivery = order.picking_ids
        with self.assertRaises(UserError):
            self.Delivery.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 100.0}],
                                            True, False, None, str(self.today + timedelta(days=1)))
        self.assertEqual(delivery.state, 'assigned')

    def test_a_late_return_carries_its_day(self):
        self._add_stock(self.coil, 100.0, self.stock, lot_name='LATE-5')
        order = self._sale([(self.coil, 100.0, 0, 50.0)])
        delivery = order.picking_ids
        self.Delivery.validate_delivery(delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 100.0}], True, False,
                                        None, str(self.day))
        returned = self.env['stock.picking'].browse(self.Delivery.validate_return(
            delivery.id, [{'move_id': delivery.move_ids.id, 'qty': 20.0}], str(self.day + timedelta(days=1)))['id'])
        self.assertEqual((returned.state, self._local_day(returned.date_done)), ('done', self.day + timedelta(days=1)))
