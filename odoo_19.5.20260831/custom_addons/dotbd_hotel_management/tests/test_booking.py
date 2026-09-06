# -*- coding: utf-8 -*-
from datetime import datetime, timedelta

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestBooking(HotelCommon):

    def test_amounts_and_deposit(self):
        booking = self._make_booking()
        self.assertEqual(booking.nights, 2)
        self.assertEqual(booking.line_ids.amount_room, 11000.0)
        self.assertEqual(booking.amount_total, 11000.0)
        self.assertEqual(
            booking.deposit_amount, 5500.0,
            "50% of the total holds the room",
        )

    def test_rate_breakdown_is_shown_as_arithmetic(self):
        booking = self._make_booking()
        breakdown = booking.line_ids.rate_breakdown
        self.assertIn('6,000', breakdown)
        self.assertIn('5,000', breakdown)

    def test_extra_adult_charged_and_waivable(self):
        booking = self._make_booking(adults=3)
        line = booking.line_ids
        self.assertEqual(line.extra_adults, 1)
        self.assertEqual(line.amount_extra_adult, 5000.0, "2,500 x 2 nights")

        line.waive_extra_adult = True
        self.assertEqual(
            line.amount_extra_adult, 0.0,
            "Front desk courtesy removes the charge but not the occupancy",
        )
        self.assertEqual(line.extra_adults, 1)

    def test_child_charge_uses_declared_age(self):
        booking = self._make_booking(children=1, child_ages=(8,))
        self.assertEqual(
            booking.line_ids.amount_child, 2000.0,
            "Age 8 falls in the 1,000-per-night band, over two nights",
        )

    def test_infant_is_free(self):
        booking = self._make_booking(children=1, child_ages=(3,))
        self.assertEqual(booking.line_ids.amount_child, 0.0)

    def test_child_count_must_match_ages(self):
        with self.assertRaises(ValidationError):
            self._make_booking(children=2, child_ages=(8,))

    def test_occupancy_ceiling_enforced(self):
        with self.assertRaises(ValidationError):
            self._make_booking(adults=4)

    def test_line_must_sit_inside_the_stay(self):
        booking = self._make_booking()
        with self.assertRaises(ValidationError):
            booking.line_ids.date_to = self.monday_after + timedelta(days=3)

    def test_departure_must_follow_arrival(self):
        """The header dates are validated in their own right.

        Written against a booking with no room line, because a bad line trips
        its own database CHECK first and would mask the header rule.
        """
        booking = self.env['hotel.booking'].create({
            'property_id': self.property.id,
            'guest_name': 'Date Test',
            'arrival': datetime.combine(
                self.saturday, datetime.min.time()).replace(hour=14),
            'departure': datetime.combine(
                self.saturday + timedelta(days=1),
                datetime.min.time()).replace(hour=12),
        })
        with self.assertRaises(ValidationError):
            booking.departure = booking.arrival - timedelta(days=1)

    def test_stay_must_cover_a_night(self):
        with self.assertRaises(ValidationError):
            self.env['hotel.booking'].create({
                'property_id': self.property.id,
                'guest_name': 'Day Use',
                'arrival': datetime.combine(
                    self.saturday, datetime.min.time()).replace(hour=10),
                'departure': datetime.combine(
                    self.saturday, datetime.min.time()).replace(hour=18),
            })

    def test_state_machine_and_room_status(self):
        booking = self._make_booking()
        room = self.rooms[0]
        self.assertEqual(booking.state, 'draft')
        self.assertEqual(room.status, 'available')

        booking.action_confirm()
        self.assertEqual(booking.state, 'confirmed')
        self.assertEqual(room.status, 'reserved')

        booking.action_check_in()
        self.assertEqual(booking.state, 'checked_in')
        self.assertEqual(
            room.status, 'occupied',
            "A checked-in guest occupies the room even on an early arrival",
        )
        self.assertEqual(room.current_booking_id, booking)

        booking._do_check_out()
        self.assertEqual(booking.state, 'checked_out')
        self.assertEqual(
            room.status, 'dirty',
            "The room is not sellable until housekeeping releases it",
        )
        self.assertFalse(room.current_booking_id)

    def test_cannot_check_in_a_dirty_room(self):
        booking = self._make_booking()
        booking.action_confirm()
        self.rooms[0].status = 'dirty'
        with self.assertRaises(UserError):
            booking.action_check_in()

    def test_checkout_raises_housekeeping_task(self):
        booking = self._make_booking()
        booking.action_confirm()
        booking.action_check_in()
        booking._do_check_out()
        task = self.env['hotel.housekeeping.task'].search([
            ('room_id', '=', self.rooms[0].id),
        ])
        self.assertTrue(task, "A checkout queues the room for cleaning")
        self.assertEqual(task[0].task_type, 'checkout_clean')

    def test_housekeeping_checklist_gates_room_ready(self):
        kit = self.env['hotel.kit'].create({
            'name': 'Test Kit',
            'property_id': self.property.id,
            'item_ids': [(0, 0, {
                'product_id': self.product_pool.id,
                'name': 'Towels',
                'quantity': 2,
                'is_mandatory': True,
            })],
        })
        self.room_type.kit_id = kit
        task = self.env['hotel.housekeeping.task'].create({
            'room_id': self.rooms[0].id,
            'task_type': 'checkout_clean',
        })
        self.assertEqual(len(task.checklist_ids), 1)
        task.action_start()
        with self.assertRaises(UserError):
            task.action_done()

        task.checklist_ids.is_done = True
        task.action_done()
        self.assertEqual(task.state, 'done')
        self.assertEqual(self.rooms[0].status, 'ready')

    def test_reported_fault_blocks_the_room(self):
        task = self.env['hotel.housekeeping.task'].create({
            'room_id': self.rooms[0].id,
            'task_type': 'inspection',
            'issue_found': True,
            'issue_note': 'Air conditioner leaking',
        })
        task.action_start()
        task.action_done()
        self.assertEqual(
            self.rooms[0].status, 'out_of_order',
            "A faulty room is not ready however clean it is",
        )

    def test_cancellation_request_awaits_a_human(self):
        booking = self._make_booking()
        booking.action_confirm()
        booking.action_request_cancellation(reason='Change of plan', by='guest')
        self.assertEqual(booking.state, 'cancel_requested')
        self.assertEqual(booking.cancel_requested_by, 'guest')
        self.assertTrue(
            booking.activity_ids,
            "Somebody has to ring the guest back about the refund",
        )

    def test_guest_lookup_needs_reference_and_contact(self):
        booking = self._make_booking()
        Booking = self.env['hotel.booking']
        self.assertEqual(
            Booking._find_for_guest(booking.name, '01700000000'), booking,
        )
        self.assertFalse(
            Booking._find_for_guest(booking.name, '01999999999'),
            "A guessed reference alone must not expose a reservation",
        )
        self.assertFalse(Booking._find_for_guest(booking.name, ''))

    def test_room_move_splits_the_line(self):
        """A guest changing room mid-stay gets one line per room."""
        booking = self._make_booking(
            date_from=self.saturday, date_to=self.saturday + timedelta(days=3),
        )
        booking.action_confirm()
        line = booking.line_ids
        move_date = self.saturday + timedelta(days=1)

        wizard = self.env['hotel.room.move'].create({
            'line_id': line.id,
            'move_date': move_date,
            'new_room_id': self.rooms[1].id,
            'reason': 'unavailable',
        })
        wizard.action_move()

        self.assertEqual(len(booking.line_ids), 2)
        first, second = booking.line_ids.sorted('date_from')
        self.assertEqual(first.room_id, self.rooms[0])
        self.assertEqual(first.date_to, move_date)
        self.assertEqual(second.room_id, self.rooms[1])
        self.assertEqual(second.date_from, move_date)
        self.assertEqual(
            first.nights + second.nights, 3,
            "No night is lost or double-counted by the move",
        )

    def test_deposit_invoice_is_not_double_taxed(self):
        """The deposit is a share of a tax-inclusive total, so it carries no tax."""
        tax = self.env['account.tax'].create({
            'name': 'Test VAT 15%',
            'amount': 15.0,
            'amount_type': 'percent',
            'type_tax_use': 'sale',
            'company_id': self.company.id,
        })
        self.room_type.tax_ids = tax
        self.product_deposit.taxes_id = tax

        booking = self._make_booking()
        expected_total = 11000.0 * 1.15
        self.assertAlmostEqual(booking.amount_total, expected_total, 2)

        booking.action_request_deposit()
        invoice = booking.invoice_ids
        self.assertAlmostEqual(
            invoice.amount_total, booking.deposit_amount, 2,
            "The deposit invoice must equal the deposit, not the deposit plus tax",
        )
