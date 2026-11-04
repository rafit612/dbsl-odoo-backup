# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#
################################################################################
import logging
import pytz
from datetime import datetime, timedelta
from odoo import fields, models, api, _

_logger = logging.getLogger(__name__)


class HrAttendance(models.Model):
    """Inherit the module to add late check-in tracking with tolerance"""
    _inherit = 'hr.attendance'

    late_check_in = fields.Integer(
        string="Actual Late Time (Minutes)",
        compute="_compute_late_check_in",
        help="This shows the actual duration of the employee's tardiness (without tolerance).",
        store=True)

    tolerance_late_time = fields.Integer(
        string="Counted Late Time (Minutes)",
        compute="_compute_tolerance_late_time",
        help="Late time after applying tolerance settings. 0 means within tolerance limit.",
        store=True)

    is_within_tolerance = fields.Boolean(
        string="Within Tolerance",
        compute="_compute_tolerance_late_time",
        help="True if the employee is within the late tolerance limit.",
        store=True)

    late_check_in_id = fields.Many2one(
        'late.check.in',
        string="Late Check-in Record",
        help="Related late check-in record if created")

    # ZK Machine Integration
    zk_punch_ids = fields.One2many(
        'zk.machine.attendance', 'hr_attendance_id',
        string='Device Punches',
        help='Raw punch records from biometric device that contributed to this attendance')

    zk_punch_count = fields.Integer(
        string='Punch Count',
        compute='_compute_zk_punch_count',
        store=True,
        help='Number of device punches linked to this attendance')

    # ── Export-friendly split columns ─────────────────────────────────────────
    # One attendance = one row with its date, time and device for check-in and
    # check-out side by side. Exporting the Device Punches one2many instead
    # spreads a single attendance over several Excel rows.
    dotbd_employee_code = fields.Char(string='Employee Code', compute='_compute_dotbd_employee_code')
    dotbd_employee_name = fields.Char(string='Employee Name', related='employee_id.name')
    check_in_date = fields.Date(
        string='Check In Date', compute='_compute_split_check_times', store=True,
        help="Check-in date in the employee's timezone.")
    check_in_time = fields.Char(
        string='Check In Time', compute='_compute_split_check_times', store=True,
        help="Check-in time (HH:MM:SS) in the employee's timezone.")
    check_out_date = fields.Date(
        string='Check Out Date', compute='_compute_split_check_times', store=True,
        help="Check-out date in the employee's timezone.")
    check_out_time = fields.Char(
        string='Check Out Time', compute='_compute_split_check_times', store=True,
        help="Check-out time (HH:MM:SS) in the employee's timezone.")
    check_in_device_id = fields.Many2one(
        'biometric.device.details', string='Check In Device',
        compute='_compute_check_devices', store=True, index=True,
        help='Device of the first punch of this attendance.')
    check_out_device_id = fields.Many2one(
        'biometric.device.details', string='Check Out Device',
        compute='_compute_check_devices', store=True, index=True,
        help='Device of the last punch of this attendance (empty while the '
             'employee has not checked out).')

    attendance_source = fields.Selection([
        ('biometric', 'Biometric Device'),
        ('mobile_app', 'Mobile App'),
        ('web', 'Web Browser'),
        ('manual', 'Manual Entry'),
        ('system', 'System Generated')
    ], string='Attendance Source', compute='_compute_attendance_source', store=True,
       help='Source of this attendance record')

    # ── Source tracking fields (written by OdooHub / other mobile APIs) ───────
    # These are defined here so they exist even when odoo_messenger_api is not
    # installed.  Independent module — no cross-dependency.
    in_browser = fields.Char(
        string='Check-in Source',
        help='Browser or app name used for check-in (e.g. "Odoo Messenger App")')
    out_browser = fields.Char(
        string='Check-out Source',
        help='Browser or app name used for check-out (e.g. "Odoo Messenger App")')
    in_mode = fields.Char(
        string='Check-in Mode',
        help='Mode used for check-in (e.g. "manual")')
    out_mode = fields.Char(
        string='Check-out Mode',
        help='Mode used for check-out (e.g. "manual")')

    # ── Display helpers ───────────────────────────────────────────────────────
    attendance_source_icon = fields.Html(
        string='Source', compute='_compute_attendance_source_icon', store=False,
        help='Colored badge showing attendance source')

    checkin_distance = fields.Float(
        string='Check-in Distance (m)', compute='_compute_checkin_distance',
        store=True, digits=(10, 1),
        help='Distance in meters between check-in GPS and nearest ZK device')

    has_checkin_location = fields.Boolean(
        string='Has Check-in Location', compute='_compute_has_location', store=True)
    has_checkout_location = fields.Boolean(
        string='Has Check-out Location', compute='_compute_has_location', store=True)

    # ── Plan 2: HR review / flag / audit trail ────────────────────────────────
    # A flagged record is one whose check-in or check-out the module had to
    # FABRICATE (auto-close, assumed check-in) instead of reading a real device
    # punch. It is created normally so Odoo is never blocked, but marked here so
    # HR can review/correct it. See biometric_device_details._flag_attendance().
    dotbd_close_type = fields.Selection([
        ('device', 'Real Device Punch'),
        ('auto_last_punch', 'Auto — Last Real Punch'),
        ('auto_shift_end', 'Auto — Shift/Roster End'),
        ('auto_eod', 'Auto — End of Day (23:59)'),
        ('assumed_check_in', 'Assumed Check-In (was missing)'),
        ('manual_correction', 'Manual HR Correction'),
    ], string='Close Type', default='device', index=True, copy=False,
       help='How the check-in/check-out on this record was determined. Anything '
            'other than "Real Device Punch" is a value the module inferred.')

    dotbd_flag_reason = fields.Selection([
        ('missing_check_out', 'Missing Check-Out'),
        ('missing_check_in', 'Missing Check-In'),
        ('auto_closed', 'Auto-Closed at Shift End'),
        ('over_max_hours', 'Exceeded Max Shift Length'),
        ('duplicate', 'Duplicate Punch'),
        ('no_schedule', 'No Work Schedule Found'),
        ('suspect_direction', 'Suspected Wrong Direction'),
        ('off_schedule', 'Off-Schedule Punch (outside roster)'),
        ('over_max_late', 'Late Beyond Maximum (no penalty counted)'),
    ], string='Flag Reason', index=True, copy=False,
       help='Why this attendance was flagged for HR review.')

    dotbd_needs_review = fields.Boolean(
        string='Needs HR Review', default=False, index=True, copy=False,
        help='True when the module fabricated a time on this record. '
             'HR should confirm or correct it.')

    dotbd_review_state = fields.Selection([
        ('pending', 'Pending Review'),
        ('approved', 'Approved'),
        ('corrected', 'Corrected'),
    ], string='Review State', index=True, copy=False,
       help='Pending: fabricated, not yet checked by HR. '
            'Approved: HR confirmed the fabricated time is acceptable. '
            'Corrected: HR edited the time.')

    dotbd_flag_note = fields.Char(
        string='Flag Note', copy=False,
        help='Human-readable explanation of what the module did and why.')

    dotbd_original_check_in = fields.Datetime(
        string='Original Check-In', copy=False, readonly=True,
        help='Check-in as first recorded, before any HR correction.')
    dotbd_original_check_out = fields.Datetime(
        string='Original Check-Out', copy=False, readonly=True,
        help='Check-out as first recorded (may be fabricated), before any HR correction.')
    dotbd_reviewed_by = fields.Many2one(
        'res.users', string='Reviewed By', copy=False, readonly=True)
    dotbd_reviewed_on = fields.Datetime(
        string='Reviewed On', copy=False, readonly=True)

    dotbd_flag_badge = fields.Html(
        string='Review', compute='_compute_dotbd_flag_badge', store=False,
        help='Colored badge showing the review state of this record.')

    @api.depends('dotbd_needs_review', 'dotbd_review_state', 'dotbd_flag_reason')
    def _compute_dotbd_flag_badge(self):
        labels = dict(self._fields['dotbd_flag_reason'].selection)
        for rec in self:
            if not rec.dotbd_needs_review and rec.dotbd_review_state != 'pending':
                rec.dotbd_flag_badge = ''
                continue
            reason = labels.get(rec.dotbd_flag_reason, 'Review')
            if rec.dotbd_review_state == 'approved':
                rec.dotbd_flag_badge = (
                    '<span style="background:#28a745;color:#fff;border-radius:8px;'
                    'padding:2px 8px;font-size:11px;">✔ Approved</span>')
            elif rec.dotbd_review_state == 'corrected':
                rec.dotbd_flag_badge = (
                    '<span style="background:#7c7cff;color:#fff;border-radius:8px;'
                    'padding:2px 8px;font-size:11px;">✎ Corrected</span>')
            else:
                rec.dotbd_flag_badge = (
                    '<span style="background:#dc3545;color:#fff;border-radius:8px;'
                    f'padding:2px 8px;font-size:11px;">⚠ {reason}</span>')

    # ── Safety-net field ──────────────────────────────────────────────────────
    # Prevents JS crash from stale column_invisible="(bool(not auto_punch_out))"
    # references left in the database by uninstalled / third-party modules.
    # Always False, no behaviour change.
    auto_punch_out = fields.Boolean(
        string='Auto Punch Out',
        compute='_compute_auto_punch_out',
        store=False,
        help='Safety-net field: always False. Prevents JS crash from stale '
             'view references left by uninstalled modules.')

    @api.depends()
    def _compute_auto_punch_out(self):
        for rec in self:
            rec.auto_punch_out = False

    @api.depends('in_latitude', 'in_longitude', 'out_latitude', 'out_longitude')
    def _compute_has_location(self):
        for rec in self:
            rec.has_checkin_location = bool(rec.in_latitude and rec.in_longitude)
            rec.has_checkout_location = bool(rec.out_latitude and rec.out_longitude)

    @api.depends('zk_punch_ids')
    def _compute_zk_punch_count(self):
        """Count the number of ZK punches linked to this attendance"""
        for rec in self:
            rec.zk_punch_count = len(rec.zk_punch_ids)

    @api.depends('employee_id')
    def _compute_dotbd_employee_code(self):
        for rec in self:
            rec.dotbd_employee_code = rec.employee_id._dotbd_employee_code() if rec.employee_id else False

    @api.depends('check_in', 'check_out', 'employee_id.tz')
    def _compute_split_check_times(self):
        for rec in self:
            tz_name = (rec.employee_id.tz or rec.employee_id.company_id.resource_calendar_id.tz
                       or self.env.user.tz or 'UTC')
            try:
                tz = pytz.timezone(tz_name)
            except pytz.UnknownTimeZoneError:
                tz = pytz.UTC
            for field in ('check_in', 'check_out'):
                value = rec[field]
                if value:
                    local = pytz.utc.localize(value).astimezone(tz)
                    rec[field + '_date'] = local.date()
                    rec[field + '_time'] = local.strftime('%H:%M:%S')
                else:
                    rec[field + '_date'] = False
                    rec[field + '_time'] = False

    @api.depends('check_out', 'zk_punch_ids.device_id', 'zk_punch_ids.punching_time')
    def _compute_check_devices(self):
        for rec in self:
            punches = rec.zk_punch_ids.filtered('punching_time').sorted('punching_time')
            rec.check_in_device_id = punches[:1].device_id
            rec.check_out_device_id = punches[-1:].device_id \
                if rec.check_out and len(punches) > 1 else False

    @api.depends('zk_punch_ids', 'in_browser')
    def _compute_attendance_source(self):
        """Determine the source of attendance record."""
        for rec in self:
            if rec.zk_punch_ids:
                rec.attendance_source = 'biometric'
            elif rec.in_browser and any(
                keyword in (rec.in_browser or '')
                for keyword in ('Messenger', 'OdooHub', 'Mobile', 'mobile', 'Flutter')
            ):
                rec.attendance_source = 'mobile_app'
            elif rec.in_browser:
                rec.attendance_source = 'web'
            else:
                rec.attendance_source = 'manual'

    def _compute_attendance_source_icon(self):
        """Render a colored badge showing where the punch came from."""
        for rec in self:
            src = rec.attendance_source
            if src == 'biometric':
                rec.attendance_source_icon = (
                    '<span style="background:#7c7cff;color:#fff;border-radius:8px;'
                    'padding:2px 8px;font-size:11px;">🔐 ZK Device</span>'
                )
            elif src == 'mobile_app':
                rec.attendance_source_icon = (
                    '<span style="background:#28a745;color:#fff;border-radius:8px;'
                    'padding:2px 8px;font-size:11px;">📱 Mobile App</span>'
                )
            elif src == 'web':
                rec.attendance_source_icon = (
                    '<span style="background:#ffc107;color:#333;border-radius:8px;'
                    'padding:2px 8px;font-size:11px;">🌐 Web</span>'
                )
            elif src == 'system':
                rec.attendance_source_icon = (
                    '<span style="background:#6c757d;color:#fff;border-radius:8px;'
                    'padding:2px 8px;font-size:11px;">⚙️ System</span>'
                )
            else:
                rec.attendance_source_icon = (
                    '<span style="background:#6c757d;color:#fff;border-radius:8px;'
                    'padding:2px 8px;font-size:11px;">✏️ Manual</span>'
                )

    @api.depends('in_latitude', 'in_longitude')
    def _compute_checkin_distance(self):
        """Calculate distance between check-in GPS and nearest ZK device."""
        import math
        for rec in self:
            if not (rec.in_latitude and rec.in_longitude):
                rec.checkin_distance = 0
                continue
            devices = self.env['biometric.device.details'].sudo().search([
                ('latitude', '!=', 0), ('longitude', '!=', 0),
            ])
            if not devices:
                rec.checkin_distance = 0
                continue
            min_dist = float('inf')
            for dev in devices:
                lat1 = math.radians(rec.in_latitude)
                lon1 = math.radians(rec.in_longitude)
                lat2 = math.radians(dev.latitude)
                lon2 = math.radians(dev.longitude)
                dlat = lat2 - lat1
                dlon = lon2 - lon1
                a = math.sin(dlat / 2) ** 2 + (
                    math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
                )
                dist = 6371000 * (2 * math.asin(math.sqrt(a)))
                if dist < min_dist:
                    min_dist = dist
            rec.checkin_distance = round(min_dist, 1)

    @staticmethod
    def _dotbd_select_shift_line(day_schedules, check_in_hour):
        """Return the schedule line whose shift START this check-in belongs to.

        Night-shift safe. A weekday can carry both an evening start line
        (e.g. 21:00->24:00) and an early-morning TAIL line (00:00->06:00) that
        is really the roll-over of the PREVIOUS night's shift. The old code took
        the global ``min(hour_from)`` and so treated 00:00 as the start, marking
        an on-time 21:00 punch as ~21 hours late. Priority:
          1. the line whose [from, to) window contains the check-in — and among
             those the LARGEST hour_from (the actual current shift start);
          2. otherwise the next upcoming line at/after the check-in (early
             arrival -> not late);
          3. otherwise the latest-starting line of the day.
        """
        containing = [s for s in day_schedules
                      if s.hour_from <= check_in_hour < (
                          s.hour_to if s.hour_to > s.hour_from else 24.0)]
        if containing:
            return max(containing, key=lambda s: s.hour_from)
        upcoming = [s for s in day_schedules if s.hour_from >= check_in_hour]
        if upcoming:
            return min(upcoming, key=lambda s: s.hour_from)
        return max(day_schedules, key=lambda s: s.hour_from)

    @api.depends('check_in', 'employee_id.resource_calendar_id.attendance_ids')
    def _compute_late_check_in(self):
        """Calculate actual late check-in minutes without applying tolerance.

        Only the FIRST check-in of the day is ever counted as late.
        Subsequent check-ins (after a check-out and re-entry) always get
        late_check_in = 0 so they never generate a late penalty.
        """
        # Pre-compute first check-in per (employee, local_date) for the whole
        # batch — one query per unique employee+day, not one per record.
        _user_tz = pytz.timezone(self.env.user.tz or 'UTC')
        first_map = self._first_checkin_map()

        for rec in self:
            rec.late_check_in = 0
            if not rec.check_in or not rec.employee_id:
                continue

            # Skip late calculation for non-first punches
            local_date = pytz.utc.localize(rec.check_in).astimezone(_user_tz).date()
            first_ci = first_map.get((rec.employee_id.id, local_date))
            if first_ci and abs((rec.check_in - first_ci).total_seconds()) > 60:
                continue

            # Get resource calendar from employee or contract
            calendar = None
            # Try to get calendar from current contract/version
            try:
                # Odoo 19: employee has version_id instead of direct calendar
                if hasattr(rec.employee_id, 'current_version_id') and rec.employee_id.current_version_id:
                    calendar = rec.employee_id.current_version_id.resource_calendar_id
                elif hasattr(rec.employee_id, '_get_contracts'):
                    contracts = rec.employee_id._get_contracts(rec.check_in.date())
                    if contracts and rec.employee_id.id in contracts:
                        contract_versions = contracts[rec.employee_id.id]
                        if contract_versions and hasattr(contract_versions, 'resource_calendar_id'):
                            calendar = contract_versions.resource_calendar_id
            except Exception as e:
                _logger.debug("Could not get contract calendar for %s: %s", rec.employee_id.name, e)

            if not calendar:
                # Odoo 19: resource_calendar_id is on version
                if hasattr(rec.employee_id, 'current_version_id') and rec.employee_id.current_version_id:
                    calendar = rec.employee_id.current_version_id.resource_calendar_id
                elif hasattr(rec.employee_id, 'resource_calendar_id'):
                    calendar = rec.employee_id.resource_calendar_id
                else:
                    calendar = rec.employee_id.company_id.resource_calendar_id

            if not calendar:
                continue

            # Convert check_in using the calendar's timezone (same tz as hour_from).
            # calendar.tz takes priority because hour_from is stored in calendar.tz.
            # This matches the priority order used by Odoo 19's _get_tz().
            cal_tz_name = (calendar.tz
                           or rec.employee_id.tz
                           or (rec.employee_id.current_version_id.resource_calendar_id.tz if hasattr(rec.employee_id, 'current_version_id') and rec.employee_id.current_version_id else None)
                           or 'UTC')
            tz_obj = pytz.timezone(cal_tz_name) if cal_tz_name in pytz.all_timezones else pytz.utc
            dt_local = pytz.utc.localize(rec.check_in).astimezone(tz_obj)
            local_weekday = str(dt_local.weekday())

            # Find the earliest start time among all schedule lines for this weekday.
            # Avoids day_period=='morning' filter which silently skips full-day lines.
            day_schedules = [s for s in calendar.attendance_ids
                             if s.dayofweek == local_weekday]
            if not day_schedules:
                continue
            # Night-shift safe: pick the line whose shift START matches this
            # check-in, NOT the global earliest (which would be the 00:00-06:00
            # roll-over tail of the previous night's shift and produce a bogus
            # "hours late" for an on-time night worker).
            check_in_hour = dt_local.hour + dt_local.minute / 60.0
            schedule = self._dotbd_select_shift_line(day_schedules, check_in_hour)

            str_time = dt_local.strftime("%H:%M")
            check_in_date = datetime.strptime(str_time, "%H:%M").time()
            start_date = datetime.strptime(
                '{0:02.0f}:{1:02.0f}'.format(*divmod(
                    schedule.hour_from * 60, 60)), "%H:%M").time()

            check_in_td = timedelta(hours=check_in_date.hour, minutes=check_in_date.minute)
            start_date_td = timedelta(hours=start_date.hour, minutes=start_date.minute)

            if check_in_td > start_date_td:
                final = check_in_td - start_date_td
                rec.late_check_in = int(final.total_seconds() / 60)

    @api.depends('late_check_in')
    def _compute_tolerance_late_time(self):
        """Calculate late time after applying tolerance settings."""
        for rec in self:
            # Get tolerance parameter from system configuration
            minutes_after = int(self.env['ir.config_parameter'].sudo().get_param(
                'dotbd_hr_zk_attendance_suite.late_check_in_after', default=0))

            if rec.late_check_in > minutes_after:
                rec.tolerance_late_time = rec.late_check_in - minutes_after
                rec.is_within_tolerance = False
            else:
                rec.tolerance_late_time = 0
                rec.is_within_tolerance = True

    @api.model
    def create_late_check_in_records(self):
        """Function creates records in late.check.in model for employees who were late
        This is called by cron job or manually"""
        max_limit = int(self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zk_attendance_suite.maximum_minutes', default=240))

        enable_penalties = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zk_attendance_suite.enable_late_penalties', default='True') in ('True', 'true', '1', True)

        if not enable_penalties:
            return

        # Get existing late check-in records
        existing_late_records = self.env['late.check.in'].sudo().search([])
        existing_attendance_ids = set(existing_late_records.mapped('attendance_id.id'))

        # Get all attendance records without late check-in record
        attendance_records = self.sudo().search([
            ('check_in', '!=', False),
            ('late_check_in', '>', 0),
        ])

        # Pre-compute the first check-in of each day per employee so that only
        # the first punch can ever be penalised.  Subsequent re-entries (after
        # lunch, floor changes, etc.) are skipped even if their late_check_in > 0.
        _user_tz = pytz.timezone(self.env.user.tz or 'UTC')
        first_map = attendance_records._first_checkin_map()

        # Over-max-late HR flag (opt-in): when a check-in is later than the
        # Maximum Late Time, NO penalty is counted — instead the record is
        # flagged so HR decides (treat as absent, half-day, excuse, …).
        ICP = self.env['ir.config_parameter'].sudo()
        flag_over_max = (
            ICP.get_param('dotbd_hr_zk_attendance_suite.enable_hr_review',
                          'False') in ('True', 'true', '1')
            and ICP.get_param('dotbd_hr_zk_attendance_suite.flag_over_max_late',
                              'False') in ('True', 'true', '1'))

        for rec in attendance_records:
            # Skip if within tolerance
            if rec.is_within_tolerance:
                continue

            # Skip if exceeds maximum limit (considered absent instead of late)
            if max_limit > 0 and rec.late_check_in > max_limit:
                # No penalty is counted. Optionally flag for HR review instead
                # of disappearing silently (only flag once, never re-flag a
                # record HR already handled).
                if (flag_over_max and not rec.dotbd_needs_review
                        and not rec.dotbd_review_state):
                    # only the first check-in of the day can be flagged
                    local_date = pytz.utc.localize(rec.check_in).astimezone(_user_tz).date()
                    first_ci = first_map.get((rec.employee_id.id, local_date))
                    if first_ci and abs((rec.check_in - first_ci).total_seconds()) > 60:
                        continue
                    rec.with_context(dotbd_sync=True).write({
                        'dotbd_needs_review': True,
                        'dotbd_review_state': 'pending',
                        'dotbd_flag_reason': 'over_max_late',
                        'dotbd_flag_note': _(
                            'Check-in was %(late)s minutes late — beyond the '
                            'Maximum Late Time (%(max)s min). No late penalty '
                            'was counted. Please review: absent, half-day, or '
                            'excused?') % {'late': rec.late_check_in,
                                           'max': max_limit},
                    })
                    rec._dotbd_post_employee_note(_(
                        'Attendance on %(date)s: check-in %(late)s min late — '
                        'over the maximum late time. No penalty counted; '
                        'flagged for HR review.') % {
                            'date': rec.check_in.date(),
                            'late': rec.late_check_in})
                continue

            # Skip if this is not the first check-in of the day
            local_date = pytz.utc.localize(rec.check_in).astimezone(_user_tz).date()
            first_ci = first_map.get((rec.employee_id.id, local_date))
            if first_ci and abs((rec.check_in - first_ci).total_seconds()) > 60:
                continue

            record_data = {
                'employee_id': rec.employee_id.id,
                'late_minutes': rec.tolerance_late_time,
                'actual_late_minutes': rec.late_check_in,
                'date': rec.check_in.date(),
                'attendance_id': rec.id,
            }

            if rec.id not in existing_attendance_ids:
                # Create new late check-in record
                late_record = self.env['late.check.in'].sudo().create(record_data)
                rec.late_check_in_id = late_record.id
            else:
                # Update existing record
                existing_record = existing_late_records.filtered(
                    lambda x: x.attendance_id.id == rec.id
                )
                if existing_record:
                    existing_record.write(record_data)

    @api.model
    def late_check_in_records(self):
        """Alias method for backward compatibility with employee_late_check_in module
        Calls create_late_check_in_records() method"""
        return self.create_late_check_in_records()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_late_check_in()
        return records

    def write(self, vals):
        """Mark a flagged record 'corrected' when HR edits its times.

        If a pending record's check_in/check_out is changed by a real user
        (not the sync engine, not our own approve path), treat it as an HR
        correction: clear the flag, stamp the auditor, mark corrected.
        """
        touching_times = 'check_in' in vals or 'check_out' in vals
        is_correction = (
            touching_times
            and not self.env.context.get('dotbd_sync')
            and not self.env.context.get('dotbd_reviewing'))
        pending_before = self.filtered('dotbd_needs_review') if is_correction else self.browse()
        result = super().write(vals)
        if pending_before:
            pending_before.with_context(dotbd_reviewing=True)._dotbd_mark_reviewed('corrected')
            for rec in pending_before:
                rec._dotbd_post_employee_note(
                    _("Attendance corrected by %s.") % self.env.user.name)
        if 'check_in' in vals or 'employee_id' in vals:
            self._sync_late_check_in()
        return result

    # ==================== PLAN 2: HR REVIEW ACTIONS ====================

    def _dotbd_mark_reviewed(self, state):
        """Stamp the audit fields and clear the review flag."""
        self.write({
            'dotbd_needs_review': False,
            'dotbd_review_state': state,
            'dotbd_reviewed_by': self.env.user.id,
            'dotbd_reviewed_on': fields.Datetime.now(),
        })

    def action_dotbd_approve(self):
        """HR confirms the fabricated time is acceptable as-is. Payroll is never
        altered by this module — worked hours feed payroll natively either way."""
        reviewable = self.filtered('dotbd_needs_review')
        reviewable.with_context(dotbd_reviewing=True)._dotbd_mark_reviewed('approved')
        for rec in reviewable:
            rec._dotbd_post_employee_note(
                _("Attendance on %s approved by %s (kept as recorded).")
                % (rec.check_in, self.env.user.name))
        return self._dotbd_review_notification(len(reviewable), 'approved')

    def action_dotbd_reset_review(self):
        """Re-open a record for review (undo an approve/correct)."""
        self.with_context(dotbd_reviewing=True).write({
            'dotbd_needs_review': True,
            'dotbd_review_state': 'pending',
            'dotbd_reviewed_by': False,
            'dotbd_reviewed_on': False,
        })
        return True

    def _dotbd_post_employee_note(self, body):
        """Post a note on the employee's chatter (hr.employee has mail.thread).
        Chatter is kept OFF hr.attendance (high-volume table) on purpose."""
        try:
            emp = self.employee_id
            if emp and hasattr(emp, 'message_post'):
                emp.sudo().message_post(body=body)
        except Exception as e:
            _logger.debug("dotbd flag note skipped: %s", e)

    def _dotbd_review_notification(self, count, state):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Attendance Review'),
                'message': _('%(n)s record(s) marked %(s)s.', n=count, s=state),
                'type': 'success' if count else 'warning',
                'sticky': False,
            },
        }

    def action_dotbd_open_review(self):
        """Open the current record in a form (used by the review list button)."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hr.attendance',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.model
    def _cron_dotbd_review_digest(self):
        """Daily digest: email HR managers the list of attendances still
        Pending Review. No-op when the feature is off or nothing is pending."""
        ICP = self.env['ir.config_parameter'].sudo()
        if str(ICP.get_param(
                'dotbd_hr_zk_attendance_suite.enable_hr_review', 'False')) \
                not in ('True', 'true', '1', 'yes'):
            return
        # Digest email can be turned off independently (the review page stays on).
        if str(ICP.get_param(
                'dotbd_hr_zk_attendance_suite.enable_review_digest', 'True')) \
                not in ('True', 'true', '1', 'yes'):
            return
        pending = self.sudo().search([('dotbd_needs_review', '=', True)],
                                     order='check_in desc')
        if not pending:
            return
        group = (self.env.ref('hr.group_hr_manager', raise_if_not_found=False)
                 or self.env.ref('hr_attendance.group_hr_attendance_manager',
                                 raise_if_not_found=False))
        if not group:
            return
        # Odoo 19 renamed res.groups.users -> user_ids; fall back for older cores.
        group_users = group.user_ids if 'user_ids' in group._fields else group.users
        recipients = group_users.filtered(lambda u: u.email)
        if not recipients:
            return
        reason_labels = dict(self._fields['dotbd_flag_reason'].selection)
        intro = ICP.get_param(
            'dotbd_hr_zk_attendance_suite.review_digest_intro',
            'The following attendance records need HR review.')
        subject_tmpl = ICP.get_param(
            'dotbd_hr_zk_attendance_suite.review_digest_subject',
            'Attendance Review: {count} record(s) pending')
        try:
            subject = subject_tmpl.format(count=len(pending))
        except Exception:
            subject = subject_tmpl
        rows = ''.join(
            '<tr>'
            f'<td style="padding:4px 8px;border:1px solid #ddd;">{r.employee_id.name or ""}</td>'
            f'<td style="padding:4px 8px;border:1px solid #ddd;">{r.check_in or ""}</td>'
            f'<td style="padding:4px 8px;border:1px solid #ddd;">{r.check_out or ""}</td>'
            f'<td style="padding:4px 8px;border:1px solid #ddd;">'
            f'{reason_labels.get(r.dotbd_flag_reason, "")}</td></tr>'
            for r in pending[:100])
        body = (
            f'<p>{intro} ({len(pending)} pending)</p>'
            '<table style="border-collapse:collapse;font-size:13px;">'
            '<tr>'
            '<th style="padding:4px 8px;border:1px solid #ddd;background:#f5f5f5;">Employee</th>'
            '<th style="padding:4px 8px;border:1px solid #ddd;background:#f5f5f5;">Check-In</th>'
            '<th style="padding:4px 8px;border:1px solid #ddd;background:#f5f5f5;">Check-Out</th>'
            '<th style="padding:4px 8px;border:1px solid #ddd;background:#f5f5f5;">Reason</th>'
            f'</tr>{rows}</table>'
            '<p style="margin-top:12px;">Open <b>Attendance → Attendance Review</b> to resolve them.</p>')
        mail = self.env['mail.mail'].sudo().create({
            'subject': subject,
            'body_html': body,
            'email_to': ','.join(recipients.mapped('email')),
            'auto_delete': True,
        })
        mail.send()
        _logger.info("Attendance review digest sent to %s HR user(s): %s pending",
                     len(recipients), len(pending))

    def _first_checkin_map(self):
        """Return {(employee_id, local_date): earliest_check_in_utc} for self.

        Used by _sync_late_check_in and create_late_check_in_records to
        determine which attendance record is the first punch of the day so
        that only the first punch is ever counted as late.
        """
        _user_tz = pytz.timezone(self.env.user.tz or 'UTC')
        emp_dates = set()
        for rec in self:
            if rec.check_in and rec.employee_id:
                local_date = pytz.utc.localize(rec.check_in).astimezone(_user_tz).date()
                emp_dates.add((rec.employee_id.id, local_date))

        result = {}
        for emp_id, local_date in emp_dates:
            day_start = _user_tz.localize(
                datetime.combine(local_date, datetime.min.time())
            ).astimezone(pytz.utc).replace(tzinfo=None)
            day_end = _user_tz.localize(
                datetime.combine(local_date, datetime.max.time().replace(microsecond=0))
            ).astimezone(pytz.utc).replace(tzinfo=None)
            first = self.env['hr.attendance'].sudo().search([
                ('employee_id', '=', emp_id),
                ('check_in', '>=', day_start),
                ('check_in', '<=', day_end),
            ], order='check_in asc', limit=1)
            if first:
                result[(emp_id, local_date)] = first.check_in
        return result

    def _sync_late_check_in(self):
        """Create or update late.check.in records for attendance records in self.

        Called immediately on create/write so the dashboard reflects late
        status in real time — the daily cron remains a safety net only.
        Only the FIRST check-in of the day counts as late; subsequent
        check-ins (re-entries after lunch etc.) are never penalised.
        """
        enable_penalties = self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zk_attendance_suite.enable_late_penalties', default='True'
        ) in ('True', 'true', '1', True)
        if not enable_penalties:
            return

        max_limit = int(self.env['ir.config_parameter'].sudo().get_param(
            'dotbd_hr_zk_attendance_suite.maximum_minutes', default=240))

        _user_tz = pytz.timezone(self.env.user.tz or 'UTC')
        first_map = self._first_checkin_map()

        existing = self.env['late.check.in'].sudo().search([
            ('attendance_id', 'in', self.ids)
        ])
        existing_by_att = {r.attendance_id.id: r for r in existing}

        to_unlink = self.env['late.check.in'].sudo()
        for rec in self:
            if not rec.check_in or not rec.employee_id:
                continue

            # Only the first punch of the day can be late
            local_date = pytz.utc.localize(rec.check_in).astimezone(_user_tz).date()
            first_ci = first_map.get((rec.employee_id.id, local_date))
            if first_ci and abs((rec.check_in - first_ci).total_seconds()) > 60:
                # Subsequent check-in — remove any stale late record and skip
                if rec.id in existing_by_att:
                    to_unlink |= existing_by_att[rec.id]
                continue

            if rec.is_within_tolerance or (max_limit > 0 and rec.late_check_in > max_limit):
                # Remove stale late record if this record is no longer "late"
                if rec.id in existing_by_att:
                    to_unlink |= existing_by_att[rec.id]
                continue

            record_data = {
                'employee_id': rec.employee_id.id,
                'late_minutes': rec.tolerance_late_time,
                'actual_late_minutes': rec.late_check_in,
                'date': fields.Date.to_date(rec.check_in),
                'attendance_id': rec.id,
            }
            if rec.id in existing_by_att:
                existing_by_att[rec.id].write(record_data)
            else:
                late = self.env['late.check.in'].sudo().create(record_data)
                rec.late_check_in_id = late.id

        if to_unlink:
            to_unlink.unlink()

    def unlink(self):
        """Override the unlink method to delete corresponding records in late.check.in model"""
        late_records_to_delete = self.env['late.check.in'].sudo().search([
            ('attendance_id', 'in', self.ids)
        ])
        late_records_to_delete.unlink()
        return super(HrAttendance, self).unlink()

    def action_auto_close_at_shift_end(self):
        """Manager-triggered bulk auto-close: sets check_out on each selected
        open record using the shift-aware helper.

        Usable from the 'Open Attendance (No Check-Out)' list view via the
        action menu. Silently skips records that already have a check_out.
        """
        helper = self.env['biometric.device.details']
        closed = 0
        skipped = 0
        for rec in self:
            if rec.check_out:
                skipped += 1
                continue
            try:
                helper._close_open_record_at_shift_end(rec, rec.employee_id)
                closed += 1
            except Exception as e:
                _logger.warning(
                    "Manual auto-close failed for attendance %s: %s", rec.id, e)
                skipped += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Auto-Close at Shift End',
                'message': f'Closed {closed} record(s). Skipped {skipped}.',
                'type': 'success' if closed else 'warning',
                'sticky': False,
            },
        }
