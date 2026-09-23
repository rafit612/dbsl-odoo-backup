# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

from odoo import api, fields, models
from odoo.tools import SQL

from .hotel_transport import LIVE_VEHICLE_STATES


class HotelDashboard(models.AbstractModel):
    """Numbers the duty manager actually asks for.

    Deliberately one round trip. A dashboard that fires fifteen separate
    read_groups feels fine on demo data and crawls once a property has a few
    seasons of history, so the counts are gathered in a handful of grouped
    reads and two aggregate queries rather than per-tile calls.
    """

    _name = 'hotel.dashboard'
    _description = 'Hotel Dashboard'

    @api.model
    def get_dashboard_data(self, property_id=None):
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)

        Property = self.env['hotel.property']
        properties = Property.search([])
        if property_id:
            current = Property.browse(int(property_id)).exists() or properties[:1]
        else:
            current = properties[:1]

        if not current:
            return {'has_property': False, 'properties': []}

        base = [('property_id', '=', current.id)]
        Booking = self.env['hotel.booking']

        # --- one grouped read covers every state count ------------------
        state_counts = dict(Booking._read_group(
            base, groupby=['state'], aggregates=['__count'],
        ))

        in_house = Booking.search_count(base + [('state', '=', 'checked_in')])
        arrivals = Booking.search_count(base + [
            ('arrival_date', '=', today),
            ('state', 'in', ('confirmed', 'checked_in')),
        ])
        departures = Booking.search_count(base + [
            ('departure_date', '=', today),
            ('state', 'in', ('checked_in', 'checked_out')),
        ])

        # --- short lists for the quick check-in / check-out panel -------
        arrivals_today = Booking.search_fetch(
            base + [
                ('arrival_date', '=', today),
                ('state', '=', 'confirmed'),
            ],
            ['guest_name', 'room_names'],
            order='guest_name', limit=8,
        )
        departures_today = Booking.search_fetch(
            base + [
                ('departure_date', '=', today),
                ('state', '=', 'checked_in'),
            ],
            ['guest_name', 'room_names'],
            order='guest_name', limit=8,
        )
        pending_deposit = state_counts.get('pending_payment', 0)
        cancel_requests = state_counts.get('cancel_requested', 0)

        # --- guests in house -------------------------------------------
        in_house_bookings = Booking.search_fetch(
            base + [('state', '=', 'checked_in')], ['adults', 'children'],
        )
        guests_in_house = sum(
            (b.adults or 0) + (b.children or 0) for b in in_house_bookings
        )

        # --- actually done today, not just expected ----------------------
        # "Arriving today" / "Departing today" above are the day's plan; these
        # are what the desk actually did, which is a different question once
        # the day is half over — a no-show still counts as "arriving today".
        day_start = datetime.combine(today, time.min)
        day_end = datetime.combine(today, time.max)
        checked_in_today_guests = sum(
            (b.adults or 0) + (b.children or 0)
            for b in Booking.search_fetch(
                base + [('actual_checkin', '>=', day_start),
                        ('actual_checkin', '<=', day_end)],
                ['adults', 'children'],
            )
        )
        checked_out_today_guests = sum(
            (b.adults or 0) + (b.children or 0)
            for b in Booking.search_fetch(
                base + [('actual_checkout', '>=', day_start),
                        ('actual_checkout', '<=', day_end)],
                ['adults', 'children'],
            )
        )

        # --- cancellations & refunds --------------------------------------
        cancelled_today = Booking.search_count(base + [
            ('cancelled_on', '>=', day_start), ('cancelled_on', '<=', day_end),
        ])
        cancelled_total = state_counts.get('cancelled', 0)
        # Expired holds are archived by the cron that cancels them, so this
        # specific count needs active_test off or it silently reads zero.
        expired_holds_today = Booking.with_context(active_test=False).search_count(
            base + [
                ('hold_expired', '=', True),
                ('cancelled_on', '>=', day_start), ('cancelled_on', '<=', day_end),
            ],
        )
        refund_moves = self.env['account.move'].search_fetch(
            [
                ('move_type', '=', 'out_refund'),
                ('state', '=', 'posted'),
                ('invoice_date', '=', today),
                ('hotel_booking_ids.property_id', '=', current.id),
            ],
            ['amount_total'],
        )
        refunds_today_count = len(refund_moves)
        refunds_today_amount = sum(refund_moves.mapped('amount_total'))

        # --- tomorrow -------------------------------------------------------
        tomorrow = today + timedelta(days=1)
        arrivals_tomorrow = Booking.search_count(base + [
            ('arrival_date', '=', tomorrow),
            ('state', '=', 'confirmed'),
        ])

        # --- rooms ------------------------------------------------------
        room_counts = dict(self.env['hotel.room']._read_group(
            [('property_id', '=', current.id)],
            groupby=['status'], aggregates=['__count'],
        ))
        total_rooms = sum(room_counts.values())
        occupied = room_counts.get('occupied', 0)
        occupancy = (100.0 * occupied / total_rooms) if total_rooms else 0.0

        # --- money ------------------------------------------------------
        revenue_today = self._sum_folio_lines(current.id, today, today)
        revenue_month = self._sum_folio_lines(current.id, month_start, today)
        receivable = self._sum_receivable(current.id)
        deposits_held = sum(Booking.search_fetch(
            base + [('state', 'in', ('confirmed', 'checked_in'))],
            ['amount_paid'],
        ).mapped('amount_paid'))

        # --- averages ---------------------------------------------------
        room_nights = self._count_room_nights(current.id, month_start, today)
        adr = (revenue_month / room_nights) if room_nights else 0.0
        days_elapsed = (today - month_start).days + 1
        revpar = (
            revenue_month / (total_rooms * days_elapsed)
            if total_rooms and days_elapsed else 0.0
        )

        # --- operational queues -----------------------------------------
        housekeeping_open = self.env['hotel.housekeeping.task'].search_count([
            ('property_id', '=', current.id),
            ('state', 'in', ('draft', 'in_progress')),
        ])
        laundry_open = self.env['hotel.laundry.order'].search_count([
            ('property_id', '=', current.id),
            ('state', 'in', ('draft', 'collected', 'processing', 'ready')),
        ])
        transport_open = self.env['hotel.transport.request'].search_count([
            ('property_id', '=', current.id),
            ('state', 'in', ('draft', 'confirmed', 'dispatched')),
        ])
        entitlements_today = self.env['hotel.entitlement'].search_count([
            ('property_id', '=', current.id),
            ('service_date', '=', today),
            ('state', 'in', ('available', 'partially_used')),
        ])

        # --- vehicles -----------------------------------------------------
        # Company-wide, not filtered by property: a car is not tied to one
        # property (hotel.vehicle.block.property_id is informational only),
        # so "how many cars do we have" means the whole fleet, not this
        # property's slice of it.
        vehicles = self._vehicle_stats(today)

        return {
            'has_property': True,
            'properties': [
                {'id': p.id, 'name': p.name} for p in properties
            ],
            'property_id': current.id,
            'property_name': current.name,
            'currency': current.currency_id.symbol or '',
            'currency_position': current.currency_id.position,
            'today': today.isoformat(),
            'tomorrow': tomorrow.isoformat(),
            'guests': {
                'in_house': in_house,
                'guests_in_house': guests_in_house,
                'arrivals_today': arrivals,
                'departures_today': departures,
                'pending_deposit': pending_deposit,
                'cancel_requests': cancel_requests,
                'arrivals_list': [
                    {'id': b.id, 'guest_name': b.guest_name, 'rooms': b.room_names}
                    for b in arrivals_today
                ],
                'departures_list': [
                    {'id': b.id, 'guest_name': b.guest_name, 'rooms': b.room_names}
                    for b in departures_today
                ],
                'checked_in_today_guests': checked_in_today_guests,
                'checked_out_today_guests': checked_out_today_guests,
                'cancelled_today': cancelled_today,
                'cancelled_total': cancelled_total,
                'expired_holds_today': expired_holds_today,
                'arrivals_tomorrow': arrivals_tomorrow,
            },
            'rooms': {
                'total': total_rooms,
                'occupied': occupied,
                'available': room_counts.get('available', 0) + room_counts.get('ready', 0),
                'reserved': room_counts.get('reserved', 0),
                'dirty': room_counts.get('dirty', 0) + room_counts.get('cleaning', 0),
                'out_of_service': room_counts.get('blocked', 0) + room_counts.get('out_of_order', 0),
                'occupancy_percent': round(occupancy, 1),
            },
            'money': {
                'revenue_today': round(revenue_today, 2),
                'revenue_month': round(revenue_month, 2),
                'receivable': round(receivable, 2),
                'deposits_held': round(deposits_held, 2),
                'adr': round(adr, 2),
                'revpar': round(revpar, 2),
                'refunds_today_amount': round(refunds_today_amount, 2),
                'refunds_today_count': refunds_today_count,
            },
            'queues': {
                'housekeeping': housekeeping_open,
                'laundry': laundry_open,
                'transport': transport_open,
                'entitlements_today': entitlements_today,
            },
            'vehicles': vehicles,
        }

    # ------------------------------------------------------------------
    # Aggregates
    # ------------------------------------------------------------------
    @api.model
    def _sum_folio_lines(self, property_id, date_from, date_to):
        """Charged revenue in a window, from the folio rather than invoices.

        Folio lines are the earliest honest record of revenue: a charge exists
        the moment a department raises it, whether or not the invoice has been
        cut yet.
        """
        result = self.env['hotel.folio.line']._read_group(
            [
                ('property_id', '=', property_id),
                ('charge_date', '>=', date_from),
                ('charge_date', '<=', date_to),
            ],
            aggregates=['price_total:sum'],
        )
        return (result[0][0] or 0.0) if result else 0.0

    @api.model
    def _sum_receivable(self, property_id):
        """Outstanding balances on live and just-departed folios."""
        folios = self.env['hotel.folio'].search_fetch(
            [
                ('property_id', '=', property_id),
                ('state', 'in', ('open', 'invoiced')),
            ],
            ['balance_due'],
        )
        return sum(f.balance_due for f in folios if f.balance_due > 0)

    @api.model
    def _count_room_nights(self, property_id, date_from, date_to):
        """Room nights actually sold in a window.

        Needed as the denominator for the average daily rate. Counting nightly
        rows rather than multiplying bookings by nights keeps it correct when a
        stay straddles the edge of the window.
        """
        rows = self.env.execute_query(SQL(
            """
            SELECT COUNT(*)
              FROM hotel_booking_line_night n
              JOIN hotel_booking_line l ON l.id = n.line_id
             WHERE l.property_id = %s
               AND l.booking_state IN ('confirmed', 'checked_in')
               AND n.date >= %s
               AND n.date <= %s
            """,
            property_id, date_from, date_to,
        ))
        return rows[0][0] if rows else 0

    @api.model
    def _vehicle_stats(self, today):
        """Fleet headcount for the dashboard's Vehicles tile row.

        "Booked today" and "out of service" are both read as *distinct
        vehicles*, not request counts — three separate transfers on the same
        car today still show that car as one busy vehicle, not three. A
        vehicle blocked (repair/reserved/etc.) is reported as out of service
        even if it also happens to have a stray non-cancelled request
        overlapping the block window, since the block is what a front-desk
        reader actually needs to know before offering that car to a guest.
        """
        today_start = datetime.combine(today, time.min)
        today_end = datetime.combine(today, time.max)

        vehicles = self.env['fleet.vehicle'].search_fetch([], ['seats'])
        total = len(vehicles)
        total_seats = sum(v.seats or 0 for v in vehicles)

        blocked_ids = set(self.env['hotel.vehicle.block'].search([
            ('state', '=', 'active'),
            ('date_from', '<=', today_end),
            ('date_to', '>=', today_start),
        ]).vehicle_id.ids)

        booked_ids = set(self.env['hotel.transport.request'].search([
            ('state', 'in', list(LIVE_VEHICLE_STATES)),
            ('scheduled_at', '<=', today_end),
            ('scheduled_to', '>=', today_start),
            ('vehicle_id', '!=', False),
        ]).vehicle_id.ids) - blocked_ids

        out_of_service = len(blocked_ids)
        booked_today = len(booked_ids)
        free = max(total - out_of_service - booked_today, 0)

        return {
            'total': total,
            'total_seats': total_seats,
            'booked_today': booked_today,
            'free': free,
            'out_of_service': out_of_service,
        }

    @api.model
    def action_open_list(self, model, domain=None, name=None):
        """Open a filtered list from a dashboard tile."""
        return {
            'type': 'ir.actions.act_window',
            'name': name or model,
            'res_model': model,
            'view_mode': 'list,form',
            'domain': domain or [],
        }

    @api.model
    def action_new_booking(self, property_id=None):
        """The "New Booking" quick action: a blank booking, room pre-selected."""
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("New Booking"),
            'res_model': 'hotel.booking',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'context': {'default_property_id': property_id} if property_id else {},
        }

    @api.model
    def action_quick_guest_search(self, query, property_id=None):
        """The dashboard's guest search box.

        Front desk types a name, a mobile number or a room number and wants
        to land on that guest's booking, not on a search screen. A single
        match opens the booking form directly; more than one match opens a
        list so they can pick.
        """
        query = (query or '').strip()
        if not query:
            return False

        domain = [
            '|', '|',
            ('guest_name', 'ilike', query),
            ('guest_mobile', 'ilike', query),
            ('room_names', 'ilike', query),
        ]
        if property_id:
            domain = ['&', ('property_id', '=', property_id)] + domain

        Booking = self.env['hotel.booking']
        matches = Booking.search(domain, order='arrival_date desc', limit=21)

        if not matches:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': self.env._("No match"),
                    'message': self.env._(
                        "No booking found for %(query)s.", query=query,
                    ),
                    'type': 'warning',
                },
            }

        if len(matches) == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': matches.guest_name,
                'res_model': 'hotel.booking',
                'view_mode': 'form',
                'views': [[False, 'form']],
                'res_id': matches.id,
            }

        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Search: %(query)s", query=query),
            'res_model': 'hotel.booking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', matches.ids)],
        }

    @api.model
    def action_quick_check_in(self, booking_id):
        """Check in one booking straight from the dashboard's arrivals list."""
        booking = self.env['hotel.booking'].browse(booking_id)
        booking.action_check_in()
        return True
