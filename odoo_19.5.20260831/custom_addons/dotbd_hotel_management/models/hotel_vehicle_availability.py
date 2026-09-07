# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models

# 30 days ahead by default, matching what was asked for. Capped rather than
# unbounded for the same reason the room board's grid is: a wider request is
# cheap to construct and unreadable once drawn.
DEFAULT_GRID_DAYS = 30
MAX_GRID_DAYS = 60

STATE_LABEL = {
    'draft': 'requested',
    'confirmed': 'booked',
    'dispatched': 'dispatched',
}
LIVE_STATES = tuple(STATE_LABEL)


class HotelVehicleAvailability(models.AbstractModel):
    """The vehicle board: which car is free, for which hours, and when.

    Two questions, the same as the room board asks about rooms:
      * by month — 30 days across, one row per vehicle, each day coloured by
        how much of it is already spoken for, so a gap between two transfers
        is visible at a glance;
      * by day — pick one date and get every vehicle's actual hour-by-hour
        schedule, because "free on the 12th" is not an answer when a guest
        wants a 5am pickup and the only opening that day is the afternoon.

    Booked time comes from ``hotel.transport.request`` (the guest-facing
    side) and ``hotel.vehicle.block`` (repair, maintenance, anything held
    back without a guest attached) — both read elevated, the same reasoning
    as the room board: whether an hour is free is not the reader's business
    to have filtered out from under them.
    """

    _name = 'hotel.vehicle.availability'
    _description = 'Vehicle Availability Board'

    @api.model
    def _check_board_access(self):
        self.env['fleet.vehicle'].check_access('read')

    @api.model
    def _may_see_bookings(self):
        """Whether the caller may know *what* a vehicle is committed to.

        Same shape as the room board's guest-identity gate: the elevated read
        below would otherwise leak booking references to anyone who can reach
        the endpoint. Transport and front desk both hold read on
        ``hotel.transport.request`` already, so this answers yes for them.
        """
        return self.env['hotel.transport.request'].has_access('read')

    @api.model
    def _vehicles(self, property_id=None):
        domain = [('active', '=', True)]
        # Fleet vehicles are not owned by a hotel property the way a room is;
        # a transport request's own property_id scopes bookings, so filtering
        # the vehicle list itself is left open unless the deployment is
        # actually running more than one fleet, which the module does not
        # assume.
        return self.env['fleet.vehicle'].sudo().search(domain, order='id')

    @api.model
    def _filters(self):
        return {
            'properties': [
                {'id': p.id, 'name': p.name}
                for p in self.env['hotel.property'].sudo().search([])
            ],
        }

    # ------------------------------------------------------------------
    # By month
    # ------------------------------------------------------------------
    @api.model
    def get_vehicle_grid(self, date_from=None, days=None):
        """One row per vehicle, one cell per day, for the next N days.

        A cell is ``free`` / ``partial`` / ``full`` / ``blocked`` — full means
        every request that day, laid end to end, would not leave a gap a new
        one could fit in without checking the hours; partial means some of the
        day is spoken for and some is not. The day view is what resolves
        "partial" into actual times.
        """
        self._check_board_access()
        start = fields.Date.to_date(date_from) or fields.Date.context_today(self)
        span = min(int(days or DEFAULT_GRID_DAYS), MAX_GRID_DAYS)
        end = start + timedelta(days=span)
        dates = [start + timedelta(days=i) for i in range(span)]

        vehicles = self._vehicles()
        if not vehicles:
            return {'has_vehicles': False, **self._filters()}

        window_start = fields.Datetime.to_datetime(f'{start} 00:00:00')
        window_end = fields.Datetime.to_datetime(f'{end} 00:00:00')

        requests = self.env['hotel.transport.request'].sudo().search([
            ('vehicle_id', 'in', vehicles.ids),
            ('state', 'in', LIVE_STATES),
            ('scheduled_at', '<', window_end),
            ('scheduled_to', '>', window_start),
        ])
        blocks = self.env['hotel.vehicle.block'].sudo().search([
            ('vehicle_id', 'in', vehicles.ids),
            ('state', '=', 'active'),
            ('date_from', '<', window_end),
            ('date_to', '>', window_start),
        ])

        by_vehicle_day = {}
        for r in requests:
            self._bucket_by_day(
                by_vehicle_day, r.vehicle_id.id, r.scheduled_at, r.scheduled_to,
                start, end, blocked=False,
            )
        for b in blocks:
            self._bucket_by_day(
                by_vehicle_day, b.vehicle_id.id, b.date_from, b.date_to,
                start, end, blocked=True,
            )

        rows = []
        for vehicle in vehicles:
            cells = []
            for d in dates:
                hours = by_vehicle_day.get((vehicle.id, d), {'busy': 0.0, 'blocked': False})
                if hours['blocked'] and hours['busy'] >= 23.99:
                    status = 'blocked'
                elif hours['busy'] >= 23.99:
                    status = 'full'
                elif hours['busy'] > 0:
                    status = 'partial'
                else:
                    status = 'free'
                cells.append({'status': status})
            rows.append({
                'id': vehicle.id,
                'name': vehicle.display_name,
                'license_plate': vehicle.license_plate or '',
                'cells': cells,
            })

        return {
            'has_vehicles': True,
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
            'vehicles': rows,
            **self._filters(),
        }

    @api.model
    def _bucket_by_day(self, acc, vehicle_id, dt_from, dt_to, window_start,
                       window_end, blocked):
        """Add ``[dt_from, dt_to)`` hours onto each calendar day it touches.

        Deliberately approximate: this feeds the month grid's three-way
        free/partial/full colouring, not a billing calculation, so a night
        crossing a shift boundary being counted once on each side of midnight
        is fine — the day view is what gives the exact hours.
        """
        day = max(dt_from.date(), window_start)
        stop_date = min(dt_to.date(), window_end - timedelta(days=1))
        while day <= stop_date:
            day_start = fields.Datetime.to_datetime(f'{day} 00:00:00')
            day_end = day_start + timedelta(days=1)
            overlap_start = max(dt_from, day_start)
            overlap_end = min(dt_to, day_end)
            hours = max((overlap_end - overlap_start).total_seconds() / 3600.0, 0.0)
            key = (vehicle_id, day)
            entry = acc.setdefault(key, {'busy': 0.0, 'blocked': False})
            entry['busy'] = min(entry['busy'] + hours, 24.0)
            entry['blocked'] = entry['blocked'] or blocked
            day += timedelta(days=1)

    # ------------------------------------------------------------------
    # By day
    # ------------------------------------------------------------------
    @api.model
    def get_day_schedule(self, date):
        """Every vehicle's actual slots on one date, hour-exact.

        Slots are clipped to the day so a transfer that starts the evening
        before still shows correctly from midnight, and one that runs past
        midnight shows through to the end of the day rather than vanishing.
        """
        self._check_board_access()
        show_bookings = self._may_see_bookings()
        day = fields.Date.to_date(date) or fields.Date.context_today(self)
        day_start = fields.Datetime.to_datetime(f'{day} 00:00:00')
        day_end = day_start + timedelta(days=1)

        vehicles = self._vehicles()
        if not vehicles:
            return {'has_vehicles': False, **self._filters()}

        requests = self.env['hotel.transport.request'].sudo().search([
            ('vehicle_id', 'in', vehicles.ids),
            ('state', 'in', LIVE_STATES),
            ('scheduled_at', '<', day_end),
            ('scheduled_to', '>', day_start),
        ], order='scheduled_at')
        blocks = self.env['hotel.vehicle.block'].sudo().search([
            ('vehicle_id', 'in', vehicles.ids),
            ('state', '=', 'active'),
            ('date_from', '<', day_end),
            ('date_to', '>', day_start),
        ], order='date_from')

        def clip(dt_from, dt_to):
            return max(dt_from, day_start), min(dt_to, day_end)

        slots_by_vehicle = {v.id: [] for v in vehicles}
        for r in requests:
            f, t = clip(r.scheduled_at, r.scheduled_to)
            slot = {
                'kind': 'request',
                'status': STATE_LABEL.get(r.state, r.state),
                'from': f.strftime('%H:%M'),
                'to': t.strftime('%H:%M'),
                'from_hour': (f - day_start).total_seconds() / 3600.0,
                'to_hour': (t - day_start).total_seconds() / 3600.0,
            }
            if show_bookings:
                slot.update({
                    'id': r.id,
                    'label': r.name,
                    'guest': r.guest_name or '',
                })
            else:
                slot['label'] = self.env._("Booked")
            slots_by_vehicle.setdefault(r.vehicle_id.id, []).append(slot)
        for b in blocks:
            f, t = clip(b.date_from, b.date_to)
            reason_labels = dict(b._fields['reason'].selection)
            slots_by_vehicle.setdefault(b.vehicle_id.id, []).append({
                'kind': 'block',
                'status': 'blocked',
                'from': f.strftime('%H:%M'),
                'to': t.strftime('%H:%M'),
                'from_hour': (f - day_start).total_seconds() / 3600.0,
                'to_hour': (t - day_start).total_seconds() / 3600.0,
                'label': reason_labels.get(b.reason, b.reason),
            })

        return {
            'has_vehicles': True,
            'date': day.isoformat(),
            'vehicles': [
                {
                    'id': v.id,
                    'name': v.display_name,
                    'license_plate': v.license_plate or '',
                    'slots': sorted(
                        slots_by_vehicle.get(v.id, []),
                        key=lambda s: s['from_hour'],
                    ),
                }
                for v in vehicles
            ],
            **self._filters(),
        }

    # ------------------------------------------------------------------
    # Hand off to a new transport request
    # ------------------------------------------------------------------
    @api.model
    def action_book_vehicle(self, vehicle_id, date, from_hour, to_hour,
                            property_id=None):
        """Open a new transport request with this vehicle and window filled in.

        The actual availability check happens where it has to happen anyway —
        ``hotel.transport.request``'s own constraint — the moment the guest
        details are saved. This only saves re-typing what the board already
        knows.
        """
        day = fields.Date.to_date(date)
        vehicle = self.env['fleet.vehicle'].sudo().browse(int(vehicle_id))
        start = fields.Datetime.to_datetime(f'{day} 00:00:00') + timedelta(
            hours=float(from_hour)
        )
        stop = fields.Datetime.to_datetime(f'{day} 00:00:00') + timedelta(
            hours=float(to_hour)
        )
        prop = self.env['hotel.property']
        if property_id:
            prop = prop.browse(int(property_id)).exists()
        if not prop:
            prop = self.env['hotel.property'].search([], limit=1)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("New Transport Request"),
            'res_model': 'hotel.transport.request',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'context': {
                'default_property_id': prop.id,
                'default_vehicle_id': vehicle.id,
                'default_scheduled_at': fields.Datetime.to_string(start),
                'default_scheduled_to': fields.Datetime.to_string(stop),
            },
        }

    @api.model
    def action_open_request(self, request_id):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hotel.transport.request',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'res_id': int(request_id),
        }
