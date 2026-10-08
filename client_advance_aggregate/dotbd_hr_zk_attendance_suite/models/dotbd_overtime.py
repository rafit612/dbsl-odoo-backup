# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#
################################################################################
"""Hourly overtime: public-holiday rule, daily/weekly overlap, location rates.

Built on the Odoo 19 core overtime engine (``hr.attendance.overtime.ruleset``).
Core already knows "more than N hours a day / a week" and "on a non-working
day". This file adds what core lacks:

  * a timing type "On a public holiday";
  * a weekly rule that counts only the regular hours of normal working days,
    so a 5 x 10 h week gives 10 overtime hours and not 18;
  * an overtime type label (Overtime / Rest day / Holiday) on every line;
  * a work location on the attendance, taken from the punch device, and a
    rate table per location that replaces the rule's rate;
  * HR approvals that survive the recomputation core runs on every punch.
"""
from collections import defaultdict
from datetime import datetime, time, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare
from odoo.tools.intervals import Intervals

OT_TYPES = [
    ('overtime', 'Overtime'),
    ('rest_day', 'Rest-Day Overtime'),
    ('holiday', 'Holiday Overtime'),
]
OT_CODES = {'overtime': 'OT', 'rest_day': 'RDOT', 'holiday': 'HOT'}
HOLIDAY_TIMING = 'dotbd_public_holiday'


def _hours(delta):
    return delta.total_seconds() / 3600.0


