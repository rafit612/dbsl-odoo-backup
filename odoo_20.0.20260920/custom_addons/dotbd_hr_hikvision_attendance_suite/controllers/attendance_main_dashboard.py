# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit
#
################################################################################
import calendar
from datetime import date, datetime, timedelta

import pytz

from odoo import http
from odoo.http import request


def _export_flag_key(uid):
    return f'attendance.export.running.{uid}'


class AttendanceMainDashboard(http.Controller):

    def _is_attendance_officer(self):
        """Return True if the current user has Officer or higher access."""
        env = request.env
        return (
            env.user.has_group('dotbd_hr_hikvision_attendance_suite.group_attendance_officer')
            or env.user.has_group('dotbd_hr_hikvision_attendance_suite.group_attendance_manager')
            or env.user.has_group('dotbd_hr_hikvision_attendance_suite.group_attendance_admin')
        )

    @http.route('/attendance/export/status', type='jsonrpc', auth='user')
    def get_export_status(self):
        """Return whether a report generation is currently running for this user."""
        uid = request.env.uid
        key = _export_flag_key(uid)
        val = request.env['ir.config_parameter'].sudo().get_str(key, '')
        if not val:
            return {'running': False}
        # Treat flags older than 30 minutes as stale (handles server crash/restart)
        try:
            ts = datetime.fromisoformat(val)
            if (datetime.now() - ts).total_seconds() > 1800:
                request.env['ir.config_parameter'].sudo().set_str(key, '')
                return {'running': False}
        except Exception:
            pass
        return {'running': True}

    @http.route('/attendance/main/dashboard/filters', type='jsonrpc', auth='user')
    def get_filters(self):
        """Return departments and employees for filter dropdowns."""
        if not self._is_attendance_officer():
            # Regular employees see no filter options — data is locked to themselves
            return {'departments': [], 'employees': []}

        departments = request.env['hr.department'].sudo().search_read(
            [], ['id', 'name'], order='name asc'
        )
        employees = request.env['hr.employee'].sudo().search_read(
            [('active', '=', True)],
            ['id', 'name', 'department_id', 'device_id_num', 'work_location_id'],
            order='name asc'
        )
        # Add "Others" entry if any active employee has no department assigned
        if any(not e['department_id'] for e in employees):
            departments.append({'id': -1, 'name': 'Others (No Department)'})

        # Devices — cascading filter (Device -> Department -> Employee). Each
        # device carries its own "Working Address" (biometric.device.details
        # .address_id), so the dropdown label already shows the device's
        # location without needing a separate hr.work.location concept.
        device_recs = request.env['biometric.device.details'].sudo().search(
            [], order='name asc')
        devices = []
        for d in device_recs:
            label = d.name
            if d.address_id:
                label = f"{d.name} — {d.address_id.name}"
            devices.append({'id': d.id, 'name': label})

        # Per-employee device history: which device(s) each employee has ever
        # punched at (used client-side to filter Department/Employee options
        # once a Device is picked). One grouped query, not one per employee.
        request.env.cr.execute("""
            SELECT DISTINCT employee_id, device_id
            FROM hikvision_machine_attendance
            WHERE device_id IS NOT NULL
        """)
        emp_device_map = {}
        for emp_id, dev_id in request.env.cr.fetchall():
            emp_device_map.setdefault(emp_id, []).append(dev_id)
        for e in employees:
            e['device_ids'] = emp_device_map.get(e['id'], [])

        # Odoo Work Location — a SEPARATE, independent filter alongside Device
        # (some users assign employees to a standard Odoo hr.work.location
        # instead of/as well as a biometric device; both are offered so users
        # can pick whichever matches how their company is set up).
        work_locations = []
        if 'hr.work.location' in request.env:
            work_locations = request.env['hr.work.location'].sudo().search_read(
                [], ['id', 'name'], order='name asc'
            )
        if any(not e.get('work_location_id') for e in employees):
            work_locations.append({'id': -1, 'name': 'Others (No Work Location)'})

        return {
            'departments': departments,
            'employees': employees,
            'devices': devices,
            'work_locations': work_locations,
        }

    @http.route('/attendance/main/dashboard/data', type='jsonrpc', auth='user')
    def get_dashboard_data(self, month, year, department_id=False, employee_id=False,
                            device_id=False, work_location_id=False):
        """Return today's summary counts and monthly attendance calendar matrix."""
        month = int(month)
        year = int(year)

        # Use the logged-in user's local timezone for "today" so the dashboard
        # never jumps to the next day for western-timezone users while they are
        # still in the previous local day (e.g. 10 PM Chicago = 3 AM UTC next day).
        _user_tz_name = request.env.user.tz or 'UTC'
        try:
            _user_tz = pytz.timezone(_user_tz_name)
            today = datetime.now(_user_tz).date()
        except Exception:
            today = date.today()

        # ── Access control: non-officers can only see their own data ──────────
        if not self._is_attendance_officer():
            own_employee = request.env['hr.employee'].sudo().search(
                [('user_id', '=', request.env.uid)], limit=1)
            if own_employee:
                employee_id = own_employee.id
            else:
                # No linked employee record — return empty data
                return {
                    'today': {
                        'total': 0, 'present': 0, 'absent': 0, 'on_leave': 0,
                        'late': 0, 'total_fine': 0.0, 'currency_symbol': '',
                        'late_enabled': False,
                    },
                    'days': [], 'month_name': '', 'calendar': [],
                }
            department_id = False  # ignore any dept filter passed by client
            device_id = False  # ignore any device filter passed by client
            work_location_id = False  # ignore any location filter passed by client

        # ── Penalty settings ───────────────────────────────────────────────────
        ICP = request.env['ir.config_parameter'].sudo()
        # Default 'True': the setting is ON out of the box, and the parameter
        # only exists once Settings has been saved at least once.
        enable_late_raw = ICP.get_str(
            'dotbd_hr_hikvision_attendance_suite.enable_late_penalties', 'True')
        enable_late = enable_late_raw in ('True', '1', 'true')

        # ── Weekend day configuration ──────────────────────────────────────────
        # Apply the Fri+Sat (Bangladesh) default only when the user has never
        # saved settings; once saved, an empty set means "no weekends, 7-day
        # work week" and must be respected.
        _day_codes = {0: 'mon', 1: 'tue', 2: 'wed', 3: 'thu', 4: 'fri', 5: 'sat', 6: 'sun'}
        weekend_days = set()
        for _num, _code in _day_codes.items():
            _val = ICP.get_str(f'dotbd_hr_hikvision_attendance_suite.weekend_{_code}', 'False')
            if _val in ('True', '1', 'true'):
                weekend_days.add(_num)
        # weekend_configured: True when ANY weekend param record exists in the DB,
        # meaning settings were saved at least once (even with all boxes unchecked).
        # Using search() instead of get_param() so existing installs work without
        # requiring the user to re-save settings after upgrading the module.
        weekend_configured = bool(
            ICP.search(
                [('key', '=', 'dotbd_hr_hikvision_attendance_suite.weekend_fri')], limit=1
            )
        )
        if not weekend_days and not weekend_configured:
            weekend_days = {4, 5}  # Default: Friday + Saturday (Bangladesh)

        currency_symbol = request.env.company.currency_id.symbol or ''

        # ── Today's holiday + upcoming holidays ───────────────────────────────
        today_holiday_name = ''
        upcoming_holidays = []
        all_holidays = request.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('date_to', '>=', datetime(today.year, today.month, today.day)),
        ], order='date_from asc', limit=30)
        for _h in all_holidays:
            _h_start = _h.date_from.date()
            _h_end = _h.date_to.date()
            if _h_start <= today <= _h_end:
                today_holiday_name = _h.name or 'Public Holiday'
            elif _h_start > today and len(upcoming_holidays) < 2:
                upcoming_holidays.append({
                    'name': _h.name or 'Public Holiday',
                    'date': _h_start.strftime('%b %d'),
                })

        # ── Resolve department filter ───────────────────────────────────────────
        # -1 is the sentinel for "Others (No Department)" — employees with no dept.
        dept_filter = None       # domain leaf for attendance/leave records
        emp_dept_filter = None   # domain leaf for hr.employee records
        if department_id:
            dept_id_int = int(department_id)
            if dept_id_int == -1:
                dept_filter = ('employee_id.department_id', '=', False)
                emp_dept_filter = ('department_id', '=', False)
            else:
                dept_filter = ('employee_id.department_id', '=', dept_id_int)
                emp_dept_filter = ('department_id', '=', dept_id_int)

        # ── Resolve device filter ────────────────────────────────────────────────
        # A device isn't a static employee attribute (unlike department), so
        # scoping is two-tier:
        #  1. loc_filter/emp_loc_filter — which employees have EVER punched at
        #     this device — narrows the employee/department dropdowns and
        #     which rows appear at all (reuses the existing dept_filter-shaped
        #     plumbing everywhere below, so no other section needs to change).
        #  2. device_allowed_keys — which (employee, date) pairs actually have
        #     a punch from THIS device on THAT day — so an employee who
        #     sometimes uses a different device isn't shown "present" there
        #     on days they didn't actually use this one.
        loc_filter = None        # domain leaf for attendance/leave records
        emp_loc_filter = None    # domain leaf for hr.employee records
        device_allowed_keys = None   # {(employee_id, date)} or None = no filter
        if device_id:
            device_id_int = int(device_id)
            request.env.cr.execute("""
                SELECT DISTINCT employee_id FROM hikvision_machine_attendance
                WHERE device_id = %s
            """, (device_id_int,))
            device_emp_ids = [r[0] for r in request.env.cr.fetchall()]
            loc_filter = ('employee_id', 'in', device_emp_ids)
            emp_loc_filter = ('id', 'in', device_emp_ids)

            _days_in_month_for_device = calendar.monthrange(year, month)[1]
            _range_start = min(today, date(year, month, 1))
            _range_end = max(today, date(year, month, _days_in_month_for_device))
            request.env.cr.execute("""
                SELECT employee_id, punching_time FROM hikvision_machine_attendance
                WHERE device_id = %s
                  AND punching_time >= %s AND punching_time <= %s
            """, (device_id_int,
                  datetime(_range_start.year, _range_start.month, _range_start.day),
                  datetime(_range_end.year, _range_end.month, _range_end.day, 23, 59, 59)))
            device_allowed_keys = set()
            for _emp_id, _punch_utc in request.env.cr.fetchall():
                _local = pytz.utc.localize(_punch_utc).astimezone(_user_tz)
                device_allowed_keys.add((_emp_id, _local.date()))

        # ── Resolve Odoo Work Location filter ───────────────────────────────────
        # Independent of Device — some companies assign employees to a
        # standard Odoo hr.work.location instead of (or as well as) a
        # biometric device. Both filters can be active at once (AND-ed).
        # -1 is the sentinel for "Others (No Work Location)".
        wl_filter = None        # domain leaf for attendance/leave records
        emp_wl_filter = None    # domain leaf for hr.employee records
        if work_location_id:
            wl_id_int = int(work_location_id)
            if wl_id_int == -1:
                wl_filter = ('employee_id.work_location_id', '=', False)
                emp_wl_filter = ('work_location_id', '=', False)
            else:
                wl_filter = ('employee_id.work_location_id', '=', wl_id_int)
                emp_wl_filter = ('work_location_id', '=', wl_id_int)

        # ── Build domain for summary view ──────────────────────────────────────
        domain = []
        if loc_filter:
            domain.append(loc_filter)
        if wl_filter:
            domain.append(wl_filter)
        if dept_filter:
            domain.append(dept_filter)
        if employee_id:
            domain.append(('employee_id', '=', int(employee_id)))

        # ── Today's summary counts ─────────────────────────────────────────────
        today_domain = domain + [('attendance_date', '=', today)]
        summary_recs = request.env['attendance.summary.analysis'].sudo().search(today_domain)

        total_employees = request.env['hr.employee'].sudo().search_count(
            [('active', '=', True)]
            + ([emp_loc_filter] if emp_loc_filter else [])
            + ([emp_wl_filter] if emp_wl_filter else [])
            + ([emp_dept_filter] if emp_dept_filter else [])
            + ([('id', '=', int(employee_id))] if employee_id else [])
        )
        if device_allowed_keys is not None:
            present = sum(1 for r in summary_recs if r.status == 'present'
                          and (r.employee_id.id, today) in device_allowed_keys)
        else:
            present = sum(1 for r in summary_recs if r.status == 'present')

        # ── Today's on-leave count (hr.leave, include pending approvals) ──────
        # The SQL view only contains present records so we query hr.leave directly.
        on_leave = 0
        if 'hr.leave' in request.env:
            today_leave_domain = [
                ('state', 'in', ['validate', 'validate1', 'confirm']),
                ('request_date_from', '<=', today),
                ('request_date_to', '>=', today),
            ]
            if loc_filter:
                today_leave_domain.append(loc_filter)
            if wl_filter:
                today_leave_domain.append(wl_filter)
            if dept_filter:
                today_leave_domain.append(dept_filter)
            if employee_id:
                today_leave_domain.append(('employee_id', '=', int(employee_id)))
            on_leave = request.env['hr.leave'].sudo().search_count(today_leave_domain)

        # ── Today's late & fine ────────────────────────────────────────────────
        late_today = 0
        total_fine_today = 0.0
        if enable_late:
            late_today_domain = [('date', '=', today)]
            if loc_filter:
                late_today_domain.append(loc_filter)
            if wl_filter:
                late_today_domain.append(wl_filter)
            if dept_filter:
                late_today_domain.append(dept_filter)
            if employee_id:
                late_today_domain.append(('employee_id', '=', int(employee_id)))
            late_today_recs = request.env['late.check.in'].sudo().search(
                late_today_domain)
            late_today = len(late_today_recs)
            total_fine_today = sum(r.penalty_amount for r in late_today_recs)

        absent = total_employees - present - on_leave

        # ── Monthly calendar data ──────────────────────────────────────────────
        days_in_month = calendar.monthrange(year, month)[1]
        month_domain = domain + [
            ('attendance_date', '>=', date(year, month, 1)),
            ('attendance_date', '<=', date(year, month, days_in_month)),
        ]
        month_recs = request.env['attendance.summary.analysis'].sudo().search(month_domain)

        # Index by (employee_id, local_date).
        # The SQL view's attendance_date is DATE(check_in) in UTC which is
        # wrong for users west of UTC — a 10 PM Chicago punch becomes the next
        # UTC day.  Re-key using the check_in_time converted to the user's
        # local timezone so the calendar cell matches the user's local date.
        rec_index = {}
        for r in month_recs:
            if r.check_in_time:
                local_ci = pytz.utc.localize(r.check_in_time).astimezone(_user_tz)
                local_date = local_ci.date()
            else:
                local_date = r.attendance_date
            rec_index[(r.employee_id.id, local_date)] = r

        # ── Monthly late lookup (from hr.attendance stored fields) ────────────
        # Querying hr.attendance directly (late_check_in, is_within_tolerance are
        # stored computed fields) keeps the dashboard consistent with the Excel
        # export which also uses the work-schedule comparison — not late.check.in
        # records that depend on a cron job. This fixes P/LT mismatches.
        late_set = set()  # {(employee_id, date)}
        if enable_late:
            max_limit = int(ICP.get_str(
                'dotbd_hr_hikvision_attendance_suite.maximum_minutes', default=240))
            month_start_dt = datetime(year, month, 1)
            month_end_dt = datetime(year, month, days_in_month, 23, 59, 59)
            att_late_domain = [
                ('check_in', '>=', month_start_dt),
                ('check_in', '<=', month_end_dt),
                ('late_check_in', '>', 0),
                ('is_within_tolerance', '=', False),
            ]
            if loc_filter:
                att_late_domain.append(loc_filter)
            if wl_filter:
                att_late_domain.append(wl_filter)
            if dept_filter:
                att_late_domain.append(dept_filter)
            if employee_id:
                att_late_domain.append(('employee_id', '=', int(employee_id)))
            late_atts = request.env['hr.attendance'].sudo().search(att_late_domain)
            for att in late_atts:
                if max_limit > 0 and att.late_check_in > max_limit:
                    continue
                # Use local date so late markers align with local calendar cells
                local_ci = pytz.utc.localize(att.check_in).astimezone(_user_tz)
                key = (att.employee_id.id, local_ci.date())
                # Only mark the day as late if this is the FIRST check-in of the day.
                # rec_index[key].check_in_time = earliest check_in (from SQL view).
                # A diff > 60 s means this is a re-entry (after lunch etc.) — skip it
                # so a second check-in never turns an on-time day into LT.
                day_rec = rec_index.get(key)
                if day_rec and day_rec.check_in_time:
                    diff = abs((att.check_in - day_rec.check_in_time).total_seconds())
                    if diff > 60:
                        continue
                late_set.add(key)

        # ── Monthly leave lookup ────────────────────────────────────────────────
        # Build {(employee_id, date): short_code} for all leave days in the month.
        # Includes validated, awaiting-second-approval, and pending-approval leaves
        # so that employees on leave are never shown as absent.
        # leave_map stores {(employee_id, date): {'code': str, 'name': str, 'desc': str}}
        # code  = short display code (CL, SL, etc.)
        # name  = full leave type name (Annual Leave, Sick Leave, etc.)
        # desc  = leave request reason/name (shown in popup)
        leave_map = {}
        if 'hr.leave' in request.env:
            month_leave_domain = [
                ('state', 'in', ['validate', 'validate1', 'confirm']),
                ('request_date_from', '<=', date(year, month, days_in_month)),
                ('request_date_to', '>=', date(year, month, 1)),
            ]
            if loc_filter:
                month_leave_domain.append(loc_filter)
            if wl_filter:
                month_leave_domain.append(wl_filter)
            if dept_filter:
                month_leave_domain.append(dept_filter)
            if employee_id:
                month_leave_domain.append(('employee_id', '=', int(employee_id)))
            month_leave_recs = request.env['hr.leave'].sudo().search(month_leave_domain)
            month_start = date(year, month, 1)
            month_end = date(year, month, days_in_month)
            for lr in month_leave_recs:
                ht = lr.work_entry_type_id
                code = (ht.leave_short_code if ht and ht.leave_short_code
                        else (ht.name[:2].upper() if ht else 'L'))
                leave_name = ht.name if ht else ''
                leave_desc = lr.name or ''
                lv_start = max(lr.request_date_from, month_start)
                lv_end = min(lr.request_date_to, month_end)
                d_iter = lv_start
                while d_iter <= lv_end:
                    key = (lr.employee_id.id, d_iter)
                    if key not in leave_map:
                        leave_map[key] = {
                            'code': code,
                            'name': leave_name,
                            'desc': leave_desc,
                        }
                    d_iter += timedelta(days=1)

        # Public holidays
        holiday_dates = set()
        public_holidays = request.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('date_from', '>=', datetime(year, month, 1)),
            ('date_to', '<=', datetime(year, month, days_in_month, 23, 59, 59)),
        ])
        for h in public_holidays:
            d = h.date_from.date()
            while d <= h.date_to.date():
                if d.month == month:
                    holiday_dates.add(d)
                d = date(d.year, d.month, d.day + 1) if d.day < days_in_month else date(d.year, d.month + 1, 1) if d.month < 12 else date(d.year + 1, 1, 1)

        # Mandatory days (Odoo hr.leave.mandatory.day): dates on which employees
        # MUST work even when the weekday is normally an off-day / weekend.
        # Scopable by company, department and working schedule — matches Odoo core.
        # A mandatory day overrides the normal off-day so absence counts as Absent.
        mandatory_rules = []  # [{dates:set, dept_ids:set, calendar_id:int|False, company_id:int}]
        if 'hr.leave.mandatory.day' in request.env:
            md_recs = request.env['hr.leave.mandatory.day'].sudo().search([
                ('start_date', '<=', date(year, month, days_in_month)),
                ('end_date', '>=', date(year, month, 1)),
            ])
            for md in md_recs:
                md_dates = set()
                dd = md.start_date
                while dd <= md.end_date:
                    if dd.year == year and dd.month == month:
                        md_dates.add(dd)
                    dd += timedelta(days=1)
                if md_dates:
                    mandatory_rules.append({
                        'dates': md_dates,
                        'dept_ids': set(md.department_ids.ids),
                        'calendar_id': md.resource_calendar_id.id or False,
                        'company_id': md.company_id.id,
                    })

        # Get employees
        emp_domain = [('active', '=', True)]
        if emp_loc_filter:
            emp_domain.append(emp_loc_filter)
        if emp_wl_filter:
            emp_domain.append(emp_wl_filter)
        if emp_dept_filter:
            emp_domain.append(emp_dept_filter)
        if employee_id:
            emp_domain.append(('id', '=', int(employee_id)))
        employees = request.env['hr.employee'].sudo().search(emp_domain, order='name asc')

        # Build calendar rows
        calendar_data = []
        days_list = list(range(1, days_in_month + 1))

        for emp in employees:
            cal = getattr(emp, 'resource_calendar_id', None) or getattr(emp.company_id, 'resource_calendar_id', None)
            # Effective OFF weekdays for this employee: personal working schedule
            # → company weekend policy (authoritative; empty = 7-day week) → default.
            _emp_off = emp._dotbd_weekend_weekdays(weekend_days, weekend_configured)
            # Mandatory dates that apply to THIS employee (scope: company → dept → calendar)
            _emp_mandatory = set()
            if mandatory_rules:
                _emp_dept = emp.department_id.id
                _emp_cal_id = cal.id if cal else False
                for mr in mandatory_rules:
                    if mr['company_id'] and mr['company_id'] != emp.company_id.id:
                        continue
                    if mr['dept_ids'] and _emp_dept not in mr['dept_ids']:
                        continue
                    if mr['calendar_id'] and mr['calendar_id'] != _emp_cal_id:
                        continue
                    _emp_mandatory |= mr['dates']
            row = {
                'employee_id': emp.id,
                'employee_name': emp.name,
                'job_title': emp.job_title or emp.job_id.name if emp.job_id else '',
                'device_id_num': emp.device_id_num or 'No ID',
                'avatar_url': f'/web/image/hr.employee/{emp.id}/image_128',
                'days': [],
                'summary': {'P': 0, 'A': 0, 'L': 0, 'W': 0, 'H': 0, 'LT': 0, 'Late': 0},
            }
            for day in days_list:
                d = date(year, month, day)
                weekday = d.weekday()  # 0=Mon, 6=Sun
                is_weekend = weekday in _emp_off
                # A mandatory day overrides a normal off-day: the employee is
                # expected to work, so it is NOT treated as weekend.
                if is_weekend and d in _emp_mandatory:
                    is_weekend = False
                is_holiday = d in holiday_dates
                is_future = d > today
                is_late_day = (emp.id, d) in late_set

                rec = rec_index.get((emp.id, d))
                # Device filter: a day is only "present via this device" if the
                # employee actually punched at THIS device that day — an
                # employee who occasionally uses another device is correctly
                # shown as not-present-here (falls through to Absent below)
                # rather than counted as present for every device.
                is_present_here = (
                    rec and rec.status == 'present'
                    and (device_allowed_keys is None
                         or (emp.id, d) in device_allowed_keys)
                )
                # Exceptional attendance: employee came in on a weekend or holiday —
                # show P/LT rather than W/H so the cell reflects actual presence.
                if is_present_here:
                    if is_late_day:
                        cell_class = 'o_cell_present_late'
                        cell_text = 'LT'
                        row['summary']['P'] += 1
                        row['summary']['LT'] += 1
                        row['summary']['Late'] += 1
                    else:
                        cell_class = 'o_cell_present'
                        cell_text = 'P'
                        row['summary']['P'] += 1
                elif is_holiday:
                    cell_class = 'o_cell_holiday'
                    cell_text = 'H'
                    row['summary']['H'] += 1
                elif is_weekend:
                    cell_class = 'o_cell_weekend'
                    cell_text = 'W'
                    row['summary']['W'] += 1
                elif is_future:
                    cell_class = 'o_cell_none'
                    cell_text = ''
                elif rec:
                    status = rec.status
                    if status == 'leave':
                        cell_class = 'o_cell_leave'
                        cell_text = 'L'
                        row['summary']['L'] += 1
                    else:
                        cell_class = 'o_cell_absent'
                        cell_text = 'A'
                        row['summary']['A'] += 1
                else:
                    # No attendance record — check if employee is on leave
                    leave_info = leave_map.get((emp.id, d))
                    if leave_info:
                        cell_class = 'o_cell_leave'
                        cell_text = leave_info['code']
                        row['summary']['L'] += 1
                    else:
                        cell_class = 'o_cell_absent'
                        cell_text = 'A'
                        row['summary']['A'] += 1

                # ── Popup detail data ──────────────────────────────────────
                check_in_str = ''
                check_out_str = ''
                worked_h = 0.0
                late_min = 0
                if rec and rec.check_in_time:
                    _local_ci = pytz.utc.localize(rec.check_in_time).astimezone(_user_tz)
                    check_in_str = _local_ci.strftime('%H:%M')
                    if rec.check_out_time:
                        _local_co = pytz.utc.localize(rec.check_out_time).astimezone(_user_tz)
                        check_out_str = _local_co.strftime('%H:%M')
                    worked_h = round(float(rec.worked_hours or 0), 2)
                    late_min = int(rec.late_minutes or 0)

                _leave_info = leave_map.get((emp.id, d)) or {}
                row['days'].append({
                    'day': day,
                    'day_name': d.strftime('%a'),
                    'cell_class': cell_class,
                    'cell_text': cell_text,
                    'is_weekend': is_weekend,
                    'is_today': d == today,
                    # Popup detail fields
                    'check_in': check_in_str,
                    'check_out': check_out_str,
                    'worked_hours': worked_h,
                    'late_minutes': late_min,
                    'leave_type': _leave_info.get('name', ''),
                    'leave_desc': _leave_info.get('desc', ''),
                })
            calendar_data.append(row)

        tolerance_minutes = int(ICP.get_str(
            'dotbd_hr_hikvision_attendance_suite.late_check_in_after', default=0))

        return {
            'today': {
                'total': total_employees,
                'present': present,
                'absent': absent,
                'on_leave': on_leave,
                'late': late_today,
                'total_fine': total_fine_today,
                'currency_symbol': currency_symbol,
                'late_enabled': enable_late,
            },
            'today_holiday': today_holiday_name,
            'upcoming_holidays': upcoming_holidays,
            'weekend_days': sorted(weekend_days),
            'days': days_list,
            'month_name': date(year, month, 1).strftime('%B %Y'),
            'calendar': calendar_data,
            'tolerance_minutes': tolerance_minutes,
            'roster': self._roster_kpis(today, dept_filter, employee_id, _user_tz, loc_filter, wl_filter),
            'review': self._review_kpi(dept_filter, employee_id, loc_filter, wl_filter),
        }

    def _review_kpi(self, dept_filter, employee_id, loc_filter=None, wl_filter=None):
        """Missing-Punch HR Review KPI: how many attendance records still need
        review. Returns {'enabled': False} when the feature is off so the client
        hides the card/button."""
        ICP = request.env['ir.config_parameter'].sudo()
        enabled = ICP.get_str(
            'dotbd_hr_hikvision_attendance_suite.enable_hr_review', 'False') in ('True', '1', 'true')
        if not enabled:
            return {'enabled': False}
        Att = request.env['hr.attendance'].sudo()
        if 'dotbd_needs_review' not in Att._fields:
            return {'enabled': False}
        dom = [('dotbd_needs_review', '=', True)]
        if employee_id:
            dom.append(('employee_id', '=', int(employee_id)))
        else:
            if loc_filter:
                dom.append(loc_filter)
            if wl_filter:
                dom.append(wl_filter)
            if dept_filter:
                dom.append(dept_filter)
        return {'enabled': True, 'pending': Att.search_count(dom)}

    def _roster_kpis(self, today, dept_filter, employee_id, user_tz, loc_filter=None, wl_filter=None):
        """Today's roster KPI counts for the dashboard 'Roster' row. Returns
        {'enabled': False} when the Roster feature is off, so the client hides
        the whole row. Never touches payroll."""
        ICP = request.env['ir.config_parameter'].sudo()
        enabled = ICP.get_str(
            'dotbd_hr_hikvision_attendance_suite.enable_roster', 'False') in ('True', '1', 'true')
        if not enabled or 'dotbd.roster.line' not in request.env:
            return {'enabled': False}

        Line = request.env['dotbd.roster.line'].sudo()
        Att = request.env['hr.attendance'].sudo()

        emp_leaf = []
        if employee_id:
            emp_leaf = [('employee_id', '=', int(employee_id))]
        else:
            if loc_filter:
                emp_leaf.append(loc_filter)  # ('employee_id', 'in', <device_emp_ids>)
            if wl_filter:
                emp_leaf.append(wl_filter)  # ('employee_id.work_location_id', '=', <id|False>)
            if dept_filter:
                emp_leaf.append(dept_filter)  # ('employee_id.department_id', '=', <id|False>)

        # Local day bounds → naive UTC (matches hr.attendance.check_in storage)
        day_start_local = user_tz.localize(datetime(today.year, today.month, today.day))
        day_end_local = day_start_local + timedelta(days=1)
        day_start = day_start_local.astimezone(pytz.UTC).replace(tzinfo=None)
        day_end = day_end_local.astimezone(pytz.UTC).replace(tzinfo=None)
        now_utc = datetime.utcnow()

        # Lines dated today (the roster for today)
        lines_today = Line.search([('date', '=', today)] + emp_leaf)
        rostered_ids = set(lines_today.mapped('employee_id').ids)
        rostered = len(rostered_ids)
        night = sum(1 for l in lines_today if l.crosses_midnight)
        flexible = sum(1 for l in lines_today if l.is_flexible)

        # On shift now — check today's + yesterday's (night roll-over) fixed
        # windows; flexible days have no window so they are not counted here.
        on_shift = 0
        span_lines = Line.search(
            [('date', 'in', [today, today - timedelta(days=1)])] + emp_leaf)
        for l in span_lines:
            if l.is_flexible:
                continue
            tz = pytz.timezone(l.employee_id.tz or getattr(user_tz, 'zone', 'UTC') or 'UTC')
            s, e = l._window_utc(tz)
            if s <= now_utc <= e:
                on_shift += 1

        # Present vs rostered — rostered employees who have punched in today
        present_ids = set()
        if rostered_ids:
            atts = Att.search([('employee_id', 'in', list(rostered_ids)),
                               ('check_in', '>=', day_start), ('check_in', '<', day_end)])
            present_ids = set(atts.mapped('employee_id').ids)
        present = len(present_ids)
        missing = rostered - present  # rostered but no punch yet

        # Off-schedule — punched in today but NOT rostered for today
        punched_today = set(Att.search(
            [('check_in', '>=', day_start), ('check_in', '<', day_end)] + emp_leaf
        ).mapped('employee_id').ids)
        off_schedule = len(punched_today - rostered_ids)

        return {
            'enabled': True,
            'rostered': rostered,
            'on_shift': on_shift,
            'present': present,
            'missing': missing,
            'off_schedule': off_schedule,
            'night': night,
            'flexible': flexible,
        }
