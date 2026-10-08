# -*- coding: utf-8 -*-
"""Today, for one person: when they came in, when they left, whether they
were late, and what their next day off is.

One route for internal and portal users alike, so My day and Overview show
the same facts whichever way someone signs in.

Lateness follows whichever rules this database actually runs; see
_lateness.py.
"""
import inspect
from datetime import datetime, time, timedelta

import pytz

from odoo import fields, http
from odoo.http import request

from ._compat import JSON, ok, err
from ._lateness import installed_suite, judge

class KormiAttendanceToday(http.Controller):

    def _employee(self):
        user = request.env.user
        emp = user.sudo().employee_id
        if not emp:
            emp = request.env['kormi.access.grant'].sudo()._resolve_for_user(
                user.id).employee_id
        return emp

    @http.route('/kormi/api/v1/attendance/today', type=JSON, auth='user')
    def today(self, **kw):
        emp = self._employee()
        if not emp:
            return err('no_employee',
                       'Your account is not linked to an employee.')
        emp = emp.sudo()
        Notification = request.env['kormi.notification'].sudo()
        tz = Notification._employee_tz(emp)
        local_today = datetime.now(tz).date()

        # The local day, as a UTC range: check_in is stored in UTC.
        start = tz.localize(datetime.combine(local_today, time.min))
        start_utc = start.astimezone(pytz.utc).replace(tzinfo=None)
        end_utc = start_utc + timedelta(days=1)

        Att = request.env['hr.attendance'].sudo()
        todays = Att.search([
            ('employee_id', '=', emp.id),
            ('check_in', '>=', start_utc),
            ('check_in', '<', end_utc),
        ], order='check_in asc')
        open_rec = todays.filtered(lambda a: not a.check_out)[-1:]
        first = todays[:1]
        last = todays[-1:]

        return ok({
            'employee_id': emp.id,
            'employee_name': emp.name,
            'timezone': tz.zone,
            'checked_in': bool(open_rec),
            'first_check_in': fields.Datetime.to_string(first.check_in) if first else None,
            # Only once the day is closed: while someone is checked in, their
            # "last check-out" is an earlier break, not the end of the day.
            'last_check_out': (fields.Datetime.to_string(last.check_out)
                               if last and last.check_out and not open_rec else None),
            'hours_today': round(sum(todays.mapped('worked_hours') or [0.0]), 2),
            'late': self._late(emp, first, tz, local_today),
            'next_off': self._next_off(emp, local_today),
        })

    # ── Lateness ────────────────────────────────────────────────────────────

    def _late(self, emp, first, tz, local_today):
        suite = installed_suite(request.env) or False
        # The start shown must be the one the verdict was measured from, or
        # the card reads "Starts 08:00 · Late 30 min" beside a 14:30
        # check-in. The suites read the schedule in the calendar's zone;
        # Odoo's own intervals read it in the employee's. On most databases
        # the two zones are the same and so are the answers.
        if suite:
            scheduled = self._suite_start(emp, local_today, tz)
        else:
            scheduled = self._scheduled_start(emp, local_today, tz)
        if scheduled is None:
            # A day off in the schedule: nobody is late on it.
            return None
        verdict = judge(request.env, emp, first, scheduled, suite=suite)
        # In the employee's own time, which is what the app displays. The
        # schedule itself is kept in the calendar's zone, so a calendar left
        # on UTC for staff in Dhaka reads 14:00 here, not a misleading 08:00.
        verdict['scheduled_start'] = scheduled.astimezone(tz).strftime('%H:%M')
        return verdict

    def _scheduled_start(self, emp, day, tz):
        """When work was due to start that day, as an aware UTC datetime, or
        None when the schedule has the day off.

        Asked of Odoo itself (_work_intervals_batch), the way the live
        workday card does: that already knows each version's calendar model
        — Odoo 20 moved to dated, recurring and hours-only lines — and takes
        out public holidays and approved leave, so nobody is "late" on a day
        they were not due in.
        """
        calendar = emp.resource_calendar_id or emp.company_id.resource_calendar_id
        if not calendar or not emp.resource_id:
            return None
        start = tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc)
        end = start + timedelta(days=1)
        batch = calendar._work_intervals_batch
        if 'resources_per_tz' in inspect.signature(batch).parameters:
            kwargs = {'resources_per_tz': emp.resource_id._get_resources_per_tz()}
        else:
            kwargs = {'resources': emp.resource_id}
        intervals = batch(start, end, **kwargs).get(emp.resource_id.id, [])
        return min((a for a, _, _ in intervals), default=None)

    def _suite_start(self, emp, day, tz):
        """The start the attendance suites measure from: the earliest
        schedule line for the weekday, in the calendar's own zone (the
        employee's on Odoo 20, which dropped resource.calendar.tz)."""
        calendar = emp.resource_calendar_id or emp.company_id.resource_calendar_id
        if not calendar:
            return None
        weekday = str(day.weekday())
        Line = request.env['resource.calendar.attendance']
        dated = 'date' in Line._fields

        def applies(line):
            if line.dayofweek != weekday or line.hour_to <= line.hour_from:
                return False
            if getattr(line, 'day_period', None) == 'lunch':
                return False
            # Odoo 20 dated lines: only the ones for this very day.
            return not (dated and line.date and not line.recurrency
                        and line.date != day)

        lines = calendar.attendance_ids.filtered(applies)
        if not lines:
            return None
        hour = min(lines.mapped('hour_from'))
        h = int(hour)
        m = int(round((hour - h) * 60))
        zone = ((calendar.tz if 'tz' in calendar._fields else None)
                or emp.tz or 'UTC')
        cal_tz = pytz.timezone(zone) if zone in pytz.all_timezones else pytz.utc
        local = cal_tz.localize(datetime.combine(day, time(min(h, 23), min(m, 59))))
        return local.astimezone(pytz.utc)

    # ── Next day off ────────────────────────────────────────────────────────

    def _next_off(self, emp, local_today):
        """The nearest public holiday or own time off, whichever comes first.

        Mandatory days are left out: they are days you must work, not days
        off, and would read as the opposite on a card labelled "Next day off".
        """
        candidates = []

        Notification = request.env['kormi.notification'].sudo()
        until = local_today + timedelta(days=366)
        for key, kind, name, first, last in Notification._upcoming_days_off(
                emp, local_today, until):
            if kind == 'holiday':
                candidates.append({
                    'kind': 'holiday', 'name': name,
                    'date_from': first, 'date_to': last, 'state': None,
                })
                break

        Leave = request.env['hr.leave'].sudo()
        type_field = ('work_entry_type_id' if 'work_entry_type_id' in Leave._fields
                      else 'holiday_status_id')
        leave = Leave.search([
            ('employee_id', '=', emp.id),
            ('state', 'in', ('confirm', 'validate1', 'validate')),
            ('request_date_to', '>=', local_today),
        ], order='request_date_from asc', limit=1)
        if leave:
            candidates.append({
                'kind': 'time_off',
                'name': leave[type_field].name or 'Time off',
                'date_from': leave.request_date_from,
                'date_to': leave.request_date_to,
                'state': leave.state,
            })

        if not candidates:
            return None
        nearest = min(candidates, key=lambda c: c['date_from'])
        return {
            'kind': nearest['kind'],
            'name': nearest['name'],
            'date_from': nearest['date_from'].isoformat(),
            'date_to': nearest['date_to'].isoformat(),
            'days_until': max(0, (nearest['date_from'] - local_today).days),
            'state': nearest['state'],
        }