class HrAttendanceOvertimeRule(models.Model):
    _inherit = 'hr.attendance.overtime.rule'

    timing_type = fields.Selection(
        selection_add=[(HOLIDAY_TIMING, "On a public holiday")],
        ondelete={HOLIDAY_TIMING: 'set default'})
    dotbd_regular_hours_only = fields.Boolean(
        string="Count regular hours only",
        help="Weekly rule only. Hours worked on a rest day or public holiday, "
             "and hours already above the daily limit, are not counted "
             "towards the weekly limit. This prevents the same hours being "
             "treated as overtime twice.")

    # ── helpers ──────────────────────────────────────────────────────────────
    @api.model
    def _dotbd_public_holiday_dates(self, leave_intervals):
        """Dates covered by a company-wide leave (no resource = public holiday)."""
        dates = set()
        for start, stop, leaves in leave_intervals or []:
            if getattr(leaves, '_name', None) != 'resource.calendar.leaves':
                continue
            if not any(not leave.resource_id for leave in leaves):
                continue
            last = stop.date()
            if stop.time() == time.min and stop > start:
                last -= timedelta(days=1)
            day = start.date()
            while day <= last:
                dates.add(day)
                day += timedelta(days=1)
        return dates

    def _dotbd_daily_cap(self):
        """Daily limit of the sibling "per day" rule, or None."""
        self.ensure_one()
        day_rules = self.ruleset_id.rule_ids.filtered(
            lambda r: r.base_off == 'quantity' and r.quantity_period == 'day'
            and not r.expected_hours_from_contract and r.expected_hours > 0)
        return min(day_rules.mapped('expected_hours')) if day_rules else None

    # ── public holiday timing type ───────────────────────────────────────────
    def _get_rules_intervals_by_timing_type(self, min_check_in, max_check_out,
                                            employees,
                                            schedules_intervals_by_employee):
        res = super()._get_rules_intervals_by_timing_type(
            min_check_in, max_check_out, employees,
            schedules_intervals_by_employee)
        if HOLIDAY_TIMING in self.mapped('timing_type'):
            Calendar = self.env['resource.calendar']
            holiday_intervals = {}
            for employee in employees:
                dates = self._dotbd_public_holiday_dates(
                    schedules_intervals_by_employee['leave'][employee])
                holiday_intervals[employee] = Intervals([
                    (datetime.combine(day, time.min),
                     datetime.combine(day, time.max), Calendar)
                    for day in sorted(dates)
                ], keep_distinct=True)
            res[HOLIDAY_TIMING] = holiday_intervals
        return res

    # ── weekly rule on regular hours only ────────────────────────────────────
    def _get_daterange_overtime_undertime_intervals_for_quantity_rule(
            self, start, stop, attendance_intervals, schedule):
        self.ensure_one()
        if not (self.dotbd_regular_hours_only
                and self.quantity_period == 'week'
                and not self.expected_hours_from_contract):
            return super()._get_daterange_overtime_undertime_intervals_for_quantity_rule(
                start, stop, attendance_intervals, schedule)

        Calendar = self.env['resource.calendar']
        period = Intervals([(start, stop, Calendar)])
        lunch = schedule['lunch'] - schedule['leave']
        holidays = self._dotbd_public_holiday_dates(schedule['leave'])
        work_dates = {w_start.date() for w_start, _w_stop, _rec in schedule['work']}
        cap = self._dotbd_daily_cap()

        # Net attendance pieces, one per calendar day, in time order.
        pieces = []
        for a_start, a_stop, attendance in attendance_intervals:
            net = (Intervals([(a_start, a_stop, Calendar)]) - lunch) & period
            for p_start, p_stop, _rec in net:
                while p_start.date() < p_stop.date():
                    midnight = datetime.combine(
                        p_start.date() + timedelta(days=1), time.min)
                    pieces.append((p_start, midnight, attendance))
                    p_start = midnight
                if p_stop > p_start:
                    pieces.append((p_start, p_stop, attendance))
        pieces.sort(key=lambda piece: piece[0])

        used_by_day = defaultdict(float)
        remaining = self.expected_hours
        overtime = defaultdict(list)
        total = 0.0
        for p_start, p_stop, attendance in pieces:
            day = p_start.date()
            if day in holidays or (work_dates and day not in work_dates):
                continue  # premium day: paid by its own rule, not counted here
            duration = _hours(p_stop - p_start)
            countable = duration
            if cap is not None:
                countable = max(0.0, min(duration, cap - used_by_day[day]))
                used_by_day[day] += duration
            if countable <= 0:
                continue
            if remaining - countable > -1e-6:
                remaining = max(0.0, remaining - countable)
                continue
            ot_start = p_start + timedelta(hours=remaining)
            ot_stop = p_start + timedelta(hours=countable)
            remaining = 0.0
            overtime[attendance].append((ot_start, ot_stop, self))
            total += _hours(ot_stop - ot_start)

        if float_compare(total, self.employer_tolerance, 5) != 1:
            return {}, {}
        return overtime, {}

    # ── type label + location rate on the generated lines ────────────────────
    def _dotbd_overtime_type(self):
        """Type of an overtime line produced by this combination of rules."""
        timing = self.filtered(lambda r: r.base_off == 'timing')
        if HOLIDAY_TIMING in timing.mapped('timing_type'):
            return 'holiday'
        if 'non_work_days' in timing.mapped('timing_type'):
            return 'rest_day'
        return 'overtime'

    def _generate_overtime_vals_v2(self, min_check_in, max_check_out,
                                   attendances,
                                   schedules_intervals_by_employee):
        vals_list = super()._generate_overtime_vals_v2(
            min_check_in, max_check_out, attendances,
            schedules_intervals_by_employee)
        attendance_by_key = {
            (att.employee_id.id, att.check_in): att for att in attendances}
        LocationRate = self.env['dotbd.location.rate'].sudo()
        for vals in vals_list:
            if vals.get('duration', 0.0) <= 0:
                continue  # undertime
            rules = self.browse(vals.get('rule_ids') or [])
            ot_type = rules._dotbd_overtime_type()
            attendance = attendance_by_key.get(
                (vals['employee_id'], vals['time_start']))
            location = attendance.dotbd_work_location_id if attendance else \
                self.env['hr.work.location']
            vals['dotbd_ot_type'] = ot_type
            vals['dotbd_work_location_id'] = location.id
            vals['dotbd_rule_rate'] = vals.get('amount_rate', 0.0)
            if not vals.get('amount_rate'):
                continue  # unpaid rule: a location never turns it into pay
            company = attendance.employee_id.company_id if attendance else \
                self.env.company
            rate = LocationRate._find(company, location, vals['date'])
            multiplier = rate._multiplier(ot_type) if rate else 0.0
            if multiplier:
                vals['amount_rate'] = multiplier
                vals['dotbd_location_rate_id'] = rate.id
        return vals_list


