# -*- coding: utf-8 -*-
"""The Overview status board: who is where, right now.

Everyone the caller can see lands in one bucket for today:

* Not clocked in yet — due in today, no check-in, not on leave.
* Clocked in — in now, on their first stint of the day.
* Break — came in, went out, and their schedule has not ended yet.
* After break — back in after a break.
* Clocked out — came in and left, day over.
* Leave — on approved time off today.
* Overtime in / out — in past the end of their schedule, or left having
  worked more than planned.

Odoo has no "break" of its own; a check-out followed by a check-in inside
working hours is what a break looks like in attendance data, so that is what
is called one here.

Also here: four trend cards (this month so far against the same days last
month) and hours worked this week per person.
"""
from datetime import datetime, timedelta

import pytz

from odoo import http
from odoo.exceptions import AccessError
from odoo.http import request

from ._compat import JSON, ok, err
from ._lateness import installed_suite
from .workforce import employee_scope, workday

BUCKETS = (
    ('not_in', 'Not clocked in yet'),
    ('in', 'Clocked in'),
    ('break', 'On break'),
    ('back', 'After break'),
    ('out', 'Clocked out'),
    ('leave', 'On leave'),
    ('overtime_in', 'Overtime in'),
    ('overtime_out', 'Overtime out'),
)


def _pct(now, before):
    if not before:
        return None
    return round((now - before) * 100.0 / before, 1)


