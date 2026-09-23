# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models

# Same window as the vehicle board, same reasoning: cheap to build wider,
# unreadable once drawn.
DEFAULT_GRID_DAYS = 30
MAX_GRID_DAYS = 60

# Matches hotel.spa.booking._therapist_is_free()'s own overlap check exactly
# — a draft appointment has not actually claimed the therapist's time yet,
# so it must not show as a conflict here either.
LIVE_STATES = ('confirmed', 'in_progress')

UNASSIGNED_ID = 0


class HotelSpaAvailability(models.AbstractModel):
    """The spa board: which therapist is free, for which hours, and when.

    Same two questions as the vehicle and room boards ask about their own
    resource — a month grid to spot a gap, a day view to resolve it into
    actual hours — except the bookable resource here is a therapist, not a
    vehicle or a room, because that is what ``hotel.spa.booking`` actually
    contends over: ``_therapist_is_free()`` is a per-therapist overlap check,
    not a per-service one, so two different therapists can run the same
    treatment at the same time without conflict. There is no dedicated
    "therapist" model in this module, so the row list is built from whoever
    has actually been assigned a booking; appointments with no therapist yet
    are pooled under a synthetic "Unassigned" row so they stay visible
    instead of disappearing from the board.
    """

    _name = 'hotel.spa.availability'
    _description = 'Spa Availability Board'

    @api.model
    def _check_board_access(self):
        self.env['hotel.spa.booking'].check_access('read')

    @api.model
    def _may_see_bookings(self):
        return self.env['hotel.spa.booking'].has_access('read')

    @api.model
    def _therapists(self):
        bookings = self.env['hotel.spa.booking'].sudo().search([
            ('therapist_id', '!=', False),
        ])
        partners = bookings.therapist_id.sorted('name')
        return partners

    @api.model
    def _filters(self):
        return {
            'properties': [
                {'id': p.id, 'name': p.name}
                for p in self.env['hotel.property'].sudo().search([])
            ],
            'services': [
                {'id': s.id, 'name': s.name}
                for s in self.env['hotel.spa.service'].sudo().search(
                    [('active', '=', True)], order='name'
                )
            ],
        }

    # ------------------------------------------------------------------
    # By month
    # ------------------------------------------------------------------
    @api.model
    def get_spa_grid(self, date_from=None, days=None):
        """One row per therapist (plus Unassigned), one cell per day."""
        self._check_board_access()
        start = fields.Date.to_date(date_from) or fields.Date.context_today(self)
        span = min(int(days or DEFAULT_GRID_DAYS), MAX_GRID_DAYS)
        end = start + timedelta(days=span)
        dates = [start + timedelta(days=i) for i in range(span)]

        therapists = self._therapists()

        window_start = fields.Datetime.to_datetime(f'{start} 00:00:00')
        window_end = fields.Datetime.to_datetime(f'{end} 00:00:00')

        bookings = self.env['hotel.spa.booking'].sudo().search([
            ('state', 'in', LIVE_STATES),
            ('start_datetime', '<', window_end),
            ('stop_datetime', '>', window_start),
        ])
        if not bookings and not therapists:
            return {'has_therapists': False, **self._filters()}

        by_row_day = {}
        for b in bookings:
            row_id = b.therapist_id.id or UNASSIGNED_ID
            self._bucket_by_day(
                by_row_day, row_id, b.start_datetime, b.stop_datetime,
                start, end,
            )

        rows = []
        for therapist in therapists:
            rows.append(self._grid_row(
                therapist.id, therapist.name, by_row_day, dates,
            ))
        unassigned_row = self._grid_row(
            UNASSIGNED_ID, self.env._("Unassigned"), by_row_day, dates,
        )
        if any(c['status'] != 'free' for c in unassigned_row['cells']) or not therapists:
            rows.append(unassigned_row)

        return {
            'has_therapists': True,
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
            'therapists': rows,
            **self._filters(),
        }

    def _grid_row(self, row_id, name, by_row_day, dates):
        cells = []
        for d in dates:
            hours = by_row_day.get((row_id, d), 0.0)
            if hours >= 7.99:
                status = 'full'
            elif hours > 0:
                status = 'partial'
            else:
                status = 'free'
            cells.append({'status': status})
        return {'id': row_id, 'name': name, 'cells': cells}

    @api.model
    def _bucket_by_day(self, acc, row_id, dt_from, dt_to, window_start, window_end):
        """Add ``[dt_from, dt_to)`` hours onto each calendar day it touches.

        Approximate on purpose, same as the vehicle board — this only feeds
        the month grid's free/partial/full colouring, the day view is what
        gives exact hours. Full is reached at 8 booked hours rather than 24:
        a therapist's working day is not round the clock, and treating an
        8-hour day as "fully booked" reads truer than waiting for 24.
        """
        day = max(dt_from.date(), window_start)
        stop_date = min(dt_to.date(), window_end - timedelta(days=1))
        while day <= stop_date:
            day_start = fields.Datetime.to_datetime(f'{day} 00:00:00')
            day_end = day_start + timedelta(days=1)
            overlap_start = max(dt_from, day_start)
            overlap_end = min(dt_to, day_end)
            hours = max((overlap_end - overlap_start).total_seconds() / 3600.0, 0.0)
            key = (row_id, day)
            acc[key] = min(acc.get(key, 0.0) + hours, 24.0)
            day += timedelta(days=1)

    # ------------------------------------------------------------------
    # By day
    # ------------------------------------------------------------------
    @api.model
    def get_day_schedule(self, date):
        """Every therapist's actual slots on one date, hour-exact."""
        self._check_board_access()
        show_bookings = self._may_see_bookings()
        day = fields.Date.to_date(date) or fields.Date.context_today(self)
        day_start = fields.Datetime.to_datetime(f'{day} 00:00:00')
        day_end = day_start + timedelta(days=1)

        therapists = self._therapists()

        bookings = self.env['hotel.spa.booking'].sudo().search([
            ('state', 'in', LIVE_STATES),
            ('start_datetime', '<', day_end),
            ('stop_datetime', '>', day_start),
        ], order='start_datetime')

        def clip(dt_from, dt_to):
            return max(dt_from, day_start), min(dt_to, day_end)

        rows = {t.id: [] for t in therapists}
        rows[UNASSIGNED_ID] = []
        for b in bookings:
            f, t = clip(b.start_datetime, b.stop_datetime)
            slot = {
                'kind': 'booking',
                'status': b.state,
                'from': f.strftime('%H:%M'),
                'to': t.strftime('%H:%M'),
                'from_hour': (f - day_start).total_seconds() / 3600.0,
                'to_hour': (t - day_start).total_seconds() / 3600.0,
            }
            if show_bookings:
                slot.update({
                    'id': b.id,
                    'label': b.service_id.name,
                    'guest': b.contact_name or b.guest_id.name or '',
                })
            else:
                slot['label'] = self.env._("Booked")
            rows.setdefault(b.therapist_id.id or UNASSIGNED_ID, []).append(slot)

        result_rows = [
            {
                'id': t.id,
                'name': t.name,
                'slots': sorted(rows.get(t.id, []), key=lambda s: s['from_hour']),
            }
            for t in therapists
        ]
        if rows[UNASSIGNED_ID] or not therapists:
            result_rows.append({
                'id': UNASSIGNED_ID,
                'name': self.env._("Unassigned"),
                'slots': sorted(rows[UNASSIGNED_ID], key=lambda s: s['from_hour']),
            })

        return {
            'has_therapists': True,
            'date': day.isoformat(),
            'therapists': result_rows,
            **self._filters(),
        }

    # ------------------------------------------------------------------
    # Hand off to a new / existing appointment
    # ------------------------------------------------------------------
    @api.model
    def action_book_service(self, therapist_id, date, from_hour, to_hour,
                             service_id=None, property_id=None):
        day = fields.Date.to_date(date)
        start = fields.Datetime.to_datetime(f'{day} 00:00:00') + timedelta(
            hours=float(from_hour)
        )
        prop = self.env['hotel.property']
        if property_id:
            prop = prop.browse(int(property_id)).exists()
        if not prop:
            prop = self.env['hotel.property'].search([], limit=1)
        context = {
            'default_property_id': prop.id,
            'default_start_datetime': fields.Datetime.to_string(start),
        }
        if therapist_id and int(therapist_id):
            context['default_therapist_id'] = int(therapist_id)
        if service_id:
            context['default_service_id'] = int(service_id)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("New Spa Appointment"),
            'res_model': 'hotel.spa.booking',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'context': context,
        }

    @api.model
    def action_open_booking(self, booking_id):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hotel.spa.booking',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'res_id': int(booking_id),
        }
