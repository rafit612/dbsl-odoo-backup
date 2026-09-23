# -*- coding: utf-8 -*-
"""Time-off statistics for the Approvals screen, on both planes.

Odoo's Time Off reporting cut down for a phone: totals, requests by status,
approved days per month, a breakdown grouped by leave type, department,
employee, month or status, and a ranking of employees that can be sorted by
approved days, requests, pending or refused. Optional filters: period, leave
types, departments and employees.

Scope is decided before any sudo read, the way workforce.employee_scope does:

* Portal users need a manager grant (`is_manager`) that may see the team or
  its time off; they get the grant's scoped employees.
* Internal users: Time Off Officers and Administrators see every employee in
  their allowed companies; a Time Off Responsible sees the employees they
  approve time off for. Anyone else is refused.

Filters only ever narrow that scope: an employee or department outside it is
ignored, never added.
"""
from collections import defaultdict
from datetime import date, datetime, time

from odoo import fields, http
from odoo.http import request

from ._compat import JSON, ok, err

SORT_KEYS = ('approved_days', 'requests', 'pending', 'refused')
GROUP_BYS = ('leave_type', 'department', 'employee', 'month', 'state')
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


def _type_field(env):
    return ('holiday_status_id' if 'holiday_status_id' in env['hr.leave']._fields
            else 'work_entry_type_id')


def _months(start, end):
    months = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append('%04d-%02d' % (year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def _ids(value):
    """A list of ints from a list (or a single value) of ids; junk dropped."""
    if value in (None, False, ''):
        return []
    if not isinstance(value, (list, tuple, set)):
        value = [value]
    ids = []
    for item in value:
        try:
            ids.append(int(item))
        except (TypeError, ValueError):
            continue
    return ids


def narrow_employees(employees, department_ids=None, employee_ids=None):
    """Apply the department / employee filters inside the scope."""
    if department_ids:
        employees = employees.filtered(
            lambda e: e.department_id.id in department_ids)
    if employee_ids:
        employees = employees.filtered(lambda e: e.id in employee_ids)
    return employees


def filter_options(env, employees):
    """What the filter sheet may offer: only choices inside the scope."""
    type_field = _type_field(env)
    Type = env[env['hr.leave']._fields[type_field].comodel_name].sudo()
    # 19.5 keeps leave types among all work entry types.
    types = Type.search([('is_leave', '=', True)] if 'is_leave' in Type._fields else [])
    departments = employees.mapped('department_id').sorted('name')
    return {
        'leave_types': [{'id': t.id, 'name': t.name} for t in types.sorted('name')],
        'departments': [{'id': d.id, 'name': d.name} for d in departments],
        'employees': [{'id': e.id, 'name': e.name,
                       'department_id': e.department_id.id or None}
                      for e in employees.sorted('name')],
    }


def compute_leave_stats(env, employees, date_from, date_to,
                        sort='approved_days', limit=10, now=None,
                        leave_type_ids=None, group_by='leave_type'):
    """Statistics for the time off of `employees` overlapping the period.

    Cancelled requests are left out. Days are Odoo's `number_of_days` of the
    whole request, not prorated to the period.
    """
    Leave = env['hr.leave'].sudo()
    type_field = _type_field(env)
    domain = [
        ('employee_id', 'in', employees.ids),
        ('date_from', '<=', datetime.combine(date_to, time.max)),
        ('date_to', '>=', datetime.combine(date_from, time.min)),
        ('state', 'in', list(STATE_LABELS)),
    ]
    if leave_type_ids:
        domain.append((type_field, 'in', leave_type_ids))
    rows = Leave.search_read(domain, [
        'employee_id', 'department_id', type_field, 'state',
        'number_of_days', 'date_from'])

    per_employee = defaultdict(lambda: {
        'requests': 0, 'approved_days': 0.0, 'pending': 0, 'refused': 0})
    by_state = {state: {'count': 0, 'days': 0.0} for state in STATE_LABELS}
    tables = {'leave_type': {}, 'department': {}, 'employee': {},
              'month': {}, 'state': {}}
    months = _months(date_from, date_to)
    by_month = dict.fromkeys(months, 0.0)

    def bucket(table, key, name):
        return table.setdefault(key, {
            'key': key, 'name': name, 'requests': 0,
            'approved_days': 0.0, 'pending': 0, 'refused': 0})

    def pair(value, empty):
        return (value[0], value[1]) if value else (0, empty)

    for row in rows:
        days = row['number_of_days'] or 0.0
        state = row['state']
        month = row['date_from'].strftime('%Y-%m')
        by_state[state]['count'] += 1
        by_state[state]['days'] += days
        employee = per_employee[row['employee_id'][0]]
        items = [
            employee,
            bucket(tables['leave_type'], *pair(row[type_field], 'Time off')),
            bucket(tables['department'], *pair(row['department_id'], 'No department')),
            bucket(tables['employee'], *pair(row['employee_id'], '')),
            bucket(tables['month'], month, month),
            bucket(tables['state'], state, STATE_LABELS[state]),
        ]
        for item in items:
            item['requests'] += 1
            if state == 'validate':
                item['approved_days'] += days
            elif state in PENDING_STATES:
                item['pending'] += 1
            elif state == 'refuse':
                item['refused'] += 1
        if state == 'validate' and month in by_month:
            by_month[month] += days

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

    def table(name):
        items = [{**i, 'approved_days': round(i['approved_days'], 2)}
                 for i in tables[name].values()]
        if name == 'month':
            return sorted(items, key=lambda i: i['key'])
        if name == 'state':
            order = list(STATE_LABELS)
            return sorted(items, key=lambda i: order.index(i['key']))
        return sorted(items, key=lambda i: (
            -i['approved_days'], -i['requests'], i['name'] or ''))

    def legacy(name):
        # 1.8.0 shape, kept for apps that read by_type / by_department.
        return [{'id': i['key'] or None, 'name': i['name'],
                 'requests': i['requests'], 'approved_days': i['approved_days']}
                for i in table(name)]

    now = now or fields.Datetime.now()
    return {
        'period': {'date_from': str(date_from), 'date_to': str(date_to)},
        'sort': sort,
        'group_by': group_by,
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
            ] + ([(type_field, 'in', leave_type_ids)] if leave_type_ids else [])
            ).mapped('employee_id').ids)),
        },
        'by_state': [{'state': state, 'label': label,
                      'count': by_state[state]['count'],
                      'days': round(by_state[state]['days'], 2)}
                     for state, label in STATE_LABELS.items()],
        'groups': table(group_by),
        'by_type': legacy('leave_type'),
        'by_department': legacy('department'),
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
              limit=10, group_by='leave_type', leave_type_ids=None,
              department_ids=None, employee_ids=None, with_options=False,
              **kw):
        env = request.env
        scoped, scope = leave_stats_employees(env)
        if scoped is None:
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
        if group_by not in GROUP_BYS:
            group_by = 'leave_type'
        try:
            limit = max(1, min(int(limit), 50))
        except (TypeError, ValueError):
            limit = 10
        types, departments, people = (
            _ids(leave_type_ids), _ids(department_ids), _ids(employee_ids))
        employees = narrow_employees(scoped, departments, people)
        data = compute_leave_stats(env, employees, start, end, sort, limit,
                                   leave_type_ids=types, group_by=group_by)
        data['scope'] = scope
        data['filters'] = {'leave_type_ids': types, 'department_ids': departments,
                           'employee_ids': people}
        if with_options is True:
            data['options'] = filter_options(env, scoped)
        return ok(data)
