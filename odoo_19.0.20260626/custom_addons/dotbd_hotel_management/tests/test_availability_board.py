# -*- coding: utf-8 -*-
from datetime import date, timedelta

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import HotelCommon


@tagged('post_install', '-at_install')
class TestAvailabilityBoard(HotelCommon):
    """The front desk's selling board.

    Asserts on the *cells*, not just on the query returning something. The
    board's whole job is to say which nights of which room are sellable, and a
    grid that renders the right shape with the wrong colours is worse than one
    that fails outright — the desk would sell a room that is already taken.
    """

    def _grid(self, **kwargs):
        return self.env['hotel.availability'].get_room_grid(
            property_id=self.property.id, **kwargs
        )

    def _row(self, grid, room):
        return next(r for r in grid['rooms'] if r['id'] == room.id)

    def _cell(self, grid, room, day):
        row = self._row(grid, room)
        index = next(
            i for i, d in enumerate(grid['dates']) if d['date'] == day.isoformat()
        )
        return row['cells'][index]

    # ------------------------------------------------------------------
    # By room
    # ------------------------------------------------------------------
    def test_empty_property_grid_is_all_free(self):
        grid = self._grid(date_from=self.saturday, days=7)
        self.assertTrue(grid['has_property'])
        self.assertTrue(grid['has_rooms'])
        self.assertEqual(len(grid['rooms']), 3)
        self.assertEqual(len(grid['dates']), 7)
        for room in grid['rooms']:
            self.assertEqual(
                {c['status'] for c in room['cells']}, {'free'},
                "Nothing is booked, so every night must read free",
            )

    def test_confirmed_booking_paints_only_its_own_nights(self):
        booking = self._make_booking()
        booking.action_confirm()
        room = booking.line_ids.room_id

        grid = self._grid(date_from=self.saturday - timedelta(days=1), days=5)

        self.assertEqual(
            self._cell(grid, room, self.saturday - timedelta(days=1))['status'],
            'free', "The night before arrival is still sellable",
        )
        self.assertEqual(
            self._cell(grid, room, self.saturday)['status'], 'booked',
        )
        self.assertEqual(
            self._cell(grid, room, self.saturday + timedelta(days=1))['status'],
            'booked',
        )
        # Departure day is not a night: the guest leaves that morning.
        self.assertEqual(
            self._cell(grid, room, self.monday_after)['status'], 'free',
            "Departure day must stay sellable — that is the turnaround",
        )

    def test_cell_carries_the_booking_it_belongs_to(self):
        booking = self._make_booking()
        booking.action_confirm()
        room = booking.line_ids.room_id

        cell = self._cell(self._grid(date_from=self.saturday, days=2), room,
                          self.saturday)
        self.assertEqual(cell['booking_id'], booking.id)
        self.assertEqual(cell['guest'], booking.guest_name)
        self.assertEqual(cell['reference'], booking.name)

    def test_checked_in_reads_as_in_house_not_merely_booked(self):
        today = date.today()
        booking = self._make_booking(
            date_from=today, date_to=today + timedelta(days=2),
        )
        booking.action_confirm()
        booking.action_check_in()
        room = booking.line_ids.room_id

        grid = self._grid(date_from=today, days=2)
        self.assertEqual(self._cell(grid, room, today)['status'], 'occupied')

    def test_deposit_pending_reads_as_reserved(self):
        booking = self._make_booking()
        booking.action_request_deposit()
        room = booking.line_ids.room_id

        grid = self._grid(date_from=self.saturday, days=2)
        self.assertEqual(
            self._cell(grid, room, self.saturday)['status'], 'reserved',
            "A room awaiting a deposit is not held the way a paid one is, and "
            "the board has to show that difference",
        )

    def test_draft_booking_paints_nothing(self):
        booking = self._make_booking()
        room = booking.line_ids.room_id
        grid = self._grid(date_from=self.saturday, days=2)
        self.assertEqual(self._cell(grid, room, self.saturday)['status'], 'free')

    def test_block_paints_blocked_and_respects_its_release_window(self):
        room = self.rooms[0]
        block = self.env['hotel.room.block'].create({
            'room_id': room.id,
            'date_from': self.saturday,
            'date_to': self.saturday + timedelta(days=2),
            'reason': 'maintenance',
        })
        block.action_activate()

        grid = self._grid(date_from=self.saturday, days=3)
        self.assertEqual(
            self._cell(grid, room, self.saturday)['status'], 'blocked',
        )

        # An exception for the middle night must reopen exactly that night.
        self.env['hotel.room.block.exception'].create({
            'block_id': block.id,
            'name': 'Released for a wedding party',
            'date_from': self.saturday + timedelta(days=1),
            'date_to': self.saturday + timedelta(days=1),
        })
        grid = self._grid(date_from=self.saturday, days=3)
        self.assertEqual(
            self._cell(grid, room, self.saturday)['status'], 'blocked',
        )
        self.assertEqual(
            self._cell(grid, room, self.saturday + timedelta(days=1))['status'],
            'free', "The released night has to come back as sellable",
        )

    def test_filters_narrow_the_rows(self):
        other_type = self.env['hotel.room.type'].create({
            'name': 'Board Test Suite',
            'code': 'BTS',
            'property_id': self.property.id,
            'product_id': self.product_room.id,
            'rack_rate': 20000.0,
        })
        self.env['hotel.room'].create({
            'name': '901',
            'property_id': self.property.id,
            'floor_id': self.floor.id,
            'room_type_id': other_type.id,
        })

        all_rooms = self._grid(date_from=self.saturday, days=2)
        self.assertEqual(len(all_rooms['rooms']), 4)

        filtered = self._grid(
            date_from=self.saturday, days=2, room_type_id=other_type.id,
        )
        self.assertEqual([r['name'] for r in filtered['rooms']], ['901'])

    def test_grid_span_is_capped(self):
        grid = self._grid(date_from=self.saturday, days=9999)
        self.assertLessEqual(
            len(grid['dates']), 122,
            "An unbounded span would let one click pull a year of nights",
        )

    # ------------------------------------------------------------------
    # By date
    # ------------------------------------------------------------------
    def test_free_rooms_splits_free_from_taken(self):
        booking = self._make_booking()
        booking.action_confirm()
        taken = booking.line_ids.room_id

        data = self.env['hotel.availability'].get_free_rooms(
            property_id=self.property.id,
            date_from=self.saturday, date_to=self.monday_after,
        )
        free_ids = {r['id'] for r in data['free_rooms']}
        taken_ids = {r['id'] for r in data['taken_rooms']}

        self.assertNotIn(taken.id, free_ids)
        self.assertIn(taken.id, taken_ids)
        self.assertEqual(len(free_ids), 2)
        self.assertEqual(data['nights'], 2)

    def test_taken_room_says_who_has_it_and_until_when(self):
        booking = self._make_booking()
        booking.action_confirm()
        taken = booking.line_ids.room_id

        data = self.env['hotel.availability'].get_free_rooms(
            property_id=self.property.id,
            date_from=self.saturday, date_to=self.monday_after,
        )
        row = next(r for r in data['taken_rooms'] if r['id'] == taken.id)
        self.assertEqual(row['held_by']['booking_id'], booking.id)
        self.assertEqual(row['held_by']['guest'], booking.guest_name)
        self.assertEqual(
            row['held_by']['until'], self.monday_after.isoformat(),
            "The desk offers the guest the day the room frees up, so that "
            "date has to be on the card",
        )

    def test_reversed_dates_are_refused_not_guessed(self):
        data = self.env['hotel.availability'].get_free_rooms(
            property_id=self.property.id,
            date_from=self.monday_after, date_to=self.saturday,
        )
        self.assertTrue(data.get('error'))
        self.assertNotIn('free_rooms', data)

    def test_capacity_is_honoured_by_date_mode(self):
        data = self.env['hotel.availability'].get_free_rooms(
            property_id=self.property.id,
            date_from=self.saturday, date_to=self.monday_after,
            adults=10,
        )
        self.assertFalse(
            data['free_rooms'],
            "No test room takes ten adults, so nothing may be offered",
        )

    # ------------------------------------------------------------------
    # Handing off to the booking
    # ------------------------------------------------------------------
    def test_book_room_prefills_room_and_dates(self):
        room = self.rooms[0]
        action = self.env['hotel.availability'].action_book_room(
            self.property.id, room.id, self.saturday, self.monday_after,
        )
        ctx = action['context']
        self.assertEqual(ctx['default_property_id'], self.property.id)
        line = ctx['default_line_ids'][0][2]
        self.assertEqual(line['room_id'], room.id)
        self.assertEqual(line['date_from'], self.saturday.isoformat())
        self.assertEqual(line['date_to'], self.monday_after.isoformat())

    def test_prefilled_context_actually_creates_that_booking(self):
        """The context is only useful if the form really honours it."""
        room = self.rooms[0]
        action = self.env['hotel.availability'].action_book_room(
            self.property.id, room.id, self.saturday, self.monday_after,
        )
        booking = self.env['hotel.booking'].with_context(
            **action['context']
        ).create({'guest_name': 'Board Walk-in'})

        self.assertEqual(booking.property_id, self.property)
        self.assertEqual(booking.line_ids.room_id, room)
        self.assertEqual(booking.line_ids.date_from, self.saturday)
        self.assertEqual(booking.line_ids.date_to, self.monday_after)
        self.assertEqual(booking.arrival_date, self.saturday)
        self.assertEqual(booking.departure_date, self.monday_after)

    def test_booking_a_room_that_just_went_refuses(self):
        booking = self._make_booking()
        booking.action_confirm()
        room = booking.line_ids.room_id

        with self.assertRaises(UserError):
            self.env['hotel.availability'].action_book_room(
                self.property.id, room.id, self.saturday, self.monday_after,
            )

    # ------------------------------------------------------------------
    # Who may see what
    # ------------------------------------------------------------------
    def _user_in(self, group_xmlid, login):
        return self.env['res.users'].create({
            'name': login,
            'login': login,
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref(group_xmlid).id,
            ])],
        })

    def test_board_is_refused_to_someone_with_no_hotel_access(self):
        outsider = self.env['res.users'].create({
            'name': 'Outsider', 'login': 'board_outsider',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            self.env['hotel.availability'].with_user(outsider).get_room_grid(
                property_id=self.property.id, date_from=self.saturday, days=3,
            )

    def test_occupancy_without_booking_access_hides_the_guest(self):
        """The board's queries run elevated, so the guest is gated separately.

        Every hotel group that can reach the board today can also read
        bookings — housekeeping deliberately included, since they are told who
        is in the room — so this builds a reader that can see rooms and
        nothing else, which is exactly the case the gate exists for. Without
        it, running the occupancy query under `sudo()` would hand guest names
        to anyone who can reach the RPC endpoint.
        """
        booking = self._make_booking()
        booking.action_confirm()
        room = booking.line_ids.room_id

        rooms_only = self.env['res.groups'].create({'name': 'Rooms Only (test)'})
        self.env['ir.model.access'].create({
            'name': 'hotel.room read for the rooms-only test group',
            'model_id': self.env['ir.model']._get_id('hotel.room'),
            'group_id': rooms_only.id,
            'perm_read': True,
            'perm_write': False,
            'perm_create': False,
            'perm_unlink': False,
        })
        watcher = self.env['res.users'].create({
            'name': 'Rooms Only', 'login': 'board_rooms_only',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id, rooms_only.id,
            ])],
        })
        self.assertFalse(
            self.env['hotel.booking'].with_user(watcher).has_access('read'),
            "Fixture is wrong if this reader can read bookings",
        )

        grid = self.env['hotel.availability'].with_user(watcher).get_room_grid(
            property_id=self.property.id, date_from=self.saturday, days=3,
        )
        cell = self._cell(grid, room, self.saturday)
        self.assertEqual(cell['status'], 'booked', "Occupancy must be visible")
        self.assertNotIn('guest', cell)
        self.assertNotIn('booking_id', cell)

    def test_housekeeping_is_told_who_is_in_the_room(self):
        """Documents a deliberate ACL choice, so narrowing it is a decision.

        `hotel.booking` grants housekeeping read access on purpose. If that is
        ever tightened, this test fails and whoever tightened it can decide
        whether the board should still name the guest.
        """
        booking = self._make_booking()
        booking.action_confirm()
        room = booking.line_ids.room_id
        cleaner = self._user_in(
            'dotbd_hotel_management.group_hotel_housekeeping', 'board_cleaner',
        )

        grid = self.env['hotel.availability'].with_user(cleaner).get_room_grid(
            property_id=self.property.id, date_from=self.saturday, days=3,
        )
        self.assertEqual(
            self._cell(grid, room, self.saturday)['guest'], booking.guest_name,
        )

    def test_front_desk_sees_the_guest(self):
        booking = self._make_booking()
        booking.action_confirm()
        room = booking.line_ids.room_id
        desk = self._user_in(
            'dotbd_hotel_management.group_hotel_front_desk', 'board_desk',
        )

        grid = self.env['hotel.availability'].with_user(desk).get_room_grid(
            property_id=self.property.id, date_from=self.saturday, days=3,
        )
        cell = self._cell(grid, room, self.saturday)
        self.assertEqual(cell['guest'], booking.guest_name)
        self.assertEqual(cell['booking_id'], booking.id)

    def test_blocks_paint_even_for_a_reader_who_cannot_read_blocks(self):
        """A blocked night has to show as unsellable to everyone.

        Only front desk and above can read `hotel.room.block`, so computing the
        board under the caller's own rights would quietly show housekeeping a
        blocked room as free — the one mistake this screen exists to prevent.
        """
        room = self.rooms[0]
        block = self.env['hotel.room.block'].create({
            'room_id': room.id,
            'date_from': self.saturday,
            'date_to': self.saturday + timedelta(days=1),
            'reason': 'maintenance',
        })
        block.action_activate()
        cleaner = self._user_in(
            'dotbd_hotel_management.group_hotel_housekeeping', 'board_cleaner2',
        )

        grid = self.env['hotel.availability'].with_user(cleaner).get_room_grid(
            property_id=self.property.id, date_from=self.saturday, days=2,
        )
        self.assertEqual(
            self._cell(grid, room, self.saturday)['status'], 'blocked',
        )

    def test_zero_night_stay_refuses(self):
        with self.assertRaises(UserError):
            self.env['hotel.availability'].action_book_room(
                self.property.id, self.rooms[0].id,
                self.saturday, self.saturday,
            )
