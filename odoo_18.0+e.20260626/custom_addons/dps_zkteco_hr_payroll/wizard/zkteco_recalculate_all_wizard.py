# -*- coding: utf-8 -*-
#
# Manual "Recalculate All" tool — a backup/fix-it wizard, separate from the
# automatic flow (zkteco.calculation.wizard.calculate_attendance, used by the
# "Calculate Attendance" menu and the daily cron). That automatic flow only
# scans logs where user_punch_calculated = False, so it never reprocesses a
# log it already turned into attendance — that stays unchanged.
#
# This wizard scans ALL logs (including ones already marked calculated) for
# the ZKTeco-tracked employees, but it does NOT delete or touch any existing
# attendance. It only looks for an employee/day where logs exist but no
# attendance record was ever created for that day (e.g. a calculation that
# failed, was skipped, or a device that added logs late) and reprocesses
# ONLY that day's logs through the same calculate_attendance method. Days
# that already have attendance — even 10, 20, or more of them — are left
# completely untouched, so nothing is wiped and nothing is duplicated.
import logging
from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ZktecoRecalculateAllWizard(models.TransientModel):
    _name = 'zkteco.recalculate.all.wizard'
    _description = 'Recalculate Missing Attendance From Device Logs'

    employee_ids = fields.Many2many(
        'hr.employee',
        string='Employees',
        help="Leave empty to check every employee that has a "
             "ZKTeco device-user mapping."
    )

    def _build_company_branch_summary(self, employees):
        """Multi-company/multi-branch breakdown for the result toast.

        'Branch' here means a ZKTeco device (zkteco.device.setting) the
        employees are mapped to via zkteco.attendance.machine — in this
        client's data each device represents a physical branch/location
        (e.g. "Head Office", "Shahaniya", "ck"...).
        """
        companies = employees.mapped('company_id')

        device_users = self.env['zkteco.attendance.machine'].search([
            ('employee_id', 'in', employees.ids)
        ])
        branches = device_users.mapped('device_id')

        per_company = defaultdict(int)
        for emp in employees:
            per_company[emp.company_id.name or _('No Company')] += 1

        lines = [
            _("Companies covered: %s") % len(companies),
            _("Branches/Devices covered: %s") % len(branches),
            _("Employees per company:"),
        ]
        for name, count in sorted(per_company.items(), key=lambda x: -x[1]):
            lines.append("  - %s: %s" % (name, count))

        return "\n".join(lines)

    def action_recalculate_all(self):
        self.ensure_one()

        # Multi-company fix: without sudo(), every search below would be
        # silently scoped by the global multi-company ir.rule to only
        # whichever company(ies) the clicking user currently has active in
        # the company switcher. For a client with 10 companies / 20
        # branches, that means clicking this button while viewing Company 1
        # would only check Company 1 — the other 9 companies' missing
        # attendance would never even be looked at, with no warning. sudo()
        # bypasses that restriction so this always checks every company.
        self = self.sudo()

        if self.employee_ids:
            employees = self.employee_ids
        else:
            employees = self.env['zkteco.attendance.machine'].search([
                ('employee_id', '!=', False)
            ]).mapped('employee_id')

        if not employees:
            raise UserError(_(
                "No ZKTeco-tracked employees found. Map employees to a "
                "device user first, or select employees explicitly."
            ))

        _logger.info(
            "[ATT-RECALC-ALL] Checking %s employee(s) for days with logs but no attendance",
            len(employees),
        )

        company_branch_summary = self._build_company_branch_summary(employees)

        Logs = self.env['zkteco.device.logs']
        Attendance = self.env['hr.attendance']

        # ALL logs regardless of the calculated flag — this is the "scan
        # everything, including previously scanned" requirement.
        all_logs = Logs.search([
            ('employee_id', 'in', employees.ids),
            ('user_punch_time', '!=', False),
        ])

        total_logs = len(all_logs)

        logs_by_emp_day = defaultdict(list)
        for log in all_logs:
            logs_by_emp_day[(log.employee_id.id, log.user_punch_time.date())].append(log.id)

        existing_attendance = Attendance.search([
            ('employee_id', 'in', employees.ids),
            ('check_in', '!=', False),
        ])
        before_count = len(existing_attendance)
        days_with_attendance = {
            (att.employee_id.id, att.check_in.date()) for att in existing_attendance
        }

        # Only the days that have logs but NO attendance at all are
        # "missing". Days that already have attendance are left exactly as
        # they are — not touched, not re-flagged, not duplicated.
        missing_log_ids = []
        missing_keys = []
        for key, log_ids in logs_by_emp_day.items():
            if key in days_with_attendance:
                continue
            missing_keys.append(key)
            missing_log_ids.extend(log_ids)
        missing_days = len(missing_keys)

        if not missing_log_ids:
            ratio_str = (
                "%.1f" % (total_logs / before_count) if before_count else "N/A"
            )
            _logger.info(
                "[ATT-RECALC-ALL] Nothing missing — checked %s log(s) against %s attendance "
                "record(s) for %s employee(s). Ratio: %s logs/attendance",
                total_logs, before_count, len(employees), ratio_str,
            )
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Recalculate — All Good, Nothing Missing'),
                    'message': (_(
                        "Employees checked: %(emp)s\n"
                        "ZKTeco device logs scanned (all-time, lifetime): %(logs)s\n"
                        "Existing attendance records: %(att)s\n"
                        "Ratio check: %(logs)s logs ÷ %(att)s attendance ≈ %(ratio)s "
                        "logs per attendance record\n\n"
                        "✓ This is the GOOD result: every calendar day that has device "
                        "logs already has its attendance record. Nothing was missing, "
                        "so nothing needed to be added or changed."
                    ) % {
                        'emp': len(employees),
                        'logs': total_logs,
                        'att': before_count,
                        'ratio': ratio_str,
                    }) + "\n\n" + company_branch_summary,
                    'sticky': True,
                    'type': 'success',
                },
            }

        missing_logs = Logs.browse(missing_log_ids)
        _logger.info(
            "[ATT-RECALC-ALL] Found %s day(s) with logs but no attendance (%s log(s)) — "
            "resetting only those for rescan",
            missing_days, len(missing_logs),
        )

        # Un-flag ONLY the missing days' logs so the shared calculate_attendance
        # method picks them up; every other log (belonging to a day that
        # already has attendance) is left exactly as it was.
        missing_logs.write({'user_punch_calculated': False})

        # Reuse the existing, unmodified calculation method so both the
        # automatic flow and this manual one always agree on the result. If
        # ANOTHER installed module overrides/restricts hr.attendance (e.g. a
        # validation constraint or a create()/write() override that raises),
        # calculate_attendance can fail here — catch that and tell the client
        # plainly instead of leaving them with a generic Odoo error popup.
        try:
            self.env['zkteco.calculation.wizard'].create({}).calculate_attendance()
        except Exception as calc_error:
            _logger.exception(
                "[ATT-RECALC-ALL] calculate_attendance failed while filling %s missing day(s)",
                missing_days,
            )
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Recalculate — Failed to Add Missing Attendance'),
                    'message': (_(
                        "Found %(days)s missing day(s) (%(logs)s log(s)) but could not "
                        "create the attendance — the calculation stopped with an error:\n"
                        "%(error)s\n\n"
                        "This usually means another installed module is restricting or "
                        "overriding Attendance creation (e.g. a validation rule, a "
                        "create()/write() override, or a record rule). Existing "
                        "attendance was NOT changed or deleted — only the new records "
                        "could not be added. Please check Settings > Technical > Logs, "
                        "or review any other custom HR/Attendance module installed."
                    ) % {
                        'days': missing_days,
                        'logs': len(missing_logs),
                        'error': str(calc_error),
                    }) + "\n\n" + company_branch_summary,
                    'sticky': True,
                    'type': 'danger',
                },
            }

        after_count = Attendance.search_count([('employee_id', 'in', employees.ids)])
        added = after_count - before_count
        ratio_str = "%.1f" % (total_logs / after_count) if after_count else "N/A"

        # Re-verify: calculate_attendance did not raise, but did it actually
        # produce attendance for EVERY day we flagged as missing? A silent
        # gap here (e.g. a pairing edge case, or another module quietly
        # vetoing some of the writes) would otherwise be reported as success.
        still_existing = Attendance.search([
            ('employee_id', 'in', employees.ids),
            ('check_in', '!=', False),
        ])
        still_have_attendance = {
            (att.employee_id.id, att.check_in.date()) for att in still_existing
        }
        still_missing = [key for key in missing_keys if key not in still_have_attendance]

        _logger.info(
            "[ATT-RECALC-ALL] Done: %s missing day(s) rescanned -> %s new attendance record(s) added, "
            "%s day(s) still unresolved. Ratio: %s logs/attendance",
            missing_days, added, len(still_missing), ratio_str,
        )

        if still_missing:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Recalculate — Partially Done, Some Data Still Missing'),
                    'message': (_(
                        "Employees checked: %(emp)s\n"
                        "Missing day(s) found: %(days)s (%(misslogs)s log(s))\n"
                        "New attendance record(s) added: %(added)s\n"
                        "Still missing after recalculation: %(still)s day(s)\n\n"
                        "Existing attendance was not changed. The %(still)s day(s) that "
                        "are still missing could not be turned into attendance even "
                        "though logs exist for them — this can happen if another "
                        "installed custom module restricts, validates, or overrides "
                        "Attendance records for those specific cases. Please check for "
                        "other HR/Attendance customizations, or check Settings > "
                        "Technical > Logs for details."
                    ) % {
                        'emp': len(employees),
                        'days': missing_days,
                        'misslogs': len(missing_logs),
                        'added': added,
                        'still': len(still_missing),
                    }) + "\n\n" + company_branch_summary,
                    'sticky': True,
                    'type': 'warning',
                },
            }

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Recalculate — Done'),
                'message': (_(
                    "Employees checked: %(emp)s\n"
                    "ZKTeco device logs scanned (all-time, lifetime): %(logs)s\n"
                    "Attendance records before: %(before)s\n"
                    "Missing day(s) found: %(days)s (%(misslogs)s log(s))\n"
                    "New attendance record(s) added: %(added)s\n"
                    "Ratio check (after): %(logs)s logs ÷ %(after)s attendance ≈ "
                    "%(ratio)s logs per attendance record\n"
                    "Existing attendance was not changed."
                ) % {
                    'emp': len(employees),
                    'logs': total_logs,
                    'before': before_count,
                    'days': missing_days,
                    'misslogs': len(missing_logs),
                    'added': added,
                    'after': after_count,
                    'ratio': ratio_str,
                }) + "\n\n" + company_branch_summary,
                'sticky': True,
                'type': 'success',
            }
        }
