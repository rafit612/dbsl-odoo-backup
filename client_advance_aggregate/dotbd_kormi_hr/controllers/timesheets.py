# -*- coding: utf-8 -*-
"""Timesheets for the app, when the Timesheets app is installed.

Odoo keeps timesheet entries in ``account.analytic.line``; ``hr_timesheet``
is what turns them into employee time. Nothing here is drawn unless that
module is installed and the setting in ``kormi.config`` allows it, so a
database without Timesheets never shows an empty screen.

Scope: a user sees their own entries. An internal manager may ask for one of
their employees; a portal grant may ask within its scope.
"""
from datetime import date, timedelta

from odoo import http
from odoo.exceptions import AccessError
from odoo.http import request

from ._compat import JSON, ok, err

MODEL = 'account.analytic.line'


def enabled():
    return request.env['kormi.config'].get_singleton()._timesheets_enabled()


def _own_employee():
    env = request.env
    employee = env['hr.employee'].sudo().search(
        [('user_id', '=', env.uid)], limit=1)
    if employee:
        return employee
    grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
    return grant.employee_id if grant else env['hr.employee'].sudo()


def _scope(employee_id=None):
    """(model, domain) for the entries this user may read."""
    env = request.env
    own = _own_employee()
    if employee_id and int(employee_id) != own.id:
        target = int(employee_id)
        if env.user._is_internal():
            # Read with the user's own rights: Odoo decides.
            return env[MODEL], [('employee_id', '=', target)]
        grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
        allowed = (grant._scoped_employee_ids()
                   if grant and grant.can_view_team else [])
        if target not in allowed:
            raise AccessError('That employee is not in your scope.')
        return env[MODEL].sudo(), [('employee_id', '=', target)]
    if not own:
        raise AccessError('This account is not linked to an employee.')
    model = env[MODEL] if env.user._is_internal() else env[MODEL].sudo()
    return model, [('employee_id', '=', own.id)]


def _week_bounds(today=None):
    today = today or date.today()
    start = today - timedelta(days=today.weekday())
    return start, start + timedelta(days=6)


class KormiTimesheets(http.Controller):

    @http.route('/kormi/api/v1/timesheets', type=JSON, auth='user')
    def timesheets(self, date_from=None, date_to=None, employee_id=None,
                   offset=0, limit=60):
        if not enabled():
            return err('module_missing',
                       'Timesheets are not installed on this server.')
        try:
            model, domain = _scope(employee_id)
        except AccessError as exc:
            return err('access_denied', str(exc))
        if date_from:
            domain = domain + [('date', '>=', date_from)]
        if date_to:
            domain = domain + [('date', '<=', date_to)]
        names = [name for name in
                 ['id', 'date', 'name', 'unit_amount', 'project_id', 'task_id',
                  'employee_id', 'so_line', 'company_id']
                 if name in model._fields]
        try:
            rows = model.search_read(domain, names, order='date desc, id desc',
                                     offset=max(0, int(offset)),
                                     limit=min(120, int(limit)))
            total_rows = model.search_count(domain)
        except AccessError:
            return err('access_denied',
                       'Odoo access rules do not allow these timesheets.')
        week_from, week_to = _week_bounds()
        week = model.search_read(
            domain + [('date', '>=', str(week_from)), ('date', '<=', str(week_to))],
            ['unit_amount', 'date'], limit=500)
        by_day = {}
        for row in week:
            by_day[str(row['date'])] = by_day.get(str(row['date']), 0.0) + (row['unit_amount'] or 0.0)
        return ok({
            'records': rows,
            'total': total_rows,
            'hours': round(sum(row.get('unit_amount') or 0.0 for row in rows), 2),
            'week': {
                'from': str(week_from),
                'to': str(week_to),
                'hours': round(sum(by_day.values()), 2),
                'by_day': by_day,
            },
        })

    @http.route('/kormi/api/v1/timesheets/record', type=JSON, auth='user',
                methods=['POST'])
    def record(self, project_id=None, task_id=None, hours=None, description=None,
               entry_date=None):
        """Logs time for the signed-in user's own employee record."""
        if not enabled():
            return err('module_missing',
                       'Timesheets are not installed on this server.')
        if not project_id or not hours:
            return err('bad_request', 'project_id and hours are required.')
        employee = _own_employee()
        if not employee:
            return err('no_employee', 'This account is not linked to an employee.')
        env = request.env
        values = {
            'name': description or '/',
            'date': entry_date or str(date.today()),
            'unit_amount': float(hours),
            'project_id': int(project_id),
            'employee_id': employee.id,
        }
        if task_id:
            values['task_id'] = int(task_id)
        try:
            line = env[MODEL].create(values)
        except AccessError:
            return err('access_denied', 'You may not log time on that project.')
        return ok({'id': line.id}, message='Time logged.')

    @http.route('/kormi/api/v1/timesheets/projects', type=JSON, auth='user')
    def projects(self, query=None, limit=30):
        """Projects this user can log time on, for the entry form."""
        if not enabled():
            return err('module_missing',
                       'Timesheets are not installed on this server.')
        env = request.env
        if 'project.project' not in env:
            return ok({'records': []})
        domain = [('allow_timesheets', '=', True)] if 'allow_timesheets' in env['project.project']._fields else []
        if query:
            domain = domain + [('name', 'ilike', query)]
        try:
            rows = env['project.project'].search_read(
                domain, ['id', 'name'], limit=min(60, int(limit)), order='name')
        except AccessError:
            return ok({'records': []})
        return ok({'records': rows})
