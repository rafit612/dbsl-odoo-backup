# -*- coding: utf-8 -*-
"""In-app / phone notifications for the Kormi HR app.

Two kinds of message, two mechanisms:

* Leave events (a request for the managers, a decision for the employee) are
  STORED here when they happen, from the hr.leave hooks in hr_leave.py, so
  they are raised however the leave was created or decided: Odoo web, an
  internal user in the app, or a portal manager through the Kormi API.
* Public holidays and mandatory days are NOT stored. They are known in
  advance, so the feed computes them per employee with the reminder moments
  from kormi.config and the app schedules them on the phone itself — they
  then fire even when the app is closed or offline.
"""
import logging
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class KormiNotification(models.Model):
    _name = 'kormi.notification'
    _description = 'Kormi HR App Notification'
    _order = 'id desc'

    user_id = fields.Many2one('res.users', required=True, index=True,
                              ondelete='cascade', string='Recipient')
    company_id = fields.Many2one('res.company', index=True)
    kind = fields.Selection([
        ('leave_request', 'Time-off request'),
        ('leave_decision', 'Time-off decision'),
    ], required=True, index=True)
    title = fields.Char(required=True)
    body = fields.Text()
    leave_id = fields.Many2one('hr.leave', ondelete='cascade', index=True)
    employee_id = fields.Many2one('hr.employee', ondelete='cascade')
    # Only internal users may approve / refuse from the app; portal managers
    # are told, never asked (owner decision, 2026-09-11).
    can_act = fields.Boolean()
    popup = fields.Boolean(default=True,
                           help='Show as a pop-up inside the app, not only in the list.')
    read_at = fields.Datetime(index=True)

    # ── Creation ────────────────────────────────────────────────────────────

    @api.model
    def _push(self, users, kind, title, body, leave=None, can_act_for=None):
        """Create one notification per user. Never raises: a notification
        must not be the reason a leave cannot be saved."""
        users = users.filtered(lambda u: u.active)
        if not users:
            return self.browse()
        vals = []
        for user in users:
            vals.append({
                'user_id': user.id,
                'company_id': (leave.employee_id.company_id.id if leave else user.company_id.id),
                'kind': kind,
                'title': title,
                'body': body,
                'leave_id': leave.id if leave else False,
                'employee_id': leave.employee_id.id if leave else False,
                'can_act': bool(can_act_for and can_act_for(user)),
            })
        try:
            with self.env.cr.savepoint():
                return self.sudo().create(vals)
        except Exception:  # pragma: no cover - defensive
            _logger.exception('kormi: could not store notifications (%s)', kind)
            return self.browse()

    # ── Leave helpers ───────────────────────────────────────────────────────

    @api.model
    def _leave_summary(self, leave):
        leave = leave.sudo()
        start = leave.request_date_from or (leave.date_from and leave.date_from.date())
        end = leave.request_date_to or (leave.date_to and leave.date_to.date())
        dates = start.strftime('%d %b %Y') if start == end else '%s – %s' % (
            start.strftime('%d %b'), end.strftime('%d %b %Y'))
        days = leave.number_of_days or 0
        days_txt = ('%g day' % days) if days == 1 else ('%g days' % days)
        # 19.5 moved leave types to hr.work.entry.type (field work_entry_type_id).
        type_field = 'holiday_status_id' if 'holiday_status_id' in leave._fields else 'work_entry_type_id'
        return '%s · %s (%s)' % (leave[type_field].name, dates, days_txt)

    @api.model
    def _employee_users(self, employee):
        """Every account that is this employee: the linked user and any
        portal grant user for them."""
        employee = employee.sudo()
        users = employee.user_id
        Grant = self.env['kormi.access.grant'].sudo()
        users |= Grant.search([('employee_id', '=', employee.id), ('active', '=', True)]).user_id
        return users

    @api.model
    def _leave_approvers(self, leave):
        """Who hears about a new request: the time-off approver, the manager,
        the department manager, and portal managers whose grant covers the
        employee. Never the employee themselves."""
        leave = leave.sudo()
        emp = leave.employee_id
        users = emp.leave_manager_id | emp.parent_id.user_id | emp.department_id.manager_id.user_id
        Grant = self.env['kormi.access.grant'].sudo()
        grants = Grant.search([
            ('active', '=', True), ('employee_id', '!=', emp.id),
            '|', '|', ('can_approve_leave', '=', True), ('can_view_leave', '=', True),
            ('is_manager', '=', True),
        ])
        for grant in grants:
            if not grant.is_expired and grant._may_touch_employee(emp.id):
                users |= grant.user_id
        return users - self._employee_users(emp)

    @api.model
    def _notify_leave_request(self, leaves):
        if not self.env['kormi.config'].get_singleton().notify_leave_requests:
            return
        for leave in leaves.sudo():
            title = 'Time-off request: %s' % leave.employee_id.name
            self._push(self._leave_approvers(leave), 'leave_request', title,
                       self._leave_summary(leave), leave=leave,
                       can_act_for=lambda u: not u.share)

    @api.model
    def _notify_leave_decision(self, leave, new_state):
        if not self.env['kormi.config'].get_singleton().notify_leave_decisions:
            return
        leave = leave.sudo()
        title = {
            'validate': 'Time off approved',
            'validate1': 'Time off approved by your manager — waiting for final approval',
            'refuse': 'Time off refused',
        }.get(new_state)
        if not title:
            return
        self._push(self._employee_users(leave.employee_id), 'leave_decision', title,
                   self._leave_summary(leave), leave=leave)
        if new_state in ('validate', 'refuse'):
            # Someone decided: nobody else should still be offered the buttons.
            self.sudo().search([('leave_id', '=', leave.id), ('kind', '=', 'leave_request'),
                                ('can_act', '=', True)]).write({'can_act': False})

    # ── Holiday / mandatory-day reminders (computed, not stored) ────────────

    @api.model
    def _employee_tz(self, employee):
        name = employee.tz or employee.user_id.tz or employee.resource_calendar_id.tz or 'UTC'
        try:
            return pytz.timezone(name)
        except pytz.UnknownTimeZoneError:
            return pytz.utc

    @api.model
    def _working_weekdays(self, employee):
        cal = employee.resource_calendar_id or employee.company_id.resource_calendar_id
        days = {int(d) for d in cal.attendance_ids.mapped('dayofweek')} if cal else set()
        return days or {0, 1, 2, 3, 4}

    @api.model
    def _upcoming_days_off(self, employee, today, until):
        """[(key, kind, name, first_day, last_day)] starting within [today, until]."""
        employee = employee.sudo()
        tz = self._employee_tz(employee)
        cfg = self.env['kormi.config'].get_singleton()
        out = []
        if cfg.notify_holidays:
            Leaves = self.env['resource.calendar.leaves'].sudo()
            domain = [
                ('resource_id', '=', False),
                ('company_id', 'in', [False, employee.company_id.id]),
                ('calendar_id', 'in', [False, employee.resource_calendar_id.id]),
                ('date_to', '>=', datetime.combine(today, time.min) - timedelta(days=1)),
                ('date_from', '<=', datetime.combine(until, time.max) + timedelta(days=1)),
            ]
            if 'time_type' in Leaves._fields:
                domain.append(('time_type', '=', 'leave'))
            for rec in Leaves.search(domain, order='date_from'):
                first = pytz.utc.localize(rec.date_from).astimezone(tz).date()
                last = pytz.utc.localize(rec.date_to).astimezone(tz).date()
                if today <= first <= until:
                    out.append(('holiday-%d' % rec.id, 'holiday', rec.name, first, last))
        if cfg.notify_mandatory_days and 'hr.leave.mandatory.day' in self.env:
            Mandatory = self.env['hr.leave.mandatory.day'].sudo()
            for rec in Mandatory.search([
                ('company_id', '=', employee.company_id.id),
                ('start_date', '>=', today), ('start_date', '<=', until),
            ], order='start_date'):
                if ('resource_calendar_id' in rec._fields and rec.resource_calendar_id
                        and rec.resource_calendar_id != employee.resource_calendar_id):
                    continue
                fields_ = rec._fields
                if ('department_ids' in fields_ and rec.department_ids
                        and employee.department_id not in rec.department_ids):
                    continue
                if 'job_ids' in fields_ and rec.job_ids and employee.job_id not in rec.job_ids:
                    continue
                out.append(('mandatory-%d' % rec.id, 'mandatory_day', rec.name,
                            rec.start_date, rec.end_date))
        return sorted(out, key=lambda r: r[3])

    @api.model
    def _reminders_for(self, employee, today=None):
        """Upcoming days off with the moments the phone should remind."""
        employee = employee.sudo()
        cfg = self.env['kormi.config'].get_singleton()
        tz = self._employee_tz(employee)
        today = today or datetime.now(tz).date()
        until = today + timedelta(days=max(cfg.holiday_lookahead_days or 30, 1))
        workdays = self._working_weekdays(employee)
        off = self._upcoming_days_off(employee, today, until)
        off_days = {first + timedelta(days=k) for _, _, _, first, last in off
                    for k in range((last - first).days + 1)}

        def moment(day, hour):
            h = int(hour)
            m = int(round((hour - h) * 60))
            return tz.localize(datetime.combine(day, time(min(h, 23), min(m, 59))))

        result = []
        for key, kind, name, first, last in off:
            moments = []
            if cfg.holiday_notify_days_before:
                moments.append(('before', moment(first - timedelta(days=cfg.holiday_notify_days_before),
                                                 cfg.holiday_notify_hour)))
            if cfg.holiday_notify_last_workday:
                day = first - timedelta(days=1)
                for _ in range(14):
                    if day.weekday() in workdays and day not in off_days:
                        break
                    day -= timedelta(days=1)
                at = moment(day, cfg.holiday_last_workday_hour)
                if all(abs((at - m).total_seconds()) > 3600 for _, m in moments):
                    moments.append(('last_workday', at))
            span = first.strftime('%a %d %b') if first == last else '%s – %s' % (
                first.strftime('%a %d %b'), last.strftime('%a %d %b'))
            label = 'Public holiday' if kind == 'holiday' else 'Mandatory working day'
            result.append({
                'key': key,
                'kind': kind,
                'name': name,
                'date_from': first.isoformat(),
                'date_to': last.isoformat(),
                'days_until': (first - today).days,
                'title': '%s: %s' % (label, name),
                'body': span if kind == 'holiday' else '%s — time off cannot be taken' % span,
                'popup': (first - today).days <= (cfg.holiday_popup_days or 0),
                'remind_at': [{'id': '%s-%s' % (key, tag), 'at': at.isoformat()}
                              for tag, at in moments],
            })
        return result
