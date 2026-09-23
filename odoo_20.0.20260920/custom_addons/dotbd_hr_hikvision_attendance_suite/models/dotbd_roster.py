# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Plan 1: Roster / shift schedule
#
################################################################################
import datetime
import pytz
from .employee_type_compat import calendar_attendance_vals
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

WEEKDAYS = [('0', 'Monday'), ('1', 'Tuesday'), ('2', 'Wednesday'),
            ('3', 'Thursday'), ('4', 'Friday'), ('5', 'Saturday'), ('6', 'Sunday')]

# Short weekday labels (Mon..Sun) indexed by Python weekday() (0 = Monday)
WD_SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
# Boolean field names on dotbd.shift.template, one per weekday (Mon..Sun)
WD_FIELDS = ['work_mon', 'work_tue', 'work_wed', 'work_thu',
             'work_fri', 'work_sat', 'work_sun']
# Timetable period options (Break = an unpaid gap, not written to the calendar)
SHIFT_PERIODS = [('morning', 'Morning'), ('afternoon', 'Afternoon'),
                 ('break', 'Break / Lunch')]


def _float_to_hm(value):
    """0.0..24.0 float hour -> (h, m) tuple, safe."""
    value = max(0.0, min(float(value or 0.0), 47.99))
    h = int(value)
    m = int(round((value - h) * 60))
    if m == 60:
        h, m = h + 1, 0
    return h, m