class KormiBoard(http.Controller):

    @http.route('/kormi/api/v1/workforce/board', type=JSON, auth='user')
    def board(self, **kw):
        try:
            employees, portal = employee_scope(True)
        except AccessError:
            return err('access_denied', 'You cannot see your team.')
        env = request.env
        Att = env['hr.attendance'].sudo() if portal else env['hr.attendance']
        Emp = employees.sudo() if portal else employees
        now = datetime.now(pytz.UTC)
        suite = installed_suite(env) or False

        on_leave = self._on_leave(Emp, now)
        buckets = {key: [] for key, _ in BUCKETS}
        for emp in Emp.sorted('name'):
            day = workday(emp, Att, now, suite=suite)
            person = {
                'id': emp.id,
                'name': emp.name,
                'job': emp.job_title or emp.job_id.name or '',
                'department': emp.department_id.name or '',
                'phone': emp.mobile_phone or emp.work_phone or '',
                'email': emp.work_email or '',
                'since': day['first_in'],
                'worked_seconds': day['worked_seconds'],
                'late_minutes': day['late_minutes'] if day['late'] else 0,
                'late_actual_minutes': day['late_actual_minutes'] if day['late'] else 0,
                'grace_minutes': day['grace_minutes'],
            }
            if emp.id in on_leave:
                person['leave'] = on_leave[emp.id]
            key = self._bucket(emp, day, on_leave, now)
            if key:
                buckets[key].append(person)

        return ok({
            'buckets': [{'key': key, 'label': label, 'people': buckets[key]}
                        for key, label in BUCKETS],
            'total': len(Emp),
            'trends': self._trends(Emp, Att, now, suite),
            'week': self._week(Emp, Att, now),
        })

    # ── Buckets ─────────────────────────────────────────────────────────────

    def _bucket(self, emp, day, on_leave, now):
        came = day['stints'] > 0
        running = day['running']
        # workday() gives an aware ISO timestamp.
        try:
            planned_end = datetime.fromisoformat(day['planned_end'])
            if planned_end.tzinfo is None:
                planned_end = pytz.UTC.localize(planned_end)
        except (TypeError, ValueError):
            planned_end = now
        over = day['worked_seconds'] > day['planned_seconds'] > 0
        if not came:
            if emp.id in on_leave:
                return 'leave'
            # Not due today (a day off in their schedule) and not here: no
            # bucket at all, or on a Friday everyone would read "clocked out".
            return 'not_in' if day['scheduled'] else None
        if running:
            if now > planned_end or over:
                return 'overtime_in'
            return 'back' if day['stints'] > 1 else 'in'
        if over:
            return 'overtime_out'
        if now < planned_end and day['scheduled']:
            return 'break'
        return 'out'

    def _on_leave(self, employees, now):
        """{employee_id: leave type name} for approved time off right now."""
        if 'hr.leave' not in request.env:
            return {}
        Leave = request.env['hr.leave'].sudo()
        type_field = ('work_entry_type_id' if 'work_entry_type_id' in Leave._fields
                      else 'holiday_status_id')
        naive = now.replace(tzinfo=None)
        leaves = Leave.search([
            ('employee_id', 'in', employees.ids),
            ('state', '=', 'validate'),
            ('date_from', '<=', naive), ('date_to', '>=', naive),
        ])
        return {l.employee_id.id: l[type_field].name or 'Time off' for l in leaves}

    # ── Trends ──────────────────────────────────────────────────────────────

    def _trends(self, employees, Att, now, suite):
        """This month so far against the same number of days last month."""
        today = now.date()
        start = today.replace(day=1)
        days = (today - start).days + 1
        prev_start = (start - timedelta(days=1)).replace(day=1)
        prev_end = min(prev_start + timedelta(days=days), start)

        def window(a, b):
            return [('employee_id', 'in', employees.ids),
                    ('check_in', '>=', datetime.combine(a, datetime.min.time())),
                    ('check_in', '<', datetime.combine(b, datetime.min.time()))]

        this = window(start, today + timedelta(days=1))
        last = window(prev_start, prev_end)

        def present(domain):
            rows = Att.search_read(domain, ['employee_id', 'check_in'])
            return len({(r['employee_id'][0], r['check_in'].date()) for r in rows})

        out = [{'key': 'attendance', 'label': 'Attendance',
                'value': present(this), 'change': _pct(present(this), present(last)),
                'good_when': 'up'}]

        if suite and 'tolerance_late_time' in Att._fields:
            late_now = Att.search_count(this + [('tolerance_late_time', '>', 0)])
            late_before = Att.search_count(last + [('tolerance_late_time', '>', 0)])
            out.append({'key': 'late', 'label': 'Late check-ins', 'value': late_now,
                        'change': _pct(late_now, late_before), 'good_when': 'down'})

        if 'hr.leave' in request.env:
            Leave = request.env['hr.leave'].sudo()

            def leaves(a, b):
                return Leave.search_count([
                    ('employee_id', 'in', employees.ids), ('state', '=', 'validate'),
                    ('request_date_from', '<', b), ('request_date_to', '>=', a)])
            l_now = leaves(start, today + timedelta(days=1))
            l_before = leaves(prev_start, prev_end)
            out.append({'key': 'leave', 'label': 'On leave', 'value': l_now,
                        'change': _pct(l_now, l_before), 'good_when': 'down'})

        if 'overtime_hours' in Att._fields:
            o_now = Att.search_count(this + [('overtime_hours', '>', 0)])
            o_before = Att.search_count(last + [('overtime_hours', '>', 0)])
            out.append({'key': 'overtime', 'label': 'Overtime', 'value': o_now,
                        'change': _pct(o_now, o_before), 'good_when': 'down'})
        return out

    # ── This week ───────────────────────────────────────────────────────────

    def _week(self, employees, Att, now):
        """Hours worked since Monday, most first."""
        today = now.date()
        monday = today - timedelta(days=today.weekday())
        rows = Att.search_read([
            ('employee_id', 'in', employees.ids),
            ('check_in', '>=', datetime.combine(monday, datetime.min.time())),
        ], ['employee_id', 'worked_hours'])
        totals = {}
        names = {}
        for r in rows:
            emp_id, name = r['employee_id']
            totals[emp_id] = totals.get(emp_id, 0.0) + (r['worked_hours'] or 0.0)
            names[emp_id] = name
        ordered = sorted(totals.items(), key=lambda kv: -kv[1])
        return [{'id': e, 'name': names[e], 'hours': round(h, 1)}
                for e, h in ordered]
