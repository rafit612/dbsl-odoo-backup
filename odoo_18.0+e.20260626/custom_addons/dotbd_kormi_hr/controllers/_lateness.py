# -*- coding: utf-8 -*-
"""One answer to "was this person late?", for every screen that asks.

Before this, the live workday card judged lateness with no tolerance at all
and called someone late the moment their start time passed, checked in or
not — so a person the ZKTeco suite counted as on time (inside its grace
period) showed "Late" in the app, and someone who had not arrived yet showed
"Late" instead of absent.

The rules, in order:

* One of the DOT BD attendance suites installed: the suite has already
  judged the day's first check-in and stored it on hr.attendance
  (`late_check_in` before tolerance, `tolerance_late_time` after), using its
  own `<module>.late_check_in_after` setting. That stored verdict is
  reported as is, so the app can never disagree with the suite's reports or
  the payroll deductions built on them.
* No suite: the first check-in against the schedule's start, less Odoo's
  "Tolerance Time In Favor Of Employee" (18.0 and 19.0; Odoo 20 removed the
  field, so no tolerance there).

Nobody is late before they check in. Not having arrived is "absent", a
different thing, and the caller reports it as such.
"""
import pytz

# Preferred first when several are installed: the combined module replaces
# the other two.
SUITES = (
    ('dotbd_hr_zkteco_hikvision', 'ZKTeco + Hikvision'),
    ('dotbd_hr_zk_attendance_suite', 'ZKTeco'),
    ('dotbd_hr_hikvision_attendance_suite', 'Hikvision'),
)


def installed_suite(env):
    """(module, label) of the installed attendance suite, or None."""
    names = [name for name, _ in SUITES]
    installed = set(env['ir.module.module'].sudo().search([
        ('name', 'in', names), ('state', '=', 'installed'),
    ]).mapped('name'))
    for name, label in SUITES:
        if name in installed:
            return name, label
    return None


def judge(env, employee, first, scheduled_utc, suite=None):
    """Lateness of [first] (the day's first hr.attendance, or empty).

    [scheduled_utc] is the aware UTC datetime work was due to start, or
    None on a day the schedule has off. [suite] may be passed in when
    judging many employees at once, to look it up only once.
    """
    if suite is None:
        suite = installed_suite(env) or False
    att_fields = env['hr.attendance']._fields
    if suite and 'tolerance_late_time' in att_fields:
        module, label = suite
        icp = env['ir.config_parameter'].sudo()
        # Odoo 20 renamed get_param to typed getters; 18/19 only have get_param.
        read = getattr(icp, 'get_str', None) or icp.get_param
        tolerance = int(read('%s.late_check_in_after' % module) or 0)
        actual = int(first.late_check_in or 0) if first else 0
        counted = int(first.tolerance_late_time or 0) if first else 0
        source, source_label = module, label
    else:
        company = employee.company_id
        tolerance = (int(company.overtime_employee_threshold or 0)
                     if 'overtime_employee_threshold' in company._fields else 0)
        actual = 0
        if first and scheduled_utc:
            came = pytz.utc.localize(first.check_in)
            actual = max(0, int((came - scheduled_utc).total_seconds() // 60))
        counted = max(0, actual - tolerance)
        source, source_label = 'odoo', 'Odoo'
    return {
        'tolerance_minutes': tolerance,
        'late_minutes': actual,
        'counted_minutes': counted,
        'is_late': bool(first) and counted > 0,
        'checked_in': bool(first),
        'source': source,
        'source_label': source_label,
    }
