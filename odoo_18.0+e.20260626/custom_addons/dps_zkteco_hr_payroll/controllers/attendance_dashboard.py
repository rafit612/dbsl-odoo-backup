import datetime
from datetime import date,timedelta
from odoo import http
from odoo.http import request
import math, calendar
import pytz
from calendar import monthrange
import io
import xlsxwriter
import base64
import logging

_logger = logging.getLogger(__name__)


class AttendanceDashboard(http.Controller):
    
    @http.route('/attendance/report/download', type='http', auth='user')
    def download_attendance_report(self, **kwargs):
        request_data = kwargs
        domains = self.roomDashboardFilterApply({'request': request_data})
        employee_domain = domains.get('employee_domain', [])
        department_domain = domains.get('department_domain', [])
        month = int(domains.get('month_domain') or datetime.date.today().month)
        year = int(domains.get('year_domain') or datetime.date.today().year)

        employee_name = "All"
        department_name = "All"
        if employee_domain:
            emp_id = employee_domain[0][2]
            employee_name = request.env['hr.employee'].browse(emp_id).name
        if department_domain:
            dept_id = department_domain[0][2]
            department_name = request.env['hr.department'].browse(dept_id).name

        employee_ids = request.env['hr.employee'].search(employee_domain + department_domain)
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        sheet = workbook.add_worksheet('Attendance Report')

        bold = workbook.add_format({'bold': True, 'align': 'center'})
        center_format = workbook.add_format({'align': 'center'})
        header_format = workbook.add_format({'align': 'center',  'bold': True})
        present_format = workbook.add_format({'bg_color': 'green', 'align': 'center','border': 1})
        absent_format = workbook.add_format({'bg_color': '#f27f74', 'align': 'center','border': 1})
        leave_format = workbook.add_format({'bg_color': '#f7bb59', 'align': 'center','border': 1})
        weekend_format = workbook.add_format({'bg_color': '#e0dfdc', 'align': 'center','border': 1})
        holiday_format = workbook.add_format({'bg_color': '#a2bbf5', 'align': 'center','border': 1})

        sheet.write('A1', 'Employee', bold)
        sheet.write('B1', employee_name,center_format)
        sheet.write('A2', 'Department', bold)
        sheet.write('B2', department_name,center_format)
        sheet.write('A3', 'Month', bold)
        sheet.write('B3', calendar.month_name[month],center_format)
        sheet.write('A4', 'Year', bold)
        sheet.write('B4', str(year),center_format)

        bold_wrap = workbook.add_format({'bold': True,'bg_color': '#a1a2a6'})
        sheet.write('D1', '[W-Weekend]', bold_wrap)
        sheet.write('D2', '[P-Present]', bold_wrap)
        sheet.write('D3', '[A-Absent]', bold_wrap)
        sheet.write('D4', '[H-Holiday]', bold_wrap)
        sheet.write('D5', '[L-Leave]', bold_wrap)
        
        sheet.write('A7', 'Seq.', bold)
        sheet.write('B7', 'Employee', bold)

        sheet.set_column('A:A', 15)
        sheet.set_column('B:B', 20)
        sheet.set_column('C:C', 15)

        days = calendar.monthrange(year, month)[1]
        start_col = 2
        for day in range(1, days + 1):
            date = datetime.date(year, month, day)
            weekday = calendar.day_name[date.weekday()][:3].upper()
            col = start_col + day - 1
            sheet.write(6, col, f'{date.strftime("%d/%m/%Y")} - {weekday}', header_format)
            sheet.set_column(col, col, 20, center_format)

        row = 7
        seq = 1
        for employee in employee_ids:
            sheet.write(row, 0, seq,center_format)
            sheet.write(row, 1, employee.name,center_format)

            for day in range(1, days + 1):
                date = datetime.datetime(year, month, day)
                check_in = date.replace(hour=0, minute=0, second=1)
                check_out = date.replace(hour=23, minute=59, second=59)
                weekday = date.weekday()

                workdays = [int(wd.dayofweek) for wd in employee.resource_calendar_id.attendance_ids]
                is_weekend = weekday not in workdays

                is_holiday = any(
                    h.date_from.date() <= date.date() <= h.date_to.date()
                    for h in employee.resource_calendar_id.global_leave_ids
                )

                col = start_col + day - 1

                leave_ids = request.env['hr.leave'].search([
                    ('employee_id', '=', employee.id),
                    ('request_date_from', '<=', check_in.date()),
                    ('request_date_to', '>=', check_out.date()),
                    ('state', '=', 'validate')
                ])

                attendance_ids = request.env['hr.attendance'].search([
                    ('employee_id', '=', employee.id),
                    ('check_in', '>=', check_in),
                    ('check_out', '<=', check_out)
                ])

                if is_holiday:
                    sheet.write(row, col, 'H', holiday_format)
                elif leave_ids:
                    sheet.write(row, col, 'L', leave_format)
                elif attendance_ids:
                    total_seconds = 0
                    for att in attendance_ids:
                        if att.check_in and att.check_out:
                            total_seconds += (att.check_out - att.check_in).total_seconds()

                    hours = int(total_seconds // 3600)
                    minutes = int((total_seconds % 3600) // 60)
                    hours_worked = f"{hours:02}:{minutes:02}"

                    if hours > 0 or minutes > 0:
                        sheet.write(row, col, f"{hours_worked} Hours", present_format)
                    else:
                        sheet.write(row, col, 'P', present_format)
                elif is_weekend:
                    sheet.write(row, col, 'W', weekend_format)
                else:
                    sheet.write(row, col, 'A', absent_format)

            row += 1
            seq += 1

        workbook.close()
        output.seek(0)
        return request.make_response(output.read(), [
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', 'attachment; filename=attendance_report.xlsx')
        ])

    
    @http.route('/send_attendance_email', type='json', auth='user')
    def send_attendance_email(self, data=None, **kwargs):
        try:
            request_data = kwargs
            domains = self.roomDashboardFilterApply({'request': request_data})
            employee_domain = domains.get('employee_domain', [])
            department_domain = domains.get('department_domain', [])
            month = int(domains.get('month_domain') or datetime.date.today().month)
            year = int(domains.get('year_domain') or datetime.date.today().year)
            days_in_month = calendar.monthrange(year, month)[1]

            employees = request.env['hr.employee'].search(employee_domain + department_domain)

            if not employees:
                return {'success': False, 'message': 'No matching employees found.'}

            local = pytz.timezone(request.env.user.tz or 'UTC')

            for employee in employees:
                summary = {'p': 0, 'a': 0, 'l': 0, 'W': 0, 'h': 0}
                attendance_table_rows = ""
                public_holidays = employee.resource_calendar_id.global_leave_ids
                working_days = [int(x.dayofweek) for x in employee.resource_calendar_id.attendance_ids]

                for day in range(1, days_in_month + 1):
                    dt_in = datetime.datetime(year, month, day, 0, 0, 1)
                    dt_out = datetime.datetime(year, month, day, 23, 59, 59)
                    date_str = dt_in.strftime("%d %b - %A")

                    status = "-"
                    details = "-"
                    color = "black"
                    holiday_found = False

                    for holiday in public_holidays:
                        from_date = holiday.date_from.astimezone(local).date()
                        to_date = holiday.date_to.astimezone(local).date()
                        if from_date <= dt_in.date() <= to_date:
                            status = "Holiday"
                            details = holiday.name or "Public Holiday"
                            color = "blue"
                            summary['h'] += 1
                            holiday_found = True
                            break

                    if holiday_found:
                        pass
                    else:
                        leave = request.env['hr.leave'].search([
                            ('employee_id', '=', employee.id),
                            ('request_date_from', '<=', dt_in.date()),
                            ('request_date_to', '>=', dt_out.date()),
                            ('state', '=', 'validate')
                        ], limit=1)

                        attendance = request.env['hr.attendance'].search([
                            ('employee_id', '=', employee.id),
                            ('check_in', '>=', dt_in),
                            ('check_out', '<=', dt_out),
                        ], limit=1)

                        if leave:
                            status = "Leave"
                            details = leave.holiday_status_id.name or "Leave"
                            color = "orange"
                            summary['l'] += 1
                        elif attendance:
                            status = "Present"
                            worked_hours = attendance.worked_hours or 0
                            hours = int(worked_hours)
                            minutes = int((worked_hours - hours) * 60)
                            details = f"{hours} hour{'s' if hours != 1 else ''} {minutes} minute{'s' if minutes != 1 else ''}"
                            color = "green"
                            summary['p'] += 1
                        elif dt_in.weekday() not in working_days:
                            status = "Week Off"
                            details = "-"
                            color = "gray"
                            summary['W'] += 1
                        else:
                            status = "Absent"
                            details = "-"
                            color = "red"
                            summary['a'] += 1

                    attendance_table_rows += f"""
                        <tr>
                            <td style="text-align:center;">{date_str}</td>
                            <td style="color:{color}; font-weight:bold; text-align:center;">{status}</td>
                            <td style="text-align:center;">{details}</td>
                        </tr>
                    """

                
                email_body = f"""
                    <div style="font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; color: #2c3e50; padding: 20px;">

                        <h2 style="background-color: #4A90E2; color: white; text-align: center; padding: 15px; border-radius: 8px;">
                            Monthly Attendance Report
                        </h2>

                        <div style="background-color: #f7f9fc; border: 1px solid #dcdfe6; border-radius: 8px; padding: 15px; margin-top: 20px;">
                            <p><strong> Employee:</strong> {employee.name}</p>
                            <p><strong> Month:</strong> {calendar.month_name[month]} {year}</p>
                            <p><strong> Job Position:</strong> {employee.job_id.name or 'N/A'}</p>
                            <p><strong> Department:</strong> {employee.department_id.name or 'N/A'}</p>
                        </div>

                        <h3 style="color: #4A90E2; margin-top: 30px;"> Summary</h3>
                        <table border='1' style="width: 100%; border-collapse: collapse; margin-bottom: 20px; text-align: center;">
                            <thead style="background-color: #e9eff7;">
                                <tr>
                                    <th style="padding: 8px;">Present</th>
                                    <th style="padding: 8px;">Absent</th>
                                    <th style="padding: 8px;">Leave</th>
                                    <th style="padding: 8px;">Week Off</th>
                                    <th style="padding: 8px;">Holiday</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr>
                                    <td style="padding: 8px;">{summary['p']}</td>
                                    <td style="padding: 8px;">{summary['a']}</td>
                                    <td style="padding: 8px;">{summary['l']}</td>
                                    <td style="padding: 8px;">{summary['W']}</td>
                                    <td style="padding: 8px;">{summary['h']}</td>
                                </tr>
                            </tbody>
                        </table>

                        <h3 style="color: #4A90E2; margin-top: 30px;"> Daily Attendance</h3>
                        <table border='1' cellpadding='9' cellspacing='0' style='border-collapse: collapse; width: 100%; font-size: 14px;'>
                            <thead style="background-color: #e9eff7;">
                                <tr>
                                    <th style="width: 33%; text-align: center;">Date</th>
                                    <th style="width: 33%; text-align: center;">Status</th>
                                    <th style="width: 34%; text-align: center;">Details</th>
                                </tr>
                            </thead>
                            <tbody>
                                {attendance_table_rows}
                            </tbody>
                        </table>

                    </div>
                    """

                if employee.work_email:
                    request.env['mail.mail'].sudo().create({
                        'subject': f"Attendance Report - {calendar.month_name[month]} {year}",
                        'email_to': employee.work_email,
                        'body_html': email_body,
                    }).send()

                    employee.message_post(
                        body=f"Attendance report for {calendar.month_name[month]} {year} sent to {employee.work_email}.",
                        subject="Attendance Report Sent",
                        message_type='notification',
                        subtype_xmlid='mail.mt_note'
                    )

            return {'success': True}

        except Exception as e:
            _logger.exception("Error in send_attendance_email")
            return {'success': False, 'message': str(e)}

    

    
    @http.route('/employee/attendance', auth='public', type='json')
    def employee_attendance(self, **kw):
        user_tz = request.env.user.tz or pytz.utc
        local = pytz.timezone(user_tz)
        employee_domain = []
        month_domain = datetime.date.today().month
        year_domain = datetime.date.today().year
        department_domain = []
        domains = self.roomDashboardFilterApply(kw)

        if domains:
            if domains['employee_domain']:
                employee_domain = domains['employee_domain']

            if domains['department_domain']:
                department_domain = domains['department_domain']

            if domains['month_domain']:
                month_domain = domains['month_domain']

            if domains['year_domain']:
                year_domain = domains['year_domain']

        response = [[]]
        employee_ids = request.env['hr.employee'].search(employee_domain + department_domain)

        days = calendar.monthrange(year_domain, month_domain)[1]

        for employee in employee_ids:
            emp_dict = {}
            att_dict = {}
            all_leaves = []
            all_present = []
            all_holidays = []
            leave = 0
            absent = 0
            present = 0
            weekoff = 0
            t_holiday = 0
            emp_dict['id'] = employee.id

            if employee.image_1920 and len(employee.image_1920) > 1000:
                emp_dict['img'] = employee.image_1920
            else:
                emp_dict['img'] = None
            emp_dict['name'] = employee.name
            emp_dict['job'] = employee.job_id.name

            for day in range(1,days+1):
                check_in = datetime.datetime(year_domain, month_domain, day, 00, 00, 1)
                check_out = datetime.datetime(year_domain, month_domain, day, 23, 59, 59)
                employee_work_schedule = employee.resource_calendar_id.attendance_ids
                workingdays = list(set([int(schedule.dayofweek) for schedule in employee_work_schedule]))

                public_holiday_ids = employee.resource_calendar_id.global_leave_ids   

                if check_in.weekday() not in workingdays:
                    attendance_ids = request.env['hr.attendance'].search([('employee_id', 'in', [employee.id]), ('check_in', '>=', check_in), ('check_out', '<=', check_out)], order='id asc') 
                    if attendance_ids:
                        for att in attendance_ids.ids:
                            all_present.append(att)
                        total_hours = sum(att.worked_hours for att in attendance_ids)
                        td = timedelta(hours=total_hours)
                        hours, remainder = divmod(td.total_seconds(), 3600)
                        minutes = remainder // 60
                        att_dict[day] = {'status':'p', 'hours': '{:02}:{:02}'.format(int(hours), int(minutes)),'ids': attendance_ids.ids}
                        present+=1
                    else:
                        att_dict[day] = {'status':'W'}
                        weekoff+=1

                else:
                    leave_ids = request.env['hr.leave'].search([('employee_id', 'in', [employee.id]), ('request_date_from', '<=', check_in.date()), ('request_date_to', '>=', check_out.date()),('state', 'in', ['validate'])])
                    
                    if leave_ids:
                        all_leaves.append(leave_ids.id)
                        if leave_ids.request_unit_half or leave_ids.request_unit_hours:
                            total_hours = leave_ids.number_of_hours
                            td = timedelta(hours=total_hours)
                            hours, remainder = divmod(td.total_seconds(), 3600)
                            minutes = remainder // 60
                            att_dict[day] = {'status':'l', 'hours': '{:02}:{:02} H'.format(int(hours), int(minutes)), 'ids': leave_ids.id}
                        else:
                            att_dict[day] = {'status':'l', 'hours': 'L', 'ids': leave_ids.id}

                        leave+=1
                    else:
                        attendance_ids = request.env['hr.attendance'].search([('employee_id', 'in', [employee.id]), ('check_in', '>=', check_in), ('check_out', '<=', check_out)], order='id asc') 
                        if attendance_ids:
                            for att in attendance_ids.ids:
                                all_present.append(att)
                            total_hours = sum(att.worked_hours for att in attendance_ids)
                            td = timedelta(hours=total_hours)
                            hours, remainder = divmod(td.total_seconds(), 3600)
                            minutes = remainder // 60
                            att_dict[day] = {'status':'p', 'hours': '{:02}:{:02}'.format(int(hours), int(minutes)),'ids': attendance_ids.ids}
                            present+=1
                        else:
                            att_dict[day] = {'status':'absent'}
                            absent+=1

                    for holiday in public_holiday_ids:
                        from_date = holiday.date_from.astimezone(local).date()
                        to_date = holiday.date_to.astimezone(local).date()

                        if from_date <= check_in.date() and to_date >= check_out.date():
                            if att_dict[day]['status'] == 'l':
                                leave-=1
                            att_dict[day] = {'status':'holiday', 'ids':holiday.id}
                            all_holidays.append(holiday.id)
                            t_holiday += 1

            emp_dict['attendance'] = att_dict
            if all_leaves:
                emp_dict['all_leave'] = list(set(all_leaves))
            if all_present:
                emp_dict['all_present'] = all_present
            if all_holidays:
                emp_dict['all_holidays'] = all_holidays
            emp_dict['summary'] = {'w':weekoff, 'l':leave, 'p':present, 'a':absent-t_holiday, 'h':t_holiday}
            response[0].append(emp_dict)
        response.append({'days':days})
        return response
        
        
    
    
    @http.route('/employee/leave', auth='user', type='json')
    def get_leave_detail(self, **kw):
        """Return validated leave records for the dashboard Leave Summary.

        Fixes:
        - Uses sudo so users with the dashboard group can read leave data even if they
          do not have full Time Off access rights.
        - Uses date-overlap logic, so leaves that start before the selected month but
          continue into the month are also shown.
        - Applies department and employee filters at the SQL/domain level instead of
          filtering manually after search_read.
        """
        domains = self.roomDashboardFilterApply(kw)

        today = datetime.date.today()
        month_domain = int(domains.get('month_domain') or today.month)
        year_domain = int(domains.get('year_domain') or today.year)

        month_start = datetime.date(year_domain, month_domain, 1)
        month_end = datetime.date(year_domain, month_domain, monthrange(year_domain, month_domain)[1])

        leave_domain = [
            ('state', '=', 'validate'),
            ('request_date_from', '<=', month_end),
            ('request_date_to', '>=', month_start),
        ]

        if domains.get('employee_domain'):
            employee_id = domains['employee_domain'][0][2]
            leave_domain.append(('employee_id', '=', employee_id))
        elif domains.get('department_domain'):
            department_id = domains['department_domain'][0][2]
            employee_ids = request.env['hr.employee'].sudo().search([('department_id', '=', department_id)]).ids
            leave_domain.append(('employee_id', 'in', employee_ids or [0]))

        leaves = request.env['hr.leave'].sudo().search_read(
            leave_domain,
            ['employee_id', 'holiday_status_id', 'request_date_from', 'request_date_to', 'duration_display', 'name', 'state'],
            order='request_date_from asc, employee_id asc'
        )
        return leaves


    @http.route('/render_attendance_dashboard_filter', auth='user', type='json')
    def renderAttendanceDashboardFilter(self):
        user = request.env.user
        employee_ids = []
        department_ids = []

        is_admin = user.has_group('base.group_system')

        if is_admin:
            employee_ids = request.env['hr.employee'].sudo().search_read([], ['id', 'name'])
            department_ids = request.env['hr.department'].sudo().search_read([], ['id', 'name'])
        else:
            current_employee = request.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)

            if current_employee and current_employee.department_id:
                dept = current_employee.department_id
                employee_ids = request.env['hr.employee'].sudo().search_read([('department_id', '=', dept.id)],['id', 'name'])
                department_ids = [{'id': dept.id, 'name': dept.name}]
        
        return [employee_ids, department_ids]

    
    @http.route('/get_employees_by_department', auth='user', type='json')
    def getEmployeesByDepartment(self, department_id=None):
        user = request.env.user
        is_admin = user.has_group('base.group_system')

        current_employee = request.env['hr.employee'].sudo().search([('user_id', '=', user.id)], limit=1)
        allowed_dept_id = current_employee.department_id.id if current_employee else False

        domain = [('id', '=', -1)]

        if is_admin:
            if department_id and department_id != 'all':
                domain = [('department_id', '=', int(department_id))]
            elif department_id == 'all':
                domain = [] 
        else:
            if department_id and department_id != 'all':
                if int(department_id) == allowed_dept_id:
                    domain = [('department_id', '=', allowed_dept_id)]
            else:
                if allowed_dept_id:
                    domain = [('department_id', '=', allowed_dept_id)]

        employees = request.env['hr.employee'].sudo().search_read(domain, ['id', 'name'])
        return employees
    

    @http.route('/attn/user_detail', auth='public', type='json')
    def hotel_user_detail(self):
        user_name = request.env.user.name
        user_img = request.env.user.image_1920

        if user_img and len(user_img) > 1000:
            final_user_img = request.env.user.image_1920
        else:
            final_user_img = False

        return {
            'user_img': final_user_img,
            'user_name': user_name
        }

    # ================counters==============
    @http.route('/get/attendance/tiles/data', auth='public', type='json')
    def get_tiles_data(self, **kw):
        user_tz = request.env.user.tz or pytz.utc
        local = pytz.timezone(user_tz)

        domains = self.roomDashboardFilterApply(kw)

        today = date.today()
        month = domains.get('month_domain') or today.month
        
        year = domains.get('year_domain') or today.year

        start_date = date(year, month, 1)
        end_date = date(year, month, monthrange(year, month)[1])

        employee_domain = domains.get('employee_domain', [])
        department_domain = domains.get('department_domain', [])

        all_present = []
        all_absent = []
        on_leave = []
        late_checkin = []

        all_employee_data = request.env['hr.employee'].search(employee_domain + department_domain)

        for employee in all_employee_data:
            attendances = request.env['hr.attendance'].search([
                ('employee_id', '=', employee.id),
                ('check_in', '>=', start_date),
                ('check_in', '<=', end_date)
            ], order='check_in asc', limit=1)

            if attendances:
                check_in = attendances[0]
                all_present.append(employee.id)

                checkin_dt = check_in.check_in.astimezone(local)
                checkin_hour = checkin_dt.hour + checkin_dt.minute / 60.0
                weekday = checkin_dt.weekday()  # 0 = Monday

                calendar = employee.resource_calendar_id
                if calendar:
                    for schedule in calendar.attendance_ids:
                        if int(schedule.dayofweek) == weekday and schedule.day_period == 'morning':
                            if checkin_hour > schedule.hour_from:
                                late_checkin.append(employee.id)
            else:
                leaves = request.env['hr.leave'].search([
                    ('employee_id', '=', employee.id),
                    ('request_date_from', '<=', end_date),
                    ('request_date_to', '>=', start_date),
                    ('state', '=', 'validate'),
                ])
                if leaves:
                    on_leave.append(employee.id)
                else:
                    all_absent.append(employee.id)

        return {
            'all_employee_data': all_employee_data.ids,
            'all_present': all_present,
            'all_absent': all_absent,
            'on_leave': on_leave,
            'late_checkin': late_checkin
        }


    @http.route('/attendance_dashboard_filter_apply', auth='public', type='json')
    def roomDashboardFilterApply(self, kw):

        request_data = kw.get('request', {}) if kw else {}

        employee_domain = []
        department_domain = []
        month_domain = None
        year_domain = None

        user = request.env.user
        user_department = user.employee_id.department_id

        is_admin = user.has_group('base.group_system')  

        employee_id = request_data.get('employee')
        if employee_id and employee_id != "all":
            employee_id = int(employee_id)
            employee_domain = [('id', '=', employee_id)]

        department_id = request_data.get('department')
        if department_id and department_id != "all":
            department_id = int(department_id)
            department_domain = [('department_id', '=', department_id)]
        else:
            if not is_admin:
                if user_department:
                    department_domain = [('department_id', '=', user_department.id)]
            else:
                department_domain = []

        month = request_data.get('month')
        if month:
            month_domain = int(month) + 1  

        year = request_data.get('year')
        if year:
            year_domain = int(year)

        return {
            'employee_domain': employee_domain,
            'department_domain': department_domain,
            'month_domain': month_domain,
            'year_domain': year_domain
        }


    

    
    