class HrAttendanceOvertimeLine(models.Model):
    _inherit = 'hr.attendance.overtime.line'

    dotbd_ot_type = fields.Selection(
        OT_TYPES, string='Overtime Type', index=True,
        help="Why these hours are overtime. Decides the payslip line.")
    dotbd_work_location_id = fields.Many2one(
        'hr.work.location', string='Work Location', index=True)
    dotbd_rule_rate = fields.Float(
        string='Rule Rate',
        help="Rate given by the overtime rules, before the location table.")
    dotbd_location_rate_id = fields.Many2one(
        'dotbd.location.rate', string='Location Rate Used',
        ondelete='set null')
    dotbd_approved_by = fields.Many2one(
        'res.users', string='Decided By', readonly=True)
    dotbd_approved_on = fields.Datetime(string='Decided On', readonly=True)

    def write(self, vals):
        if vals.get('status') in ('approved', 'refused') \
                and not self.env.context.get('dotbd_restore_overtime'):
            vals = dict(vals, dotbd_approved_by=self.env.user.id,
                        dotbd_approved_on=fields.Datetime.now())
        return super().write(vals)

    def action_dotbd_approve(self):
        self.write({'status': 'approved'})

    def action_dotbd_refuse(self):
        self.write({'status': 'refused'})


class DotbdLocationRate(models.Model):
    """Overtime multipliers, hourly rate and allowance for one work location."""
    _name = 'dotbd.location.rate'
    _description = 'Overtime Rates by Work Location'
    _inherit = ['mail.thread']
    _order = 'work_location_id, date_from desc, id desc'

    name = fields.Char(compute='_compute_name', store=True)
    work_location_id = fields.Many2one(
        'hr.work.location', string='Work Location', required=True,
        ondelete='cascade', tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(string='Effective From', tracking=True)
    date_to = fields.Date(string='Effective To', tracking=True)
    active = fields.Boolean(default=True, tracking=True)
    rate_overtime = fields.Float(
        string='Overtime ×', default=1.5, tracking=True,
        help="Multiplier for overtime on a normal working day. "
             "0 = use the rate of the overtime rule.")
    rate_rest_day = fields.Float(
        string='Rest Day ×', default=2.0, tracking=True,
        help="Multiplier for work on the employee's rest day. "
             "0 = use the rate of the overtime rule.")
    rate_holiday = fields.Float(
        string='Holiday ×', default=2.0, tracking=True,
        help="Multiplier for work on a public holiday. "
             "0 = use the rate of the overtime rule.")
    hourly_rate = fields.Monetary(
        string='Hourly Rate', tracking=True,
        help="Regular hourly rate at this location, for hourly-paid "
             "employees. 0 = use the employee's own hourly rate.")
    allowance_per_day = fields.Monetary(
        string='Allowance per Day', tracking=True,
        help="Fixed amount for each day worked at this location.")
    note = fields.Char(string='Note')

    @api.depends('work_location_id', 'date_from')
    def _compute_name(self):
        for rec in self:
            name = rec.work_location_id.name or ''
            if rec.date_from:
                name = '%s (%s)' % (name, rec.date_from)
            rec.name = name

    @api.constrains('date_from', 'date_to', 'work_location_id', 'company_id',
                    'active')
    def _check_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_to < rec.date_from:
                raise ValidationError(_(
                    "Location rate '%s': the end date is before the start "
                    "date.", rec.work_location_id.name))
            if not rec.active:
                continue
            others = self.search([
                ('id', '!=', rec.id),
                ('work_location_id', '=', rec.work_location_id.id),
                ('company_id', '=', rec.company_id.id),
            ])
            low, high = rec.date_from or fields.Date.to_date('1900-01-01'), \
                rec.date_to or fields.Date.to_date('2999-12-31')
            for other in others:
                o_low = other.date_from or fields.Date.to_date('1900-01-01')
                o_high = other.date_to or fields.Date.to_date('2999-12-31')
                if low <= o_high and o_low <= high:
                    raise ValidationError(_(
                        "Location '%s' already has rates for an overlapping "
                        "period. Close the old row with an end date first.",
                        rec.work_location_id.name))

    @api.constrains('rate_overtime', 'rate_rest_day', 'rate_holiday',
                    'hourly_rate', 'allowance_per_day')
    def _check_positive(self):
        for rec in self:
            if min(rec.rate_overtime, rec.rate_rest_day, rec.rate_holiday,
                   rec.hourly_rate, rec.allowance_per_day) < 0:
                raise ValidationError(_("Rates cannot be negative."))

    @api.model
    def _find(self, company, location, date):
        """Rate row for a location on a date, or an empty recordset."""
        if not location:
            return self.browse()
        date = fields.Date.to_date(date)
        return self.search([
            ('work_location_id', '=', location.id),
            ('company_id', '=', company.id),
            '|', ('date_from', '=', False), ('date_from', '<=', date),
            '|', ('date_to', '=', False), ('date_to', '>=', date),
        ], limit=1)

    def _multiplier(self, ot_type):
        self.ensure_one()
        return {
            'overtime': self.rate_overtime,
            'rest_day': self.rate_rest_day,
            'holiday': self.rate_holiday,
        }.get(ot_type, 0.0)

    def action_recalculate_overtime(self):
        """Apply the current rates to the overtime already recorded.

        HR decisions (approved / refused) are kept. Confirmed payslips are
        not touched: they hold their own copy of hours and rates.
        """
        Attendance = self.env['hr.attendance']
        for rec in self:
            domain = [('dotbd_work_location_id', '=', rec.work_location_id.id),
                      ('employee_id.company_id', '=', rec.company_id.id),
                      ('check_out', '!=', False)]
            if rec.date_from:
                domain.append(('date', '>=', rec.date_from))
            if rec.date_to:
                domain.append(('date', '<=', rec.date_to))
            attendances = Attendance.search(domain)
            if attendances:
                attendances._update_overtime()
            rec.message_post(body=_(
                "Overtime recalculated for %s attendance record(s).",
                len(attendances)))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Overtime recalculated"),
                'message': _("The current rates were applied. Recalculate "
                             "draft payslips to see the new amounts."),
                'type': 'success',
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }


