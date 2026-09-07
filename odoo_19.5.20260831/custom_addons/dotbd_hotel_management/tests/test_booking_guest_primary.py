# -*- coding: utf-8 -*-
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestBookingGuestPrimary(HotelCommon):
    """A group of rooms billed under one main guest.

    The scenario this covers: a party books three rooms under twelve names,
    everyone gets recorded on the roster, but the bill — and anything raised
    against the booking afterwards, like a car — has to land on whichever one
    of them is the "main guest", not on whoever happened to book first.
    """

    def _multi_room_booking(self):
        booking = self._make_booking(room=self.rooms[0])
        booking.line_ids |= self.env['hotel.booking.line'].create({
            'booking_id': booking.id,
            'room_type_id': self.room_type.id,
            'room_id': self.rooms[1].id,
            'date_from': booking.line_ids[0].date_from,
            'date_to': booking.line_ids[0].date_to,
            'adults': 2,
        })
        return booking

    def test_marking_a_roster_guest_primary_rebills_the_booking(self):
        booking = self._multi_room_booking()
        self.assertEqual(booking.guest_name, 'Test Guest')

        partner = self.env['res.partner'].create({'name': 'Rafiur Rahman'})
        primary = self.env['hotel.booking.guest'].create({
            'booking_id': booking.id,
            'name': 'Rafiur Rahman',
            'mobile': '01711111111',
            'partner_id': partner.id,
            'room_id': self.rooms[0].id,
            'is_primary': True,
        })
        self.assertEqual(booking.guest_name, primary.name)
        self.assertEqual(booking.guest_mobile, primary.mobile)
        self.assertEqual(booking.partner_id, partner)
        self.assertEqual(booking._get_invoice_partner(), partner)

    def test_re_marking_a_different_guest_primary_moves_the_bill_again(self):
        booking = self._multi_room_booking()
        first = self.env['hotel.booking.guest'].create({
            'booking_id': booking.id, 'name': 'First Guest',
            'room_id': self.rooms[0].id, 'is_primary': True,
        })
        self.assertEqual(booking.guest_name, 'First Guest')

        first.is_primary = False
        second = self.env['hotel.booking.guest'].create({
            'booking_id': booking.id, 'name': 'Second Guest',
            'room_id': self.rooms[1].id, 'is_primary': True,
        })
        self.assertEqual(booking.guest_name, 'Second Guest')

    def test_only_one_primary_guest_per_booking(self):
        booking = self._multi_room_booking()
        self.env['hotel.booking.guest'].create({
            'booking_id': booking.id, 'name': 'First Guest',
            'room_id': self.rooms[0].id, 'is_primary': True,
        })
        with self.assertRaises(ValidationError):
            self.env['hotel.booking.guest'].create({
                'booking_id': booking.id, 'name': 'Second Guest',
                'room_id': self.rooms[1].id, 'is_primary': True,
            })

    def test_a_non_primary_roster_guest_does_not_touch_billing(self):
        booking = self._multi_room_booking()
        original_name = booking.guest_name
        self.env['hotel.booking.guest'].create({
            'booking_id': booking.id, 'name': 'Just Along For The Trip',
            'room_id': self.rooms[1].id,
        })
        self.assertEqual(booking.guest_name, original_name)

    def test_roster_can_hold_every_guest_across_every_room(self):
        """The recording side the group actually asked about: can I add
        3 rooms and 12 names, whatever billing ends up doing."""
        booking = self._multi_room_booking()
        for i in range(12):
            self.env['hotel.booking.guest'].create({
                'booking_id': booking.id, 'name': f'Guest {i}',
                'room_id': self.rooms[0 if i < 6 else 1].id,
            })
        self.assertEqual(len(booking.guest_ids), 12)
        self.assertEqual(len(booking.line_ids), 2)
