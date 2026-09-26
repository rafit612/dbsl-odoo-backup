# -*- coding: utf-8 -*-
"""The HR tools the assistant may call.

Every tool reads through the same scope helpers the app's own screens use
(dotbd_kormi_hr controllers), so a manager asking about "late people" sees
their team only and an HR officer the company — never more than Odoo would
show them. A tool that is not allowed answers ``{"error": ...}`` instead of
raising, so the model can say so in plain words.

Tools run inside an HTTP request (the /ai/ask route), which the payroll and
workforce helpers rely on.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError

from odoo.addons.dotbd_kormi_hr.controllers import leave_stats, payroll
from odoo.addons.dotbd_kormi_hr.controllers._lateness import installed_suite
from odoo.addons.dotbd_kormi_hr.controllers.workforce import employee_scope, workday
try:        # kormiDotHRM 1.13+: portal managers' read-only windows
    from odoo.addons.dotbd_kormi_hr.controllers._portal_read import (
        portal_read_scope as _portal_scope)
except ImportError:
    def _portal_scope(env, feature):
        return None

MAX_DAYS = 92
MAX_ROWS = 60


def _date(value, default=None):
    if not value:
        return default
    try:
        return fields.Date.to_date(str(value)[:10])
    except (TypeError, ValueError):
        return default


def _schema(props, required=()):
    return {'type': 'object', 'properties': props, 'required': list(required)}


DATE = {'type': 'string', 'description': 'A date, YYYY-MM-DD.'}
IDS = {'type': 'array', 'items': {'type': 'integer'},
       'description': 'Employee ids from find_employees. Empty: everyone you may see.'}

SPECS = [
    ('find_employees',
     'Find employees by name, job or department. Returns ids, job, department, '
     'manager and work contact. Use it first to turn a name into an id.',
     _schema({'query': {'type': 'string', 'description': 'Name, job title or department.'},
              'limit': {'type': 'integer'}})),
    ('attendance_report',
     'Attendance per employee over a period: days present, hours worked, late days '
     '(by the attendance suite or Odoo rules), check-ins without check-out.',
     _schema({'date_from': DATE, 'date_to': DATE, 'employee_ids': IDS,
              'department': {'type': 'string'}}, ['date_from', 'date_to'])),
    ('late_arrivals',
     'Who arrived late on one day and by how many minutes.',
     _schema({'date': DATE})),
    ('arrivals',
     'Arrival timing per employee and day (up to 31 days): scheduled start, first check-in '
     'and a verdict — on_time (by the start), in_grace (after the start but inside the grace '
     'period, not counted as late), late (past the grace: minutes late and minutes past the '
     'grace), absent, on_leave or off_day. Uses the installed attendance suite (ZKTeco, '
     'Hikvision or both) and its grace period, else Odoo schedules. Use it for "who came on '
     'time", "who came within grace", "who was late and by how much". Up to 3 days gives one '
     'row per person per day; a longer range (a week, a month) gives a per-person summary — '
     'call it ONCE for the whole range, never day by day.',
     _schema({'date_from': DATE, 'date_to': DATE, 'employee_ids': IDS,
              'department': {'type': 'string'},
              'verdict': {'type': 'string', 'enum': ['all', 'on_time', 'in_grace', 'late',
                                                     'absent', 'on_leave']}},
             ['date_from'])),
    ('today_overview',
     "Right now: how many are in, on break, gone home, on leave, not in yet, on overtime.",
     _schema({})),
    ('time_off',
     'Time off requests overlapping a period, with type, dates, days and state.',
     _schema({'date_from': DATE, 'date_to': DATE, 'employee_ids': IDS,
              'state': {'type': 'string', 'enum': ['approved', 'pending', 'refused', 'all']}},
             ['date_from', 'date_to'])),
    ('leave_balance',
     "An employee's time off balances per type: allocated, taken, pending, available.",
     _schema({'employee_id': {'type': 'integer', 'description': 'Empty: yourself.'}})),
    ('payroll',
     'Payslips in a month: employee, reference, basic, gross, net, state, and totals.',
     _schema({'month': {'type': 'string', 'description': 'YYYY-MM'}, 'employee_ids': IDS},
             ['month'])),
    ('headcount',
     'Headcount by department, job, gender and employment status.',
     _schema({})),
    ('search_company_documents',
     "Search this company's HR policies and reference documents (leave policy, "
     'handbook, rules…). Returns the best matching passages with the document '
     'title. Use it for any question about rules or policies, and name the '
     'document in the answer.',
     _schema({'query': {'type': 'string', 'description': 'What to look for.'}}, ['query'])),
    ('expenses',
     'Expenses the asker may see: totals by state and the rows (employee, category, '
     'date, amount, state). Scope "mine", "to_approve" or "all".',
     _schema({'scope': {'type': 'string', 'enum': ['mine', 'to_approve', 'all']},
              'date_from': DATE, 'date_to': DATE,
              'state': {'type': 'string', 'description': 'draft, submitted, approved, '
                                                          'posted, paid, refused or empty'}})),
    ('approval_requests',
     'Odoo Approvals requests (Enterprise): mine, waiting for my review, or all '
     '(officers), with category, owner, status and dates.',
     _schema({'scope': {'type': 'string', 'enum': ['mine', 'to_review', 'all']},
              'status': {'type': 'string', 'description': 'new, pending, approved, '
                                                           'refused, cancel or empty'}})),
]

SPECS.append(
    ('remember',
     'Save one short preference the person explicitly asked you to remember '
     '(language, report style, which team they mean). Not data about others.',
     _schema({'fact': {'type': 'string'}}, ['fact'])))

# ── Actions: every change is a proposal the person confirms in the app ───
S = {'type': 'string'}
AID = {'type': 'integer', 'description': 'The action_id from an earlier call, to update it.'}
FILES = {'type': 'array', 'items': {'type': 'integer'},
         'description': 'file_id of files the person attached, to keep with the record.'}
PROPOSE = {
    'employee': ('Propose a new employee (from what the person said or attached files). '
                 'Names of department, job position, manager, coach and working schedule are '
                 'matched to Odoo; the reply lists what is missing or ambiguous.',
                 {'name': S, 'job_position': S, 'job_title': S, 'department': S, 'manager': S,
                  'coach': S, 'working_schedule': S, 'work_email': S, 'work_phone': S, 'mobile': S,
                  'private_email': S, 'private_phone': S, 'emergency_contact': S,
                  'emergency_phone': S, 'birthday': DATE, 'gender': S, 'address': S,
                  'identification_id': S, 'action_id': AID, 'file_ids': FILES}),
    'time_off': ('Propose a time off request for an employee. Checks balance, allocation, '
                 'clashes and who else from the department is off.',
                 {'employee': S, 'leave_type': S, 'date_from': DATE, 'date_to': DATE,
                  'reason': S, 'action_id': AID}),
    'allocation': ('Propose a time off allocation (days, or adding the employee to an '
                   'accrual plan).',
                   {'employee': S, 'leave_type': S, 'days': {'type': 'number'},
                    'accrual_plan': S, 'reason': S, 'action_id': AID}),
    'leave_decision': ('Propose approving or refusing an employee\'s waiting time off request.',
                       {'employee': S, 'date': DATE, 'decision': {'type': 'string',
                        'enum': ['approve', 'refuse']}, 'reason': S, 'action_id': AID}),
    'public_holiday': ('Propose a public holiday. Needs the full date with the year and whether '
                       'it is for all working schedules or one — ask if not said.',
                       {'name': S, 'date_from': DATE, 'date_to': DATE,
                        'working_schedule': {'type': 'string', 'description':
                                             '"all" or a schedule name — ONLY what the person '
                                             'said; leave it out when they did not say, never '
                                             'assume "all"'},
                        'action_id': AID}),
    'mandatory_day': ('Propose a mandatory day (no time off allowed).',
                      {'name': S, 'date_from': DATE, 'date_to': DATE, 'working_schedule': S,
                       'departments': {'type': 'array', 'items': S}, 'action_id': AID}),
    'payslips': ('Propose generating payslips for a month (all, some employees or a '
                 'department). Returns a full preview of every payslip before anything is made.',
                 {'month': {'type': 'string', 'description': 'YYYY-MM'},
                  'employees': {'type': 'array', 'items': S}, 'department': S, 'action_id': AID}),
    'check_in': ('Propose a manual check-in or check-out for an employee who could not do it '
                 'themselves (field work, no internet). For "check me out" use '
                 'action=check_out: it closes the open attendance, or corrects today\'s one '
                 'when Odoo closed it automatically — it never creates a new check-in.',
                 {'employee': S,
                  'action': {'type': 'string', 'enum': ['check_in', 'check_out']},
                  'check_in': {'type': 'string', 'description': 'HH:MM or '
                  'YYYY-MM-DD HH:MM, local time; empty = now'}, 'check_out': S, 'note': S,
                  'action_id': AID}),
    'expense': ('Propose an expense (from a message, voice or an attached receipt).',
                {'employee': S, 'category': S, 'amount': {'type': 'number'}, 'date': DATE,
                 'description': S, 'paid_by': {'type': 'string', 'enum': ['employee', 'company']},
                 'new_category': {'type': 'boolean', 'description': 'true only when the person '
                                  'asked to create a new expense category with that name'},
                 'action_id': AID, 'file_ids': FILES}),
    'call': ('Propose calling people or meeting a whole department in Kormi Chat. Checks '
             'they exist and whether a group with them already exists.',
             {'people': {'type': 'array', 'items': S}, 'department': S,
              'video': {'type': 'boolean'}, 'meeting_name': S, 'action_id': AID}),
    'approval_decision': ('Propose approving or refusing an Odoo Approvals request waiting '
                          'for this person (Enterprise).',
                          {'request': S, 'decision': {'type': 'string', 'enum': ['approve', 'refuse']},
                           'reason': S, 'action_id': AID}),
}
for _kind, (_desc, _props) in PROPOSE.items():
    SPECS.append(('propose_' + _kind, _desc, _schema(_props)))
SPECS.append(('accrual_plan', 'Employees on an accrual plan (or list the plans when no name).',
              _schema({'plan': S})))

# Which tools a question needs, by the words in it (English and Bangla). A
# question that matches nothing gets every tool; matches get only their
# area's tools plus the always-useful ones — far fewer tokens every round.
ALWAYS = ('find_employees', 'search_company_documents', 'remember')
AREAS = [
    (r'late|lateness|দেরি|লেট|attendance|present|absent|check.?in|check.?out|hours|overtime|'
     r'হাজিরা|উপস্থিত|অনুপস্থিত|ওভারটাইম|ঘণ্টা|today|আজ',
     ('attendance_report', 'late_arrivals', 'arrivals', 'today_overview')),
    (r'on.?time|grace|tolerance|punctual|working (time|hours)|start time|arriv|came|'
     r'সময়মতো|সময় মত|গ্রেস|টলারেন্স|দেরিতে|এসেছে|আসছে',
     ('arrivals', 'late_arrivals')),
    (r'leave|time.?off|holiday|vacation|balance|ছুটি|লিভ|ব্যালেন্স',
     ('time_off', 'leave_balance')),
    (r'pay|salary|payslip|wage|বেতন|স্যালারি|পে.?স্লিপ', ('payroll',)),
    (r'expense|receipt|reimburs|খরচ|ব্যয়|রসিদ', ('expenses',)),
    (r'approv|request|অনুমোদন|রিকোয়েস্ট', ('approval_requests', 'expenses', 'time_off')),
    (r'headcount|how many|department|team|staff|employees?|কতজন|বিভাগ|কর্মী|টিম',
     ('headcount', 'today_overview')),
    (r'new employee|add employee|create employee|hire|joining|নতুন কর্মী|এমপ্লয়ি যোগ|attached|file|cv|resume',
     ('propose_employee',)),
    (r'(create|add|request|apply|give|book).{0,30}(leave|time.?off)|ছুটি (দাও|দিন|যোগ|তৈরি)',
     ('propose_time_off', 'propose_allocation', 'time_off', 'leave_balance')),
    (r'allocat|accrual|বরাদ্দ', ('propose_allocation', 'accrual_plan')),
    (r'approve|refuse|decline|reject|অনুমোদন|বাতিল|মঞ্জুর',
     ('propose_leave_decision', 'propose_approval_decision', 'time_off', 'approval_requests')),
    (r'holiday|ছুটির দিন|সরকারি ছুটি', ('propose_public_holiday',)),
    (r'mandatory|বাধ্যতামূলক', ('propose_mandatory_day',)),
    (r'payslip|payroll|salary|generate|বেতন|পে.?স্লিপ', ('propose_payslips', 'payroll')),
    (r'check.?in|check.?out|চেক.?ইন|হাজিরা দাও|internet|field', ('propose_check_in',)),
    (r'expense|receipt|bill|খরচ|রসিদ|বিল', ('propose_expense', 'expenses')),
    (r'call|meeting|connect|talk|কল|মিটিং|কথা বলব', ('propose_call',)),
    (r'policy|rule|handbook|নীতি|নিয়ম|পলিসি', ()),
]


def tools_for(text):
    import re
    text = (text or '').lower()
    names = set()
    for pattern, tools in AREAS:
        if re.search(pattern, text):
            names.update(tools)
    if not names and not re.search(AREAS[-1][0], text):
        return None                                   # unknown: every tool
    return sorted(names | set(ALWAYS))


# Tools that only exist where their Odoo app is installed.
REQUIRES = {'expenses': 'hr.expense', 'approval_requests': 'approval.request',
            'payroll': None, 'time_off': 'hr.leave', 'leave_balance': 'hr.leave'}

# Short labels for the references shown under an answer.
LABELS = {
    'find_employees': 'Employee directory', 'attendance_report': 'Attendance report',
    'late_arrivals': 'Late arrivals', 'arrivals': 'Arrival times',
    'today_overview': "Today's overview",
    'time_off': 'Time off', 'leave_balance': 'Leave balances', 'payroll': 'Payslips',
    'headcount': 'Headcount', 'expenses': 'Expenses', 'approval_requests': 'Approvals',
    'remember': 'Saved to your memory', 'accrual_plan': 'Accrual plans',
}


class KormiAiTools(models.AbstractModel):
    _name = 'kormi.ai.tools'
    _description = 'kormiDotHRM AI Tools'

    @api.model
    def specs(self, names=None):
        return [{'name': n, 'description': d, 'schema': s} for n, d, s in SPECS
                if (not REQUIRES.get(n) or REQUIRES[n] in self.env)
                and (names is None or n in names)]

    @api.model
    def run(self, name, args):
        method = getattr(self, '_tool_' + name, None)
        if not method or name not in {s[0] for s in SPECS}:
            return {'error': 'Unknown tool %s.' % name}
        try:
            return method(**(args or {}))
        except AccessError as exc:
            return {'error': 'No access: %s' % (exc.args[0] if exc.args else 'not allowed')}
        except TypeError as exc:
            return {'error': 'Bad arguments: %s' % exc}
        except Exception as exc:  # a tool bug must not look like "every AI model is out"
            import logging
            logging.getLogger(__name__).warning('kormi ai tool %s failed', name, exc_info=True)
            return {'error': 'Could not do that: %s' % str(exc)[:200]}

    # ── Scope ────────────────────────────────────────────────────────────────

    def _people(self, employee_ids=None, department=None):
        """(employees whose attendance the asker may see — narrowed, the
        attendance model to read it with). The app's attendance scope: a
        manager without attendance rights sees only themselves."""
        employees, portal = employee_scope(True)
        Att = self.env['hr.attendance'].sudo() if portal else self.env['hr.attendance']
        emps = employees.sudo()
        if employee_ids:
            emps = emps.filtered(lambda e: e.id in set(employee_ids))
        if department:
            needle = department.lower()
            emps = emps.filtered(lambda e: needle in (e.department_id.name or '').lower())
        return emps, Att

    def _directory(self):
        """Who the asker may look up: for internal users whoever Odoo's
        Employees app shows them (their own read rights, as the Team tab);
        for portal managers their grant's scope."""
        env = self.env
        if env.user._is_internal():
            return env['hr.employee'].search([('company_id', 'in', env.companies.ids)]).sudo()
        employees, _portal = employee_scope(True)
        return employees.sudo()

    def _period(self, date_from, date_to):
        start = _date(date_from, fields.Date.today())
        end = _date(date_to, start)
        if end < start:
            start, end = end, start
        if (end - start).days > MAX_DAYS:
            start = end - timedelta(days=MAX_DAYS)
        return start, end

    # ── Tools ────────────────────────────────────────────────────────────────

    def _tool_find_employees(self, query='', limit=20):
        emps = self._directory()
        needle = (query or '').strip().lower()
        if needle:
            emps = emps.filtered(lambda e: any(needle in (v or '').lower() for v in (
                e.name, e.job_title, e.job_id.name, e.department_id.name, e.work_email)))
        hr = self.env.user.has_group('hr.group_hr_user')
        rows = []
        for e in emps.sorted('name')[:min(int(limit or 20), MAX_ROWS)]:
            row = {
                'id': e.id, 'name': e.name,
                'job': e.job_title or e.job_id.name or '',
                'department': e.department_id.name or '',
                'manager': e.parent_id.name or '',
                'work_email': e.work_email or '', 'work_phone': e.work_phone or e.mobile_phone or '',
            }
            if hr:
                gender = next((f for f in ('sex', 'gender') if f in e._fields), None)
                row['gender'] = e[gender] if gender else None
            rows.append(row)
        return {'employees': rows, 'total_matches': len(emps)}

    def _tool_attendance_report(self, date_from=None, date_to=None, employee_ids=None, department=None):
        start, end = self._period(date_from, date_to)
        emps, Att = self._people(employee_ids, department)
        records = Att.search([
            ('employee_id', 'in', emps.ids),
            ('check_in', '>=', datetime.combine(start, time.min) - timedelta(hours=14)),
            ('check_in', '<', datetime.combine(end + timedelta(days=1), time.min) + timedelta(hours=14)),
        ])
        suite = installed_suite(self.env) or False
        stats = defaultdict(lambda: {'days': set(), 'hours': 0.0, 'late_days': set(), 'open': 0})
        for rec in records:
            emp = rec.employee_id
            zone = pytz.timezone(emp.tz or 'UTC')
            local_day = pytz.UTC.localize(rec.check_in).astimezone(zone).date()
            if not start <= local_day <= end:
                continue
            s = stats[emp.id]
            s['days'].add(local_day)
            s['hours'] += rec.worked_hours or 0.0
            if not rec.check_out:
                s['open'] += 1
            if suite and 'tolerance_late_time' in rec._fields and (rec.tolerance_late_time or 0) > 0:
                s['late_days'].add(local_day)
        if not suite:
            # No suite: judge each worked day by Odoo's own schedule.
            for emp in emps.filtered(lambda e: e.id in stats):
                for day in stats[emp.id]['days']:
                    moment = pytz.UTC.localize(datetime.combine(day, time(12)))
                    if workday(emp, Att, moment, suite=False)['late']:
                        stats[emp.id]['late_days'].add(day)
        rows = []
        for emp in emps.sorted('name'):
            s = stats.get(emp.id)
            rows.append({
                'employee_id': emp.id, 'employee': emp.name,
                'department': emp.department_id.name or '',
                'days_present': len(s['days']) if s else 0,
                'hours_worked': round(s['hours'], 1) if s else 0,
                'late_days': len(s['late_days']) if s else 0,
                'missing_check_out': s['open'] if s else 0,
            })
        rows.sort(key=lambda r: (-r['late_days'], r['employee']))
        return {
            'period': [str(start), str(end)],
            'late_rules': suite[1] if suite else 'Odoo working schedule',
            'totals': {
                'employees': len(rows),
                'present_days': sum(r['days_present'] for r in rows),
                'hours': round(sum(r['hours_worked'] for r in rows), 1),
                'late_days': sum(r['late_days'] for r in rows),
            },
            'rows': rows[:MAX_ROWS],
            'truncated': len(rows) > MAX_ROWS,
        }

    def _tool_late_arrivals(self, date=None):
        day = _date(date, fields.Date.today())
        emps, Att = self._people()
        suite = installed_suite(self.env) or False
        moment = pytz.UTC.localize(datetime.combine(day, time(12)))
        if day == fields.Date.today():
            moment = datetime.now(pytz.UTC)
        late = []
        for emp in emps:
            w = workday(emp, Att, moment, suite=suite)
            if w['late']:
                # Real lateness first; the minutes past the grace period are
                # what the suite's reports and payroll count.
                late.append({'employee_id': emp.id, 'employee': emp.name,
                             'department': emp.department_id.name or '',
                             'late_minutes': w.get('late_actual_minutes') or w['late_minutes'],
                             'past_grace_minutes': w['late_minutes']})
        late.sort(key=lambda r: -r['late_minutes'])
        return {'date': str(day), 'late_rules': suite[1] if suite else 'Odoo working schedule',
                'grace_minutes': self._grace(suite),
                'how_to_show': 'Show late_minutes as the lateness; mention past_grace_minutes '
                               'as "counted after the grace period".',
                'count': len(late), 'late': late[:MAX_ROWS]}

    def _grace(self, suite):
        if not suite:
            return 0
        icp = self.env['ir.config_parameter'].sudo()
        read = getattr(icp, 'get_str', None) or icp.get_param
        return int(read('%s.late_check_in_after' % suite[0]) or 0)

    def _tool_arrivals(self, date_from=None, date_to=None, employee_ids=None, department=None,
                       verdict='all'):
        start, end = self._period(date_from, date_to or date_from)
        if (end - start).days > 30:
            start = end - timedelta(days=30)
        emps, Att = self._people(employee_ids, department)
        if (end - start).days >= 3:
            return self._arrivals_summary(emps, Att, start, end, verdict)
        # Each person-day is a schedule lookup: keep a month of a big
        # workforce from taking minutes (ask for fewer days or people then).
        shortened = False
        while emps and (end - start).days > 0 and len(emps) * ((end - start).days + 1) > 1500:
            start += timedelta(days=1)
            shortened = True
        suite = installed_suite(self.env) or False
        leaves = set()
        if 'hr.leave' in self.env and emps:
            for leave in self.env['hr.leave'].sudo().search([
                    ('employee_id', 'in', emps.ids), ('state', '=', 'validate'),
                    ('request_date_from', '<=', end), ('request_date_to', '>=', start)]):
                day = max(leave.request_date_from, start)
                while day <= min(leave.request_date_to, end):
                    leaves.add((leave.employee_id.id, day))
                    day += timedelta(days=1)

        def clock(iso, zone):
            if not iso:
                return None
            return datetime.fromisoformat(iso).astimezone(pytz.timezone(zone)).strftime('%H:%M')

        def span(minutes):
            h, m = divmod(int(minutes or 0), 60)
            return ('%dh %dm' % (h, m)) if h else ('%d min' % m)

        rows, counts = [], Counter()
        today = fields.Date.today()
        day = start
        while day <= end and day <= today:
            moment = (datetime.now(pytz.UTC) if day == today
                      else pytz.UTC.localize(datetime.combine(day, time(12))))
            for emp in emps:
                w = workday(emp, Att, moment, suite=suite)
                if w['status'] == 'present':
                    actual, past = w['late_actual_minutes'], w['late_minutes']
                    kind = 'late' if w['late'] else ('in_grace' if actual > 0 else 'on_time')
                elif (emp.id, day) in leaves:
                    kind, actual, past = 'on_leave', 0, 0
                elif w['status'] == 'absent':
                    kind, actual, past = 'absent', 0, 0
                else:
                    kind, actual, past = 'off_day', 0, 0
                counts[kind] += 1
                if verdict not in (None, 'all') and kind != verdict:
                    continue
                if kind == 'off_day':
                    continue
                row = {'date': str(day), 'employee': emp.name,
                       'department': emp.department_id.name or '', 'verdict': kind,
                       'scheduled_start': clock(w.get('scheduled_start'), w['timezone']),
                       'first_check_in': clock(w.get('first_in'), w['timezone'])}
                if kind in ('late', 'in_grace'):
                    row['late_by'] = span(actual)
                if kind == 'late':
                    row['past_grace_by'] = span(past)
                rows.append(row)
            day += timedelta(days=1)
        order = {'late': 0, 'in_grace': 1, 'absent': 2, 'on_leave': 3, 'on_time': 4}
        rows.sort(key=lambda r: (r['date'], order.get(r['verdict'], 9), r['employee']))
        return {
            'period': [str(start), str(end)],
            'rules': suite[1] if suite else 'Odoo working schedule',
            'grace_minutes': self._grace(suite),
            'counts': {k: v for k, v in counts.items() if k != 'off_day'},
            'how_to_show': 'A table grouped by verdict with, for every person, the first '
                           'check-in time and — for in_grace and late — "late_by" (from the '
                           'scheduled start) and, for late, "past_grace_by" (what counts as '
                           'late). Times are each employee\'s local time. Mention the grace '
                           'period in minutes.',
            'rows': rows[:MAX_ROWS * 2],
            'truncated': len(rows) > MAX_ROWS * 2,
            'shortened': shortened and 'Too many people for the whole period; showing from %s. '
                         'Ask for fewer days or one department.' % start,
        }

    def _arrivals_summary(self, emps, Att, start, end, verdict='all'):
        """Several days: one read of the check-ins, verdicts from the
        attendance suite's stored late fields (what payroll uses) or, without
        a suite, from the weekly schedule — and a per-person summary instead
        of hundreds of rows."""
        suite = installed_suite(self.env) or False
        grace = self._grace(suite)
        if not suite and 'overtime_employee_threshold' in self.env.company._fields:
            grace = int(self.env.company.overtime_employee_threshold or 0)
        today = fields.Date.today()
        end = min(end, today)
        emps = emps.sudo()
        fields_ = Att._fields
        stored = suite and 'tolerance_late_time' in fields_ and 'late_check_in' in fields_
        rows = Att.search([('employee_id', 'in', emps.ids),
                           ('check_in', '>=', datetime.combine(start - timedelta(days=1), time.min)),
                           ('check_in', '<', datetime.combine(end + timedelta(days=2), time.min))],
                          order='check_in')
        first = {}
        for att in rows:
            zone = pytz.timezone(att.employee_id.tz or self.env.user.tz or 'UTC')
            local = pytz.UTC.localize(att.check_in).astimezone(zone)
            key = (att.employee_id.id, local.date())
            if start <= local.date() <= end and key not in first:
                first[key] = (att, local)
        leaves = set()
        if 'hr.leave' in self.env and emps:
            for leave in self.env['hr.leave'].sudo().search([
                    ('employee_id', 'in', emps.ids), ('state', '=', 'validate'),
                    ('request_date_from', '<=', end), ('request_date_to', '>=', start)]):
                day = max(leave.request_date_from, start)
                while day <= min(leave.request_date_to, end):
                    leaves.add((leave.employee_id.id, day))
                    day += timedelta(days=1)
        holidays = set()
        for h in self.env['resource.calendar.leaves'].sudo().search([
                ('resource_id', '=', False), ('date_from', '<=', datetime.combine(end, time.max)),
                ('date_to', '>=', datetime.combine(start, time.min))]):
            day = max(h.date_from.date(), start)
            while day <= min(h.date_to.date(), end):
                holidays.add(day)
                day += timedelta(days=1)

        def schedule(emp):
            """weekday → earliest start hour, from the working schedule."""
            cal = emp.resource_calendar_id
            out = {}
            for line in cal.attendance_ids if cal else []:
                if 'day_period' in line._fields and line.day_period == 'lunch':
                    continue
                wd = int(line.dayofweek)
                out[wd] = min(out.get(wd, 24.0), line.hour_from)
            return out

        def span(minutes):
            h, m = divmod(int(minutes or 0), 60)
            return ('%dh %dm' % (h, m)) if h else ('%d min' % m)

        people, totals = [], Counter()
        for emp in emps:
            plan = schedule(emp)
            stat = Counter()
            late_min = past_min = 0
            day = start
            while day <= end:
                hit = first.get((emp.id, day))
                if hit:
                    att, local = hit
                    if stored:
                        actual, past = int(att.late_check_in or 0), int(att.tolerance_late_time or 0)
                    elif day.weekday() in plan:
                        h = plan[day.weekday()]
                        due = local.replace(hour=int(h), minute=int(round((h % 1) * 60)), second=0)
                        actual = max(0, int((local - due).total_seconds() // 60))
                        past = max(0, actual - grace)
                    else:
                        actual = past = 0
                    kind = 'late' if past > 0 else ('in_grace' if actual > 0 else 'on_time')
                    late_min += actual if kind in ('late', 'in_grace') else 0
                    past_min += past
                elif (emp.id, day) in leaves:
                    kind = 'on_leave'
                elif day.weekday() in plan and day not in holidays and day < today:
                    kind = 'absent'
                else:
                    kind = None
                if kind:
                    stat[kind] += 1
                    totals[kind] += 1
                day += timedelta(days=1)
            if verdict not in (None, 'all') and not stat.get(verdict):
                continue
            people.append({'employee': emp.name, 'department': emp.department_id.name or '',
                           'on_time': stat['on_time'], 'in_grace': stat['in_grace'],
                           'late': stat['late'], 'absent': stat['absent'],
                           'on_leave': stat['on_leave'],
                           'late_total': span(late_min) if late_min else None,
                           'past_grace_total': span(past_min) if past_min else None,
                           '_past': past_min})
        people.sort(key=lambda r: (-r['late'], -r['_past'], r['employee']))
        for r in people:
            r.pop('_past')
        return {
            'period': [str(start), str(end)],
            'rules': suite[1] if suite else 'Odoo working schedule',
            'grace_minutes': grace,
            'totals': dict(totals),
            'how_to_show': 'A table per person: on time, within grace, late (days), total minutes '
                           'late and past the grace, absent and on-leave days, most often late '
                           'first. Mention the grace period.',
            'people': people[:MAX_ROWS],
        }

    def _tool_today_overview(self):
        from odoo.addons.dotbd_kormi_hr.controllers.board import KormiBoard
        result = KormiBoard().board()
        if not result.get('success'):
            return {'error': result.get('message') or 'Not allowed.'}
        data = result['data']
        return {
            'total_people': data['total'],
            'now': {b['label']: len(b['people']) for b in data['buckets']},
            'this_month_vs_last': [{'metric': t['label'], 'value': t['value'],
                                    'change_percent': t['change']} for t in data['trends']],
        }

    def _tool_time_off(self, date_from=None, date_to=None, employee_ids=None, state='all'):
        start, end = self._period(date_from, date_to)
        emps, _scope = leave_stats.leave_stats_employees(self.env)
        if emps is None:
            return {'error': 'You may not see other people\'s time off.'}
        if employee_ids:
            emps = emps.filtered(lambda e: e.id in set(employee_ids))
        Leave = self.env['hr.leave'].sudo()
        type_field = 'work_entry_type_id' if 'work_entry_type_id' in Leave._fields else 'holiday_status_id'
        states = {'approved': ['validate'], 'pending': ['confirm', 'validate1'],
                  'refused': ['refuse'], 'all': ['confirm', 'validate1', 'validate', 'refuse']}
        leaves = Leave.search([
            ('employee_id', 'in', emps.ids),
            ('state', 'in', states.get(state or 'all', states['all'])),
            ('request_date_from', '<=', end), ('request_date_to', '>=', start),
        ], order='request_date_from')
        label = dict(Leave._fields['state']._description_selection(self.env))
        rows = [{
            'employee': l.employee_id.name, 'type': l[type_field].name or '',
            'from': str(l.request_date_from), 'to': str(l.request_date_to),
            'days': round(l.number_of_days or 0.0, 2), 'state': label.get(l.state, l.state),
        } for l in leaves]
        by_type = Counter()
        for r in rows:
            by_type[r['type']] += r['days']
        return {'period': [str(start), str(end)], 'count': len(rows),
                'days_by_type': dict(by_type), 'requests': rows[:MAX_ROWS],
                'truncated': len(rows) > MAX_ROWS}

    def _tool_leave_balance(self, employee_id=None):
        own = leave_stats._own_employee(self.env)
        if employee_id and employee_id != own.id:
            team = leave_stats.balance_team(self.env)
            if not team or employee_id not in team.ids:
                return {'error': 'You may not see this person\'s balances.'}
            employee = self.env['hr.employee'].sudo().browse(employee_id)
        else:
            employee = own
        if not employee:
            return {'error': 'No employee found.'}
        return {'employee': employee.name, 'balances': leave_stats.balance_cards(self.env, employee)}

    def _tool_payroll(self, month=None, employee_ids=None):
        try:
            first = datetime.strptime((month or '')[:7], '%Y-%m').date()
        except ValueError:
            first = fields.Date.today().replace(day=1)
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        model, extra = payroll._scope()
        which, spec = payroll.backend()
        domain = extra + [('date_from', '<=', last), ('date_to', '>=', first)]
        if employee_ids:
            domain.append(('employee_id', 'in', list(employee_ids)))
        slips = model.search(domain, limit=500)
        rows = [payroll._row(s, which, spec) for s in slips]
        compact = [{
            'employee': (r['employee'] or {}).get('name'), 'reference': r['reference'],
            'basic': r['basic'], 'gross': r['gross'], 'net': r.get('net', 0),
            'state': r.get('state'),
        } for r in rows]
        return {
            'month': first.strftime('%Y-%m'), 'payroll': which, 'count': len(compact),
            'totals': {k: round(sum((r[k] or 0) for r in compact), 2) for k in ('basic', 'gross', 'net')},
            'payslips': compact[:MAX_ROWS], 'truncated': len(compact) > MAX_ROWS,
        }

    def _tool_headcount(self):
        emps = self._directory()
        gender = next((f for f in ('sex', 'gender') if f in emps._fields), None)
        status = 'employee_type' if 'employee_type' in emps._fields else None
        return {
            'total': len(emps),
            'by_department': dict(Counter(e.department_id.name or 'No department' for e in emps).most_common()),
            'by_job': dict(Counter(e.job_title or e.job_id.name or 'Not set' for e in emps).most_common(15)),
            'by_gender': dict(Counter((e[gender] or 'Not set') for e in emps)) if gender else None,
            'by_employment': dict(Counter((e[status] or 'Not set') for e in emps)) if status else None,
        }

    def _tool_search_company_documents(self, query=''):
        role = self.env.context.get('kormi_ai_role') or 'manager'
        found = self.env['kormi.ai.knowledge'].search_documents(role, query)
        if not found:
            return {'documents': [], 'note': 'No company document matches. Say so; '
                                             'do not answer from general knowledge.'}
        return {'documents': found}

    def _tool_expenses(self, scope='mine', date_from=None, date_to=None, state=None):
        if 'hr.expense' not in self.env:
            return {'error': 'Expenses is not installed.'}
        Expense = self.env['hr.expense']          # the asker's own rights
        user = self.env.user
        mine = user.employee_ids.ids
        portal = _portal_scope(self.env, 'can_view_expenses')
        if user.share and portal is None:
            return {'error': 'No access: expenses are not shared with this account.'}
        if portal is not None:
            # A portal manager reads (only reads) their grant's scope.
            Expense = Expense.sudo()
            scope = 'all'
            domain = [('employee_id', 'in', portal.ids)]
        elif scope == 'to_approve':
            domain = [('state', '=', 'submitted'), ('employee_id', 'not in', mine)]
        elif scope == 'all':
            domain = []
        else:
            domain = [('employee_id', 'in', mine)]
        if date_from or date_to:
            start, end = self._period(date_from, date_to)
            domain += [('date', '>=', start), ('date', '<=', end)]
        if state:
            domain.append(('state', '=', state))
        rows = Expense.search(domain, order='date desc, id desc', limit=MAX_ROWS)
        totals = {}
        for group_state, amount, count in Expense._read_group(
                domain, ['state'], ['total_amount:sum', '__count']):
            totals[group_state] = {'amount': round(amount or 0, 2), 'count': count}
        return {
            'scope': scope, 'currency': self.env.company.currency_id.name, 'by_state': totals,
            'expenses': [{'id': e.id, 'name': e.name, 'employee': e.employee_id.name,
                          'category': e.product_id.display_name, 'date': str(e.date or ''),
                          'amount': round(e.total_amount, 2), 'state': e.state}
                         for e in rows],
            'truncated': Expense.search_count(domain) > MAX_ROWS,
        }

    def _tool_approval_requests(self, scope='mine', status=None):
        if 'approval.request' not in self.env:
            return {'error': 'Odoo Approvals (Enterprise) is not installed.'}
        Request = self.env['approval.request']    # the asker's own rights
        uid = self.env.uid
        portal = _portal_scope(self.env, 'can_view_approvals')
        if self.env.user.share and portal is None:
            return {'error': 'No access: approval requests are not shared with this account.'}
        if portal is not None:
            Request = Request.sudo()
            scope = 'all'
            domain = [('request_owner_id', 'in', portal.mapped('user_id').ids)]
        elif scope == 'to_review':
            domain = [('approver_ids.user_id', '=', uid), ('request_status', '=', 'pending')]
        elif scope == 'all':
            if not self.env.user.has_group('approvals.group_approval_user'):
                return {'error': 'No access: only Approval Officers see every request.'}
            domain = []
        else:
            domain = [('request_owner_id', '=', uid)]
        if status:
            domain.append(('request_status', '=', status))
        rows = Request.search(domain, order='create_date desc', limit=MAX_ROWS)
        return {'scope': scope, 'requests': [{
            'id': r.id, 'name': r.name, 'category': r.category_id.name,
            'owner': r.request_owner_id.name, 'status': r.request_status,
            'amount': r.amount or None, 'date': str(r.date or r.date_start or r.create_date or ''),
        } for r in rows]}

    def _tool_remember(self, fact=''):
        memory = self.env['kormi.ai.memory']._remember(self.env.user, fact)
        return {'saved': bool(memory), 'fact': memory.text if memory else None}

    # ── actions ──────────────────────────────────────────────────────────────
    def _propose(self, kind, **args):
        conv = self.env['kormi.ai.conversation'].sudo().browse(
            self.env.context.get('kormi_ai_conversation') or 0).exists()
        return self.env['kormi.ai.actions'].propose(kind, args, conv or None)

    def _tool_accrual_plan(self, plan=''):
        if 'hr.leave.accrual.plan' not in self.env:
            return {'error': 'Accrual plans are not available.'}
        Plan = self.env['hr.leave.accrual.plan']
        if not plan:
            return {'plans': Plan.search([], limit=40).mapped('name')}
        plans = Plan.search([('name', 'ilike', plan)], limit=3)
        if not plans:
            return {'error': 'No accrual plan called %s.' % plan}
        allocations = self.env['hr.leave.allocation'].search(
            [('accrual_plan_id', 'in', plans.ids), ('state', '=', 'validate')], limit=200)
        return {'plans': [{'plan': p.name, 'employees': sorted(set(
            allocations.filtered(lambda a: a.accrual_plan_id == p).mapped('employee_id.name')))}
            for p in plans]}

    def _tool_propose_employee(self, **args):
        return self._propose('employee', **args)

    def _tool_propose_time_off(self, **args):
        return self._propose('time_off', **args)

    def _tool_propose_allocation(self, **args):
        return self._propose('allocation', **args)

    def _tool_propose_leave_decision(self, **args):
        return self._propose('leave_decision', **args)

    def _tool_propose_public_holiday(self, **args):
        return self._propose('public_holiday', **args)

    def _tool_propose_mandatory_day(self, **args):
        return self._propose('mandatory_day', **args)

    def _tool_propose_payslips(self, **args):
        return self._propose('payslips', **args)

    def _tool_propose_check_in(self, **args):
        return self._propose('check_in', **args)

    def _tool_propose_expense(self, **args):
        return self._propose('expense', **args)

    def _tool_propose_call(self, **args):
        return self._propose('call', **args)

    def _tool_propose_approval_decision(self, **args):
        return self._propose('approval_decision', **args)
