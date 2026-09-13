# -*- coding: utf-8 -*-
"""Time-off statistics for the Approvals screen, on both planes.

Odoo's Time Off reporting cut down for a phone: totals, requests by status,
leave type and department, approved days per month, and a ranking of
employees that can be sorted by approved days, requests, pending or refused.

Scope is decided before any sudo read, the way workforce.employee_scope does:

* Portal users need a manager grant (`is_manager`) that may see the team or
  its time off; they get the grant's scoped employees.
* Internal users: Time Off Officers and Administrators see every employee in
  their allowed companies; a Time Off Responsible sees the employees they
  approve time off for. Anyone else is refused.
"""
from collections import defaultdict
from datetime import date, datetime, time

from odoo import fields, http
from odoo.http import request

from ._compat import JSON, ok, err

SORT_KEYS = ('approved_days', 'requests', 'pending', 'refused')
PENDING_STATES = ('confirm', 'validate1')
STATE_LABELS = {
    'confirm': 'To approve',
    'validate1': 'Second approval',
    'validate': 'Approved',
    'refuse': 'Refused',
}


def portal_may_view_leave_stats(grant):
    """A portal manager grant that may see its team or the team's time off."""
    return bool(grant and grant.is_manager and (
        grant.can_view_leave or grant.can_approve_leave or grant.can_view_team))


def internal_leave_stats_scope(env):
    """'company', 'team' or None for the internal user of `env`."""
    if 'hr.leave' not in env:
        return None

    def group(xmlid):
        return (bool(env.ref(xmlid, raise_if_not_found=False))
                and env.user.has_group(xmlid))

    if (group('hr_holidays.group_hr_holidays_user')
            or group('hr_holidays.group_hr_holidays_manager')):
        return 'company'
    if group('hr_holidays.group_hr_holidays_responsible'):
        return 'team'
    return None


def leave_stats_employees(env):
    """(employees, scope) the caller may see statistics for, else (None, None)."""
    Employee = env['hr.employee'].sudo()
    if env.user._is_internal():
        scope = internal_leave_stats_scope(env)
        company = [('company_id', 'in', env.companies.ids)]
        if scope == 'company':
            return Employee.search(company), scope
        if scope == 'team':
            approver = ('leave_manager_id' if 'leave_manager_id' in Employee._fields
                        else 'parent_id.user_id')
            return Employee.search(company + [
                '|', (approver, '=', env.uid), ('user_id', '=', env.uid)]), scope
        return None, None
    grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
    if 'hr.leave' not in env or not portal_may_view_leave_stats(grant):
        return None, None
    return Employee.browse(grant._scoped_employee_ids()), 'grant'