class DotbdShiftTemplate(models.Model):
    """A reusable named shift time block (e.g. Morning 09:00–17:00, Night 22:00–06:00)."""
    _name = 'dotbd.shift.template'
    _description = 'Roster Shift Template'
    _order = 'hour_from, name'

    name = fields.Char(required=True)
    hour_from = fields.Float(string='Start (HH.MM 24h)', required=True, default=9.0,
                             help='Shift start hour in 24h float form: 9.5 = 09:30.')
    hour_to = fields.Float(string='End (HH.MM 24h)', required=True, default=17.0,
                           help='Shift end hour. If End <= Start the shift crosses midnight '
                                '(e.g. 22.0 -> 6.0 is a night shift ending next day).')
    crosses_midnight = fields.Boolean(compute='_compute_crosses_midnight', store=True)
    duration_hours = fields.Float(compute='_compute_crosses_midnight', store=True,
                                  string='Length (h)')
    color = fields.Integer(default=0)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    active = fields.Boolean(default=True)

    # A flexible shift still runs on given WEEKDAYS and targets a TOTAL number
    # of hours per day, but has no fixed clock-in / clock-out time — the
    # employee may come and go freely (paid hourly / on-demand).
    is_flexible = fields.Boolean(
        string='Flexible (no fixed start/end time)',
        help='Tick for on-demand / hourly staff. Keep the Days of Week and set a '
             'Total Hours target, but no fixed start/end time. Auto-close for these '
             'employees uses their last real punch, and the Working Schedule (where '
             'supported) becomes a flexible calendar with these hours.')
    flex_hours = fields.Float(
        string='Total Hours / Day', default=8.0,
        help='Expected working hours per day for a flexible shift (no fixed '
             'start/end). Used for the Working Schedule and shown on the roster.')

    # Which weekdays this shift applies to (both static and flexible). Used by
    # the "By Shift Template Days" generator mode and shown for clarity.
    work_mon = fields.Boolean(string='Mon', default=True)
    work_tue = fields.Boolean(string='Tue', default=True)
    work_wed = fields.Boolean(string='Wed', default=True)
    work_thu = fields.Boolean(string='Thu', default=True)
    work_fri = fields.Boolean(string='Fri', default=True)
    work_sat = fields.Boolean(string='Sat', default=False)
    work_sun = fields.Boolean(string='Sun', default=False)
    weekday_label = fields.Char(compute='_compute_weekday_label', string='Days')

    # ── Detailed weekly timetable (morning / break / afternoon per day) ───────
    use_timetable = fields.Boolean(
        string='Detailed Timetable',
        help='Turn on to define a full weekly timetable — multiple blocks per '
             'day with breaks (e.g. Morning 09:00–13:00, Break 13:00–13:40, '
             'Afternoon 13:40–15:00) — instead of a single Start/End. The shared '
             'Working Schedule is built from this timetable.')
    line_ids = fields.One2many('dotbd.shift.template.line', 'template_id',
                               string='Timetable', copy=True)
    night_shift = fields.Boolean(
        string='Night Shift (crosses midnight)',
        help='Turn on for shifts that run past midnight. The timetable then shows '
             'a "To Day" column so a block like Sunday 21:00 → Monday 06:00 is one '
             'line; the Working Schedule is auto-split (Sun 21:00–24:00 + Mon '
             '00:00–06:00) and the roster keeps it as one crossing shift.')

    # ── Shared Working Schedule + assigned employees ──────────────────────────
    resource_calendar_id = fields.Many2one(
        'resource.calendar', string='Working Schedule', copy=False, readonly=True,
        help='The shared Working Schedule generated from this shift and assigned '
             'to every employee on it. Named after the shift.')
    # Per-employee assignment (each row carries its own optional date range).
    assignment_ids = fields.One2many(
        'dotbd.shift.assignment', 'template_id', string='Assigned Employees',
        copy=False,
        help='Employees on this shift, each with an optional Start/End date. '
             'Assigning an employee builds the shared Working Schedule and sets '
             'it on them; roster lines are created when you press Generate Roster.')
    employee_ids = fields.Many2many(
        'hr.employee', string='Employees', compute='_compute_employee_ids',
        help='Employees currently on this shift (derived from the assignments).')
    employee_count = fields.Integer(compute='_compute_employee_count')
    # Quick bulk-add: pick several employees at once; they drop into the
    # assignment list (with the global dates) and this box clears itself.
    quick_employee_ids = fields.Many2many(
        'hr.employee', 'dotbd_shift_quickadd_rel', 'tpl_id', 'emp_id',
        string='Add Employees',
        help='Select multiple employees to add them all to this shift at once '
             '(they get the global Roster Start/End; edit per-employee below).')

    @api.onchange('quick_employee_ids')
    def _onchange_quick_employee_ids(self):
        if not self.quick_employee_ids:
            return
        existing = self.assignment_ids.employee_id
        for emp in self.quick_employee_ids - existing:
            self.assignment_ids = [(0, 0, {
                'employee_id': emp.id,
                'date_from': self.roster_date_from,
                'date_to': self.roster_date_to,
            })]
        self.quick_employee_ids = [(5, 0, 0)]

    # Global roster range used when an assignment leaves its own dates blank.
    roster_date_from = fields.Date(string='Roster Start (global)')
    roster_date_to = fields.Date(string='Roster End (global)')
    horizon_days = fields.Integer(
        string='Roster Horizon (days)', default=30,
        help='Fallback look-ahead when neither the employee nor the global range '
             'has dates: roster is generated from today for this many days.')
    roster_count = fields.Integer(compute='_compute_roster_count')
    auto_sync = fields.Boolean(
        string='Auto-manage Working Schedule', default=True,
        help='When on, assigning employees here builds the shared Working '
             'Schedule and sets it on each employee automatically. Roster lines '
             'are always created on demand via Generate Roster.')

    @api.depends('assignment_ids.employee_id')
    def _compute_employee_ids(self):
        for rec in self:
            rec.employee_ids = rec.assignment_ids.employee_id

    @api.depends('assignment_ids')
    def _compute_employee_count(self):
        for rec in self:
            rec.employee_count = len(rec.assignment_ids)

    def _compute_roster_count(self):
        Line = self.env['dotbd.roster.line']
        for rec in self:
            rec.roster_count = Line.search_count(
                [('shift_template_id', '=', rec.id)]) if rec.id else 0

    @api.depends('is_flexible', 'flex_hours', 'use_timetable',
                 'line_ids.dayofweek', 'line_ids.day_period',
                 'work_mon', 'work_tue', 'work_wed', 'work_thu', 'work_fri',
                 'work_sat', 'work_sun')
    def _compute_weekday_label(self):
        for rec in self:
            # In detailed-timetable mode the days come from the timetable lines,
            # not the Mon–Sun checkboxes (which are hidden in that mode).
            days = [WD_SHORT[i] for i in sorted(rec._active_weekdays())]
            label = ', '.join(days) if days else _('(no days)')
            if rec.is_flexible:
                label += _(' · flexible %gh') % (rec.flex_hours or 0.0)
            rec.weekday_label = label

    def _active_weekdays(self):
        """Return the set of Python weekday ints (0=Mon) this template covers.
        Uses the timetable lines when in detailed mode, else the checkboxes."""
        self.ensure_one()
        if self.use_timetable and self.line_ids:
            return {int(l.dayofweek) for l in self.line_ids if not l.is_break}
        return {i for i, f in enumerate(WD_FIELDS) if self[f]}

    # ── Shared Working Schedule / employee assignment engine ──────────────────
    def _roster_hours_by_weekday(self):
        """{weekday_int: (hour_from, hour_to)} spanning the day's work blocks
        (break included in the span). Used to build roster lines."""
        self.ensure_one()
        res = {}
        if self.use_timetable and self.line_ids:
            for ln in self.line_ids:
                if ln.is_break:
                    continue
                wd = int(ln.dayofweek)
                lo, hi = res.get(wd, (99.0, -1.0))
                res[wd] = (min(lo, ln.hour_from), max(hi, ln.hour_to))
        else:
            for wd in self._active_weekdays():
                res[wd] = (self.hour_from, self.hour_to)
        return res

    def _roster_default_hours(self):
        """(hour_from, hour_to) used for a day that has no specific timetable
        line — so 'every day in the range' generation always has hours. Timetable
        mode → the first non-break block; simple mode → the Start/End."""
        self.ensure_one()
        if self.use_timetable and self.line_ids:
            first = self.line_ids.filtered(lambda l: not l.is_break)[:1]
            if first:
                return (first.hour_from, first.hour_to)
        return (self.hour_from, self.hour_to)

    def _timetable_calendar_lines(self):
        """(0,0,vals) attendance lines for the shared resource.calendar, built
        from the timetable (break lines become unpaid gaps) or the simple
        Start/End applied to each ticked weekday (night-split at midnight)."""
        self.ensure_one()
        vals = []
        if self.use_timetable and self.line_ids:
            for ln in self.line_ids:
                if ln.is_break:
                    continue  # break = gap in the calendar (unpaid)
                if ln.crosses_midnight:
                    # Night block → split: eve part (start day, from → 24:00) plus
                    # the morning tail (end day, 00:00 → to). Periods filled in.
                    end_day = ln.dayofweek_to or str((int(ln.dayofweek) + 1) % 7)
                    vals.append((0, 0, calendar_attendance_vals(self.env, {
                        'name': ln.name or self.name, 'dayofweek': ln.dayofweek,
                        'hour_from': ln.hour_from, 'hour_to': 24.0,
                        'day_period': 'afternoon'})))
                    if ln.hour_to > 0.0:
                        vals.append((0, 0, calendar_attendance_vals(self.env, {
                            'name': ln.name or self.name, 'dayofweek': end_day,
                            'hour_from': 0.0, 'hour_to': ln.hour_to,
                            'day_period': 'morning'})))
                else:
                    vals.append((0, 0, calendar_attendance_vals(self.env, {
                        'name': ln.name or self.name,
                        'dayofweek': ln.dayofweek,
                        'hour_from': ln.hour_from,
                        'hour_to': ln.hour_to,
                        'day_period': 'afternoon' if ln.day_period == 'afternoon' else 'morning',
                    })))
        else:
            for wd in sorted(self._active_weekdays()):
                if self.crosses_midnight:
                    vals.append((0, 0, calendar_attendance_vals(self.env, {
                        'name': self.name, 'dayofweek': str(wd),
                        'hour_from': self.hour_from, 'hour_to': 24.0,
                        'day_period': 'afternoon'})))
                    if self.hour_to > 0.0:
                        vals.append((0, 0, calendar_attendance_vals(self.env, {
                            'name': self.name, 'dayofweek': str((wd + 1) % 7),
                            'hour_from': 0.0, 'hour_to': self.hour_to,
                            'day_period': 'morning'})))
                else:
                    vals.append((0, 0, calendar_attendance_vals(self.env, {
                        'name': self.name, 'dayofweek': str(wd),
                        'hour_from': self.hour_from, 'hour_to': self.hour_to,
                        'day_period': 'morning' if self.hour_from < 13.0 else 'afternoon'})))
        return vals

    def _sync_calendar(self):
        """Create or refresh the shared resource.calendar for this shift and
        return it. Flexible shifts get a flexible calendar where supported."""
        self.ensure_one()
        Cal = self.env['resource.calendar'].sudo()
        cal_fields = Cal._fields
        vals = {'name': self.name, 'company_id': self.company_id.id}
        if 'tz' in cal_fields:
            vals['tz'] = self.env.user.tz or 'UTC'
        if self.is_flexible and 'flexible_hours' in cal_fields:
            vals['flexible_hours'] = True
            vals['attendance_ids'] = [(5, 0, 0)]
            if 'hours_per_day' in cal_fields:
                vals['hours_per_day'] = round(self.flex_hours or 0.0, 2)
        else:
            vals['attendance_ids'] = [(5, 0, 0)] + self._timetable_calendar_lines()
            if 'flexible_hours' in cal_fields:
                vals['flexible_hours'] = False
        cal = self.resource_calendar_id
        if cal:
            cal.write(vals)
        else:
            cal = Cal.create(vals)
            self.resource_calendar_id = cal.id
        return cal

    def _default_company_calendar(self, employee):
        """Company default Working Schedule to revert a removed employee to."""
        comp = employee.company_id or self.env.company
        cal = comp.resource_calendar_id
        if not cal:
            cal = self.env['resource.calendar'].sudo().search(
                [('company_id', 'in', [comp.id, False])], limit=1)
        return cal

    def _assignment_range(self, assignment):
        """(start, end) dates for an assignment: its own dates, else the global
        roster range, else today .. today + horizon_days."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        start = assignment.date_from or self.roster_date_from or today
        end = (assignment.date_to or self.roster_date_to
               or today + datetime.timedelta(days=max(0, self.horizon_days or 0)))
        return start, end

    def _generate_roster_for_assignments(self, only_employee_ids=None):
        """Refresh this shift's roster for every assignment within its date
        range. Deletes this shift's existing lines for each employee and
        recreates them, so date/time edits are reflected. Never double-books a
        day the employee already has (unique employee+date). When
        ``only_employee_ids`` is given, only those employees are (re)generated."""
        self.ensure_one()
        Line = self.env['dotbd.roster.line'].sudo()
        day_hours = self._roster_hours_by_weekday()   # per-weekday overrides
        default_hf, default_ht = self._roster_default_hours()
        total = 0
        for a in self.assignment_ids:
            emp = a.employee_id
            if only_employee_ids is not None and emp.id not in only_employee_ids:
                continue
            start, end = self._assignment_range(a)
            # refresh: clear this shift's lines for the employee, then recreate
            Line.search([('employee_id', '=', emp.id),
                         ('shift_template_id', '=', self.id)]).unlink()
            if not end or end < start:
                continue
            # days the employee already has (another shift) — never double-book
            taken = set(Line.search([
                ('employee_id', '=', emp.id),
                ('date', '>=', start), ('date', '<=', end)]).mapped('date'))
            day = start
            while day <= end:
                # EVERY day in the range gets a line. Use the weekday's own
                # timetable hours if defined, else the shift's default hours.
                if day not in taken:
                    hf, ht = day_hours.get(day.weekday(), (default_hf, default_ht))
                    Line.create({
                        'employee_id': emp.id, 'date': day,
                        'shift_template_id': self.id,
                        'is_flexible': self.is_flexible,
                        'flex_hours': self.flex_hours if self.is_flexible else 0.0,
                        'hour_from': 0.0 if self.is_flexible else hf,
                        'hour_to': 0.0 if self.is_flexible else ht,
                    })
                    total += 1
                day += datetime.timedelta(days=1)
        return total

    def action_generate_roster(self):
        """Generate/refresh roster for all assignments (button)."""
        made = 0
        for tpl in self:
            made += tpl._generate_roster_for_assignments()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Roster'),
            'res_model': 'dotbd.roster.line',
            'view_mode': 'list,calendar,form',
            'domain': [('shift_template_id', 'in', self.ids)],
        }

    def _refresh_rostered_employees(self):
        """Regenerate roster ONLY for employees who ALREADY have roster lines for
        this shift, so a time/timetable edit flows straight into the roster.
        Employees not yet rostered are left for the Generate Roster button."""
        self.ensure_one()
        Line = self.env['dotbd.roster.line'].sudo()
        rostered = set(Line.search(
            [('shift_template_id', '=', self.id)]).mapped('employee_id').ids)
        if rostered:
            self._generate_roster_for_assignments(only_employee_ids=rostered)

    def _sync_shift(self, previous_emp_ids=None, refresh_roster=False):
        """Build the shared calendar and assign it to current employees; revert
        employees who left (and are on no other shift) to the company default.
        New roster is created only via Generate Roster, but when a shift's
        time/timetable changes (``refresh_roster``) the EXISTING roster is
        refreshed so it never goes stale."""
        for tpl in self:
            if not tpl.auto_sync:
                continue
            tpl._sync_calendar()
            current = tpl.employee_ids
            for emp in current:
                if tpl.resource_calendar_id:
                    emp.sudo().resource_calendar_id = tpl.resource_calendar_id.id
            if previous_emp_ids is not None:
                removed_ids = set(previous_emp_ids.get(tpl.id, [])) - set(current.ids)
                Assign = self.env['dotbd.shift.assignment'].sudo()
                for emp in self.env['hr.employee'].sudo().browse(list(removed_ids)):
                    # don't touch an employee who moved to another shift
                    still = Assign.search_count(
                        [('template_id', '!=', tpl.id), ('employee_id', '=', emp.id)])
                    if still:
                        continue
                    default_cal = tpl._default_company_calendar(emp)
                    if default_cal:
                        emp.sudo().resource_calendar_id = default_cal.id
                    # ARCHIVE (don't delete) this shift's future roster for the
                    # removed employee, so previous roster logs stay viewable.
                    self.env['dotbd.roster.line'].sudo().search([
                        ('employee_id', '=', emp.id),
                        ('date', '>=', fields.Date.context_today(self)),
                        ('shift_template_id', '=', tpl.id)]).write({'active': False})
            if refresh_roster:
                tpl._refresh_rostered_employees()

    _SYNC_TRIGGER = {
        'assignment_ids', 'line_ids', 'use_timetable', 'hour_from', 'hour_to',
        'is_flexible', 'flex_hours', 'name', 'auto_sync',
        'work_mon', 'work_tue', 'work_wed', 'work_thu', 'work_fri', 'work_sat',
        'work_sun', 'company_id',
    }

    @api.model_create_multi
    def create(self, vals_list):
        records = super(DotbdShiftTemplate,
                        self.with_context(dotbd_shift_sync=True)).create(vals_list)
        records = records.with_env(self.env)  # drop the internal sync flag
        records._sync_shift()
        return records

    # Fields that change the SHAPE of the shift (times/days) → existing roster
    # must be refreshed so it doesn't go stale.
    _SHAPE_TRIGGER = {
        'line_ids', 'use_timetable', 'night_shift', 'hour_from', 'hour_to',
        'is_flexible', 'flex_hours', 'roster_date_from', 'roster_date_to',
        'horizon_days', 'work_mon', 'work_tue', 'work_wed', 'work_thu',
        'work_fri', 'work_sat', 'work_sun',
    }

    def write(self, vals):
        prev = {t.id: t.employee_ids.ids for t in self}
        res = super(DotbdShiftTemplate,
                    self.with_context(dotbd_shift_sync=True)).write(vals)
        if self._SYNC_TRIGGER & set(vals.keys()):
            self._sync_shift(previous_emp_ids=prev,
                             refresh_roster=bool(self._SHAPE_TRIGGER & set(vals.keys())))
        return res

    def action_view_employees(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Employees on %s') % self.name,
            'res_model': 'hr.employee',
            'view_mode': 'kanban,list,form',
            'domain': [('id', 'in', self.employee_ids.ids)],
        }

    def action_view_roster(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Roster — %s') % self.name,
            'res_model': 'dotbd.roster.line',
            'view_mode': 'list,calendar,form',
            'domain': [('shift_template_id', '=', self.id)],
            'context': {'search_default_upcoming': 1},
        }

    def _shift_roster_lines(self):
        return self.env['dotbd.roster.line'].search(
            [('shift_template_id', 'in', self.ids)])

    def action_shift_roster_pdf(self):
        """Print this shift's roster as the duty-roster grid PDF."""
        lines = self._shift_roster_lines()
        if not lines:
            from odoo.exceptions import UserError
            raise UserError(_('No roster lines yet — press Generate Roster first.'))
        return self.env.ref(
            'dotbd_hr_hikvision_attendance_suite.action_report_dotbd_roster'
        ).report_action(lines)

    def action_shift_roster_xlsx(self):
        """Export this shift's roster as the duty-roster grid XLSX."""
        lines = self._shift_roster_lines()
        if not lines:
            from odoo.exceptions import UserError
            raise UserError(_('No roster lines yet — press Generate Roster first.'))
        return lines.action_export_xlsx()

    @api.depends('hour_from', 'hour_to')
    def _compute_crosses_midnight(self):
        for rec in self:
            rec.crosses_midnight = rec.hour_to <= rec.hour_from
            span = (rec.hour_to + 24.0 - rec.hour_from) if rec.hour_to <= rec.hour_from \
                else (rec.hour_to - rec.hour_from)
            rec.duration_hours = round(span, 2)

    @api.constrains('hour_from', 'hour_to', 'is_flexible')
    def _check_hours(self):
        for rec in self:
            if rec.is_flexible:
                continue
            if not (0.0 <= rec.hour_from < 24.0) or not (0.0 <= rec.hour_to < 24.0):
                raise ValidationError(_('Shift hours must be between 0.00 and 23.59.'))

    def name_get(self):
        res = []
        for r in self:
            if r.is_flexible:
                res.append((r.id, '%s [%s %gh]' % (r.name, _('Flexible'), r.flex_hours or 0.0)))
                continue
            fh, fm = _float_to_hm(r.hour_from)
            th, tm = _float_to_hm(r.hour_to)
            tag = ' (+1)' if r.crosses_midnight else ''
            res.append((r.id, '%s [%02d:%02d–%02d:%02d%s]' % (r.name, fh, fm, th, tm, tag)))
        return res


