# -*- coding: utf-8 -*-

# ── Odoo 20.1: employee_type is no longer a Selection ────────────────────────
# Core replaced hr.employee.employee_type with employee_type_id, a Many2one to
# the new hr.employee.type model whose records are free-form (customers add
# their own). Our salary templates, payslip filters and payroll dashboard key
# off a fixed set of codes — including 'daily_labour', which core has no
# equivalent for — so we keep our own Selection and derive it from the
# employee's type record. The field stays editable: when a customer's type
# records do not match the table below, HR can set the value by hand and it is
# kept (the compute only fills in blanks).
EMPLOYEE_TYPE_SELECTION = [
    ('employee', 'Employee'),
    ('worker', 'Worker'),
    ('student', 'Student / Intern'),
    ('trainee', 'Trainee'),
    ('contractor', 'Contractor'),
    ('freelance', 'Freelancer'),
    ('daily_labour', 'Daily Labour'),
]

# matched case-insensitively against the hr.employee.type code, then its name
EMPLOYEE_TYPE_BY_NAME = {
    'employee': 'employee',
    'company executive': 'employee',
    'worker': 'worker',
    'student': 'student',
    'intern': 'student',
    'apprenticeship': 'student',
    'thesis': 'student',
    'trainee': 'trainee',
    'contractor': 'contractor',
    'freelance': 'freelance',
    'freelancer': 'freelance',
    'interim': 'daily_labour',
    'seasonal': 'daily_labour',
    'occasional / seasonal': 'daily_labour',
    'daily labour': 'daily_labour',
}


def employee_type_code(employee):
    """Best-effort code for an employee's 20.1 hr.employee.type record."""
    etype = employee.employee_type_id if employee else None
    if not etype:
        return False
    for value in (etype.code, etype.name):
        if value and value.strip().lower() in EMPLOYEE_TYPE_BY_NAME:
            return EMPLOYEE_TYPE_BY_NAME[value.strip().lower()]
    return 'employee'


# ── Odoo 20.1: resource.calendar has no tz field ─────────────────────────────
# Working schedules used to carry their own timezone (resource.calendar.tz) and
# hour_from/hour_to were stored in it. 20.1 removed the field — the timezone now
# comes from the resource/employee. This reads it wherever it still exists so the
# same code runs on 19.x and 20.1; on 20.1 it returns False and callers fall
# through to their existing employee/user/UTC fallbacks.
def calendar_tz(calendar):
    """Timezone name of a working schedule, or False when the version of Odoo
    we are running on does not store one on the calendar."""
    if calendar and 'tz' in calendar._fields:
        return calendar.tz or False
    return False


# ── Odoo 20.1: resource.calendar.attendance has no name field ────────────────
# Schedule lines used to carry a required free-text name; 20.1 dropped it. Strip
# the key when the field is not there so the same vals work on 19.x and 20.1.
def calendar_attendance_vals(env, vals):
    """Filter schedule-line values down to fields this Odoo actually has."""
    fields_ = env['resource.calendar.attendance']._fields
    return {k: v for k, v in vals.items() if k in fields_}
