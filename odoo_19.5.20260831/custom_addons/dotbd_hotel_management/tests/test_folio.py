# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestFolio(HotelCommon):

    def _checked_in(self, **kwargs):
        booking = self._make_booking(**kwargs)
        booking.action_confirm()
        booking.action_check_in()
        return booking

    def test_room_charges_land_on_the_folio_once(self):
        booking = self._checked_in()
        folio = booking.folio_id
        self.assertTrue(folio)
        room_lines = folio.line_ids.filtered(lambda l: l.charge_type == 'room')
        self.assertEqual(len(room_lines), 1)
        self.assertEqual(room_lines.price_total, 11000.0)

        booking._post_room_charges()
        self.assertEqual(
            len(folio.line_ids.filtered(lambda l: l.charge_type == 'room')), 1,
            "Posting twice must not duplicate the room charge",
        )

    def test_laundry_charged_to_room(self):
        booking = self._checked_in()
        service = self.env['hotel.laundry.service'].create({
            'name': 'Shirt',
            'property_id': self.property.id,
            'rate_mode': 'per_piece',
            'price': 120.0,
            'product_id': self.product_laundry.id,
        })
        order = self.env['hotel.laundry.order'].create({
            'property_id': self.property.id,
            'booking_id': booking.id,
            'room_id': self.rooms[0].id,
            'settlement': 'room',
            'line_ids': [(0, 0, {
                'service_id': service.id, 'name': 'Shirts',
                'quantity': 3, 'price_unit': 120.0,
            })],
        })
        order.action_collect()
        order.action_deliver()

        self.assertTrue(order.is_charged)
        self.assertEqual(order.amount_total, 360.0)
        laundry_lines = booking.folio_id.line_ids.filtered(
            lambda l: l.charge_type == 'laundry'
        )
        self.assertEqual(len(laundry_lines), 1)
        self.assertEqual(laundry_lines.payment_state, 'to_invoice')
        self.assertEqual(laundry_lines.source_model, 'hotel.laundry.order')
        self.assertEqual(laundry_lines.source_id, order.id)

    def test_pay_now_still_records_on_the_folio(self):
        """A charge settled at the department must still appear on the bill."""
        booking = self._checked_in()
        service = self.env['hotel.laundry.service'].create({
            'name': 'Express',
            'property_id': self.property.id,
            'rate_mode': 'per_lot',
            'price': 1500.0,
            'product_id': self.product_laundry.id,
        })
        order = self.env['hotel.laundry.order'].create({
            'property_id': self.property.id,
            'booking_id': booking.id,
            'room_id': self.rooms[0].id,
            'settlement': 'now',
            'line_ids': [(0, 0, {
                'service_id': service.id, 'name': 'Lot',
                'quantity': 1, 'price_unit': 1500.0,
            })],
        })
        order.action_collect()
        order.action_deliver()

        self.assertTrue(order.invoice_id, "Paying now raises an invoice")
        line = booking.folio_id.line_ids.filtered(
            lambda l: l.source_id == order.id
        )
        self.assertEqual(
            line.payment_state, 'paid',
            "The bill shows it as already settled rather than hiding it",
        )
        self.assertEqual(line.invoice_id, order.invoice_id)

    def test_late_checkout_hourly(self):
        booking = self._checked_in()
        due = booking._with_time(booking.departure, self.property.checkout_time)
        booking.actual_checkout = due + timedelta(hours=4)
        booking._apply_late_checkout()

        late = booking.folio_id.line_ids.filtered(
            lambda l: l.charge_type == 'late_checkout'
        )
        self.assertEqual(len(late), 1)
        self.assertEqual(
            late.quantity, 3.0,
            "Four hours over, one hour of grace, three billable hours",
        )
        self.assertEqual(late.price_unit, 500.0)

    def test_late_checkout_within_grace_is_free(self):
        booking = self._checked_in()
        due = booking._with_time(booking.departure, self.property.checkout_time)
        booking.actual_checkout = due + timedelta(minutes=45)
        booking._apply_late_checkout()
        self.assertFalse(
            booking.folio_id.line_ids.filtered(
                lambda l: l.charge_type == 'late_checkout'
            ),
        )

    def test_late_checkout_charged_only_once(self):
        booking = self._checked_in()
        due = booking._with_time(booking.departure, self.property.checkout_time)
        booking.actual_checkout = due + timedelta(hours=4)
        booking._apply_late_checkout()
        booking._apply_late_checkout()
        self.assertEqual(
            len(booking.folio_id.line_ids.filtered(
                lambda l: l.charge_type == 'late_checkout')), 1,
        )

    def test_final_invoice_sweeps_outstanding_charges(self):
        booking = self._checked_in()
        folio = booking.folio_id
        self.assertGreater(folio.amount_to_invoice, 0)

        move = folio.action_create_invoice()
        self.assertTrue(move)
        self.assertEqual(folio.state, 'invoiced')
        self.assertEqual(folio.amount_to_invoice, 0.0)
        self.assertTrue(
            all(l.payment_state == 'invoiced' for l in folio.line_ids),
        )
        self.assertIn(booking, move.hotel_booking_ids)
        self.assertEqual(move.hotel_room_names, self.rooms[0].name)

        with self.assertRaises(UserError):
            folio.action_create_invoice()

    def test_invoiced_charge_cannot_be_repriced(self):
        booking = self._checked_in()
        folio = booking.folio_id
        folio.action_create_invoice()
        with self.assertRaises(UserError):
            folio.line_ids[0].price_unit = 1.0
        with self.assertRaises(UserError):
            folio.line_ids[0].unlink()

    def test_folio_lookup_by_room_and_mobile(self):
        booking = self._checked_in()
        Folio = self.env['hotel.folio']
        self.assertEqual(
            Folio.find_open_for_room(self.rooms[0]), booking.folio_id,
        )
        self.assertIn(
            booking.folio_id, Folio.find_open_for_mobile('01700000000'),
        )

    def test_folio_split_moves_selected_charges(self):
        booking = self._checked_in()
        folio = booking.folio_id
        partner = self.env['res.partner'].create({'name': 'Company Payer'})

        wizard = self.env['hotel.folio.split'].create({
            'folio_id': folio.id,
            'split_mode': 'by_type',
            'charge_type': 'room',
            'target_partner_id': partner.id,
        })
        # Give the original folio something else to keep, or the split is a no-op.
        self.env['hotel.folio.line'].create({
            'folio_id': folio.id,
            'booking_id': booking.id,
            'product_id': self.product_pool.id,
            'name': 'Pool session',
            'quantity': 1,
            'price_unit': 500.0,
            'charge_type': 'facility',
        })
        wizard.invalidate_recordset()
        wizard.action_split()

        new_folio = self.env['hotel.folio'].search(
            [('booking_id', '=', booking.id), ('id', '!=', folio.id)],
        )
        self.assertTrue(new_folio)
        self.assertEqual(new_folio.partner_id, partner)
        self.assertTrue(
            all(l.charge_type == 'room' for l in new_folio.line_ids),
        )

    def test_discount_ceiling_blocks_over_generous_staff(self):
        user = self.env['res.users'].create({
            'name': 'Desk Clerk',
            'login': 'test_desk_clerk',
            'group_ids': [(6, 0, [
                self.env.ref('dotbd_hotel_management.group_hotel_front_desk').id,
            ])],
            'hotel_max_discount_percent': 10.0,
        })
        booking = self._make_booking()
        line = booking.line_ids.with_user(user)
        with self.assertRaises(ValidationError):
            line.discount = 25.0
        # Inside the ceiling it is allowed.
        line.discount = 5.0
        self.assertEqual(line.discount, 5.0)

    def test_discount_ceiling_is_not_bypassed_by_env_user(self):
        """Regression: env.user is sudo-wrapped.

        The check used to be a method on the user record that tested
        ``self.env.su``. Because ``env.user`` hands back the record in
        superuser mode that test was always true, and the ceiling silently
        applied to nobody at all.
        """
        user = self.env['res.users'].create({
            'name': 'Bar Staff',
            'login': 'test_bar_staff',
            'group_ids': [(6, 0, [
                self.env.ref('dotbd_hotel_management.group_hotel_restaurant').id,
            ])],
            'hotel_max_discount_percent': 0.0,
        })
        with self.assertRaises(ValidationError):
            self.env['res.users'].with_user(user)._check_hotel_discount(5.0)

    def test_manager_is_exempt_from_the_ceiling(self):
        manager = self.env['res.users'].create({
            'name': 'Duty Manager',
            'login': 'test_duty_manager',
            'group_ids': [(6, 0, [
                self.env.ref('dotbd_hotel_management.group_hotel_manager').id,
            ])],
            'hotel_max_discount_percent': 0.0,
        })
        self.assertTrue(
            self.env['res.users'].with_user(manager)._check_hotel_discount(60.0),
            "Somebody has to be able to authorise a large discount",
        )

    def test_cancellation_refund_creates_credit_note(self):
        booking = self._make_booking()
        booking.action_request_deposit()
        invoice = booking.invoice_ids
        invoice.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({}).action_create_payments()

        self.assertTrue(booking.deposit_paid)
        wizard = self.env['hotel.booking.cancel'].create({
            'booking_id': booking.id,
            'reason': 'guest_request',
            'note': 'Guest called to cancel',
            'refund_percent': 50.0,
        })
        wizard.action_cancel_booking()

        self.assertEqual(booking.state, 'cancelled')
        self.assertEqual(booking.refund_percent, 50.0)
        credit = booking.invoice_ids.filtered(
            lambda m: m.move_type == 'out_refund'
        )
        self.assertTrue(credit, "A refund raises a credit note")
        self.assertAlmostEqual(
            credit.amount_total, booking.refund_amount, 2,
        )
