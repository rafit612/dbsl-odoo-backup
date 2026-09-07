# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

# Roughly a quarter ahead. The front desk plans a season, not a year, and a
# grid wider than this stops being readable long before it stops being cheap.
DEFAULT_GRID_DAYS = 92
MAX_GRID_DAYS = 122

# A live booking on a night, ranked worst-to-best so that when two rows touch
# the same night (which a mid-stay room move legitimately does) the stronger
# claim is what the front desk sees.
STATE_TO_CELL = {
    'checked_in': 'occupied',
    'confirmed': 'booked',
    'pending_payment': 'reserved',
}
CELL_RANK = {
    'free': 0,
    'reserved': 1,
    'booked': 2,
    'occupied': 3,
    'blocked': 4,
}


class HotelAvailability(models.AbstractModel):
    """The availability board the front desk sells from.

    Deliberately not a calendar view over bookings. A calendar answers "what is
    happening on the 5th"; selling a room needs the opposite question — "what is
    still free between the 5th and the 8th" — and needs it per room, because the
    answer "a Deluxe is free" is useless when the guest is asking for a specific
    room they stayed in last time.

    Two readings of the same data, because the desk works both ways round:
      * by room — one row per room, one column per night, the whole quarter at
        a glance, which is how you spot the two-night gap between bookings that
        a walk-in can have;
      * by date — pick the stay, get the rooms that can take it, which is how
        you answer the phone.

    Both are computed from booking *lines* rather than nightly rate rows: a line
    already carries its date range, so a quarter of grid costs one query instead
    of one per night.
    """

    _name = 'hotel.availability'
    _description = 'Hotel Availability Board'

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------
    @api.model
    def _check_board_access(self):
        """Refuse the board to anyone who cannot see rooms at all.

        Everything the board reads — properties, floors, room types, booking
        lines, blocks — is read elevated, the way `hotel.room._get_available`
        already reads lines and blocks. The board is derived operational data,
        and computing it under each reader's own rights produces the one
        failure that matters: a night that is actually sold or blocked quietly
        rendering as free because the reader could not see the record holding
        it.

        Elevating means the gate has to be explicit and in one place. Being
        allowed to see rooms is that gate; guest identity is gated separately
        in `_may_see_guests`.
        """
        self.env['hotel.room'].check_access('read')

    @api.model
    def _may_see_guests(self):
        """Whether the caller is allowed to know *who* is in a room.

        Occupancy is computed elevated, so without this the `sudo()` above
        would hand guest names to anyone who can reach the endpoint. Today
        every hotel group that can open the board can also read bookings —
        housekeeping deliberately included, since they are told who is in the
        room — so this currently answers yes for all of them. It is here so
        that stays a decision rather than an accident: narrow `hotel.booking`
        for some group later and the board degrades to showing that group a
        taken night with nobody's name on it.
        """
        return self.env['hotel.booking'].has_access('read')

    @api.model
    def _resolve_property(self, property_id=None):
        # Elevated like everything else the board reads: see `_check_board_access`
        # for why the gate is one explicit check rather than per-model rights.
        Property = self.env['hotel.property'].sudo()
        if property_id:
            prop = Property.browse(int(property_id)).exists()
            if prop:
                return prop
        return Property.search([], limit=1)

    @api.model
    def _room_domain(self, prop, room_type_id=None, floor_id=None):
        """Sellable rooms of a property.

        ``out_of_order`` is excluded from the board entirely rather than shown
        as blocked: an open-ended physical fault is not a date range, so a row
        of grey across the quarter would be noise on every screen.
        """
        domain = Domain('property_id', '=', prop.id) \
            & Domain('active', '=', True) \
            & Domain('status', '!=', 'out_of_order')
        if room_type_id:
            domain &= Domain('room_type_id', '=', int(room_type_id))
        if floor_id:
            domain &= Domain('floor_id', '=', int(floor_id))
        return domain

    @api.model
    def _filters(self, prop):
        """The dropdowns the board offers, scoped to the chosen property."""
        Room = self.env['hotel.room'].sudo()
        rooms = Room.search([
            ('property_id', '=', prop.id),
            ('active', '=', True),
        ])
        room_types = rooms.room_type_id.sorted(lambda t: (t.sequence, t.id))
        floors = rooms.floor_id.sorted(lambda f: (f.number, f.id))
        return {
            'properties': [
                {'id': p.id, 'name': p.name}
                for p in self.env['hotel.property'].sudo().search([])
            ],
            'room_types': [{'id': t.id, 'name': t.name} for t in room_types],
            'floors': [{'id': f.id, 'name': f.display_name} for f in floors],
        }

    # ------------------------------------------------------------------
    # By room: the rooms x nights grid
    # ------------------------------------------------------------------
    @api.model
    def get_room_grid(self, property_id=None, date_from=None, days=None,
                      room_type_id=None, floor_id=None):
        """One row per room, one cell per night.

        Every cell is ``{'status': ..., 'booking_id': ..., 'guest': ...}`` so a
        cell can both be coloured and clicked through to the reservation that
        owns it.
        """
        self._check_board_access()
        show_guests = self._may_see_guests()
        prop = self._resolve_property(property_id)
        if not prop:
            return {'has_property': False}

        start = fields.Date.to_date(date_from) or fields.Date.context_today(self)
        span = min(int(days or DEFAULT_GRID_DAYS), MAX_GRID_DAYS)
        end = start + timedelta(days=span)
        dates = [start + timedelta(days=i) for i in range(span)]

        Room = self.env['hotel.room'].sudo()
        rooms = Room.search(
            self._room_domain(prop, room_type_id, floor_id),
            order='floor_id, sequence, name',
        )
        if not rooms:
            return {
                'has_property': True, 'has_rooms': False,
                **self._filters(prop),
                'property_id': prop.id, 'property_name': prop.name,
            }

        grid = {room.id: {d.isoformat(): {'status': 'free'} for d in dates}
                for room in rooms}

        def claim(room_id, day, cell):
            """Write a cell only if it outranks whatever is already there."""
            row = grid.get(room_id)
            if row is None:
                return
            key = day.isoformat()
            current = row.get(key)
            if current is None:
                return
            if CELL_RANK[cell['status']] >= CELL_RANK[current['status']]:
                row[key] = cell

        # --- what is sold -----------------------------------------------
        # Elevated for the same reason `hotel.room._get_occupied_room_ids` is:
        # whether a night is sellable is not the reader's business to be
        # filtered out of. Who is *in* the room is, and that is gated below.
        lines = self.env['hotel.booking.line'].sudo().search([
            ('room_id', 'in', rooms.ids),
            ('booking_state', 'in', tuple(STATE_TO_CELL)),
            ('date_from', '<', end),
            ('date_to', '>', start),
        ])
        for line in lines:
            status = STATE_TO_CELL.get(line.booking_state)
            if not status:
                continue
            cell = {'status': status}
            if show_guests:
                cell.update({
                    'booking_id': line.booking_id.id,
                    'guest': line.booking_id.guest_name or '',
                    'reference': line.booking_id.name or '',
                })
            day = max(line.date_from, start)
            last = min(line.date_to, end)
            while day < last:
                claim(line.room_id.id, day, dict(cell))
                day += timedelta(days=1)

        # --- what is held back ------------------------------------------
        blocks = self.env['hotel.room.block'].sudo().search([
            ('room_id', 'in', rooms.ids),
            ('state', '=', 'active'),
            ('date_from', '<', end),
            ('date_to', '>=', start),
        ])
        reason_labels = dict(
            self.env['hotel.room.block']._fields['reason'].selection
        )
        for block in blocks:
            day = max(block.date_from, start)
            last = min(block.date_to + timedelta(days=1), end)
            while day < last:
                # covers_period knows about release windows, so a block that
                # is lifted for one night reads as free for that night.
                if block.covers_period(day, day + timedelta(days=1)):
                    claim(block.room_id.id, day, {
                        'status': 'blocked',
                        'reason': reason_labels.get(block.reason, ''),
                    })
                day += timedelta(days=1)

        return {
            'has_property': True,
            'has_rooms': True,
            'property_id': prop.id,
            'property_name': prop.name,
            'currency': prop.currency_id.symbol or '',
            'date_from': start.isoformat(),
            'days': span,
            'dates': [
                {
                    'date': d.isoformat(),
                    'day': d.day,
                    'weekday': d.strftime('%a'),
                    'month': d.strftime('%b %Y'),
                    'is_today': d == fields.Date.context_today(self),
                    'is_weekend': d.weekday() >= 5,
                }
                for d in dates
            ],
            'rooms': [
                {
                    'id': room.id,
                    'name': room.name,
                    'room_type': room.room_type_id.name or '',
                    'room_type_id': room.room_type_id.id,
                    'floor': room.floor_id.display_name or '',
                    'rate': room.rack_rate,
                    'cells': [grid[room.id][d.isoformat()] for d in dates],
                }
                for room in rooms
            ],
            **self._filters(prop),
        }

    # ------------------------------------------------------------------
    # By date: what can take this stay
    # ------------------------------------------------------------------
    @api.model
    def get_free_rooms(self, property_id=None, date_from=None, date_to=None,
                       room_type_id=None, floor_id=None, adults=0, children=0):
        """Rooms sellable for the whole stay, plus the ones that are not.

        The taken rooms are returned too, with who has them. A front desk told
        only "nothing is free" phones the guest back; a front desk shown that
        305 leaves on the 7th offers them the 7th.
        """
        self._check_board_access()
        show_guests = self._may_see_guests()
        prop = self._resolve_property(property_id)
        if not prop:
            return {'has_property': False}

        start = fields.Date.to_date(date_from)
        stop = fields.Date.to_date(date_to)
        if not start or not stop or stop <= start:
            return {
                'has_property': True,
                'error': self.env._(
                    "Choose an arrival and a departure at least one night apart."
                ),
                **self._filters(prop),
                'property_id': prop.id, 'property_name': prop.name,
            }

        Room = self.env['hotel.room'].sudo()
        candidates = Room.search(
            self._room_domain(prop, room_type_id, floor_id),
            order='floor_id, sequence, name',
        )
        free = Room._get_available(
            prop.id, start, stop,
            room_type_id=int(room_type_id) if room_type_id else None,
            adults=int(adults or 0), children=int(children or 0),
        )
        free_ids = set(free.ids)

        # Who holds each unavailable room, so the taken list is actionable.
        holders = {}
        lines = self.env['hotel.booking.line'].sudo().search([
            ('room_id', 'in', candidates.ids),
            ('booking_state', 'in', tuple(STATE_TO_CELL)),
            ('date_from', '<', stop),
            ('date_to', '>', start),
        ])
        for line in lines:
            holder = {
                'until': line.date_to.isoformat() if line.date_to else '',
                'status': STATE_TO_CELL.get(line.booking_state, 'booked'),
            }
            if show_guests:
                holder.update({
                    'booking_id': line.booking_id.id,
                    'reference': line.booking_id.name or '',
                    'guest': line.booking_id.guest_name or '',
                })
            holders.setdefault(line.room_id.id, holder)

        nights = (stop - start).days

        def room_dict(room):
            return {
                'id': room.id,
                'name': room.name,
                'room_type': room.room_type_id.name or '',
                'room_type_id': room.room_type_id.id,
                'floor': room.floor_id.display_name or '',
                'rate': room.rack_rate,
                'max_adults': room.room_type_id.max_adults,
                'max_children': room.room_type_id.max_children,
                'held_by': holders.get(room.id),
            }

        return {
            'has_property': True,
            'property_id': prop.id,
            'property_name': prop.name,
            'currency': prop.currency_id.symbol or '',
            'date_from': start.isoformat(),
            'date_to': stop.isoformat(),
            'nights': nights,
            'free_rooms': [room_dict(r) for r in candidates if r.id in free_ids],
            'taken_rooms': [
                room_dict(r) for r in candidates if r.id not in free_ids
            ],
            **self._filters(prop),
        }

    # ------------------------------------------------------------------
    # Hand off to the booking itself
    # ------------------------------------------------------------------
    @api.model
    def action_book_room(self, property_id, room_id, date_from, date_to):
        """Open a new booking with this room and these dates already on it.

        The board decides the room and the stay; everything after that (the
        guest, the package, the money) belongs on the booking, so this does not
        try to become a second booking form.
        """
        self._check_board_access()
        prop = self._resolve_property(property_id)
        room = self.env['hotel.room'].browse(int(room_id)).exists()
        start = fields.Date.to_date(date_from)
        stop = fields.Date.to_date(date_to)
        if not prop or not room or not start or not stop or stop <= start:
            raise UserError(self.env._(
                "Pick a room and a stay of at least one night before booking."
            ))
        if room.id not in self.env['hotel.room']._get_available(
            prop.id, start, stop,
        ).ids:
            raise UserError(self.env._(
                "Room %(room)s is no longer free for %(start)s to %(end)s. "
                "Refresh the board.",
                room=room.name, start=start, end=stop,
            ))

        checkin = prop.checkin_time or 14.0
        checkout = prop.checkout_time or 12.0
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("New Booking"),
            'res_model': 'hotel.booking',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'context': {
                'default_property_id': prop.id,
                'default_arrival': fields.Datetime.to_string(
                    fields.Datetime.to_datetime(f"{start} 00:00:00")
                    + timedelta(hours=checkin)
                ),
                'default_departure': fields.Datetime.to_string(
                    fields.Datetime.to_datetime(f"{stop} 00:00:00")
                    + timedelta(hours=checkout)
                ),
                'default_line_ids': [
                    (0, 0, {
                        'room_type_id': room.room_type_id.id,
                        'room_id': room.id,
                        'date_from': start.isoformat(),
                        'date_to': stop.isoformat(),
                    }),
                ],
            },
        }

    @api.model
    def action_open_booking(self, booking_id):
        """Open the reservation that owns a cell."""
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hotel.booking',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'res_id': int(booking_id),
        }
