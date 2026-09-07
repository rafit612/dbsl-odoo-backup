# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestAvailability(HotelCommon):

    def test_all_rooms_free_initially(self):
        free = self.env['hotel.room']._get_available(
            self.property.id, self.saturday, self.monday_after,
        )
        self.assertEqual(len(free), 3)

    def test_confirmed_booking_removes_its_room(self):
        booking = self._make_booking()
        booking.action_confirm()
        free = self.env['hotel.room']._get_available(
            self.property.id, self.saturday, self.monday_after,
        )
        self.assertNotIn(self.rooms[0], free)
        self.assertEqual(len(free), 2)

    def test_draft_booking_does_not_hold_a_room(self):
        """A draft is speculative; only a confirmed booking holds a room."""
        self._make_booking()
        free = self.env['hotel.room']._get_available(
            self.property.id, self.saturday, self.monday_after,
        )
        self.assertIn(self.rooms[0], free)

    def test_same_day_turnaround_is_sellable(self):
        """One guest leaving and another arriving the same day share no night.

        The overlap test is half-open on purpose. Getting this wrong loses a
        night's revenue on every back-to-back booking.
        """
        booking = self._make_booking(
            date_from=self.saturday, date_to=self.saturday + timedelta(days=1),
        )
        booking.action_confirm()
        free = self.env['hotel.room']._get_available(
            self.property.id,
            self.saturday + timedelta(days=1),
            self.saturday + timedelta(days=2),
        )
        self.assertIn(
            self.rooms[0], free,
            "The room is sellable again from the departure date",
        )

    def test_block_hides_room(self):
        block = self.env['hotel.room.block'].create({
            'room_id': self.rooms[0].id,
            'date_from': self.saturday,
            'date_to': self.saturday + timedelta(days=10),
            'reason': 'permanent_reserved',
        })
        block.action_activate()
        free = self.env['hotel.room']._get_available(
            self.property.id, self.saturday, self.monday_after,
        )
        self.assertNotIn(self.rooms[0], free)

    def test_block_release_window_reopens_room(self):
        """A standing hold with a release window sells during that window."""
        block = self.env['hotel.room.block'].create({
            'room_id': self.rooms[0].id,
            'date_from': self.saturday,
            'date_to': self.saturday + timedelta(days=30),
            'reason': 'owner_use',
        })
        block.action_activate()
        release_from = self.saturday + timedelta(days=10)
        self.env['hotel.room.block.exception'].create({
            'block_id': block.id,
            'name': 'Special occasion',
            'date_from': release_from,
            'date_to': release_from + timedelta(days=3),
        })
        free = self.env['hotel.room']._get_available(
            self.property.id, release_from, release_from + timedelta(days=2),
        )
        self.assertIn(self.rooms[0], free)
        # Outside the window the block still bites.
        still_blocked = self.env['hotel.room']._get_available(
            self.property.id, self.saturday, self.saturday + timedelta(days=2),
        )
        self.assertNotIn(self.rooms[0], still_blocked)

    def test_capacity_filters_results(self):
        """A party larger than the room type can hold is not offered it."""
        free = self.env['hotel.room']._get_available(
            self.property.id, self.saturday, self.monday_after, adults=9,
        )
        self.assertFalse(free)

    def test_double_booking_refused_at_confirm(self):
        first = self._make_booking()
        first.action_confirm()
        second = self._make_booking()
        with self.assertRaises(UserError):
            second.action_confirm()

    def test_type_counts(self):
        counts = self.env['hotel.room']._get_available_type_counts(
            self.property.id, self.saturday, self.monday_after,
        )
        self.assertEqual(counts.get(self.room_type.id), 3)