def _months(start, end):
    months = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append('%04d-%02d' % (year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def compute_leave_stats(env, employees, date_from, date_to,
                        sort='approved_days', limit=10, now=None):
    """Statistics for the time off of `employees` overlapping the period.

    Cancelled requests are left out. Days are Odoo's `number_of_days` of the
    whole request, not prorated to the period.
    """
    Leave = env['hr.leave'].sudo()
    type_field = ('holiday_status_id' if 'holiday_status_id' in Leave._fields
                  else 'work_entry_type_id')
    rows = Leave.search_read([
        ('employee_id', 'in', employees.ids),
        ('date_from', '<=', datetime.combine(date_to, time.max)),
        ('date_to', '>=', datetime.combine(date_from, time.min)),
        ('state', 'in', list(STATE_LABELS)),
    ], ['employee_id', 'department_id', type_field, 'state',
        'number_of_days', 'date_from'])

    per_employee = defaultdict(lambda: {
        'requests': 0, 'approved_days': 0.0, 'pending': 0, 'refused': 0})
    by_state = {state: {'count': 0, 'days': 0.0} for state in STATE_LABELS}
    by_type, by_department = {}, {}
    months = _months(date_from, date_to)
    by_month = dict.fromkeys(months, 0.0)

    def bucket(table, value, empty):
        key, name = (value[0], value[1]) if value else (0, empty)
        return table.setdefault(key, {
            'id': key or None, 'name': name, 'requests': 0, 'approved_days': 0.0})

    for row in rows:
        days = row['number_of_days'] or 0.0
        state = row['state']
        approved = state == 'validate'
        employee = per_employee[row['employee_id'][0]]
        employee['requests'] += 1
        by_state[state]['count'] += 1
        by_state[state]['days'] += days
        for item in (bucket(by_type, row[type_field], 'Time off'),
                     bucket(by_department, row['department_id'], 'No department')):
            item['requests'] += 1
            if approved:
                item['approved_days'] += days
        if approved:
            employee['approved_days'] += days
            month = row['date_from'].strftime('%Y-%m')
            if month in by_month:
                by_month[month] += days
        elif state in PENDING_STATES:
            employee['pending'] += 1
        elif state == 'refuse':
            employee['refused'] += 1

    names = {e.id: e for e in employees.browse(list(per_employee))}
    ranking = sorted(
        ({'employee_id': emp_id,
          'name': names[emp_id].name,
          'department': names[emp_id].department_id.name or None,
          'job_title': names[emp_id].job_title or None,
          **{k: round(v, 2) if isinstance(v, float) else v
             for k, v in counts.items()}}
         for emp_id, counts in per_employee.items()),
        key=lambda r: (-r[sort], -r['approved_days'], r['name'] or ''))

    def table(items):
        return sorted(({**i, 'approved_days': round(i['approved_days'], 2)}
                       for i in items.values()),
                      key=lambda i: (-i['approved_days'], -i['requests'], i['name']))

    now = now or fields.Datetime.now()
    return {
        'period': {'date_from': str(date_from), 'date_to': str(date_to)},
        'sort': sort,
        'totals': {
            'employees_in_scope': len(employees),
            'employees_with_requests': len(per_employee),
            'requests': len(rows),
            'approved_days': round(by_state['validate']['days'], 2),
            'pending_requests': sum(by_state[s]['count'] for s in PENDING_STATES),
            'pending_days': round(sum(by_state[s]['days'] for s in PENDING_STATES), 2),
            'refused_requests': by_state['refuse']['count'],
            'on_leave_today': len(set(Leave.search([
                ('employee_id', 'in', employees.ids), ('state', '=', 'validate'),
                ('date_from', '<=', now), ('date_to', '>=', now),
            ]).mapped('employee_id').ids)),
        },
        'by_state': [{'state': state, 'label': label,
                      'count': by_state[state]['count'],
                      'days': round(by_state[state]['days'], 2)}
                     for state, label in STATE_LABELS.items()],
        'by_type': table(by_type),
        'by_department': table(by_department),
        # A chart of more than two years of months is unreadable on a phone.
        'by_month': ([{'month': m, 'approved_days': round(by_month[m], 2)}
                      for m in months] if len(months) <= 24 else []),
        'ranking': ranking[:limit],
    }


def _day(value, default):
    if not value:
        return default
    try:
        return fields.Date.to_date(value)
    except (TypeError, ValueError):
        return None


class KormiLeaveStatsController(http.Controller):

    @http.route('/kormi/api/v1/leave/stats', type=JSON, auth='user')
    def stats(self, date_from=None, date_to=None, sort='approved_days',
              limit=10, **kw):
        env = request.env
        employees, scope = leave_stats_employees(env)
        if employees is None:
            return err('access_denied',
                       'You do not have access to time-off statistics.')
        today = fields.Date.context_today(env.user)
        start = _day(date_from, date(today.year, 1, 1))
        end = _day(date_to, date(today.year, 12, 31))
        if not start or not end or start > end:
            return err('bad_period', 'Choose a valid date range.')
        if (end - start).days > 366 * 5:
            return err('bad_period', 'Choose a range of five years or less.')
        if sort not in SORT_KEYS:
            sort = 'approved_days'
        try:
            limit = max(1, min(int(limit), 50))
        except (TypeError, ValueError):
            limit = 10
        data = compute_leave_stats(env, employees, start, end, sort, limit)
        data['scope'] = scope
        return ok(data)