class DotbdShiftAssignment(models.Model):
    """One employee assigned to a shift template, with an optional per-employee
    roster date range. Adding/removing an assignment (re)syncs the shift's shared
    Working Schedule; the roster itself is built on demand via Generate Roster."""
    _name = 'dotbd.shift.assignment'
    _description = 'Shift Employee Assignment'
    _order = 'employee_id'
    _rec_name = 'employee_id'

    template_id = fields.Many2one('dotbd.shift.template', required=True,
                                  ondelete='cascade', index=True)
    employee_id = fields.Many2one('hr.employee', required=True,
                                  ondelete='cascade', index=True)
    date_from = fields.Date(string='Start Date',
                            help='Roster start for this employee. Blank = use the '
                                 'shift global start (or today).')
    date_to = fields.Date(string='End Date',
                          help='Roster end for this employee. Blank = use the '
                               'shift global end (or the Horizon).')
    company_id = fields.Many2one('res.company', related='template_id.company_id',
                                 store=True, index=True)

    # Odoo 19 dropped the _sql_constraints list in favour of models.Constraint.
    _uniq_tpl_emp = models.Constraint(
        'unique(template_id, employee_id)',
        'This employee is already on this shift. They were already created — '
        'change their Start/End dates from the shift\'s Assigned Employees tab '
        'instead of adding them again.',
    )

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for r in self:
            if r.date_from and r.date_to and r.date_to < r.date_from:
                raise ValidationError(_('End date must be on or after start date.'))

    @api.constrains('template_id', 'employee_id')
    def _check_unique_employee(self):
        for r in self:
            if r.template_id and r.employee_id and self.search_count([
                    ('template_id', '=', r.template_id.id),
                    ('employee_id', '=', r.employee_id.id),
                    ('id', '!=', r.id)]):
                raise ValidationError(_(
                    '%s is already on this shift — they were already created. '
                    'Change their Start/End dates from the "Assigned Employees" '
                    'tab instead of adding them again.') % r.employee_id.display_name)

    @api.model_create_multi
    def create(self, vals_list):
        recs = super().create(vals_list)
        if not self.env.context.get('dotbd_shift_sync'):
            recs.mapped('template_id')._sync_shift()
        return recs

    def unlink(self):
        templates = self.mapped('template_id')
        prev = {t.id: t.employee_ids.ids for t in templates}
        res = super().unlink()
        if templates and not self.env.context.get('dotbd_shift_sync'):
            templates._sync_shift(previous_emp_ids=prev)
        return res


