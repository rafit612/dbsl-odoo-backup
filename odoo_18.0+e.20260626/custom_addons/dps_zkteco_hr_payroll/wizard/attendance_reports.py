# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from datetime import datetime, timedelta
import base64
import io
import pytz
import math
from dateutil.relativedelta import relativedelta
from odoo.tools import DEFAULT_SERVER_DATETIME_FORMAT
from pytz import timezone, UTC
import xlsxwriter
from collections import defaultdict
from types import SimpleNamespace
from odoo.exceptions import UserError, ValidationError


class EmployeeAttendanceReports(models.TransientModel):
    _name = 'employee.attendance.reports'
    _description = 'Employee Attendance Reports'

    report_type = fields.Selection([
        ('attendance_report', 'Attendance Report'),
        ('absence_report', 'Absence Report'),
        ('daily_summary_report', 'Daily Summary Report'),
        ('calculate_attendance_difference', 'Calculate Attendance Difference'),
    ], string="Report Type", default='attendance_report', required=True)

    employee_ids = fields.Many2many('hr.employee', string='Employee')
    start_date = fields.Date(string="Start Date", required=True)
    end_date = fields.Date(string="End Date", required=True)
    report_file_store = fields.Binary('File', readonly=True)
    report_file_name = fields.Char('Filename', readonly=True)

    def _unique_sheet_name(self, used_names, base_name):
        """xlsxwriter sheet names are unique case-insensitively and capped
        at 31 chars. Two employees can share a display name (duplicate
        records, or genuinely two people with the same name), which would
        otherwise crash report generation with DuplicateWorksheetName.
        """
        base = (base_name or 'Employee')[:31]
        name = base
        suffix = 1
        while name.lower() in used_names:
            suffix += 1
            tag = f' ({suffix})'
            name = base[:31 - len(tag)] + tag
        used_names.add(name.lower())
        return name

    def _get_employee_schedule_info(self, emp, start_date, end_date):
        """Return (working_weekdays, public_holidays) for an employee.

        working_weekdays : set of int (0=Mon … 6=Sun) from the employee's
                           resource.calendar.  If no calendar is assigned,
                           returns all 7 days so nothing is silently hidden.

        public_holidays  : dict {date: name} — company-wide leaves
                           (resource_id=False) on the employee's calendar
                           that overlap the requested date range.
        """
        calendar = emp.resource_calendar_id
        if calendar and calendar.attendance_ids:
            working_weekdays = {int(a.dayofweek) for a in calendar.attendance_ids}
        else:
            working_weekdays = set(range(7))

        public_holidays = {}
        if calendar:
            start_dt = datetime.combine(start_date, datetime.min.time())
            end_dt   = datetime.combine(end_date,   datetime.max.time())
            leaves   = self.env['resource.calendar.leaves'].search([
                ('calendar_id', '=', calendar.id),
                ('resource_id', '=', False),
                ('date_from',   '<=', end_dt),
                ('date_to',     '>=', start_dt),
            ])
            for lv in leaves:
                cur = lv.date_from.date()
                end = lv.date_to.date()
                while cur <= end:
                    if cur not in public_holidays:
                        public_holidays[cur] = lv.name or 'Public Holiday'
                    cur += timedelta(days=1)

        return working_weekdays, public_holidays

    def float_to_time_str(self, hours_float):
        total_minutes = int(round(hours_float * 60))
        h, m = divmod(total_minutes, 60)
        return f"{h:02d}:{m:02d}"

    def _attendance_lines_from_hr_attendance(self, employee, start_date, end_date):
        """Attendance lines sourced from ``hr.attendance`` — the official
        record that Calculate/Recalculate produces. Every report should
        agree with whatever Calculate actually computed (including the
        duplicate-punch debounce and stale-open-attendance auto-close
        applied there), instead of re-deriving its own pairing from raw
        device logs. A day/employee not yet Calculated simply has no
        ``hr.attendance`` record and shows as Absent here — that's correct,
        since nothing was actually calculated for it.

        Multi-shift installs store the day's individual punches on
        ``multiple_checkin_ids``; single-shift installs don't use that
        sub-model, so the attendance record itself is the one punch.
        """
        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.max.time())

        attendances = self.env['hr.attendance'].search([
            ('employee_id', '=', employee.id),
            ('check_in', '>=', start_dt),
            ('check_in', '<=', end_dt),
        ], order='check_in asc')

        lines = []
        for att in attendances:
            for punch in (att.multiple_checkin_ids or [att]):
                val_ot = getattr(punch, 'validated_overtime_hours', False)
                if not val_ot:
                    val_ot = getattr(punch, 'overtime_hours', False)

                lines.append(SimpleNamespace(
                    check_in=punch.check_in,
                    check_out=punch.check_out,
                    worked_hours=getattr(punch, 'worked_hours', 0.0) or 0.0,
                    shortfall=getattr(punch, 'shortfall', 0.0) or 0.0,
                    break_time=getattr(punch, 'break_time', 0.0) or 0.0,
                    validated_overtime_hours=float(val_ot) if val_ot else 0.0,
                ))

        return lines

    def generate_report(self):
        for rec in self:
            employee_ids = rec.employee_ids or self.env['hr.employee'].search([])

            # ===============================================================
            # Attendance Report
            # ===============================================================
            if rec.report_type == 'attendance_report':
                output = io.BytesIO()
                workbook = xlsxwriter.Workbook(output, {'in_memory': True})
                used_sheet_names = set()

                # Define styles
                header_format = workbook.add_format({
                    'bold': True, 'bg_color': '#DCE6F1',
                    'border': 1, 'align': 'center'
                })
                cell_format = workbook.add_format({'border': 1, 'align': 'center'})
                date_format = workbook.add_format({
                    'border': 1, 'num_format': 'yyyy-mm-dd', 'align': 'center'
                })
                total_format = workbook.add_format({
                    'bold': True, 'bg_color': '#FFF2CC', 'border': 1, 'align': 'center'
                })
                present_status_fmt = workbook.add_format({'border': 1, 'align': 'center', 'bg_color': '#D4EDDA'})
                absent_status_fmt = workbook.add_format({'border': 1, 'align': 'center', 'bg_color': '#F8D7DA'})
                missing_status_fmt = workbook.add_format({'border': 1, 'align': 'center', 'bg_color': '#FCE4D6'})
                status_fmt_map = {
                    'Present': present_status_fmt,
                    'Absent': absent_status_fmt,
                    'Missing Check-out': missing_status_fmt,
                }

                # Full date range so days with no/partial punches still show up
                rep_start_date = fields.Date.from_string(rec.start_date)
                rep_end_date = fields.Date.from_string(rec.end_date)
                date_range = [rep_start_date + timedelta(days=i)
                              for i in range((rep_end_date - rep_start_date).days + 1)]

                # Iterate over employees
                for emp in employee_ids:
                    sheet_name = self._unique_sheet_name(used_sheet_names, emp.name)
                    worksheet = workbook.add_worksheet(sheet_name)

                    # Write headers
                    headers = [
                        'Sr No', 'Date', 'Employee Name', 'Barcode',
                        'Check In', 'Check Out', 'Worked Hours',
                        'Shortfall', 'Break Time', 'Overtime Hours', 'Status'
                    ]
                    for col, header in enumerate(headers):
                        worksheet.write(0, col, header, header_format)

                    working_weekdays, public_holidays = rec._get_employee_schedule_info(
                        emp, rep_start_date, rep_end_date
                    )

                    # Fetch attendance lines from hr.attendance (see
                    # _attendance_lines_from_hr_attendance), grouped per day
                    # so every day in the range is represented even when
                    # there's no attendance record at all for that day.
                    attendances = rec._attendance_lines_from_hr_attendance(
                        emp, rec.start_date, rec.end_date
                    )
                    lines_by_date = defaultdict(list)
                    for att in attendances:
                        lines_by_date[att.check_in.date()].append(att)

                    # Fill data
                    row = 1
                    idx = 1
                    total_worked = total_shortfall = total_break = total_overtime = 0.0

                    for day in date_range:
                        day_lines = lines_by_date.get(day, [])

                        if not day_lines:
                            # Non-working day (weekend) — skip entirely
                            if day.weekday() not in working_weekdays:
                                continue

                            # Public holiday — show with name, not as Absent
                            if day in public_holidays:
                                holiday_fmt = workbook.add_format({
                                    'border': 1, 'align': 'center',
                                    'bg_color': '#FFF2CC', 'italic': True,
                                })
                                holiday_date_fmt = workbook.add_format({
                                    'border': 1, 'num_format': 'yyyy-mm-dd',
                                    'align': 'center', 'bg_color': '#FFF2CC', 'italic': True,
                                })
                                label = f"Public Holiday: {public_holidays[day]}"
                                worksheet.write(row, 0, idx, holiday_fmt)
                                worksheet.write(row, 1, day, holiday_date_fmt)
                                worksheet.write(row, 2, emp.name or '', holiday_fmt)
                                worksheet.write(row, 3, emp.barcode or '', holiday_fmt)
                                for col in range(4, 10):
                                    worksheet.write(row, col, '', holiday_fmt)
                                worksheet.write(row, 10, label, holiday_fmt)
                                idx += 1
                                row += 1
                                continue

                            # Working day with no attendance -> Absent
                            worksheet.write(row, 0, idx, absent_status_fmt)
                            worksheet.write(row, 1, day, date_format)
                            worksheet.write(row, 2, emp.name or '', absent_status_fmt)
                            worksheet.write(row, 3, emp.barcode or '', absent_status_fmt)
                            worksheet.write(row, 4, '', absent_status_fmt)
                            worksheet.write(row, 5, '', absent_status_fmt)
                            worksheet.write(row, 6, self.float_to_time_str(0.0), absent_status_fmt)
                            worksheet.write(row, 7, self.float_to_time_str(0.0), absent_status_fmt)
                            worksheet.write(row, 8, self.float_to_time_str(0.0), absent_status_fmt)
                            worksheet.write(row, 9, self.float_to_time_str(0.0), absent_status_fmt)
                            worksheet.write(row, 10, 'Absent', absent_status_fmt)
                            idx += 1
                            row += 1
                            continue

                        date_start_row = row

                        for att in day_lines:
                            check_in = att.check_in or ''
                            check_out = att.check_out or ''
                            worked_hours = att.worked_hours or 0.0
                            shortfall = getattr(att, 'shortfall', 0.0) or 0.0
                            break_time = getattr(att, 'break_time', 0.0) or 0.0
                            overtime_hours = getattr(att, 'validated_overtime_hours', 0.0) or 0.0
                            if overtime_hours <= 0:
                                overtime_hours = 0.0

                            total_worked += worked_hours
                            total_shortfall += shortfall
                            total_break += break_time
                            total_overtime += overtime_hours

                            status = 'Present' if check_in and check_out else 'Missing Check-out'
                            fmt = status_fmt_map.get(status, cell_format)

                            # Write data row
                            worksheet.write(row, 0, idx, fmt)
                            worksheet.write(row, 1, check_in.date() if check_in else day, date_format)
                            worksheet.write(row, 2, emp.name or '', fmt)
                            worksheet.write(row, 3, emp.barcode or '', fmt)
                            worksheet.write(row, 4, str(check_in) if check_in else '', fmt)
                            worksheet.write(row, 5, str(check_out) if check_out else '', fmt)
                            worksheet.write(row, 6, self.float_to_time_str(worked_hours), fmt)
                            worksheet.write(row, 7, self.float_to_time_str(shortfall), fmt)
                            worksheet.write(row, 8, self.float_to_time_str(break_time), fmt)
                            worksheet.write(row, 9, self.float_to_time_str(overtime_hours), fmt)
                            worksheet.write(row, 10, status, fmt)
                            idx += 1
                            row += 1

                        # Group same-day rows: merge the Date cell across
                        # this day's rows so multiple check-in/out lines for
                        # one date read as one day-group, not separate days.
                        if len(day_lines) > 1:
                            worksheet.merge_range(date_start_row, 1, row - 1, 1, day, date_format)

                    # Write totals row
                    if row > 1:
                        worksheet.write(row, 5, 'Total', total_format)
                        worksheet.write(row, 6, self.float_to_time_str(total_worked), total_format)
                        worksheet.write(row, 7, self.float_to_time_str(total_shortfall), total_format)
                        worksheet.write(row, 8, self.float_to_time_str(total_break), total_format)
                        worksheet.write(row, 9, self.float_to_time_str(total_overtime), total_format)

                    # Adjust column widths
                    worksheet.set_column('A:K', 18)

                workbook.close()

                # Prepare binary output
                output.seek(0)
                file_data = base64.b64encode(output.read())
                filename = f"Employee_Attendance_Report_{fields.Date.today()}.xlsx"

                rec.write({
                    'report_file_store': file_data,
                    'report_file_name': filename
                })

                # Return file download action
                return {
                    'type': 'ir.actions.act_url',
                    'url': f'/web/content/?model={rec._name}&id={rec.id}&field=report_file_store&filename_field=report_file_name&download=true',
                    'target': 'self',
                }

            # ===============================================================
            # Absence Report
            # ===============================================================
            elif rec.report_type == 'absence_report':
                output = io.BytesIO()
                workbook = xlsxwriter.Workbook(output, {'in_memory': True})
                used_sheet_names = set()

                # Define styles
                header_format = workbook.add_format({
                    'bold': True, 'bg_color': '#F4B084',
                    'border': 1, 'align': 'center'
                })
                cell_format = workbook.add_format({'border': 1, 'align': 'center'})
                absent_fmt = workbook.add_format({
                    'border': 1, 'align': 'center', 'bg_color': '#F8D7DA'
                })
                holiday_fmt = workbook.add_format({
                    'border': 1, 'align': 'center', 'bg_color': '#FFF2CC', 'italic': True
                })
                date_format = workbook.add_format({
                    'border': 1, 'num_format': 'yyyy-mm-dd', 'align': 'center'
                })
                date_absent_fmt = workbook.add_format({
                    'border': 1, 'num_format': 'yyyy-mm-dd', 'align': 'center', 'bg_color': '#F8D7DA'
                })
                date_holiday_fmt = workbook.add_format({
                    'border': 1, 'num_format': 'yyyy-mm-dd', 'align': 'center',
                    'bg_color': '#FFF2CC', 'italic': True
                })
                total_format = workbook.add_format({
                    'bold': True, 'bg_color': '#FFF2CC',
                    'border': 1, 'align': 'center'
                })

                # Prepare date range
                start_date = fields.Date.from_string(rec.start_date)
                end_date = fields.Date.from_string(rec.end_date)
                date_range = [start_date + timedelta(days=i)
                              for i in range((end_date - start_date).days + 1)]

                # Employees
                employee_ids = rec.employee_ids or self.env['hr.employee'].search([])

                for emp in employee_ids:
                    # Create a new worksheet for each employee
                    sheet_name = self._unique_sheet_name(used_sheet_names, emp.name)
                    worksheet = workbook.add_worksheet(sheet_name)

                    # Write headers
                    headers = ['Sr No', 'Employee Name', 'Barcode', 'Date', 'Day', 'Reason']
                    for col, header in enumerate(headers):
                        worksheet.write(0, col, header, header_format)

                    working_weekdays, public_holidays = rec._get_employee_schedule_info(
                        emp, start_date, end_date
                    )

                    row = 1
                    sr_no = 1
                    total_absent = 0
                    total_holidays = 0

                    for date in date_range:
                        # Skip non-working days for this employee's schedule
                        if date.weekday() not in working_weekdays:
                            continue

                        # Public holiday on a working day — show with name, don't count as absent
                        if date in public_holidays:
                            holiday_name = public_holidays[date]
                            worksheet.write(row, 0, sr_no, holiday_fmt)
                            worksheet.write(row, 1, emp.name or '', holiday_fmt)
                            worksheet.write(row, 2, emp.barcode or '', holiday_fmt)
                            worksheet.write(row, 3, date, date_holiday_fmt)
                            worksheet.write(row, 4, date.strftime('%A'), holiday_fmt)
                            worksheet.write(row, 5, f'Public Holiday: {holiday_name}', holiday_fmt)
                            sr_no += 1
                            total_holidays += 1
                            row += 1
                            continue

                        # Check if attendance exists for that working day
                        attendance = self.env['hr.attendance'].search([
                            ('employee_id', '=', emp.id),
                            ('check_in', '>=', datetime.combine(date, datetime.min.time())),
                            ('check_in', '<=', datetime.combine(date, datetime.max.time())),
                        ], limit=1)

                        # No attendance on a working, non-holiday day => Absent
                        if not attendance:
                            worksheet.write(row, 0, sr_no, absent_fmt)
                            worksheet.write(row, 1, emp.name or '', absent_fmt)
                            worksheet.write(row, 2, emp.barcode or '', absent_fmt)
                            worksheet.write(row, 3, date, date_absent_fmt)
                            worksheet.write(row, 4, date.strftime('%A'), absent_fmt)
                            worksheet.write(row, 5, 'Absent', absent_fmt)
                            sr_no += 1
                            total_absent += 1
                            row += 1

                    # Totals row for that employee
                    if total_holidays > 0:
                        worksheet.write(row, 4, 'Total Public Holidays', total_format)
                        worksheet.write(row, 5, total_holidays, total_format)
                        row += 1
                    if total_absent > 0:
                        worksheet.write(row, 4, 'Total Absent Days', total_format)
                        worksheet.write(row, 5, total_absent, total_format)

                    worksheet.set_column('A:F', 22)

                # Finalize workbook
                workbook.close()

                # Prepare binary output
                output.seek(0)
                file_data = base64.b64encode(output.read())
                filename = f"Employee_Absence_Report_{fields.Date.today()}.xlsx"

                rec.write({
                    'report_file_store': file_data,
                    'report_file_name': filename
                })

                # Return file download action
                return {
                    'type': 'ir.actions.act_url',
                    'url': f'/web/content/?model={rec._name}&id={rec.id}&field=report_file_store&filename_field=report_file_name&download=true',
                    'target': 'self',
                }

            # ===============================================================
            # Daily Summary
            # ===============================================================
            elif rec.report_type == 'daily_summary_report':
                output = io.BytesIO()
                workbook = xlsxwriter.Workbook(output, {'in_memory': True})
                used_sheet_names = set()

                # Define formats
                header_format = workbook.add_format({
                    'bold': True, 'bg_color': '#A9D08E',
                    'border': 1, 'align': 'center'
                })
                cell_format = workbook.add_format({'border': 1, 'align': 'center'})
                date_time_format = workbook.add_format({
                    'border': 1, 'num_format': 'yyyy-mm-dd hh:mm:ss', 'align': 'center'
                })
                date_format = workbook.add_format({
                    'border': 1, 'num_format': 'yyyy-mm-dd', 'align': 'center'
                })

                # Prepare employees and date range
                employee_ids = rec.employee_ids or self.env['hr.employee'].search([])
                start_date = fields.Date.from_string(rec.start_date)
                end_date = fields.Date.from_string(rec.end_date)
                start_dt = datetime.combine(start_date, datetime.min.time())
                end_dt = datetime.combine(end_date, datetime.max.time())

                # Full date range so days with no punches still show up
                date_range = [start_date + timedelta(days=i)
                              for i in range((end_date - start_date).days + 1)]

                # Absent / holiday cell formats for daily summary
                ds_absent_fmt = workbook.add_format({
                    'border': 1, 'align': 'center', 'bg_color': '#F8D7DA'
                })
                ds_holiday_fmt = workbook.add_format({
                    'border': 1, 'align': 'center', 'bg_color': '#FFF2CC', 'italic': True
                })
                ds_date_absent_fmt = workbook.add_format({
                    'border': 1, 'num_format': 'yyyy-mm-dd',
                    'align': 'center', 'bg_color': '#F8D7DA'
                })
                ds_date_holiday_fmt = workbook.add_format({
                    'border': 1, 'num_format': 'yyyy-mm-dd',
                    'align': 'center', 'bg_color': '#FFF2CC', 'italic': True
                })

                # Iterate per employee
                for emp in employee_ids:
                    sheet_name = self._unique_sheet_name(used_sheet_names, emp.name)
                    worksheet = workbook.add_worksheet(sheet_name)

                    # Write header row
                    headers = [
                        'Sr No', 'Employee Name', 'Barcode',
                        'Date', 'Day', 'Punch Time',
                        'Device', 'ZKTeco User ID',
                        'Status', 'Status Number'
                    ]
                    for col, header in enumerate(headers):
                        worksheet.write(0, col, header, header_format)

                    working_weekdays, public_holidays = rec._get_employee_schedule_info(
                        emp, start_date, end_date
                    )

                    # Fetch logs from zkteco.device.logs
                    logs = self.env['zkteco.device.logs'].search([
                        ('employee_id', '=', emp.id),
                        ('user_punch_time', '>=', start_dt),
                        ('user_punch_time', '<=', end_dt),
                    ], order='user_punch_time asc')

                    logs_by_date = defaultdict(list)
                    for log in logs:
                        if log.user_punch_time:
                            logs_by_date[log.user_punch_time.date()].append(log)

                    row = 1
                    sr_no = 1

                    for day in date_range:
                        day_logs = logs_by_date.get(day, [])

                        if not day_logs:
                            # Non-working day — skip entirely
                            if day.weekday() not in working_weekdays:
                                continue

                            # Public holiday on a working day — show with name
                            if day in public_holidays:
                                label = f"Public Holiday: {public_holidays[day]}"
                                worksheet.write(row, 0, sr_no, ds_holiday_fmt)
                                worksheet.write(row, 1, emp.name or '', ds_holiday_fmt)
                                worksheet.write(row, 2, emp.barcode or '', ds_holiday_fmt)
                                worksheet.write(row, 3, day, ds_date_holiday_fmt)
                                worksheet.write(row, 4, day.strftime('%A'), ds_holiday_fmt)
                                for col in range(5, 9):
                                    worksheet.write(row, col, '', ds_holiday_fmt)
                                worksheet.write(row, 8, label, ds_holiday_fmt)
                                worksheet.write(row, 9, '', ds_holiday_fmt)
                                sr_no += 1
                                row += 1
                                continue

                            # Working day, no device logs -> Absent
                            worksheet.write(row, 0, sr_no, ds_absent_fmt)
                            worksheet.write(row, 1, emp.name or '', ds_absent_fmt)
                            worksheet.write(row, 2, emp.barcode or '', ds_absent_fmt)
                            worksheet.write(row, 3, day, ds_date_absent_fmt)
                            worksheet.write(row, 4, day.strftime('%A'), ds_absent_fmt)
                            worksheet.write(row, 5, '', ds_absent_fmt)
                            worksheet.write(row, 6, '', ds_absent_fmt)
                            worksheet.write(row, 7, '', ds_absent_fmt)
                            worksheet.write(row, 8, 'Absent', ds_absent_fmt)
                            worksheet.write(row, 9, '', ds_absent_fmt)
                            sr_no += 1
                            row += 1
                            continue

                        date_start_row = row

                        for log in day_logs:
                            punch_time = log.user_punch_time
                            date_val = punch_time.date() if punch_time else day
                            day_name = punch_time.strftime('%A') if punch_time else day.strftime('%A')

                            # Get status and numeric value safely
                            status = dict(log._fields['status'].selection).get(log.status, '') if log.status else ''
                            status_number = getattr(log, 'status_number', '')

                            worksheet.write(row, 0, sr_no, cell_format)
                            worksheet.write(row, 1, emp.name or '', cell_format)
                            worksheet.write(row, 2, emp.barcode or '', cell_format)
                            worksheet.write(row, 3, date_val, date_format)
                            worksheet.write(row, 4, day_name, cell_format)
                            worksheet.write(row, 5, punch_time, date_time_format)
                            worksheet.write(row, 6, getattr(log.device_id, 'name', ''), cell_format)
                            worksheet.write(row, 7, getattr(log, 'zketco_duser_id', ''), cell_format)
                            worksheet.write(row, 8, status, cell_format)
                            worksheet.write(row, 9, status_number, cell_format)

                            sr_no += 1
                            row += 1

                        # Group same-day punches: merge the Date/Day cells
                        # across this day's rows so multiple punches read as
                        # one day-group instead of repeating the date.
                        if len(day_logs) > 1:
                            worksheet.merge_range(date_start_row, 3, row - 1, 3, day, date_format)
                            worksheet.merge_range(date_start_row, 4, row - 1, 4, day.strftime('%A'), cell_format)

                    worksheet.set_column('A:J', 20)

                workbook.close()

                # Prepare binary output
                output.seek(0)
                file_data = base64.b64encode(output.read())
                filename = f"Employee_Daily_Summary_Report_{fields.Date.today()}.xlsx"

                rec.write({
                    'report_file_store': file_data,
                    'report_file_name': filename
                })

                # Return file download action
                return {
                    'type': 'ir.actions.act_url',
                    'url': f'/web/content/?model={rec._name}&id={rec.id}&field=report_file_store&filename_field=report_file_name&download=true',
                    'target': 'self',
                }

            # ===============================================================
            # Attendance Difference (Placeholders)
            # ===============================================================
            elif rec.report_type == 'calculate_attendance_difference':
                output = io.BytesIO()
                workbook = xlsxwriter.Workbook(output, {'in_memory': True})
                used_sheet_names = set()

                header_format = workbook.add_format({
                    'bold': True, 'bg_color': '#BDD7EE', 'border': 1, 'align': 'center'
                })

                cell_format = workbook.add_format({'border': 1, 'align': 'center'})
                date_format = workbook.add_format({
                    'border': 1, 'num_format': 'yyyy-mm-dd', 'align': 'center'
                })

                datetime_format = workbook.add_format({
                    'border': 1, 'num_format': 'yyyy-mm-dd hh:mm:ss', 'align': 'center'
                })

                bold_format = workbook.add_format({'bold': True, 'border': 1, 'align': 'center'})

                def float_to_time_str(hours_float):
                    """Convert float hours to HH:MM format"""
                    total_seconds = int(hours_float * 3600)
                    hrs = total_seconds // 3600
                    mins = (total_seconds % 3600) // 60
                    return f"{hrs:02d}:{mins:02d}"

                employee_ids = rec.employee_ids or self.env['hr.employee'].search([])
                start_date = fields.Date.from_string(rec.start_date)
                end_date = fields.Date.from_string(rec.end_date)
                start_dt = datetime.combine(start_date, datetime.min.time())
                end_dt = datetime.combine(end_date, datetime.max.time())

                for emp in employee_ids:
                    sheet_name = self._unique_sheet_name(used_sheet_names, emp.name)
                    worksheet = workbook.add_worksheet(sheet_name)
                    headers = [
                        'Sr No', 'Employee Name', 'Barcode', 'Date', 'Day',
                        'Check In', 'Check Out', 'Actual Working Hours',
                        'Expected Working Hours', 'Difference (Hrs)', 'Status'
                    ]

                    for col, header in enumerate(headers):
                        worksheet.write(0, col, header, header_format)

                    expected_hours = emp.resource_calendar_id.hours_per_day or 0.0

                    attendances = rec._attendance_lines_from_hr_attendance(
                        emp, rec.start_date, rec.end_date
                    )

                    row = 1
                    sr_no = 1
                    total_actual = 0.0
                    total_expected = 0.0
                    total_diff = 0.0
                    for att in attendances:
                        check_in = att.check_in
                        check_out = att.check_out
                        actual_hours = att.worked_hours or 0.0
                        difference = actual_hours - expected_hours
                        total_actual += actual_hours
                        total_expected += expected_hours
                        total_diff += difference
                        date_val = check_in.date() if check_in else ''
                        day_name = check_in.strftime('%A') if check_in else ''

                        if difference > 0.1:
                            status = 'Overtime'
                        elif difference < -0.1:
                            status = 'Less Hours'
                        else:
                            status = 'On Time'

                        worksheet.write(row, 0, sr_no, cell_format)
                        worksheet.write(row, 1, emp.name or '', cell_format)
                        worksheet.write(row, 2, emp.barcode or '', cell_format)
                        worksheet.write(row, 3, date_val, date_format)
                        worksheet.write(row, 4, day_name, cell_format)
                        worksheet.write(row, 5, check_in, datetime_format)
                        worksheet.write(row, 6, check_out, datetime_format)
                        worksheet.write(row, 7, float_to_time_str(actual_hours), cell_format)
                        worksheet.write(row, 8, float_to_time_str(expected_hours), cell_format)
                        worksheet.write(row, 9, float_to_time_str(difference), cell_format)
                        worksheet.write(row, 10, status, cell_format)

                        sr_no += 1
                        row += 1

                    if attendances:
                        worksheet.write(row, 6, 'Total', bold_format)
                        worksheet.write(row, 7, float_to_time_str(total_actual), bold_format)
                        worksheet.write(row, 8, float_to_time_str(total_expected), bold_format)
                        worksheet.write(row, 9, float_to_time_str(total_diff), bold_format)
                        worksheet.write(row, 10, '', bold_format)

                    else:
                        worksheet.write(1, 0, 'No attendance found for this employee.', cell_format)
                    worksheet.set_column('A:K', 20)

                workbook.close()
                output.seek(0)
                file_data = base64.b64encode(output.read())
                filename = f"Attendance_Difference_Report_{fields.Date.today()}.xlsx"

                rec.write({
                    'report_file_store': file_data,
                    'report_file_name': filename
                })

                return {
                    'type': 'ir.actions.act_url',
                    'url': f'/web/content/?model={rec._name}&id={rec.id}&field=report_file_store&filename_field=report_file_name&download=true',
                    'target': 'self',
                }


    def action_cancel(self):
            return {'type': 'ir.actions.act_window_close'}
