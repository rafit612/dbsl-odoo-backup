# -*- coding: utf-8 -*-

from datetime import datetime, timedelta
from odoo import api, fields, models, _
from pytz import timezone, UTC
# from odoo.tools.intervals import Intervals
from odoo.addons.resource.models.utils import Intervals

from datetime import datetime, time
from odoo.fields import Datetime
import logging

_logger = logging.getLogger(__name__)


class ZktecoCalculationWizard(models.TransientModel):
    _name = 'zkteco.calculation.wizard'

    def device_user_check_in_out(self, emp_id, time):
        """
        Retrieve the active attendance record for an employee.

        This method checks whether the specified employee currently has an
        open attendance entry (i.e., a record with `check_out` still empty).

        Args:
            emp_id (int): The ID of the employee to check.
            time (datetime): The current time or the time of check (currently unused in logic).

        Returns:
            int or None: The ID of the open attendance record if found, otherwise None.
        """
        domain = [
            ('employee_id', '=', emp_id),
            ('check_out', '=', False),
        ]

        # Only pair a check-out with an open check-in from the SAME day.
        # Without this, a forgotten check-out leaves a record open and the
        # NEXT day's first punch closes it — producing an attendance that spans
        # several days and making every day in between show as "Absent" in the
        # report. Restricting to the same calendar day keeps each day's
        # attendance self-contained.
        if time:
            day_start = datetime.combine(time.date(), datetime.min.time())
            day_end = datetime.combine(time.date(), datetime.max.time())
            domain += [
                ('check_in', '>=', day_start),
                ('check_in', '<=', day_end),
            ]

        attendances = self.env['hr.attendance'].search(
            domain, order='check_in desc', limit=1)

        if attendances:
            return attendances.id


    # def adjust_check_in_out_times(self, check_in, check_out):
    #     """
    #     Adjust employee check-in and check-out times based on company rules and user timezone.
    #
    #     This method performs the following operations:
    #         1. Converts `check_in` and `check_out` from UTC to the user's local timezone.
    #         2. Adjusts the `check_in` time:
    #             - If it's earlier than 8:15 AM, or before 1:00 AM, it is reset to 8:00 AM.
    #         3. Adjusts the `check_out` time (if provided):
    #             - Only applies adjustment if check-out is after 5:00 PM.
    #             - Rounds the minutes according to the following rules:
    #                 * 00-29 → 00
    #                 * 30-44 → 30
    #                 * 45-50 → 45
    #                 * 51-59 → Next hour (with minutes set to 00)
    #         4. Converts both times back to UTC (without timezone info).
    #
    #     Args:
    #         check_in (datetime): Original check-in time in UTC.
    #         check_out (datetime or None): Original check-out time in UTC (if available).
    #
    #     Returns:
    #         tuple: (adjusted_check_in, adjusted_check_out) as naive datetime objects in UTC.
    #     """
    #
    #     user_tz = timezone(self.env.user.tz) if self.env.user.tz else UTC
    #
    #     check_in_local = check_in.replace(tzinfo=UTC).astimezone(user_tz)
    #     check_out_local = check_out.replace(tzinfo=UTC).astimezone(user_tz) if check_out else None
    #
    #     if check_in_local.time() < time(8, 15) or check_in_local.time() < time(1, 0):
    #         check_in_local = check_in_local.replace(hour=8, minute=0, second=0, microsecond=0)
    #
    #     if check_out_local and check_out_local.time() > time(17, 0):
    #         hour = check_out_local.hour
    #         minute = check_out_local.minute
    #
    #         if 0 <= minute <= 29:
    #             minute = 0
    #         elif 30 <= minute <= 44:
    #             minute = 30
    #         elif 45 <= minute <= 50:
    #             minute = 45
    #         elif 51 <= minute <= 59:
    #             hour += 1
    #             minute = 0
    #
    #         check_out_local = check_out_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    #
    #     check_in = check_in_local.astimezone(UTC).replace(tzinfo=None)
    #     check_out = check_out_local.astimezone(UTC).replace(tzinfo=None) if check_out_local else None
    #
    #     return check_in, check_out

    def _close_stale_open_attendance(self, employee_id, current_punch_dt):
        """Close a forgotten/open attendance before a new check-in is created.

        Odoo's ``hr.attendance`` forbids a new check-in while the employee still
        has a record with no check-out ("hasn't checked out since ..."). When a
        device punch for a check-out is missing, that open record would block
        every following day. To stay self-contained per day (same rule as
        ``device_user_check_in_out``), any open attendance whose check-in is on
        an earlier day than the current punch is closed at 23:59:59 of its own
        LOCAL day, so the check-out does not display as the next calendar day
        in the user's timezone.
        """
        tz_update = self.env['ir.config_parameter'].sudo().get_param(
            'dps_zkteco_hr_payroll.tz_update'
        )
        tz_update = tz_update in [True, 'True', 'true', '1', 1]
        user_tz = timezone(self.env.user.tz) if (tz_update and self.env.user.tz) else UTC

        day_start = datetime.combine(current_punch_dt.date(), datetime.min.time())
        open_atts = self.env['hr.attendance'].search([
            ('employee_id', '=', employee_id),
            ('check_out', '=', False),
            ('check_in', '<', day_start),
        ])
        for att in open_atts:
            if tz_update and self.env.user.tz:
                check_in_local = att.check_in.replace(tzinfo=UTC).astimezone(user_tz)
                local_eod = user_tz.localize(
                    datetime.combine(check_in_local.date(), time(23, 59, 59))
                )
                end_of_day = local_eod.astimezone(UTC).replace(tzinfo=None)
            else:
                end_of_day = datetime.combine(att.check_in.date(), time(23, 59, 59))
            if end_of_day <= att.check_in:
                end_of_day = att.check_in + timedelta(seconds=1)
            att.write({'check_out': end_of_day})

    def adjust_check_in_out_times(self,check_in, check_out):
        """
        - TZ conversion ONLY if tz_update = True
        - Normalize early check-in
        - NO rounding on check-out
        """
        tz_update = self.env['ir.config_parameter'].sudo().get_param(
            'dps_zkteco_hr_payroll.tz_update'
        )
        tz_update = tz_update in [True, 'True', 'true', '1', 1]

        based_on_status = self.env['ir.config_parameter'].sudo().get_param(
            'dps_zkteco_hr_payroll.based_on_status'
        )
        based_on_status = based_on_status in [True, 'True', 'true', '1', 1]

        user_tz = timezone(self.env.user.tz) if (tz_update and self.env.user.tz) else UTC

        if tz_update:
            check_in_local = check_in.replace(tzinfo=UTC).astimezone(user_tz)
            check_out_local = (
                check_out.replace(tzinfo=UTC).astimezone(user_tz)
                if check_out else None
            )
        else:
            check_in_local = check_in
            check_out_local = check_out

        # ---------------- CHECK-IN NORMALIZATION ----------------
        # Previously any check-in before 08:15 was forced to 08:00. That assumes
        # a single fixed morning shift and corrupts real device times for early,
        # night and multi-shift workers (e.g. a genuine 02:16 check-in became
        # 08:00, which then fell AFTER a later 03:11 punch and tripped Odoo's
        # "Check Out earlier than Check In" constraint). The actual punch time is
        # kept so check-in/out stay in their true chronological order.

        # ---------------- CHECK-OUT (NO ROUNDING) ----------------
        if check_out_local and check_out_local.time() > time(17, 0):
            check_out_local = check_out_local.replace(microsecond=0)

        # ---------------- BACK TO UTC (ONLY IF TZ UPDATE) ----------------
        if tz_update:
            check_in = check_in_local.astimezone(UTC).replace(tzinfo=None)
            check_out = (
                check_out_local.astimezone(UTC).replace(tzinfo=None)
                if check_out_local else None
            )
        else:
            check_in = check_in_local
            check_out = check_out_local

        return check_in, check_out

    def get_leave_type_for_date(self, employee, dt):
        tz_update = self.env['ir.config_parameter'].sudo().get_param(
            'dps_zkteco_hr_payroll.tz_update'
        )
        tz_update = tz_update in [True, 'True', 'true', '1', 1]

        based_on_status = self.env['ir.config_parameter'].sudo().get_param(
            'dps_zkteco_hr_payroll.based_on_status'
        )
        based_on_status = based_on_status in [True, 'True', 'true', '1', 1]

        user_tz = timezone(self.env.user.tz) if (tz_update and self.env.user.tz) else UTC

        if tz_update:
            local_date = dt.replace(tzinfo=UTC).astimezone(user_tz).date()
        else:
            local_date = dt.date()

        leave_line = self.env['employee.leave.line'].search([
            ('employee_id', '=', employee.id),
            ('date', '=', local_date)
        ], limit=1)

        return leave_line.leave_type if leave_line else 'none'

    def _dedupe_punches(self, logs, threshold_seconds=15):
        """Collapse device-noise duplicate punches.

        The ZKTeco device frequently logs 2-4 entries within a few seconds
        for a single physical scan, sometimes with inconsistent status
        codes (e.g. check-in/check-out flipped). Feeding every one of
        those into the open/close pairing below creates spurious
        few-second "ghost" attendance records and leaves a real open
        check-in orphaned (later force-closed at 23:59:59). Keep only the
        first punch in each per-employee burst; mark the rest as
        calculated so they are not reprocessed but are not used either.
        """
        logs = logs.sorted('user_punch_time')
        last_kept_time_by_employee = {}
        dropped_ids = []
        kept = self.env['zkteco.device.logs']

        for log in logs:
            emp_id = log.employee_id.id
            last_time = last_kept_time_by_employee.get(emp_id)
            if last_time is not None and (log.user_punch_time - last_time).total_seconds() <= threshold_seconds:
                dropped_ids.append(log.id)
                continue
            kept |= log
            last_kept_time_by_employee[emp_id] = log.user_punch_time

        if dropped_ids:
            self.env['zkteco.device.logs'].browse(dropped_ids).write({'user_punch_calculated': True})
            _logger.info(
                "[ATT-CALC] Debounced %s near-duplicate punch log(s) (<= %ss apart)",
                len(dropped_ids), threshold_seconds,
            )

        return kept

    def _auto_close_stale_open_attendance(self):
        """Close leftover open attendance (check-in with no check-out) from
        any previous day, every time Calculate / Recalculate runs.

        An open attendance blocks every later check-in for that employee
        (Odoo's "hasn't checked out since ..." constraint) until the next
        device punch for them arrives — see ``_close_stale_open_attendance``,
        which only closes it reactively when a new punch for that SAME
        employee shows up. If the employee never punches again (resigned,
        device/network gap, a missed scan) or simply hasn't punched yet
        today, that open record stays open forever — 1 day, 1 week, 1
        month, 1 year old — and keeps blocking new attendance for them.
        Running this sweep first means Calculate/Recalculate always clears
        those out, whether or not a newer attendance already exists for
        the employee. Today's still-open shift is left alone since it may
        genuinely still be in progress.
        """
        tz_update = self.env['ir.config_parameter'].sudo().get_param(
            'dps_zkteco_hr_payroll.tz_update'
        )
        tz_update = tz_update in [True, 'True', 'true', '1', 1]
        user_tz = timezone(self.env.user.tz) if (tz_update and self.env.user.tz) else UTC

        # Use start-of-today in the LOCAL timezone (converted to UTC naive)
        # so that punches between local midnight and UTC midnight are not
        # incorrectly closed as "previous day" open attendance.
        if tz_update and self.env.user.tz:
            local_today = fields.Date.context_today(self)
            today_start_local = user_tz.localize(datetime.combine(local_today, datetime.min.time()))
            today_start = today_start_local.astimezone(UTC).replace(tzinfo=None)
        else:
            today_start = datetime.combine(fields.Date.context_today(self), datetime.min.time())

        open_atts = self.env['hr.attendance'].search([
            ('check_out', '=', False),
            ('check_in', '<', today_start),
        ])
        for att in open_atts:
            # Close at end of the LOCAL day so the check-out displays on the
            # same local date as the check-in (not the next day due to UTC offset).
            if tz_update and self.env.user.tz:
                check_in_local = att.check_in.replace(tzinfo=UTC).astimezone(user_tz)
                local_eod = user_tz.localize(
                    datetime.combine(check_in_local.date(), time(23, 59, 59))
                )
                end_of_day = local_eod.astimezone(UTC).replace(tzinfo=None)
            else:
                end_of_day = datetime.combine(att.check_in.date(), time(23, 59, 59))
            if end_of_day <= att.check_in:
                end_of_day = att.check_in + timedelta(seconds=1)
            att.write({'check_out': end_of_day})

        if open_atts:
            _logger.info(
                "[ATT-CALC] Auto-closed %s stale open attendance record(s) from previous day(s)",
                len(open_atts),
            )

    def calculate_attendance(self):
        # Multi-company fix: this is meant to process EVERY company's logs,
        # whether triggered by the daily cron or by a user manually clicking
        # "Calculate Attendance". Without sudo(), the searches below are
        # silently scoped by the global multi-company ir.rule to only the
        # companies currently active for whoever is running this method —
        # so a user with one company toggled active in the switcher would
        # only get that company calculated, with no warning that the other
        # 9 companies were skipped. sudo() bypasses that restriction (Odoo
        # skips ir.rule entirely when env.su is set — see models.py
        # _apply_ir_rules) so every company's data is always covered here.
        self = self.sudo()
        self._auto_close_stale_open_attendance()

        # =====================================================
        # CONFIG PARAMETERS
        # =====================================================
        tz_update = self.env['ir.config_parameter'].sudo().get_param(
            'dps_zkteco_hr_payroll.tz_update'
        )
        tz_update = tz_update in [True, 'True', 'true', '1', 1]

        based_on_status = self.env['ir.config_parameter'].sudo().get_param(
            'dps_zkteco_hr_payroll.based_on_status'
        )
        based_on_status = based_on_status in [True, 'True', 'true', '1', 1]

        user_tz = timezone(self.env.user.tz) if (tz_update and self.env.user.tz) else UTC

        # =====================================================
        # SHIFT MODE
        # =====================================================
        param_val = self.env['ir.config_parameter'].sudo().get_param(
            'dps_zkteco_hr_payroll.multiple_shift'
        )

        today = datetime.now(UTC) if tz_update else datetime.now()

        domain = [
            ('user_punch_time', '<=', today),
            ('user_punch_calculated', '=', False)
        ]

        attendance_log = self.env['zkteco.device.logs'].search(domain).sorted('user_punch_time')
        attendance_log = self._dedupe_punches(attendance_log)
        hr_attendance = self.env['hr.attendance']

        _logger.info(
            "[ATT-CALC] Start: %s log(s) to process | based_on_status=%s multiple_shift=%s",
            len(attendance_log), based_on_status, param_val,
        )

        if based_on_status:

            now_utc = Datetime.now()  # UTC, naive
            cutoff_time = now_utc + timedelta(minutes=5)

            # cutoff_time = now_utc + timedelta(hours=7)

            attendance_log = self.env['zkteco.device.logs'].search([
                ('user_punch_calculated', '=', False),
                ('employee_id', '!=', False),
                ('user_punch_time', '<=', cutoff_time),
            ], order='user_punch_time')
            attendance_log = self._dedupe_punches(attendance_log)

            logs_by_employee = {}

            # -------------------------------------------------
            # GROUP LOGS
            # -------------------------------------------------
            for log in attendance_log.filtered(lambda x: str(x.status) in ('0', '1')):

                # TZ NORMALIZATION — group by LOCAL date so that a punch at
                # local midnight (e.g. 00:30 Dhaka = previous UTC date) is
                # grouped with the correct local calendar day and not paired
                # with the previous day's check-in, which would produce a
                # check-out that displays on the next day in the user's TZ.
                if tz_update:
                    punch_time_aware = log.user_punch_time.replace(tzinfo=UTC).astimezone(user_tz)
                    punch_time = punch_time_aware.astimezone(UTC).replace(tzinfo=None)
                    punch_local_date = punch_time_aware.date()
                else:
                    punch_time = log.user_punch_time
                    punch_local_date = punch_time.date()

                key = (log.employee_id.id, punch_local_date)
                logs_by_employee.setdefault(key, []).append((log, punch_time))

            # -------------------------------------------------
            # PROCESS EACH EMPLOYEE / DAY (key is local date)
            # -------------------------------------------------
            for (employee_id, punch_date), entries in logs_by_employee.items():

                entries.sort(key=lambda x: x[1])

                pairs = []
                open_checkin_time = None
                open_checkin_log = None

                # -------------------------------------------------
                # SEQUENTIAL PAIRING (LOG-AWARE)
                # -------------------------------------------------
                for log, punch_time in entries:

                    if log.status == '0' and open_checkin_time is None:
                        open_checkin_time = punch_time
                        open_checkin_log = log

                    elif log.status == '1' and open_checkin_time:
                        if punch_time > open_checkin_time:
                            pairs.append((open_checkin_log, log))
                        open_checkin_time = None
                        open_checkin_log = None

                    elif log.status == '1' and not open_checkin_time:
                        pass

                    elif log.status == '0' and open_checkin_time:
                        pass

                if not pairs:
                    continue

                used_log_ids = set()

                # -------------------------------------------------
                # CREATE ATTENDANCE
                # -------------------------------------------------
                for idx, (in_log, out_log) in enumerate(pairs, start=1):
                    check_in, check_out = self.adjust_check_in_out_times(
                        in_log.user_punch_time,
                        out_log.user_punch_time
                    )

                    hr_attendance.create({
                        'employee_id': employee_id,
                        'check_in': check_in,
                        'check_out': check_out,
                        'punch_date': punch_date,
                        'leave_type': self.get_leave_type_for_date(
                            self.env['hr.employee'].browse(employee_id),
                            check_in
                        ),
                    })

                    used_log_ids.add(in_log.id)
                    used_log_ids.add(out_log.id)

                if used_log_ids:
                    self.env['zkteco.device.logs'].browse(list(used_log_ids)).write({
                        'user_punch_calculated': True
                    })

            return

        # =====================================================
        # ⬇️ EXISTING LOGIC (UNCHANGED)
        # =====================================================

        # =====================================================
        # SINGLE SHIFT
        # =====================================================
        if param_val in [False, 'False', 'false', '0', 0, None, '']:

            minimal_attendance = self.env['ir.config_parameter'].sudo().get_param(
                'dps_zkteco_hr_payroll.minimal_attendance'
            )

            single_shift_logs = attendance_log.filtered(lambda x: x.employee_id)
            total_logs = len(single_shift_logs)
            _logger.info("[ATT-CALC] Single-shift: processing %s log(s) with an employee", total_logs)

            # PERFORMANCE: track each employee's currently-open attendance in
            # memory so the loop never calls hr.attendance.search(). Every search
            # used to flush the pending rows and force the stored worked-hours /
            # break / shortfall computes (all resource-calendar queries) to run
            # one record at a time — the reason a 14k backlog took ~16 minutes.
            # With no per-log search the creates/writes stay pending and those
            # computes run once, batched, at the final flush.
            open_map = {}
            if not minimal_attendance:
                existing_open = hr_attendance.search([
                    ('employee_id', 'in', single_shift_logs.employee_id.ids),
                    ('check_out', '=', False),
                ], order='check_in asc')
                for att in existing_open:
                    open_map[att.employee_id.id] = att

            for index, log in enumerate(single_shift_logs, start=1):

                if index % 500 == 0 or index == total_logs:
                    # Flush in batches of 500 so the deferred computes and
                    # pending records don't pile up in memory. This keeps the
                    # run within reach of low-resource servers while still
                    # batching the calendar computes (500 at a time instead of
                    # one record at a time). We flush (not commit) so the whole
                    # run stays a single atomic transaction — important because
                    # calculate_attendance is also called inline from the ADMS
                    # push controller, where a mid-run commit would break the
                    # request's transaction.
                    self.env.flush_all()
                    _logger.info("[ATT-CALC] Single-shift progress: %s/%s", index, total_logs)

                if tz_update:
                    punch_time_aware = log.user_punch_time.replace(tzinfo=UTC).astimezone(user_tz)
                    punch_time = punch_time_aware.astimezone(UTC).replace(tzinfo=None)
                    punch_local_date = punch_time_aware.date()
                else:
                    punch_time = log.user_punch_time
                    punch_local_date = punch_time.date()

                if minimal_attendance:
                    attendance = hr_attendance.search([
                        ('employee_id', '=', log.employee_id.id),
                        ('punch_date', '=', punch_local_date)
                    ], limit=1)

                    if attendance:
                        if punch_time > attendance.check_in:
                            _, out = self.adjust_check_in_out_times(
                                attendance.check_in, punch_time
                            )
                            attendance.write({'check_out': out})
                    else:
                        self._close_stale_open_attendance(log.employee_id.id, punch_time)
                        check_in, _ = self.adjust_check_in_out_times(punch_time, None)
                        hr_attendance.create({
                            'employee_id': log.employee_id.id,
                            'check_in': check_in,
                            'punch_date': punch_local_date,
                            'leave_type': self.get_leave_type_for_date(
                                log.employee_id, punch_time
                            ),
                        })

                else:
                    emp_id = log.employee_id.id
                    open_att = open_map.get(emp_id)

                    # Compute the LOCAL date of the open attendance check-in
                    # for date comparison. Using UTC .date() would cause a
                    # punch at local midnight (e.g. 00:30 Dhaka = previous UTC
                    # day) to be treated as same-day and incorrectly used as
                    # a check-out, producing a check-out that displays on the
                    # next local calendar day.
                    if open_att is not None and open_att.check_in:
                        if tz_update:
                            open_att_local_date = (
                                open_att.check_in.replace(tzinfo=UTC)
                                .astimezone(user_tz).date()
                            )
                        else:
                            open_att_local_date = open_att.check_in.date()
                    else:
                        open_att_local_date = None

                    # Same-day open record (local date) -> this punch closes it.
                    if open_att is not None and open_att_local_date == punch_local_date:
                        _, out = self.adjust_check_in_out_times(
                            open_att.check_in, punch_time
                        )
                        if out and out > open_att.check_in:
                            open_att.write({'check_out': out})
                            open_map.pop(emp_id, None)
                    else:
                        # Prior-day open record (missed check-out) -> close it at
                        # end of its own LOCAL day before opening a new check-in.
                        if (open_att is not None and open_att_local_date is not None
                                and open_att_local_date < punch_local_date):
                            if tz_update and self.env.user.tz:
                                check_in_local = open_att.check_in.replace(tzinfo=UTC).astimezone(user_tz)
                                local_eod = user_tz.localize(
                                    datetime.combine(check_in_local.date(), time(23, 59, 59))
                                )
                                end_of_day = local_eod.astimezone(UTC).replace(tzinfo=None)
                            else:
                                end_of_day = datetime.combine(
                                    open_att.check_in.date(), time(23, 59, 59)
                                )
                            if end_of_day <= open_att.check_in:
                                end_of_day = open_att.check_in + timedelta(seconds=1)
                            open_att.write({'check_out': end_of_day})
                            open_map.pop(emp_id, None)

                        check_in, _ = self.adjust_check_in_out_times(punch_time, None)
                        new_att = hr_attendance.create({
                            'employee_id': emp_id,
                            'check_in': check_in,
                            'leave_type': self.get_leave_type_for_date(
                                log.employee_id, punch_time
                            ),
                        })
                        open_map[emp_id] = new_att

                log.user_punch_calculated = True

            _logger.info("[ATT-CALC] Single-shift: done, %s log(s) processed", total_logs)

        # =====================================================
        # MULTI SHIFT (UNCHANGED)
        # =====================================================
        else:
            logs_by_employee = {}

            for log in attendance_log.filtered(lambda x: x.employee_id):

                if tz_update:
                    punch_time_aware = log.user_punch_time.replace(tzinfo=UTC).astimezone(user_tz)
                    punch_time = punch_time_aware.astimezone(UTC).replace(tzinfo=None)
                    punch_local_date = punch_time_aware.date()
                else:
                    punch_time = log.user_punch_time
                    punch_local_date = punch_time.date()

                key = (log.employee_id.id, punch_local_date)
                logs_by_employee.setdefault(key, []).append((log, punch_time))

            for (employee_id, punch_date), log_entries in logs_by_employee.items():
                log_entries.sort(key=lambda x: x[1])
                punch_times = [pt for _, pt in log_entries]

                if len(punch_times) < 2:
                    continue

                check_in, check_out = punch_times[0], punch_times[-1]
                check_in, check_out = self.adjust_check_in_out_times(
                    check_in, check_out
                )

                attendance = hr_attendance.search([
                    ('employee_id', '=', employee_id),
                    ('punch_date', '=', punch_date)
                ], limit=1)

                vals = {
                    'check_in': check_in,
                    'check_out': check_out,
                    'leave_type': self.get_leave_type_for_date(
                        self.env['hr.employee'].browse(employee_id),
                        check_in
                    ),
                    'punch_date': punch_date,
                }

                if attendance:
                    attendance.write(vals)
                else:
                    vals['employee_id'] = employee_id
                    attendance = hr_attendance.create(vals)

                attendance.multiple_checkin_ids.unlink()

                for i in range(0, len(punch_times), 2):
                    self.env['multiple.punch'].create({
                        'attendance_id': attendance.id,
                        'count': i // 2 + 1,
                        'check_in': punch_times[i],
                        'check_out': punch_times[i + 1] if i + 1 < len(punch_times) else None,
                    })

                for log, _ in log_entries:
                    log.user_punch_calculated = True