class DotbdShiftTemplateLine(models.Model):
    """One block of a shift template's weekly timetable: a weekday + period
    (Morning / Afternoon / Break) + start/end. Break blocks are unpaid gaps and
    are not written to the Working Schedule."""
    _name = 'dotbd.shift.template.line'
    _description = 'Shift Template Timetable Line'
    _order = 'dayofweek, hour_from'

    template_id = fields.Many2one('dotbd.shift.template', required=True,
                                  ondelete='cascade', index=True)
    name = fields.Char(compute='_compute_name', store=True)
    dayofweek = fields.Selection(WEEKDAYS, required=True, default='0',
                                 string='Day of Week', index=True)
    day_period = fields.Selection(SHIFT_PERIODS, required=True, default='morning',
                                  string='Period')
    hour_from = fields.Float(string='From', required=True, default=9.0)
    hour_to = fields.Float(string='To', required=True, default=13.0)
    # End day for a block that crosses midnight (e.g. Sun 21:00 → Mon 06:00).
    # Blank / same as start day = the block ends the same day.
    dayofweek_to = fields.Selection(WEEKDAYS, string='To Day')
    crosses_midnight = fields.Boolean(compute='_compute_line_crosses', store=True)
    is_break = fields.Boolean(compute='_compute_is_break', store=True)

    @api.depends('dayofweek', 'dayofweek_to', 'day_period')
    def _compute_name(self):
        wd = dict(WEEKDAYS)
        pr = dict(SHIFT_PERIODS)
        for r in self:
            label = '%s %s' % (wd.get(r.dayofweek, ''), pr.get(r.day_period, ''))
            if r.dayofweek_to and r.dayofweek_to != r.dayofweek:
                label += ' → %s' % wd.get(r.dayofweek_to, '')
            r.name = label

    @api.depends('dayofweek', 'dayofweek_to', 'hour_from', 'hour_to')
    def _compute_line_crosses(self):
        for r in self:
            r.crosses_midnight = bool(
                (r.dayofweek_to and r.dayofweek_to != r.dayofweek)
                or (r.hour_to <= r.hour_from))

    @api.depends('day_period')
    def _compute_is_break(self):
        for r in self:
            r.is_break = r.day_period == 'break'

    @api.constrains('hour_from', 'hour_to', 'dayofweek', 'dayofweek_to')
    def _check_hours(self):
        for r in self:
            if not (0.0 <= r.hour_from <= 24.0) or not (0.0 <= r.hour_to <= 24.0):
                raise ValidationError(_('Timetable hours must be between 0.00 and 24.00.'))
            crosses = bool(r.dayofweek_to and r.dayofweek_to != r.dayofweek)
            if not crosses and r.hour_to <= r.hour_from:
                raise ValidationError(_(
                    'A timetable line must end after it starts. For a night block '
                    'crossing midnight, enable Night Shift and set the "To Day" '
                    '(e.g. Sunday 21:00 → Monday 06:00).'))

    def _touch_parent(self):
        """Re-sync the parent shift when a timetable line is edited directly
        (unless the parent is already mid-sync via its own write). A line edit is
        a shape change → refresh the existing roster too."""
        if self.env.context.get('dotbd_shift_sync'):
            return
        templates = self.mapped('template_id')
        if templates:
            templates._sync_shift(refresh_roster=True)

    @api.model_create_multi
    def create(self, vals_list):
        recs = super().create(vals_list)
        recs._touch_parent()
        return recs

    def write(self, vals):
        res = super().write(vals)
        self._touch_parent()
        return res

    def unlink(self):
        templates = self.mapped('template_id')
        res = super().unlink()
        if templates and not self.env.context.get('dotbd_shift_sync'):
            templates._sync_shift(refresh_roster=True)
        return res


