# -*- coding: utf-8 -*-
#
# "Recalculate: Pending & Duplicate" tool.
#
# The normal Calculate/Recalculate flow only creates attendance from a CLEAN
# check-in/check-out pair. A device log that never gets a matching opposite
# punch (a lone check-in with no check-out, an orphan check-out with no
# check-in, or a duplicate leading check-in) is silently left pending
# forever — it is scanned again on every run with no error and no progress.
# Separately, the same employee/day can end up with more than one
# hr.attendance record (duplicate attendance), which "Recalculate Missing
# Attendance" cannot see because it only asks "does ANY attendance exist for
# this day", not "is it correct".
#
# A third case: Odoo core (hr.attendance._check_validity) refuses to create
# a new attendance record for an employee that already has an open or
# overlapping attendance at that time ("Cannot create new attendance record
# for X, the employee was already checked in on ..."). The first version of
# this tool did not anticipate that and could crash the whole fix batch on
# one such employee. This version predicts that conflict up front (reported
# as "Blocked / Conflicting"), tries to resolve it automatically when it is
# safe to do so (closing a genuinely stale earlier open record), and — as a
# last resort — wraps the actual creation in a savepoint so one unresolved
# conflict never aborts everything else that was already fixed.
#
# This wizard makes all three problems visible (counts + downloadable XLSX)
# and, only after an explicit confirmation step describing exactly what will
# happen, can fix them:
#   - stale (before today) unpaired check-ins are closed at end of their own
#     local day and tagged with a chatter note, the same way
#     zkteco.calculation.wizard._auto_close_stale_open_attendance already
#     tags other auto-corrections;
#   - a stale earlier open attendance that blocks a fix is closed the same
#     way, so the blocked log can then be resolved too;
#   - duplicate attendance for one employee/day is merged into a single
#     record (earliest check-in, latest check-out) with a chatter note
#     listing the original records, and the extra records are removed.
# Nothing is silently deleted without a chatter trail, and today's still-open
# shift is left untouched (it may genuinely still be in progress), matching
# the same rule already used elsewhere in this module.

import base64
import io
import logging
from datetime import datetime, time, timedelta

