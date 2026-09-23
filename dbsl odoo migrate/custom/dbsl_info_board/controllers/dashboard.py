# -*- coding: utf-8 -*-
import logging
from datetime import datetime, time

from odoo import fields
from odoo.http import Controller, request, route

_logger = logging.getLogger(__name__)

DAYS_OF_WEEK = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']


class InfoBoardDashboard(Controller):

    @route('/web/dbsl_info_board/dashboard_data', methods=['POST'], type='json', auth='user')
    def get_dashboard_data(self, **kwargs):
        """Single endpoint returning ALL dashboard data."""
        company = request.env.company
        user = request.env.user
        today = fields.Date.context_today(request.env['res.company'])
        now = fields.Datetime.now()

        # Build settings dict
        settings = self._get_settings(company)

        result = {'settings': settings}

        # Employee info
        employee = self._get_employee(user)
        if employee:
            result['employee'] = {'name': employee.name, 'id': employee.id}
        else:
            result['employee'] = False

        # Check-in time
        if settings.get('show_check_in_time') and employee:
            result['check_in'] = self._get_check_in(employee, today)
            result['attendance_stats'] = self._get_attendance_stats(employee, today)
        else:
            result['check_in'] = False
            result['attendance_stats'] = False

        # Salat times
        if settings.get('show_salat_times'):
            result['salat_times'] = self._get_salat_times(company.id, now)
        else:
            result['salat_times'] = False

        # Ramadan info
        if settings.get('show_ramadan_info'):
            result['ramadan'] = self._get_ramadan_info(company.id, now)
        else:
            result['ramadan'] = False

        # Calendar systems
        result['calendars'] = self._get_calendars(today, settings)

        # Public holidays
        if settings.get('show_holidays'):
            result['holidays'] = self._get_holidays(company.id, today)
            result['mandatory_days'] = self._get_mandatory_days(company.id, today)
        else:
            result['holidays'] = []
            result['mandatory_days'] = []


        # Notices
        if settings.get('show_notices'):
            result['notices'] = self._get_notices(company.id)
        else:
            result['notices'] = []

        # Time off summary
        if settings.get('show_time_off_summary') and employee:
            result['time_off'] = self._get_time_off(employee, today)
        else:
            result['time_off'] = False

        # Manager-only: pending Time Off requests awaiting approval
        is_leave_manager = self._is_leave_manager(user)
        result['is_leave_manager'] = is_leave_manager
        if settings.get('show_time_off_summary') and is_leave_manager:
            result['time_off_requests'] = self._get_time_off_requests(company.id)
        else:
            result['time_off_requests'] = []

        # Project stats
        if settings.get('show_project_stats'):
            result['project_stats'] = self._get_project_stats(user)
        else:
            result['project_stats'] = False

        # Sales stats
        if settings.get('show_sales_stats'):
            result['sales_stats'] = self._get_sales_stats(user, company.id)
        else:
            result['sales_stats'] = False

        # Birthday & special day wishes
        if settings.get('show_birthday_wishes'):
            result['birthdays'] = self._get_birthdays(company.id, today)
            result['special_days'] = self._get_special_days(company.id, today)
        else:
            result['birthdays'] = []
            result['special_days'] = []

        # Daily lunch voting (only for selected users)
        result['lunch_voting'] = self._get_lunch_voting(user, company)

        return result

    def _get_lunch_voting(self, user, company):
        """Lunch-vote state for the current user, or False when not applicable."""
        try:
            company = company.sudo()
            if not company.lunch_voting_enabled:
                return False
            if user.id not in company.lunch_voting_user_ids.ids:
                return False  # Only selected users see the vote

            Vote = request.env['dbsl.lunch.vote'].sudo()
            today = fields.Date.context_today(request.env['res.company'])
            if not Vote.is_lunch_day(today):
                return False  # Voting runs every day except Friday
            window = Vote.get_window(company)
            my = Vote.search([
                ('user_id', '=', user.id),
                ('date', '=', today),
                ('company_id', '=', company.id),
            ], limit=1)
            counts = self._get_lunch_counts(company.id, today)

            # Pay note: only NON-subsidised people are told they must pay the
            # full lunch amount. Subsidised people see nothing.
            pay_note = False
            is_subsidized = user.id in company.lunch_subsidy_user_ids.ids
            full_amount = company.lunch_full_amount or 0.0
            if not is_subsidized and full_amount:
                amt = int(full_amount) if float(full_amount).is_integer() else full_amount
                pay_note = "You have to pay %s Taka for lunch." % amt

            return {
                'enabled': True,
                'eligible': True,
                'is_subsidized': is_subsidized,
                'pay_note': pay_note,
                'open_time': window['open_time'],
                'close_time': window['close_time'],
                'is_open': window['is_open'],
                'not_yet': window['not_yet'],
                'closed': window['closed'],
                'my_choice': my.choice if my else False,
                'image_url': ('/web/image/res.company/%s/lunch_vote_image' % company.id
                              if company.lunch_vote_image else False),
                'report_url': '/lunch/report?company_id=%s' % company.id,
                'company_name': company.name,
                'yes_count': counts['yes'],
                'no_count': counts['no'],
                'total_count': counts['total'],
            }
        except Exception as e:
            _logger.warning("dbsl_info_board: lunch voting failed: %s", e)
            return False

    def _get_lunch_counts(self, company_id, today):
        """Today's vote tallies for the company."""
        Vote = request.env['dbsl.lunch.vote'].sudo()
        yes = Vote.search_count([
            ('company_id', '=', company_id), ('date', '=', today), ('choice', '=', 'yes')])
        no = Vote.search_count([
            ('company_id', '=', company_id), ('date', '=', today), ('choice', '=', 'no')])
        return {'yes': yes, 'no': no, 'total': yes + no}

    @route('/web/dbsl_info_board/lunch_vote', methods=['POST'], type='json', auth='user')
    def lunch_vote(self, choice=None, **kwargs):
        """Record (or change) the current user's lunch vote for today."""
        if choice not in ('yes', 'no'):
            return {'success': False, 'error': 'Invalid choice'}

        user = request.env.user
        company = request.env.company.sudo()
        if not company.lunch_voting_enabled or user.id not in company.lunch_voting_user_ids.ids:
            return {'success': False, 'error': 'Not eligible'}

        Vote = request.env['dbsl.lunch.vote'].sudo()
        today = fields.Date.context_today(request.env['res.company'])
        if not Vote.is_lunch_day(today):
            return {'success': False, 'error': 'Voting is closed today'}
        window = Vote.get_window(company)
        if not window['is_open']:
            return {
                'success': False,
                'error': 'Voting is closed',
                'closed': window['closed'],
                'not_yet': window['not_yet'],
            }

        existing = Vote.search([
            ('user_id', '=', user.id),
            ('date', '=', today),
            ('company_id', '=', company.id),
        ], limit=1)
        if existing:
            existing.choice = choice
        else:
            Vote.create({
                'user_id': user.id,
                'date': today,
                'choice': choice,
                'company_id': company.id,
            })
        counts = self._get_lunch_counts(company.id, today)
        return {
            'success': True,
            'my_choice': choice,
            'yes_count': counts['yes'],
            'no_count': counts['no'],
            'total_count': counts['total'],
        }

    @route('/lunch/report', type='http', auth='public', website=False, sitemap=False)
    def lunch_report(self, company_id=None, date=None, **kwargs):
        """Public page: people who ordered lunch (voted yes) on a given day.

        Defaults to today; pass ``?date=YYYY-MM-DD`` (or use the picker / prev /
        next controls) to view any other date."""
        from markupsafe import escape
        from datetime import datetime as _dt, timedelta
        Company = request.env['res.company'].sudo()
        company = False
        if company_id:
            try:
                company = Company.browse(int(company_id))
                company = company if company.exists() else False
            except (ValueError, TypeError):
                company = False
        if not company:
            company = Company.search([('lunch_voting_enabled', '=', True)], limit=1)
        if not company:
            company = request.env.company.sudo()

        Vote = request.env['dbsl.lunch.vote'].sudo()
        # Selected day: ?date=YYYY-MM-DD, else today (company local).
        day = Vote._local_today(company)
        if date:
            try:
                day = _dt.strptime(date.strip(), '%Y-%m-%d').date()
            except (ValueError, TypeError):
                pass
        prev_day = (day - timedelta(days=1)).strftime('%Y-%m-%d')
        next_day = (day + timedelta(days=1)).strftime('%Y-%m-%d')

        yes_votes = Vote.search([
            ('company_id', '=', company.id),
            ('date', '=', day),
            ('choice', '=', 'yes'),
        ], order='id asc')
        no_count = Vote.search_count([
            ('company_id', '=', company.id),
            ('date', '=', day),
            ('choice', '=', 'no'),
        ])

        rows = ''
        for idx, vote in enumerate(yes_votes, start=1):
            name = vote.user_id.name or vote.user_id.login or 'User'
            rows += (
                '<tr><td class="num">%d</td><td>%s</td></tr>'
                % (idx, escape(name))
            )
        if not rows:
            rows = '<tr><td colspan="2" class="empty">No lunch orders yet.</td></tr>'

        html = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Lunch Order List</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; background:#f4f5f7; margin:0; padding:24px; color:#2c3e50; }}
  .card {{ max-width:560px; margin:0 auto; background:#fff; border-radius:14px;
           box-shadow:0 8px 30px rgba(0,0,0,.08); overflow:hidden; }}
  .head {{ background:#34495e; color:#fff; padding:18px 24px; }}
  .head h1 {{ margin:0; font-size:20px; }}
  .head .sub {{ opacity:.85; font-size:13px; margin-top:4px; }}
  .stats {{ display:flex; gap:16px; padding:16px 24px; border-bottom:1px solid #eee; }}
  .stat b {{ display:block; font-size:22px; }}
  .stat span {{ font-size:12px; text-transform:uppercase; color:#7f8c8d; letter-spacing:.04em; }}
  table {{ width:100%; border-collapse:collapse; }}
  td {{ padding:10px 24px; border-bottom:1px solid #f0f0f0; font-size:15px; }}
  td.num {{ width:48px; color:#95a5a6; }}
  td.empty {{ text-align:center; color:#95a5a6; padding:28px; }}
  .foot {{ padding:14px 24px; font-size:12px; color:#95a5a6; }}
  .controls {{ display:flex; align-items:center; gap:8px; padding:14px 24px;
               border-bottom:1px solid #eee; flex-wrap:wrap; }}
  .controls a, .controls button {{ text-decoration:none; background:#ecf0f1;
      color:#2c3e50; border:none; border-radius:8px; padding:7px 12px;
      font-size:14px; cursor:pointer; }}
  .controls input[type=date] {{ padding:6px 8px; border:1px solid #dfe4ea;
      border-radius:8px; font-size:14px; }}
  .controls button {{ background:#34495e; color:#fff; }}
</style></head>
<body>
  <div class="card">
    <div class="head">
      <h1>🍱 Lunch Order List</h1>
      <div class="sub">{company} — {date}</div>
    </div>
    <form class="controls" method="get" action="/lunch/report">
      <input type="hidden" name="company_id" value="{cid}"/>
      <a href="/lunch/report?company_id={cid}&amp;date={prev}">◀ Prev</a>
      <input type="date" name="date" value="{date_iso}"/>
      <button type="submit">View</button>
      <a href="/lunch/report?company_id={cid}&amp;date={next}">Next ▶</a>
    </form>
    <div class="stats">
      <div class="stat"><b style="color:#27ae60">{yes}</b><span>Want Lunch</span></div>
      <div class="stat"><b style="color:#e74c3c">{no}</b><span>No</span></div>
      <div class="stat"><b>{total}</b><span>Total Votes</span></div>
    </div>
    <table>{rows}</table>
    <div class="foot">Generated {date}. This list updates as people vote.</div>
  </div>
</body></html>""".format(
            company=escape(company.name),
            date=day.strftime('%A, %d %B %Y'),
            date_iso=day.strftime('%Y-%m-%d'),
            cid=company.id,
            prev=prev_day,
            next=next_day,
            yes=len(yes_votes),
            no=no_count,
            total=len(yes_votes) + no_count,
            rows=rows,
        )
        return request.make_response(
            html, headers=[('Content-Type', 'text/html; charset=utf-8')])

    def _get_settings(self, company):
        return {
            'show_widgets': company.show_widgets,
            'show_salat_times': company.show_salat_times,
            'show_ramadan_info': company.show_ramadan_info,
            'show_hijri_calendar': company.show_hijri_calendar,
            'show_bangla_calendar': company.show_bangla_calendar,
            'show_project_stats': company.show_project_stats,
            'show_sales_stats': company.show_sales_stats,
            'show_check_in_time': company.show_check_in_time,
            'show_holidays': company.show_holidays,
            'show_notices': company.show_notices,
            'show_birthday_wishes': company.show_birthday_wishes,
            'show_time_off_summary': company.show_time_off_summary,
            'hijri_offset': company.hijri_offset,
            'bangla_offset': company.bangla_offset,
        }

    def _get_employee(self, user):
        return request.env['hr.employee'].sudo().search(
            [('user_id', '=', user.id)], limit=1
        )

    def _get_check_in(self, employee, today):
        """Get today's check-in time."""
        try:
            attendance = request.env['hr.attendance'].sudo().search([
                ('employee_id', '=', employee.id),
                ('check_in', '>=', datetime.combine(today, time.min)),
                ('check_in', '<=', datetime.combine(today, time.max)),
            ], order='check_in asc', limit=1)
            if attendance:
                # Convert to user timezone
                check_in_local = fields.Datetime.context_timestamp(
                    request.env['res.users'], attendance.check_in
                )
                return {
                    'checked_in': True,
                    'time': check_in_local.strftime('%I:%M %p'),
                    'check_out': False,
                }
            return {'checked_in': False, 'time': False, 'check_out': False}
        except Exception:
            return {'checked_in': False, 'time': False, 'check_out': False}

    def _get_attendance_stats(self, employee, today):
        """Own monthly attendance KPIs for the current employee.

        Returns today's late/on-time status plus month-to-date Late / On-time /
        Absent counts and a late-alert flag. Late tracking + the alert threshold
        come from the ZKTeco attendance suite (read via global ir.config_parameter
        keys, so this works whether or not that module exposes a public API).
        """
        import pytz
        from datetime import timedelta
        try:
            ICP = request.env['ir.config_parameter'].sudo()
            tz_name = request.env.user.tz or 'UTC'
            tz = pytz.timezone(tz_name) if tz_name in pytz.all_timezones else pytz.utc

            month_start = today.replace(day=1)

            # ── Today's status (first check-in of today) ──────────────────────
            today_status = 'not_checked_in'
            today_late_minutes = 0
            first_today = request.env['hr.attendance'].sudo().search([
                ('employee_id', '=', employee.id),
                ('check_in', '>=', datetime.combine(today, time.min)),
                ('check_in', '<=', datetime.combine(today, time.max)),
            ], order='check_in asc', limit=1)
            if first_today:
                # Stored computed fields from the ZK suite (graceful if absent)
                within = getattr(first_today, 'is_within_tolerance', True)
                tol_late = int(getattr(first_today, 'tolerance_late_time', 0) or 0)
                if not within and tol_late > 0:
                    today_status = 'late'
                    today_late_minutes = tol_late
                else:
                    today_status = 'on_time'

            # ── Month-to-date present days (distinct local dates) ─────────────
            month_atts = request.env['hr.attendance'].sudo().search([
                ('employee_id', '=', employee.id),
                ('check_in', '>=', datetime.combine(month_start, time.min)),
                ('check_in', '<=', datetime.combine(today, time.max)),
            ])
            present_days = set()
            for att in month_atts:
                local_d = pytz.utc.localize(att.check_in).astimezone(tz).date()
                present_days.add(local_d)
            present_count = len(present_days)

            # ── Month-to-date late days (from late.check.in records) ──────────
            late_days = set()
            if 'late.check.in' in request.env:
                late_recs = request.env['late.check.in'].sudo().search([
                    ('employee_id', '=', employee.id),
                    ('date', '>=', month_start),
                    ('date', '<=', today),
                ])
                late_days = set(late_recs.mapped('date'))
            month_late = len(late_days)
            month_on_time = max(present_count - month_late, 0)

            # ── Weekend / holiday / leave aware absent count ──────────────────
            off_weekdays = self._dbsl_off_weekdays(employee, ICP)
            holidays = self._dbsl_holiday_dates(employee, month_start, today)
            leave_days = self._dbsl_leave_dates(employee, month_start, today)

            working_days = 0
            d = month_start
            while d <= today:
                if d.weekday() not in off_weekdays and d not in holidays:
                    working_days += 1
                d += timedelta(days=1)

            # Absent = elapsed working days not covered by presence or leave.
            leave_working = {ld for ld in leave_days
                             if ld.weekday() not in off_weekdays and ld not in holidays}
            covered = len(present_days | leave_working)
            month_absent = max(working_days - covered, 0)

            threshold = 0
            try:
                threshold = int(ICP.get_param(
                    'dotbd_hr_zk_attendance_suite.late_notify_threshold', 10))
            except (ValueError, TypeError):
                threshold = 10

            return {
                'today_status': today_status,
                'today_late_minutes': today_late_minutes,
                'month_late': month_late,
                'month_on_time': month_on_time,
                'month_absent': month_absent,
                'late_threshold': threshold,
                'late_alert': bool(threshold > 0 and month_late > threshold),
            }
        except Exception as e:
            _logger.warning("dbsl_info_board: attendance stats failed: %s", e)
            return False

    def _dbsl_off_weekdays(self, employee, ICP):
        """Weekday ints (0=Mon … 6=Sun) that are OFF for this employee.

        Mirrors the ZK suite weekend precedence: employee's own schedule first,
        then the company weekend params, else the Fri+Sat default."""
        emp_cal = getattr(employee, 'resource_calendar_id', None)
        company_cal = getattr(employee.company_id, 'resource_calendar_id', None)
        if emp_cal and emp_cal != company_cal and emp_cal.attendance_ids:
            working = {int(line.dayofweek) for line in emp_cal.attendance_ids}
            return set(range(7)) - working

        codes = {0: 'mon', 1: 'tue', 2: 'wed', 3: 'thu', 4: 'fri', 5: 'sat', 6: 'sun'}
        weekend = {n for n, c in codes.items()
                   if ICP.get_param('dotbd_hr_zk_attendance_suite.weekend_%s' % c,
                                    'False') in ('True', '1', 'true')}
        configured = bool(ICP.search(
            [('key', '=', 'dotbd_hr_zk_attendance_suite.weekend_fri')], limit=1))
        if configured:
            return weekend
        return weekend if weekend else {4, 5}

    def _dbsl_holiday_dates(self, employee, start, end):
        """Public-holiday dates between start and end (inclusive)."""
        result = set()
        try:
            leaves = request.env['resource.calendar.leaves'].sudo().search([
                ('resource_id', '=', False),
                ('company_id', 'in', (employee.company_id.id, False)),
                ('date_from', '<=', datetime.combine(end, time.max)),
                ('date_to', '>=', datetime.combine(start, time.min)),
            ])
            from datetime import timedelta
            for h in leaves:
                d = h.date_from.date()
                while d <= h.date_to.date():
                    if start <= d <= end:
                        result.add(d)
                    d += timedelta(days=1)
        except Exception:
            pass
        return result

    def _dbsl_leave_dates(self, employee, start, end):
        """Approved/pending leave dates for the employee between start and end."""
        result = set()
        if 'hr.leave' not in request.env:
            return result
        try:
            from datetime import timedelta
            leaves = request.env['hr.leave'].sudo().search([
                ('employee_id', '=', employee.id),
                ('state', 'in', ('confirm', 'validate1', 'validate')),
                ('request_date_from', '<=', end),
                ('request_date_to', '>=', start),
            ])
            for lr in leaves:
                d = max(lr.request_date_from, start)
                last = min(lr.request_date_to, end)
                while d <= last:
                    result.add(d)
                    d += timedelta(days=1)
        except Exception:
            pass
        return result

    def _get_salat_times(self, company_id, now):
        """Get salat times with upcoming prayer highlighted."""
        try:
            salat_model = request.env['dbsl.salat.time'].sudo()
            times = salat_model.get_today_salat_times(company_id)
            if not times:
                return False

            # Determine upcoming prayer
            current_hour = fields.Datetime.context_timestamp(
                request.env['res.users'], now
            ).hour + fields.Datetime.context_timestamp(
                request.env['res.users'], now
            ).minute / 60.0

            prayers = ['fajr', 'dhuhr', 'asr', 'maghrib', 'isha']
            upcoming = None
            for prayer in prayers:
                if times.get(prayer, 0) > current_hour:
                    upcoming = prayer
                    break
            if not upcoming:
                upcoming = 'fajr'  # Next day's Fajr

            times['upcoming'] = upcoming
            return times
        except Exception:
            return False

    def _get_ramadan_info(self, company_id, now):
        """Get Ramadan schedule info (Today or Upcoming in 2 days)."""
        try:
            ramadan_model = request.env['dbsl.ramadan.schedule'].sudo()
            today = fields.Date.context_today(request.env['res.company'])
            date_limit = fields.Date.add(today, days=2)

            # Search for today or upcoming (within 2 days)
            schedule = ramadan_model.search([
                ('company_id', '=', company_id),
                ('date', '>=', today),
                ('date', '<=', date_limit),
                ('active', '=', True),
            ], order='date asc', limit=1)

            if not schedule:
                return {'is_ramadan': False}

            # Get total days this Ramadan year
            total_days = ramadan_model.search_count([
                ('company_id', '=', company_id),
                ('year', '=', schedule.year),
                ('active', '=', True),
            ])

            # Get tomorrow's schedule for next sehri (if today is Ramadan)
            # Logic: If schedule.date == today, check tomorrow. 
            # If schedule.date > today (upcoming), next_sehri is irrelevant for now or is the schedule itself.
            next_sehri_str = False
            
            if schedule.date == today:
                 tomorrow = fields.Date.add(today, days=1)
                 tomorrow_schedule = ramadan_model.search([
                    ('company_id', '=', company_id),
                    ('date', '=', tomorrow),
                    ('active', '=', True),
                ], limit=1)
                 if tomorrow_schedule:
                     next_sehri_str = tomorrow_schedule._float_to_time_str(tomorrow_schedule.sehri_time)

            result = {
                'is_ramadan': True,
                'ramadan_day': schedule.ramadan_day,
                'total_days': total_days,
                'sehri_time': schedule.sehri_time,
                'iftar_time': schedule.iftar_time,
                'sehri_str': schedule._float_to_time_str(schedule.sehri_time),
                'iftar_str': schedule._float_to_time_str(schedule.iftar_time),
                'next_sehri_str': next_sehri_str,
                'date': str(schedule.date), # To check if upcoming
                'is_upcoming': schedule.date > today
            }

            # Check if times passed (only relevant if today)
            if schedule.date == today:
                current_hour = fields.Datetime.context_timestamp(
                    request.env['res.users'], now
                ).hour + fields.Datetime.context_timestamp(
                    request.env['res.users'], now
                ).minute / 60.0
                result['sehri_passed'] = current_hour > schedule.sehri_time
                result['iftar_passed'] = current_hour > schedule.iftar_time
            else:
                result['sehri_passed'] = False
                result['iftar_passed'] = False
            
            return result
        except Exception as e:
            _logger.error("Error in _get_ramadan_info: %s", e)
            return {'is_ramadan': False}

    def _get_calendars(self, today, settings):
        """Get calendar dates for different systems."""
        from ..models.dbsl_calendar_utils import gregorian_to_hijri, gregorian_to_bangla
        from datetime import timedelta

        result = {
            'english': {
                'year': today.year,
                'month': today.month,
                'day': today.day,
                'formatted': today.strftime('%d %B %Y'),
            }
        }

        if settings.get('show_hijri_calendar'):
            # Apply offset
            hijri_date = today + timedelta(days=settings.get('hijri_offset', 0))
            hijri = gregorian_to_hijri(hijri_date.year, hijri_date.month, hijri_date.day)
            result['hijri'] = {
                'year': hijri['year'],
                'month': hijri['month'],
                'day': hijri['day'],
                'month_name': hijri['month_name'],
                'formatted': f"{hijri['day']} {hijri['month_name']} {hijri['year']}",
            }

        if settings.get('show_bangla_calendar'):
            # Apply offset
            bangla_date = today + timedelta(days=settings.get('bangla_offset', 0))
            bangla = gregorian_to_bangla(bangla_date.year, bangla_date.month, bangla_date.day)
            result['bangla'] = {
                'year': bangla['year'],
                'month': bangla['month'],
                'day': bangla['day'],
                'month_name': bangla['month_name'],
                'formatted': f"{bangla['day']} {bangla['month_name']} {bangla['year']}",
            }

        return result

    def _get_holidays(self, company_id, today):
        """Get upcoming public holidays."""
        try:
            limit_date = fields.Date.add(today, days=30)
            leaves = request.env['resource.calendar.leaves'].sudo().search([
                ('resource_id', '=', False),
                ('date_from', '>=', datetime.combine(today, time.min)),
                ('date_from', '<=', datetime.combine(limit_date, time.max)),
                ('company_id', '=', company_id),
            ], order='date_from asc', limit=10)
            return [{
                'name': leave.name or 'Public Holiday',
                'date_from': str(leave.date_from.date()),
                'date_to': str(leave.date_to.date()),
            } for leave in leaves]
        except Exception:
            return []

    def _get_mandatory_days(self, company_id, today):
        """Get upcoming mandatory days."""
        try:
            limit_date = fields.Date.add(today, days=30)
            mandatory = request.env['hr.leave.mandatory.day'].sudo().search([
                ('start_date', '>=', today),
                ('start_date', '<=', limit_date),
                ('company_id', '=', company_id),
            ], order='start_date asc', limit=10)
            return [{
                'name': day.name,
                'start_date': str(day.start_date),
                'end_date': str(day.end_date),
            } for day in mandatory]
        except Exception:
            return []

        except Exception:
            return []

    def _get_notices(self, company_id):
        """Get active notices."""
        try:
            notices = request.env['dbsl.notice'].sudo().search([
                ('is_active', '=', True),
                ('company_id', '=', company_id),
            ], order='priority desc, date desc', limit=5)
            return [{
                'id': notice.id,
                'name': notice.name,
                'content': notice.content or '',
                'date': str(notice.date),
                'priority': notice.priority,
            } for notice in notices]
        except Exception:
            return []

    def _get_time_off(self, employee, today):
        """Get this month's time off summary."""
        try:
            month_start = today.replace(day=1)
            if today.month == 12:
                month_end = today.replace(year=today.year + 1, month=1, day=1)
            else:
                month_end = today.replace(month=today.month + 1, day=1)

            leaves = request.env['hr.leave'].sudo().search([
                ('employee_id', '=', employee.id),
                ('state', '=', 'validate'),
                ('date_from', '>=', datetime.combine(month_start, time.min)),
                ('date_from', '<', datetime.combine(month_end, time.min)),
            ])
            total_days = sum(leaves.mapped('number_of_days'))
            return {
                'taken_this_month': total_days,
                'leave_count': len(leaves),
            }
        except Exception:
            return {'taken_this_month': 0, 'leave_count': 0}

    def _is_leave_manager(self, user):
        """True if the user can approve Time Off (manager or officer)."""
        try:
            return (user.has_group('hr_holidays.group_hr_holidays_manager')
                    or user.has_group('hr_holidays.group_hr_holidays_user'))
        except Exception:
            return False

    def _get_time_off_requests(self, company_id):
        """Pending Time Off requests awaiting approval (manager view)."""
        try:
            leaves = request.env['hr.leave'].sudo().search([
                ('state', 'in', ('confirm', 'validate1')),
                ('company_id', 'in', (company_id, False)),
            ], order='date_from asc', limit=20)
            result = []
            for lr in leaves:
                result.append({
                    'id': lr.id,
                    'employee_name': lr.employee_id.name or '',
                    'leave_type': lr.holiday_status_id.name or '',
                    'date_from': str(lr.request_date_from) if lr.request_date_from else '',
                    'date_to': str(lr.request_date_to) if lr.request_date_to else '',
                    'number_of_days': lr.number_of_days,
                    'description': lr.name or '',
                    'state': lr.state,
                })
            return result
        except Exception:
            return []

    def _get_project_stats(self, user):
        """Get project and task stats for current user."""
        try:
            Task = request.env['project.task'].sudo()
            done = Task.search_count([('user_ids', 'in', [user.id]), ('state', '=', '1_done')])
            canceled = Task.search_count([('user_ids', 'in', [user.id]), ('state', '=', '1_canceled')])
            pending = Task.search_count([
                ('user_ids', 'in', [user.id]),
                ('state', 'not in', ['1_done', '1_canceled']),
            ])
            # Completed projects (all tasks done)
            projects = Task.search([('user_ids', 'in', [user.id])]).mapped('project_id')
            completed_projects = 0
            for project in projects:
                if project.task_ids and all(t.state == '1_done' for t in project.task_ids):
                    completed_projects += 1

            return {
                'completed_tasks': done,
                'pending_tasks': pending,
                'cancelled_tasks': canceled,
                'completed_projects': completed_projects,
                'total_projects': len(projects),
            }
        except Exception:
            return False

    def _get_sales_stats(self, user, company_id):
        """Get sales and lead stats."""
        try:
            sale_count = request.env['sale.order'].sudo().search_count([
                ('user_id', '=', user.id),
                ('state', '=', 'sale'),
                ('company_id', '=', company_id),
            ])
            sales_total = sum(request.env['sale.order'].sudo().search([
                ('user_id', '=', user.id),
                ('state', '=', 'sale'),
                ('company_id', '=', company_id),
            ]).mapped('amount_total'))

            lead_count = request.env['crm.lead'].sudo().search_count([
                ('user_id', '=', user.id),
                ('type', '=', 'lead'),
            ])
            opportunity_count = request.env['crm.lead'].sudo().search_count([
                ('user_id', '=', user.id),
                ('type', '=', 'opportunity'),
            ])

            return {
                'sale_count': sale_count,
                'sales_total': sales_total,
                'lead_count': lead_count,
                'opportunity_count': opportunity_count,
            }
        except Exception:
            return False

    def _get_birthdays(self, company_id, today):
        """Get today's birthdays."""
        try:
            employees = request.env['hr.employee'].sudo().search([
                ('company_id', '=', company_id),
                ('birthday', '!=', False),
            ])
            birthdays = []
            for emp in employees:
                if emp.birthday.month == today.month and emp.birthday.day == today.day:
                    birthdays.append({
                        'name': emp.name,
                        'message': f"Happy Birthday, {emp.name}!",
                    })
            return birthdays
        except Exception:
            return []

    def _get_special_days(self, company_id, today):
        """Get today's special days."""
        try:
            # Exact date match
            specials = request.env['dbsl.special.day'].sudo().search([
                ('company_id', '=', company_id),
                ('is_active', '=', True),
                ('date', '=', today),
            ])
            result = [{'name': s.name, 'message': s.message or ''} for s in specials]

            # Recurring yearly (same month and day, any year)
            recurring = request.env['dbsl.special.day'].sudo().search([
                ('company_id', '=', company_id),
                ('is_active', '=', True),
                ('recurring_yearly', '=', True),
                ('date', '!=', today),
            ])
            for s in recurring:
                if s.date.month == today.month and s.date.day == today.day:
                    result.append({'name': s.name, 'message': s.message or ''})
            return result
        except Exception:
            return []

    def _float_to_time(self, float_time):
        """Convert float time to HH:MM string."""
        hours = int(float_time)
        minutes = int(round((float_time - hours) * 60))
        period = 'AM' if hours < 12 else 'PM'
        display_hours = hours if hours <= 12 else hours - 12
        if display_hours == 0:
            display_hours = 12
        return f"{display_hours}:{minutes:02d} {period}"