class DotbdRosterLine(models.Model):
    """One employee's expected shift on one calendar date. Source of truth for
    the roster; Plan 3 reads it to bound auto-close and pairing. History is kept
    (past lines are not deleted)."""
    _name = 'dotbd.roster.line'
    _description = 'Roster Line'
    _order = 'date desc, employee_id'

    employee_id = fields.Many2one('hr.employee', required=True, ondelete='cascade', index=True)
    date = fields.Date(required=True, index=True, default=fields.Date.context_today)
    shift_template_id = fields.Many2one('dotbd.shift.template', string='Shift')
    hour_from = fields.Float(string='Start', required=True, default=9.0)
    hour_to = fields.Float(string='End', required=True, default=17.0)
    is_flexible = fields.Boolean(help='Flexible day — no fixed start/end; auto-close '
                                 'uses the last real punch.')
    flex_hours = fields.Float(string='Total Hours', help='Expected hours for a flexible day.')
    crosses_midnight = fields.Boolean(compute='_compute_flags', store=True)
    weekday = fields.Selection(WEEKDAYS, compute='_compute_flags', store=True)
    company_id = fields.Many2one('res.company', related='employee_id.company_id',
                                 store=True, index=True)
    note = fields.Char()
    color = fields.Integer(related='shift_template_id.color')
    # Removed-employee roster lines are ARCHIVED (active=False), not deleted, so
    # previous roster logs stay viewable under the Archived filter.
    active = fields.Boolean(default=True)

    def init(self):
        # Only ACTIVE roster lines are unique per (employee, date). Archived
        # history may repeat that pair, so a plain unique constraint won't do —
        # replace it with a partial unique index.
        self.env.cr.execute("""
            ALTER TABLE dotbd_roster_line
                DROP CONSTRAINT IF EXISTS dotbd_roster_line_uniq_emp_date;
            DROP INDEX IF EXISTS dotbd_roster_line_active_emp_date_uniq;
            CREATE UNIQUE INDEX dotbd_roster_line_active_emp_date_uniq
            ON dotbd_roster_line (employee_id, date) WHERE active;
        """)

    @api.depends('date', 'hour_from', 'hour_to', 'is_flexible')
    def _compute_flags(self):
        for rec in self:
            rec.crosses_midnight = (not rec.is_flexible) and rec.hour_to <= rec.hour_from
            rec.weekday = str(rec.date.weekday()) if rec.date else False

    @api.onchange('shift_template_id')
    def _onchange_shift_template(self):
        tpl = self.shift_template_id
        if tpl:
            self.is_flexible = tpl.is_flexible
            if tpl.is_flexible:
                self.flex_hours = tpl.flex_hours
                self.hour_from = 0.0
                self.hour_to = 0.0
            else:
                self.hour_from = tpl.hour_from
                self.hour_to = tpl.hour_to

    @api.constrains('hour_from', 'hour_to')
    def _check_hours(self):
        for rec in self:
            if not (0.0 <= rec.hour_from < 24.0) or not (0.0 <= rec.hour_to < 24.0):
                raise ValidationError(_('Roster hours must be between 0.00 and 23.59.'))

    def name_get(self):
        res = []
        for r in self:
            if r.is_flexible:
                res.append((r.id, '%s %s %s'
                            % (r.employee_id.name or '', r.date or '',
                               _('Flexible %gh') % (r.flex_hours or 0.0))))
                continue
            fh, fm = _float_to_hm(r.hour_from)
            th, tm = _float_to_hm(r.hour_to)
            res.append((r.id, '%s %s %02d:%02d–%02d:%02d'
                        % (r.employee_id.name or '', r.date or '', fh, fm, th, tm)))
        return res

    # ---- Plan 3 helper: shift window in naive UTC for a given tz ----
    def _window_utc(self, tz):
        """Return (start_utc, end_utc) naive UTC for this roster line, using
        timezone ``tz`` (pytz). Handles shifts crossing midnight."""
        self.ensure_one()
        fh, fm = _float_to_hm(self.hour_from)
        th, tm = _float_to_hm(self.hour_to)
        start_local = tz.localize(datetime.datetime.combine(
            self.date, datetime.time(fh, fm)))
        end_date = self.date + datetime.timedelta(days=1) if self.crosses_midnight else self.date
        end_local = tz.localize(datetime.datetime.combine(end_date, datetime.time(th, tm)))
        start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
        end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
        return start_utc, end_utc

    # ---- Grid matrix helpers (shared by XLSX + PDF) --------------------------
    @staticmethod
    def _cell_text(line):
        """Short shift label for a grid cell, e.g. 'Day\\n10:00–18:00' or
        'Flex\\n8h' for a flexible day."""
        name = line.shift_template_id.name or ''
        if line.is_flexible:
            body = _('Flexible %gh') % (line.flex_hours or 0.0)
        else:
            fh, fm = _float_to_hm(line.hour_from)
            th, tm = _float_to_hm(line.hour_to)
            tag = ' (+1)' if line.crosses_midnight else ''
            body = '%02d:%02d–%02d:%02d%s' % (fh, fm, th, tm, tag)
        return (name + '\n' + body) if name else body

    def _roster_matrix(self):
        """Build the duty-roster grid from these lines (or all lines).
        Returns (employees_recordset_sorted, dates_sorted, cell_map) where
        cell_map is {(employee_id, date): roster_line}."""
        records = self or self.search([])
        employees = records.mapped('employee_id').sorted(lambda e: e.name or '')
        dates = sorted(set(records.mapped('date')))
        cell_map = {}
        for ln in records:
            cell_map[(ln.employee_id.id, ln.date)] = ln
        return employees, dates, cell_map

    def _roster_matrix_data(self):
        """Structured grid for the QWeb PDF template (JSON-friendly)."""
        employees, dates, cell_map = self._roster_matrix()
        columns = [{'weekday': WD_SHORT[d.weekday()],
                    'date': d.strftime('%d %b')} for d in dates]
        rows = []
        for emp in employees:
            cells = []
            for d in dates:
                ln = cell_map.get((emp.id, d))
                if ln:
                    cells.append({'text': self._cell_text(ln),
                                  'name': ln.shift_template_id.name or '',
                                  'off': False})
                else:
                    cells.append({'text': '—', 'name': '', 'off': True})
            rows.append({'employee': emp.name or '',
                         'device_id': emp.device_id_num or '', 'cells': cells})
        span = ''
        if dates:
            span = '%s → %s' % (dates[0].strftime('%d %b %Y'),
                                dates[-1].strftime('%d %b %Y'))
        return {
            'title': _('Staff Duty Roster'),
            'company_name': self.env.company.name,
            'span': span,
            'columns': columns,
            'rows': rows,
        }

    def action_export_xlsx(self):
        """Export the selected/filtered roster as a duty-roster GRID (employees
        as rows, dates as columns) — the classic staff-duty-roster layout.
        xlsx handles large datasets far better than batch PDF (wkhtmltopdf)."""
        import io
        import base64
        try:
            import xlsxwriter
        except ImportError:
            from odoo.exceptions import UserError
            raise UserError(_('Python package "xlsxwriter" is required for XLSX export.'))

        employees, dates, cell_map = self._roster_matrix()
        output = io.BytesIO()
        wb = xlsxwriter.Workbook(output, {'in_memory': True, 'remove_timezone': True})
        ws = wb.add_worksheet('Roster')
        title_fmt = wb.add_format({'bold': True, 'font_size': 15, 'align': 'center'})
        sub_fmt = wb.add_format({'align': 'center', 'font_color': '#666666'})
        head = wb.add_format({'bold': True, 'bg_color': '#6b4f9e', 'font_color': 'white',
                              'border': 1, 'align': 'center', 'valign': 'vcenter',
                              'text_wrap': True})
        emp_fmt = wb.add_format({'bold': True, 'border': 1, 'valign': 'vcenter'})
        cell = wb.add_format({'border': 1, 'align': 'center', 'valign': 'vcenter',
                              'text_wrap': True})
        off_fmt = wb.add_format({'border': 1, 'align': 'center', 'valign': 'vcenter',
                                 'font_color': '#bbbbbb'})

        # Col 0 = Employee, Col 1 = ZK Device User ID, dates from col 2.
        date_start = 2
        last_col = max(1, date_start - 1 + len(dates))
        ws.merge_range(0, 0, 0, last_col, self.env.company.name or 'Staff Duty Roster', title_fmt)
        if dates:
            span = '%s  —  %s' % (dates[0].strftime('%d %b %Y'), dates[-1].strftime('%d %b %Y'))
            ws.merge_range(1, 0, 1, last_col, _('Staff Duty Roster   (%s)') % span, sub_fmt)
        hdr_row = 3
        ws.write(hdr_row, 0, _('Employee'), head)
        ws.write(hdr_row, 1, _('Device ID'), head)
        ws.set_column(0, 0, 26)
        ws.set_column(1, 1, 12)
        for c, d in enumerate(dates, start=date_start):
            ws.write(hdr_row, c, '%s\n%s' % (WD_SHORT[d.weekday()], d.strftime('%d %b')), head)
            ws.set_column(c, c, 14)
        ws.set_row(hdr_row, 30)
        for r, emp in enumerate(employees, start=hdr_row + 1):
            ws.set_row(r, 26)
            ws.write(r, 0, emp.name or '', emp_fmt)
            ws.write(r, 1, emp.device_id_num or '', cell)
            for c, d in enumerate(dates, start=date_start):
                ln = cell_map.get((emp.id, d))
                if ln:
                    ws.write(r, c, self._cell_text(ln).replace('\n', ' '), cell)
                else:
                    ws.write(r, c, '—', off_fmt)
        ws.freeze_panes(hdr_row + 1, date_start)
        wb.close()
        output.seek(0)
        data = base64.b64encode(output.read())
        att = self.env['ir.attachment'].create({
            'name': 'Duty_Roster_%s.xlsx' % fields.Date.context_today(self),
            'type': 'binary', 'raw': base64.b64decode(data),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % att.id,
            'target': 'self',
        }

    def action_print_pdf(self):
        """Print the roster grid as a PDF (duty-roster layout)."""
        records = self or self.search([])
        return self.env.ref(
            'dotbd_hr_hikvision_attendance_suite.action_report_dotbd_roster'
        ).report_action(records)

    @api.model
    def _find_for_checkin(self, employee, check_in_utc, tz):
        """Return (start_utc, end_utc) of the roster shift that contains
        ``check_in_utc`` (naive UTC) for ``employee``, or None. Checks the
        check-in's local date and the previous day (night shift roll-over)."""
        if check_in_utc.tzinfo is not None:
            check_in_utc = check_in_utc.astimezone(pytz.UTC).replace(tzinfo=None)
        local_date = pytz.UTC.localize(check_in_utc).astimezone(tz).date()
        lines = self.sudo().search([
            ('employee_id', '=', employee.id),
            ('date', 'in', [local_date, local_date - datetime.timedelta(days=1)]),
        ])
        # Prefer the line whose window actually contains the check-in; else the
        # same-day line.
        same_day = None
        for line in lines:
            if line.is_flexible:
                continue  # flexible day has no fixed window → close on last punch
            s, e = line._window_utc(tz)
            if s <= check_in_utc <= e:
                return s, e
            if line.date == local_date:
                same_day = (s, e)
        return same_day


class ReportRosterGrid(models.AbstractModel):
    """QWeb PDF backend for the duty-roster grid report."""
    _name = 'report.dotbd_hr_hikvision_attendance_suite.report_roster_grid'
    _description = 'Roster Grid Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        lines = self.env['dotbd.roster.line'].browse(docids or [])
        matrix = lines._roster_matrix_data()
        return {
            'doc_ids': docids,
            'doc_model': 'dotbd.roster.line',
            'docs': lines,
            **matrix,
        }