import xlsxwriter
from pytz import timezone, UTC

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class ZktecoPendingDuplicateWizard(models.TransientModel):
    _name = 'zkteco.pending.duplicate.wizard'
    _description = 'Recalculate: Pending & Duplicate Logs'

    state = fields.Selection([
        ('scan', 'Scan'),
        ('confirm', 'Confirm Fix'),
        ('done', 'Done'),
    ], default='scan', required=True)

    employee_ids = fields.Many2many(
        'hr.employee',
        string='Employees',
        help="Leave empty to check every employee.",
    )

    pending_log_count = fields.Integer(
        string='Pending Logs', compute='_compute_counts',
        help="ZKTeco device logs not yet converted into attendance "
             "(user_punch_calculated = False)."
    )
    duplicate_group_count = fields.Integer(
        string='Duplicate Employee/Day Groups', compute='_compute_counts',
        help="Number of (employee, day) combinations that have more than "
             "one attendance record."
    )
    duplicate_extra_count = fields.Integer(
        string='Extra Duplicate Records', compute='_compute_counts',
        help="Total number of attendance records that are extras within a "
             "duplicate group (i.e. would be removed if merged)."
    )
    blocked_conflict_count = fields.Integer(
        string='Blocked / Conflicting Logs', compute='_compute_counts',
        help="Pending logs whose auto-fix would collide with an attendance "
             "record the employee already has (Odoo's own 'already checked "
             "in' rule). Shown separately because these need a closer look."
    )

    report_file = fields.Binary('Report File', readonly=True)
    report_filename = fields.Char('Report Filename', readonly=True)

    result_message = fields.Text('Result', readonly=True)

    # ------------------------------------------------------------------
    # Scan
    # ------------------------------------------------------------------
    @api.depends('employee_ids')
    def _compute_counts(self):
        for rec in self:
            pending_domain = [('user_punch_calculated', '=', False)]
            dup_domain = [('check_in', '!=', False)]
            if rec.employee_ids:
                pending_domain.append(('employee_id', 'in', rec.employee_ids.ids))
                dup_domain.append(('employee_id', 'in', rec.employee_ids.ids))

            rec.pending_log_count = self.env['zkteco.device.logs'].sudo().search_count(pending_domain)

            groups = self.env['hr.attendance'].sudo().read_group(
                dup_domain, ['id'], ['employee_id', 'check_in:day'], lazy=False
            )
            dup_groups = [g for g in groups if g.get('__count', 0) > 1]
            rec.duplicate_group_count = len(dup_groups)
            rec.duplicate_extra_count = sum(g['__count'] - 1 for g in dup_groups)

            analysis = rec._process_pending_logs(apply=False)
            rec.blocked_conflict_count = analysis['blocked']

    def action_refresh(self):
        """Re-open the wizard so the counts (non-stored computes) are re-read."""
        self.ensure_one()
        return self._reopen()

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'zkteco.pending.duplicate.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    # ------------------------------------------------------------------
    # Download report
    # ------------------------------------------------------------------
    def _pending_logs_domain(self):
        domain = [('user_punch_calculated', '=', False)]
        if self.employee_ids:
            domain.append(('employee_id', 'in', self.employee_ids.ids))
        return domain

    def _duplicate_groups(self):
        """Return list of hr.attendance recordsets, one per duplicate
        (employee, local day) group, each containing 2+ records."""
        domain = [('check_in', '!=', False)]
        if self.employee_ids:
            domain.append(('employee_id', 'in', self.employee_ids.ids))
        groups = self.env['hr.attendance'].sudo().read_group(
            domain, ['id'], ['employee_id', 'check_in:day'], lazy=False
        )
        result = []
        for g in groups:
            if g.get('__count', 0) <= 1:
                continue
            recs = self.env['hr.attendance'].sudo().search(g['__domain']).sorted('check_in')
            if len(recs) > 1:
                result.append(recs)
        return result

    def action_download_report(self):
        self.ensure_one()

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        header = workbook.add_format({'bold': True, 'bg_color': '#DCE6F1', 'border': 1})
        cell = workbook.add_format({'border': 1})
        date_fmt = workbook.add_format({'border': 1, 'num_format': 'yyyy-mm-dd hh:mm:ss'})

        # ---- Sheet 1: Pending Logs ----
        ws1 = workbook.add_worksheet('Pending Logs')
        headers1 = ['Employee', 'Punch Time', 'Status', 'Device', 'Log ID']
        for col, h in enumerate(headers1):
            ws1.write(0, col, h, header)
        logs = self.env['zkteco.device.logs'].sudo().search(
            self._pending_logs_domain(), order='employee_id, user_punch_time'
        )
        status_labels = dict(logs._fields['status'].selection) if logs else {}
        row = 1
        for log in logs:
            ws1.write(row, 0, log.employee_id.name or '', cell)
            ws1.write(row, 1, log.user_punch_time, date_fmt)
            ws1.write(row, 2, status_labels.get(log.status, log.status or ''), cell)
            ws1.write(row, 3, log.device or '', cell)
            ws1.write(row, 4, log.id, cell)
            row += 1
        ws1.set_column('A:E', 20)

        # ---- Sheet 2: Duplicate Attendance ----
        ws2 = workbook.add_worksheet('Duplicate Attendance')
        headers2 = ['Group #', 'Employee', 'Day', 'Check In', 'Check Out', 'Worked Hours', 'Attendance ID']
        for col, h in enumerate(headers2):
            ws2.write(0, col, h, header)
        row = 1
        for idx, group in enumerate(self._duplicate_groups(), start=1):
            for att in group:
                ws2.write(row, 0, idx, cell)
                ws2.write(row, 1, att.employee_id.name or '', cell)
                ws2.write(row, 2, att.check_in.date() if att.check_in else '', cell)
                ws2.write(row, 3, att.check_in, date_fmt)
                ws2.write(row, 4, att.check_out or '', date_fmt if att.check_out else cell)
                ws2.write(row, 5, att.worked_hours or 0.0, cell)
                ws2.write(row, 6, att.id, cell)
                row += 1
        ws2.set_column('A:G', 20)

        # ---- Sheet 3: Blocked / Conflicting Logs ----
        ws3 = workbook.add_worksheet('Blocked-Conflicting')
        headers3 = ['Employee', 'Pending Punch Time', 'Conflicting Attendance Check In',
                    'Conflicting Attendance Check Out', 'Conflicting Attendance ID']
        for col, h in enumerate(headers3):
            ws3.write(0, col, h, header)
        analysis = self._process_pending_logs(apply=False)
        row = 1
        for item in analysis['blocked_details']:
            ws3.write(row, 0, item['employee'], cell)
            ws3.write(row, 1, item['punch_time'], date_fmt)
            ws3.write(row, 2, item['conflict_check_in'], date_fmt)
            ws3.write(row, 3, item['conflict_check_out'] or '', date_fmt if item['conflict_check_out'] else cell)
            ws3.write(row, 4, item['conflict_id'], cell)
            row += 1
        ws3.set_column('A:E', 24)

        workbook.close()
        output.seek(0)

        self.report_file = base64.b64encode(output.read())
        self.report_filename = f"ZKTeco_Pending_Duplicate_Report_{fields.Date.today()}.xlsx"

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/?model={self._name}&id={self.id}'
                   f'&field=report_file&filename_field=report_filename&download=true',
            'target': 'self',
        }

    # ------------------------------------------------------------------
    # Confirm step
    # ------------------------------------------------------------------
    def action_go_to_confirm(self):
        self.ensure_one()
        self.state = 'confirm'
        return self._reopen()

    def action_back_to_scan(self):
        self.ensure_one()
        self.state = 'scan'
        return self._reopen()

    # ------------------------------------------------------------------
    # Fix
    # ------------------------------------------------------------------
    def action_fix_now(self):
        self.ensure_one()
        self = self.sudo()

        analysis = self._process_pending_logs(apply=True)
        merged_groups, removed_records = self._fix_duplicate_attendance()

        _logger.info(
            "[ATT-FIX] Pending logs: %s fixed (checkout synthesized), %s orphan "
            "check-outs dropped, %s duplicate leading check-ins dropped, %s left "
            "open (today, untouched), %s blocked/resolved via conflict handling. "
            "Duplicate attendance: %s group(s) merged, %s extra record(s) removed.",
            analysis['fixed'], analysis['orphan'], analysis['dupe_checkin'],
            analysis['open_today'], analysis['blocked'],
            merged_groups, removed_records,
        )

        self.result_message = _(
            "Pending logs:\n"
            "  - %(fixed)s check-in(s) had no matching check-out and were closed "
            "at end of day (tagged in the employee's chatter for review).\n"
            "  - %(orphan)s orphan check-out(s) with no matching check-in were "
            "marked processed (no attendance could be created from them).\n"
            "  - %(dupe)s duplicate leading check-in(s) were marked processed "
            "(kept the first, dropped the repeat).\n"
            "  - %(open)s check-in(s) from TODAY are still open and were left "
            "untouched, since they may genuinely still be in progress.\n"
            "  - %(blocked)s log(s) conflicted with an attendance record the "
            "employee already had. Where the conflict was a stale earlier open "
            "shift, it was closed automatically so the new record could be "
            "created; where the employee's time was already covered by an "
            "existing record, the log was simply marked processed. Both kinds "
            "are listed in the XLSX report's 'Blocked-Conflicting' sheet — "
            "please review those employees, since this usually means their "
            "attendance for that period needs a manual look.\n\n"
            "Duplicate attendance:\n"
            "  - %(groups)s employee/day group(s) merged into a single record "
            "(earliest check-in, latest check-out).\n"
            "  - %(removed)s extra duplicate record(s) removed (original times "
            "preserved in the kept record's chatter)."
        ) % {
            'fixed': analysis['fixed'],
            'orphan': analysis['orphan'],
            'dupe': analysis['dupe_checkin'],
            'open': analysis['open_today'],
            'blocked': analysis['blocked'],
            'groups': merged_groups,
            'removed': removed_records,
        }
        self.state = 'done'
        return self._reopen()

    # ------------------------------------------------------------------
    # Pending-log analysis (shared by scan counts, XLSX and the fix)
    # ------------------------------------------------------------------
    def _dedupe_punches_readonly(self, logs, threshold_seconds=15):
        """Same de-noising rule as zkteco.calculation.wizard._dedupe_punches,
        but without writing anything — used for the read-only scan/XLSX pass
        so simply opening this wizard never changes data."""
        logs = logs.sorted('user_punch_time')
        last_kept_time_by_employee = {}
        kept = self.env['zkteco.device.logs']
        for log in logs:
            emp_id = log.employee_id.id
            last_time = last_kept_time_by_employee.get(emp_id)
            if last_time is not None and (log.user_punch_time - last_time).total_seconds() <= threshold_seconds:
                continue
            kept |= log
            last_kept_time_by_employee[emp_id] = log.user_punch_time
        return kept

    def _local_date(self, dt, tz_update, user_tz):
        if tz_update:
            return dt.replace(tzinfo=UTC).astimezone(user_tz).date()
        return dt.date()

    def _end_of_local_day(self, check_in, tz_update, user_tz):
        if tz_update and self.env.user.tz:
            check_in_local = check_in.replace(tzinfo=UTC).astimezone(user_tz)
            local_eod = user_tz.localize(
                datetime.combine(check_in_local.date(), time(23, 59, 59))
            )
            end_of_day = local_eod.astimezone(UTC).replace(tzinfo=None)
        else:
            end_of_day = datetime.combine(check_in.date(), time(23, 59, 59))
        if end_of_day <= check_in:
            end_of_day = check_in + timedelta(seconds=1)
        return end_of_day

    def _find_blocking_attendance(self, employee_id, check_in, tz_update, user_tz, today, apply):
        """Predict/resolve Odoo core's own hr.attendance._check_validity
        conflict before we attempt to create a record, so one conflicting
        employee never crashes the whole batch and is always reported the
        same way whether we are scanning or fixing.

        Returns None if there is no conflict (or it was resolved), otherwise
        the blocking hr.attendance record.
        """
        Attendance = self.env['hr.attendance'].sudo()
        last_before = Attendance.search([
            ('employee_id', '=', employee_id),
            ('check_in', '<=', check_in),
        ], order='check_in desc', limit=1)

        if not last_before:
            return None

        if not last_before.check_out:
            # Existing OPEN record starting before our punch — this is
            # exactly what triggers "already checked in" / "hasn't checked
            # out since". Only auto-close it if it is itself stale (before
            # today); a genuinely still-open shift for today is left alone.
            last_before_date = self._local_date(last_before.check_in, tz_update, user_tz)
            if apply and last_before_date < today:
                end_of_day = self._end_of_local_day(last_before.check_in, tz_update, user_tz)
                last_before.write({'check_out': end_of_day})
                last_before.message_post(body=_(
                    "Auto-closed by 'Recalculate: Pending & Duplicate' tool: "
                    "this attendance was blocking a pending device log from "
                    "being converted (the employee still appeared checked in "
                    "from an earlier day). Closed at end of day — please "
                    "review if exact hours matter for payroll."
                ))
                return None
            return last_before

        if last_before.check_out > check_in:
            # Existing CLOSED record whose window already covers our punch —
            # the pending log's time is already accounted for.
            return last_before

        return None

    def _process_pending_logs(self, apply=False):
        """Single categorisation pass over pending logs, shared by the scan
        counts, the XLSX report and the actual fix, so all three always
        agree on what is fixable, blocked, orphaned, etc.

        When apply=False this never writes anything.
        When apply=True it performs the fix.
        """
        tz_update = self.env['ir.config_parameter'].sudo().get_param(
            'dps_zkteco_hr_payroll.tz_update'
        )
        tz_update = tz_update in [True, 'True', 'true', '1', 1]
        user_tz = timezone(self.env.user.tz) if (tz_update and self.env.user.tz) else UTC
        today = fields.Date.context_today(self)

        calc_wizard = self.env['zkteco.calculation.wizard'].new({})

        domain = [('user_punch_calculated', '=', False)]
        if self.employee_ids:
            domain.append(('employee_id', 'in', self.employee_ids.ids))

        logs = self.env['zkteco.device.logs'].sudo().search(domain).sorted('user_punch_time')
        logs = calc_wizard._dedupe_punches(logs) if apply else self._dedupe_punches_readonly(logs)

        logs_by_key = {}
        for log in logs.filtered(lambda x: x.employee_id and str(x.status) in ('0', '1')):
            punch_local_date = self._local_date(log.user_punch_time, tz_update, user_tz)
            key = (log.employee_id.id, punch_local_date)
            logs_by_key.setdefault(key, []).append(log)

        result = {
            'fixed': 0, 'orphan': 0, 'dupe_checkin': 0, 'open_today': 0, 'blocked': 0,
            'blocked_details': [],
        }
        resolved_log_ids = []

        for (employee_id, punch_date), entries in logs_by_key.items():
            entries.sort(key=lambda x: x.user_punch_time)
            open_checkin_log = None

            for log in entries:
                if log.status == '0' and open_checkin_log is None:
                    open_checkin_log = log
                elif log.status == '1' and open_checkin_log is not None:
                    open_checkin_log = None
                elif log.status == '1' and open_checkin_log is None:
                    result['orphan'] += 1
                    resolved_log_ids.append(log.id)
                elif log.status == '0' and open_checkin_log is not None:
                    result['dupe_checkin'] += 1
                    resolved_log_ids.append(log.id)

            if open_checkin_log is None:
                continue

            if punch_date >= today:
                result['open_today'] += 1
                continue

            check_in, _unused = calc_wizard.adjust_check_in_out_times(
                open_checkin_log.user_punch_time, None
            )
            end_of_day = self._end_of_local_day(check_in, tz_update, user_tz)

            conflict = self._find_blocking_attendance(
                employee_id, check_in, tz_update, user_tz, today, apply
            )
            if conflict is not None:
                result['blocked'] += 1
                result['blocked_details'].append({
                    'employee': self.env['hr.employee'].browse(employee_id).name,
                    'punch_time': open_checkin_log.user_punch_time,
                    'conflict_check_in': conflict.check_in,
                    'conflict_check_out': conflict.check_out,
                    'conflict_id': conflict.id,
                })
                if apply:
                    resolved_log_ids.append(open_checkin_log.id)
                continue

            if not apply:
                result['fixed'] += 1
                continue

            employee = self.env['hr.employee'].browse(employee_id)
            create_vals = {
                'employee_id': employee_id,
                'check_in': check_in,
                'check_out': end_of_day,
                'punch_date': punch_date,
                'leave_type': calc_wizard.get_leave_type_for_date(employee, check_in),
            }
            if 'out_mode' in self.env['hr.attendance']._fields:
                create_vals['out_mode'] = 'auto_check_out'

            try:
                with self.env.cr.savepoint():
                    new_att = self.env['hr.attendance'].sudo().create(create_vals)
                    new_att.message_post(body=_(
                        "Auto-fixed by 'Recalculate: Pending & Duplicate' tool: "
                        "this device check-in had no matching check-out and was "
                        "stuck as a pending log. Check-out was estimated at end "
                        "of day (23:59:59 local) — please review against the "
                        "actual device log if exact hours matter for payroll."
                    ))
            except ValidationError as exc:
                # Last-resort safety net: even after the conflict prediction
                # above, do not let one employee abort everything else that
                # was already fixed in this run.
                result['blocked'] += 1
                result['blocked_details'].append({
                    'employee': employee.name,
                    'punch_time': open_checkin_log.user_punch_time,
                    'conflict_check_in': check_in,
                    'conflict_check_out': False,
                    'conflict_id': str(exc).strip(),
                })
                resolved_log_ids.append(open_checkin_log.id)
                continue

            resolved_log_ids.append(open_checkin_log.id)
            result['fixed'] += 1

        if apply and resolved_log_ids:
            self.env['zkteco.device.logs'].browse(resolved_log_ids).write({
                'user_punch_calculated': True
            })

        return result

    def _fix_duplicate_attendance(self):
        merged_groups = 0
        removed_records = 0

        for group in self._duplicate_groups():
            keep = group[0]
            others = group[1:]

            check_ins = group.mapped('check_in')
            check_outs = [c for c in group.mapped('check_out') if c]
            new_check_in = min(check_ins)
            new_check_out = max(check_outs) if check_outs else False

            detail_lines = [
                "- Check-In %s, Check-Out %s (id %s)" % (r.check_in, r.check_out or '—', r.id)
                for r in group
            ]
            keep.write({'check_in': new_check_in, 'check_out': new_check_out})
            keep.message_post(body=_(
                "Merged %(n)s duplicate attendance record(s) for this day into "
                "this one by 'Recalculate: Pending & Duplicate' tool (kept the "
                "earliest check-in and latest check-out). Original records "
                "before merge:\n%(details)s"
            ) % {'n': len(others), 'details': "\n".join(detail_lines)})
            others.unlink()
            merged_groups += 1
            removed_records += len(others)

        return merged_groups, removed_records

    def action_cancel(self):
        return {'type': 'ir.actions.act_window_close'}
