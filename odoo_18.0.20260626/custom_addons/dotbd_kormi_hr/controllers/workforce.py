# -*- coding: utf-8 -*-
"""Live, schedule-aware workdays; portal scope is enforced before sudo reads."""
from datetime import datetime, time, timedelta
import pytz
from odoo import fields, http
import inspect
from odoo.http import request
from odoo.exceptions import AccessError
from ._compat import JSON, ok, err
from .auth import SUITE_PREFIXES


def employee_scope(team=False):
    env = request.env
    grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
    if not env.user._is_internal() or (grant and team is True and grant.can_view_team):
        if not grant or not grant.can_view_attendance:
            raise AccessError('Attendance access has not been granted.')
        ids = grant._scoped_employee_ids() if team and grant.can_view_team else grant.employee_id.ids
        return env['hr.employee'].sudo().browse(ids), True
    # Internal users: the team is whoever's ATTENDANCE this user may read,
    # not whoever's employee record they may read. Employee metadata (name,
    # schedule) comes via sudo — non-HR users can only read hr.employee's
    # public fields, and the workday needs the resource/calendar — but the
    # attendance rows are read with the user's own rights (portal=False), so
    # Odoo's record rules still decide what is counted. Before this, an
    # Attendance Officer got "access denied", and HR/Time Off officers with
    # no attendance rights got every employee listed as absent.
    Employee = env['hr.employee'].sudo()
    company = [('company_id', 'in', env.companies.ids)]
    own = Employee.search(company + [('user_id', '=', env.uid)])
    if not team:
        return own, False
    return _attendance_team(env, Employee, company) or own, False


def _attendance_team(env, Employee, company):
    user = env.user

    def group(xmlid):
        return (bool(env.ref(xmlid, raise_if_not_found=False))
                and user.has_group(xmlid))

    def suite(name):
        return any(group('%s.%s' % (prefix, name)) for prefix in SUITE_PREFIXES)

    # Groups whose attendance rule is [(1, '=', 1)] on 18.0 / 19.0.
    if (group('hr_attendance.group_hr_attendance_user')
            or group('hr_attendance.group_hr_attendance_manager')
            or suite('group_attendance_officer')
            or suite('group_attendance_manager')
            or suite('group_attendance_admin')):
        return Employee.search(company)
    # Officer rule: own records + employees they are attendance manager of.
    if (group('hr_attendance.group_hr_attendance_officer')
            and 'attendance_manager_id' in Employee._fields):
        return Employee.search(company + [
            '|', ('attendance_manager_id', '=', env.uid),
            ('user_id', '=', env.uid)])
    return Employee.browse()


def workday(employee, attendance_model, now):
    calendar = employee.resource_calendar_id
    zone = pytz.timezone((calendar.tz if calendar and 'tz' in calendar._fields else employee.tz) or 'UTC')
    local = now.astimezone(zone)
    start = zone.localize(datetime.combine(local.date(), time.min)).astimezone(pytz.UTC)
    end = zone.localize(datetime.combine(local.date() + timedelta(days=1), time.min)).astimezone(pytz.UTC)
    modern = 'resources_per_tz' in inspect.signature(calendar._work_intervals_batch).parameters
    kwargs = {'resources_per_tz': employee.resource_id._get_resources_per_tz()} if modern else {'resources': employee.resource_id}
    intervals = calendar._work_intervals_batch(start, end, **kwargs).get(employee.resource_id.id, []) if calendar else []
    planned = sum((b - a).total_seconds() for a, b, _ in intervals)
    rows = attendance_model.search([
        ('employee_id', '=', employee.id), ('check_in', '<', end.replace(tzinfo=None)),
        '|', ('check_out', '=', False), ('check_out', '>', start.replace(tzinfo=None)),
    ], order='check_in')
    lunches = calendar._attendance_intervals_batch(start, end, resources=employee.resource_id, lunch=True).get(employee.resource_id.id, []) if calendar and not modern and not employee.resource_id._is_flexible() else []
    elapsed = 0
    running = False
    for row in rows:
        begin = max(pytz.UTC.localize(row.check_in), start)
        # Never count time that has not happened yet (a check-out stamped in
        # the future must not inflate today's worked time).
        finish = min(pytz.UTC.localize(row.check_out) if row.check_out else now, now, end)
        seconds = max(0, (finish - begin).total_seconds())
        seconds -= sum(max(0, (min(finish, b) - max(begin, a)).total_seconds()) for a, b, _ in lunches)
        elapsed += max(0, seconds)
        running = running or not row.check_out
    first_start = min((a for a, _, _ in intervals), default=None)
    first_in = pytz.UTC.localize(rows[0].check_in) if rows else None
    late = bool(first_start and now > first_start and (first_in is None or first_in > first_start))
    return {
        'employee_id': employee.id, 'name': employee.name,
        'department': employee.department_id.name or '',
        'date': local.date().isoformat(), 'timezone': zone.zone,
        'worked_seconds': int(elapsed), 'planned_seconds': int(planned),
        'running': running, 'overtime': elapsed > planned and elapsed > 0,
        'status': 'present' if rows else ('absent' if first_start and now >= first_start else 'not_scheduled'),
        'late': late, 'scheduled': bool(intervals),
        'counting': running and not any(a <= now < b for a, b, _ in lunches),
        'clock_boundary': min([end] + [point for a, b, _ in lunches for point in (a, b) if point > now]).isoformat(),
        'day_end': end.isoformat(), 'server_now': now.isoformat(),
    }


class KormiWorkforceController(http.Controller):
    @http.route('/kormi/api/v1/workforce/live', type=JSON, auth='user')
    def live(self, team=False, offset=0, limit=100):
        try:
            employees, portal = employee_scope(team is True)
            limit = max(1, min(int(limit), 100))
            offset = max(0, int(offset))
            attendance = request.env['hr.attendance']
            if portal:
                attendance = attendance.sudo()
            now = datetime.now(pytz.UTC)
            return ok({'records': [workday(e, attendance, now) for e in employees.sorted('name')[offset:offset + limit]],
                       'total': len(employees), 'offset': offset})
        except AccessError:
            return err('access_denied', 'You do not have access to these workdays.')