class BiometricDeviceDetails(models.Model):
    _inherit = 'biometric.device.details'

    dotbd_work_location_id = fields.Many2one(
        'hr.work.location', string='Work Location',
        help="Punches on this device count as work at this location. "
             "Used to pick the overtime rates of the location.")


class ZkMachineAttendance(models.Model):
    _inherit = 'zk.machine.attendance'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.hr_attendance_id._dotbd_refresh_overtime_location()
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'hr_attendance_id' in vals or 'device_id' in vals:
            self.hr_attendance_id._dotbd_refresh_overtime_location()
        return res


class HrAttendance(models.Model):
    _inherit = 'hr.attendance'

    dotbd_work_location_id = fields.Many2one(
        'hr.work.location', string='Work Location',
        compute='_compute_dotbd_work_location_id', store=True, readonly=False,
        index=True,
        help="Where the employee worked. Taken from the punch device, else "
             "from the employee's work location. Can be corrected by hand.")

    @api.depends('employee_id', 'zk_punch_ids.device_id.dotbd_work_location_id')
    def _compute_dotbd_work_location_id(self):
        for attendance in self:
            location = attendance.zk_punch_ids.sudo().device_id.filtered(
                'dotbd_work_location_id')[:1].dotbd_work_location_id
            if not location and attendance.employee_id:
                location = attendance.employee_id.sudo().work_location_id
            attendance.dotbd_work_location_id = location

    def _dotbd_refresh_overtime_location(self):
        """Recompute overtime when the location found on the punch changed."""
        stale = self.env['hr.attendance']
        for attendance in self.filtered('check_out'):
            lines = attendance.sudo().linked_overtime_ids
            if lines and lines.dotbd_work_location_id != \
                    attendance.dotbd_work_location_id:
                stale |= attendance
        if stale:
            stale._update_overtime()

    def write(self, vals):
        res = super().write(vals)
        if 'dotbd_work_location_id' in vals and not any(
                key in vals for key in ('employee_id', 'check_in', 'check_out')):
            self.filtered('check_out')._update_overtime()
        return res

    def _update_overtime(self, attendance_domain=None):
        """Keep HR's decisions when core rebuilds the overtime lines.

        Core deletes and recreates every line of the week whenever one
        attendance of that week changes, which resets earlier approvals.
        A decision is restored when the rebuilt line is identical.
        """
        if not attendance_domain:
            attendance_domain = self._get_overtimes_to_update_domain()
        Line = self.env['hr.attendance.overtime.line'].sudo()

        def _key(line):
            return (line.employee_id.id, line.time_start, line.time_stop,
                    line.date, frozenset(line.rule_ids.ids),
                    round(line.duration, 2))

        decisions = {}
        for line in Line.search(attendance_domain):
            if line.status in ('approved', 'refused') \
                    or line.manual_duration != line.duration:
                decisions[_key(line)] = {
                    'status': line.status,
                    'manual_duration': line.manual_duration,
                    'dotbd_approved_by': line.dotbd_approved_by.id,
                    'dotbd_approved_on': line.dotbd_approved_on,
                }
        res = super()._update_overtime(attendance_domain)
        if decisions:
            for line in Line.search(attendance_domain):
                kept = decisions.get(_key(line))
                if kept and (line.status != kept['status']
                             or line.manual_duration != kept['manual_duration']):
                    line.with_context(dotbd_restore_overtime=True).write(kept)
        return res


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    def _dotbd_hour_breakdown(self, date_from, date_to):
        """Hours of the period split into regular and approved overtime.

        Single source for every payslip (DotBD Payroll and hr.payslip), so two
        payroll screens can never disagree. Returns ``(rows, pending_hours)``.
        Each row is a dict: date, hour_type (regular / overtime / rest_day /
        holiday), location, location_rate, hours, multiplier, allowance.

        Regular hours = worked hours minus every overtime hour found, whatever
        its status: overtime that is refused or still waiting is not paid as
        regular time either.
        """
        self.ensure_one()
        company = self.company_id or self.env.company
        attendances = self.env['hr.attendance'].sudo().search([
            ('employee_id', '=', self.id),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('check_out', '!=', False),
        ], order='check_in')
        Line = self.env['hr.attendance.overtime.line'].sudo()
        overtime_lines = Line.search([
            ('employee_id', '=', self.id),
            ('time_start', 'in', attendances.mapped('check_in')),
            ('duration', '>', 0),
        ])
        lines_by_start = defaultdict(lambda: Line.browse())
        for line in overtime_lines:
            lines_by_start[line.time_start] |= line

        LocationRate = self.env['dotbd.location.rate'].sudo()
        rows, pending, allowance_days = [], 0.0, set()
        for attendance in attendances:
            location = attendance.dotbd_work_location_id
            location_rate = LocationRate._find(
                company, location, attendance.date)
            att_lines = lines_by_start[attendance.check_in]
            regular = max(
                0.0, attendance.worked_hours - sum(att_lines.mapped('duration')))
            allowance = 0.0
            day_key = (attendance.date, location.id)
            if location_rate.allowance_per_day and day_key not in allowance_days:
                allowance_days.add(day_key)
                allowance = location_rate.allowance_per_day
            if regular > 0 or allowance:
                rows.append({
                    'date': attendance.date, 'hour_type': 'regular',
                    'location': location, 'location_rate': location_rate,
                    'hours': round(regular, 2), 'multiplier': 1.0,
                    'allowance': allowance,
                })
            for line in att_lines:
                if line.status == 'to_approve':
                    pending += line.manual_duration
                if line.status != 'approved' or line.manual_duration <= 0:
                    continue
                rows.append({
                    'date': line.date,
                    'hour_type': line.dotbd_ot_type or 'overtime',
                    'location': location, 'location_rate': location_rate,
                    'hours': round(line.manual_duration, 2),
                    'multiplier': line.amount_rate, 'allowance': 0.0,
                })
        return rows, round(pending, 2)