class MultiplePuching(models.Model):
    _name = 'multiple.punch'
    _description = 'Multiple Punch'

    attendance_id = fields.Many2one('hr.attendance', string='Attendance', ondelete='cascade', copy=False)
    employee_id = fields.Many2one('hr.employee', string='Employee', related='attendance_id.employee_id', copy=False,
                                  store=True)
    count = fields.Integer(string='Count', store=True, copy=False)
    check_in = fields.Datetime(string="Check In", store=True, copy=False)
    check_out = fields.Datetime(string="Check Out", store=True, copy=False)
    break_time = fields.Float(string="Break Time", compute="_compute_work_hours_and_breaks", store=True)
    worked_hours = fields.Float(string="Total Worked Hours", compute="_compute_work_hours_and_breaks", store=True,
                                copy=False)
    actual_worked_hours = fields.Float(string="Actual Worked Hours", compute="_compute_work_hours_and_breaks",
                                       store=True, copy=False)

    @api.depends("check_in", "check_out", "employee_id")
    def _compute_work_hours_and_breaks(self):
        for attendance in self:
            worked_hours = 0.0
            break_time = 0.0
            actual_worked_hours = 0.0

            if attendance.check_in and attendance.check_out:
                delta = attendance.check_out - attendance.check_in
                worked_hours = delta.total_seconds() / 3600.0  # in hours

            if not attendance.check_in or not attendance.check_out or not attendance.employee_id.resource_calendar_id:
                attendance.worked_hours = worked_hours
                attendance.break_time = 0.0
                attendance.actual_worked_hours = worked_hours
                continue

            user_tz = self.env.user.tz or "UTC"
            local_tz = timezone(user_tz)
            check_in = attendance.check_in.astimezone(local_tz)
            check_out = attendance.check_out.astimezone(local_tz)

            check_in_day = str(check_in.weekday())
            check_out_day = str(check_out.weekday())

            working_schedule = attendance.employee_id.resource_calendar_id
            relevant_attendances = [
                att for att in working_schedule.attendance_ids
                if att.day_period == "lunch" and att.dayofweek in {check_in_day, check_out_day}
            ]

            for att in relevant_attendances:
                start_time = att.hour_from
                end_time = att.hour_to

                break_start = check_in.replace(hour=int(start_time), minute=int((start_time % 1) * 60))
                break_end = check_in.replace(hour=int(end_time), minute=int((end_time % 1) * 60))

                if check_in <= break_start <= check_out and check_in <= break_end <= check_out:
                    break_duration = (break_end - break_start).total_seconds() / 3600.0
                    break_time += break_duration

            actual_worked_hours = worked_hours - break_time

            # Assign all computed values
            attendance.worked_hours = round(worked_hours, 2)
            attendance.break_time = round(break_time, 2)
            attendance.actual_worked_hours = round(actual_worked_hours, 2)


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    break_time = fields.Float(compute="_compute_calculated_attendance_break_time", store=True)
    multiple_checkin_ids = fields.One2many('multiple.punch', 'attendance_id', string='Multiple Checkins')

    @api.depends("check_in", "check_out", "employee_id")
    def _compute_calculated_attendance_break_time(self):
        """
        Compute the total break time (in hours) for an employee within a given attendance record.

        This calculation is based on:
        - The employee's working schedule (`resource_calendar_id`).
        - The attendance record's check-in and check-out times.
        - Lunch break rules defined in the employee's schedule.

        Steps:
        1. Validate that check-in, check-out, and working schedule exist.
        2. Convert check-in and check-out times to the user's timezone.
        3. Identify lunch periods defined in the schedule for the relevant weekdays.
        4. Calculate total break duration that falls within the attendance period.
        5. Store the result as `break_time` in hours, rounded to two decimal places.

        Assumptions:
        - Breaks considered are those marked as `day_period='lunch'` in attendance rules.
        - Only breaks fully within the attendance window are counted.

        Raises:
        - No explicit errors, but invalid or missing data will result in 0.0 break time.
        """
        for attendance in self:
            if not attendance.check_in or not attendance.check_out or not attendance.employee_id.resource_calendar_id:
                attendance.break_time = 0.0
                continue

            check_in_utc = attendance.check_in
            check_out_utc = attendance.check_out
            employee = attendance.employee_id
            working_schedule = employee.resource_calendar_id

            user_tz = self.env.user.tz or "UTC"
            local_tz = timezone(user_tz)

            check_in = check_in_utc.astimezone(local_tz)
            check_out = check_out_utc.astimezone(local_tz)

            check_in_day = str(check_in.weekday())
            check_out_day = str(check_out.weekday())

            relevant_attendances = [
                att for att in working_schedule.attendance_ids
                if att.day_period == "lunch" and att.dayofweek in {check_in_day, check_out_day}
            ]

            total_break_time = 0.0  # Initialize total break time accumulator

            for att in relevant_attendances:
                start_time = att.hour_from
                end_time = att.hour_to

                break_start = check_in.replace(hour=int(start_time), minute=int((start_time % 1) * 60))
                break_end = check_in.replace(hour=int(end_time), minute=int((end_time % 1) * 60))

                if check_in <= break_start <= check_out and check_in <= break_end <= check_out:
                    break_duration = (break_end - break_start).total_seconds() / 3600  # Convert to hours
                    total_break_time += break_duration

            attendance.break_time = round(total_break_time, 2)

    @api.depends('check_in', 'check_out')
    def _compute_worked_hours(self):
        """
        Compute the total worked hours for an attendance record.

        This calculation:
        - Considers the employee's calendar and its time zone.
        - Excludes lunch break intervals from the total worked time.
        - Converts check-in and check-out times to the employee's calendar timezone.

        Steps:
        1. Validate the presence of check-in, check-out, and employee record.
        2. Determine the employee's working calendar and corresponding timezone.
        3. Calculate intervals for attendance, excluding lunch breaks.
        4. Convert the total duration from seconds to hours and assign to `worked_hours`.

        Behavior:
        - If mandatory data (check-in, check-out, employee) is missing, `worked_hours` will be set to `False`.

        Notes:
        - Relies on `_get_employee_calendar()` and `_employee_attendance_intervals()` for calendar and break handling.
        - Does not raise errors; missing or invalid calendar defaults to `False` (handled gracefully).

        Raises:
        - No explicit exceptions. If data is missing, worked hours remain unset (False).
        """
        for attendance in self:
            if attendance.check_out and attendance.check_in and attendance.employee_id:
                calendar = attendance._get_employee_calendar() or attendance.employee_id.resource_calendar_id
                if not calendar:
                    attendance.worked_hours = 0.0
                    continue

                try:
                    tz = timezone(calendar.tz)
                except Exception:
                    attendance.worked_hours = 0.0
                    continue

                check_in_tz = attendance.check_in.astimezone(tz)
                check_out_tz = attendance.check_out.astimezone(tz)

                lunch_intervals = attendance.employee_id._employee_attendance_intervals(
                    check_in_tz, check_out_tz, lunch=True
                )

                attendance_intervals = Intervals([(check_in_tz, check_out_tz, attendance)]) - lunch_intervals

                total_seconds = sum((interval[1] - interval[0]).total_seconds() for interval in attendance_intervals)
                attendance.worked_hours = total_seconds / 3600.0
            else:
                attendance.worked_hours = False
