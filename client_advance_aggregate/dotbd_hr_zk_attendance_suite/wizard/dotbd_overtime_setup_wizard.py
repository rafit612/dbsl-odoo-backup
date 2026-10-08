# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#
################################################################################
"""One-screen setup of hourly overtime: rules, holidays, locations, payroll.

Safe to run more than once: every record is matched before it is created, so
a second run updates the existing rules and rates instead of duplicating them.
"""
from datetime import date, datetime, time, timedelta

import pytz
from dateutil.easter import easter
from markupsafe import Markup, escape

from odoo import api, fields, models, _
from odoo.exceptions import UserError

RULESET_NAME = 'Hourly Work Rules'
RULE_DAILY = 'Daily overtime'
RULE_WEEKLY = 'Weekly overtime'
RULE_REST = 'Rest-day work'
RULE_HOLIDAY = 'Public-holiday work'

COMPONENTS = [
    # code, name, calculation_type, ot_type, sequence
    ('OT', 'Overtime', 'overtime', 'overtime', 510),
    ('RDOT', 'Rest-Day Overtime', 'overtime', 'rest_day', 520),
    ('HOT', 'Holiday Overtime', 'overtime', 'holiday', 530),
    ('LOC', 'Location Allowance', 'location_allowance', False, 540),
]


def _jamaica_holidays(year):
    """Public holidays of Jamaica for a year, with the day actually observed.

    A holiday that falls on a Sunday is kept on the following Monday
    (Labour Day also when it falls on a Saturday).
    """
    easter_sunday = easter(year)
    october = date(year, 10, 1)
    heroes = october + timedelta(days=(0 - october.weekday()) % 7 + 14)
    raw = [
        (date(year, 1, 1), "New Year's Day"),
        (easter_sunday - timedelta(days=46), "Ash Wednesday"),
        (easter_sunday - timedelta(days=2), "Good Friday"),
        (easter_sunday + timedelta(days=1), "Easter Monday"),
        (date(year, 5, 23), "Labour Day"),
        (date(year, 8, 1), "Emancipation Day"),
        (date(year, 8, 6), "Independence Day"),
        (heroes, "National Heroes' Day"),
        (date(year, 12, 25), "Christmas Day"),
        (date(year, 12, 26), "Boxing Day"),
    ]
    taken, result = set(), []
    for day, name in raw:
        observed = day
        if day.weekday() == 6 or (name == "Labour Day" and day.weekday() == 5):
            observed = day + timedelta(days=(7 - day.weekday()) % 7 or 7)
        while observed in taken:
            observed += timedelta(days=1)
        taken.add(observed)
        result.append((observed, name))
    return sorted(result)


class DotbdOvertimeSetupWizard(models.TransientModel):
    _name = 'dotbd.overtime.setup.wizard'
    _description = 'Hourly Overtime Setup'

    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')

    # ── 1. Policy ────────────────────────────────────────────────────────────
    daily_hours = fields.Float(string='Regular Hours per Day', default=8.0)
    weekly_hours = fields.Float(string='Regular Hours per Week', default=40.0)
    rate_overtime = fields.Float(string='Overtime ×', default=1.5)
    rate_rest_day = fields.Float(string='Rest Day ×', default=2.0)
    rate_holiday = fields.Float(string='Public Holiday ×', default=2.0)
    require_approval = fields.Boolean(
        string='Overtime must be approved', default=True,
        help="Overtime waits for a manager's approval before it is paid.")

    # ── 2. Holidays ──────────────────────────────────────────────────────────
    holiday_preset = fields.Selection(
        [('none', 'Do not add holidays'), ('jamaica', 'Jamaica')],
        string='Public Holidays', default='jamaica', required=True)
    holiday_year = fields.Integer(
        string='Year', default=lambda self: fields.Date.today().year)
    holiday_line_ids = fields.One2many(
        'dotbd.overtime.setup.holiday', 'wizard_id', string='Holidays')

    # ── 3. Locations ─────────────────────────────────────────────────────────
    location_line_ids = fields.One2many(
        'dotbd.overtime.setup.location', 'wizard_id', string='Locations')

    # ── 4. Payroll ───────────────────────────────────────────────────────────
    template_mode = fields.Selection(
        [('existing', 'Add overtime to an existing salary template'),
         ('new', 'Create a new hourly template'),
         ('none', 'Do not change payroll')],
        string='Salary Template', default='existing', required=True)
    template_id = fields.Many2one('dotbd.salary.template', string='Template')
    new_template_name = fields.Char(default='Hourly + Overtime')

    # ── 5. Employees ─────────────────────────────────────────────────────────
    employee_ids = fields.Many2many('hr.employee', string='Employees')
    default_location_id = fields.Many2one(
        'hr.work.location', string='Default Work Location',
        help="Given to selected employees who have no work location yet.")
    recompute_from = fields.Date(
        string='Recalculate Attendance From',
        default=lambda self: fields.Date.today().replace(day=1),
        help="Overtime of the selected employees is recalculated from this "
             "date with the new rules.")

    preview = fields.Html(compute='_compute_preview')

    # ── defaults ─────────────────────────────────────────────────────────────
    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        company = self.env.company
        if 'location_line_ids' in fields_list:
            Rate = self.env['dotbd.location.rate']
            lines = []
            for location in self.env['hr.work.location'].search(
                    [('company_id', '=', company.id)]):
                rate = Rate._find(company, location, fields.Date.today())
                lines.append((0, 0, {
                    'work_location_id': location.id,
                    'name': location.name,
                    'rate_overtime': rate.rate_overtime if rate else 1.5,
                    'rate_rest_day': rate.rate_rest_day if rate else 2.0,
                    'rate_holiday': rate.rate_holiday if rate else 2.0,
                    'hourly_rate': rate.hourly_rate,
                    'allowance_per_day': rate.allowance_per_day,
                }))
            res['location_line_ids'] = lines
        # a company in Jamaica starts from the Jamaican template
        predefined = self.env.ref(
            'dotbd_hr_zk_attendance_suite.tmpl_jamaica_hourly_overtime'
            if company.country_id.code == 'JM'
            else 'dotbd_hr_zk_attendance_suite.tmpl_hourly_overtime',
            raise_if_not_found=False)
        if 'template_id' in fields_list and predefined:
            res['template_id'] = predefined.id
        ruleset = self.env.ref(
            'dotbd_hr_zk_attendance_suite.dotbd_overtime_ruleset_hourly',
            raise_if_not_found=False)
        if ruleset:
            # start from the values the administrator may already have edited
            for rule in ruleset.rule_ids:
                if rule.base_off == 'quantity' and rule.quantity_period == 'day':
                    res.update(daily_hours=rule.expected_hours,
                               rate_overtime=rule.amount_rate)
                elif rule.base_off == 'quantity':
                    res['weekly_hours'] = rule.expected_hours
                elif rule.timing_type == 'non_work_days':
                    res['rate_rest_day'] = rule.amount_rate
                elif rule.timing_type == 'dotbd_public_holiday':
                    res['rate_holiday'] = rule.amount_rate
        if 'holiday_line_ids' in fields_list:
            res['holiday_line_ids'] = self._holiday_commands(
                'jamaica', fields.Date.today().year)
        return res

    @api.model
    def _holiday_commands(self, preset, year):
        if preset != 'jamaica' or not year:
            return [(5, 0, 0)]
        return [(5, 0, 0)] + [
            (0, 0, {'date': day, 'name': name, 'selected': True})
            for day, name in _jamaica_holidays(year)]

    @api.onchange('holiday_preset', 'holiday_year')
    def _onchange_holidays(self):
        self.holiday_line_ids = self._holiday_commands(
            self.holiday_preset, self.holiday_year)

    # ── preview ──────────────────────────────────────────────────────────────
    def _existing_ruleset(self):
        """The company's own rule set, else the predefined one."""
        Ruleset = self.env['hr.attendance.overtime.ruleset']
        return Ruleset.search([
            ('name', '=', RULESET_NAME),
            ('company_id', '=', self.company_id.id)], limit=1) \
            or self.env.ref(
                'dotbd_hr_zk_attendance_suite.dotbd_overtime_ruleset_hourly',
                raise_if_not_found=False) \
            or Ruleset

    def _holiday_exists(self, day):
        start, stop = self._day_bounds_utc(day)
        return bool(self.env['resource.calendar.leaves'].search_count([
            ('resource_id', '=', False),
            ('company_id', '=', self.company_id.id),
            ('date_from', '<=', stop), ('date_to', '>=', start)], limit=1))

    def _day_bounds_utc(self, day):
        tz = pytz.timezone(
            self.company_id.resource_calendar_id.tz or self.env.user.tz or 'UTC')
        start = tz.localize(datetime.combine(day, time.min))
        stop = tz.localize(datetime.combine(day, time(23, 59, 59)))
        return (start.astimezone(pytz.utc).replace(tzinfo=None),
                stop.astimezone(pytz.utc).replace(tzinfo=None))

    @api.depends('daily_hours', 'weekly_hours', 'rate_overtime',
                 'rate_rest_day', 'rate_holiday', 'require_approval',
                 'holiday_line_ids', 'location_line_ids', 'template_mode',
                 'template_id', 'new_template_name', 'employee_ids',
                 'company_id', 'recompute_from')
    def _compute_preview(self):
        for wiz in self:
            items = []
            ruleset = wiz._existing_ruleset()
            items.append(_(
                "%(action)s the rule set \"%(name)s\": over %(day)g h a day "
                "and over %(week)g h a week at %(ot)g×, rest day at %(rd)g×, "
                "public holiday at %(hol)g×. An hour is never counted twice.",
                action=_("Update") if ruleset else _("Create"),
                name=RULESET_NAME, day=wiz.daily_hours, week=wiz.weekly_hours,
                ot=wiz.rate_overtime, rd=wiz.rate_rest_day,
                hol=wiz.rate_holiday))
            items.append(
                _("Overtime will wait for a manager's approval.")
                if wiz.require_approval
                else _("Overtime will be approved automatically."))
            rest = wiz._rest_weekdays()
            if rest:
                day_names = [_("Monday"), _("Tuesday"), _("Wednesday"),
                             _("Thursday"), _("Friday"), _("Saturday"),
                             _("Sunday")]
                items.append(_(
                    "Rest days, from the company working schedule: %s. The "
                    "attendance reports will use the same days.",
                    ', '.join(day_names[day] for day in sorted(rest))))
            selected = wiz.holiday_line_ids.filtered(
                lambda l: l.selected and l.date)
            new_days = [l for l in selected if not wiz._holiday_exists(l.date)]
            items.append(_(
                "Add %(new)s public holiday(s); %(skip)s already in the "
                "calendar.", new=len(new_days),
                skip=len(selected) - len(new_days)))
            locations = wiz.location_line_ids.filtered(
                lambda l: l.work_location_id or l.name)
            items.append(_(
                "Set the rates of %(count)s location(s), of which %(new)s "
                "new.", count=len(locations),
                new=len(locations.filtered(lambda l: not l.work_location_id))))
            if wiz.template_mode == 'existing' and wiz.template_id:
                items.append(_(
                    "Add the overtime components OT, RDOT, HOT and LOC to the "
                    "salary template \"%s\". Existing components with these "
                    "codes are converted.", wiz.template_id.name))
            elif wiz.template_mode == 'new':
                items.append(_(
                    "Create the hourly salary template \"%s\".",
                    wiz.new_template_name or ''))
            else:
                items.append(_("Leave the salary templates unchanged."))
            items.append(_(
                "Give the rule set to %(count)s employee(s) and recalculate "
                "their overtime from %(date)s.",
                count=len(wiz.employee_ids), date=wiz.recompute_from or '-'))
            wiz.preview = Markup('<ul>%s</ul>') % Markup('').join(
                Markup('<li>%s</li>') % escape(item) for item in items)

    # ── apply ────────────────────────────────────────────────────────────────
    def _apply_ruleset(self):
        Ruleset = self.env['hr.attendance.overtime.ruleset']
        Rule = self.env['hr.attendance.overtime.rule']
        ruleset = self._existing_ruleset()
        if not ruleset:
            ruleset = Ruleset.create({
                'name': RULESET_NAME,
                'company_id': self.company_id.id,
                'country_id': False,
            })
        ruleset.rate_combination_mode = 'max'
        wanted = [
            (RULE_DAILY, 10, {
                'base_off': 'quantity', 'quantity_period': 'day',
                'expected_hours_from_contract': False,
                'expected_hours': self.daily_hours,
                'amount_rate': self.rate_overtime}),
            (RULE_WEEKLY, 20, {
                'base_off': 'quantity', 'quantity_period': 'week',
                'expected_hours_from_contract': False,
                'expected_hours': self.weekly_hours,
                'dotbd_regular_hours_only': True,
                'amount_rate': self.rate_overtime}),
            (RULE_REST, 30, {
                'base_off': 'timing', 'timing_type': 'non_work_days',
                'timing_start': 0, 'timing_stop': 24,
                'amount_rate': self.rate_rest_day}),
            (RULE_HOLIDAY, 40, {
                'base_off': 'timing', 'timing_type': 'dotbd_public_holiday',
                'timing_start': 0, 'timing_stop': 24,
                'amount_rate': self.rate_holiday}),
        ]
        for name, sequence, vals in wanted:
            vals = dict(vals, name=name, sequence=sequence, paid=True,
                        ruleset_id=ruleset.id)
            rule = ruleset.rule_ids.filtered(lambda r, n=name: r.name == n)[:1]
            if rule:
                rule.write(vals)
            else:
                Rule.create(vals)
        return ruleset

    def _rest_weekdays(self):
        """Weekdays (0=Mon) without working hours in the company schedule."""
        calendar = self.company_id.resource_calendar_id
        worked = {int(day) for day in calendar.attendance_ids.mapped('dayofweek')}
        return set(range(7)) - worked if worked else set()

    def _apply_weekend(self):
        """Make the attendance reports use the same rest days as overtime.

        The reports read the module's Weekend Days setting (Friday and
        Saturday until someone saves it); overtime reads the working
        schedule. Both must agree or absences are counted on rest days.
        """
        rest = self._rest_weekdays()
        if not rest:
            return
        ICP = self.env['ir.config_parameter'].sudo()
        for number, code in enumerate(
                ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']):
            ICP.set_param('dotbd_hr_zk_attendance_suite.weekend_%s' % code,
                          'True' if number in rest else 'False')
        ICP.set_param('dotbd_hr_zk_attendance_suite.weekend_configured', 'True')

    def _apply_holidays(self):
        Leave = self.env['resource.calendar.leaves']
        created = 0
        for line in self.holiday_line_ids.filtered(
                lambda l: l.selected and l.date):
            if self._holiday_exists(line.date):
                continue
            start, stop = self._day_bounds_utc(line.date)
            Leave.create({
                'name': line.name or _('Public Holiday'),
                'company_id': self.company_id.id,
                'calendar_id': False,
                'resource_id': False,
                'date_from': start,
                'date_to': stop,
                'time_type': 'leave',
            })
            created += 1
        return created

    def _apply_locations(self):
        Location = self.env['hr.work.location']
        Rate = self.env['dotbd.location.rate']
        today = fields.Date.today()
        count = 0
        for line in self.location_line_ids:
            location = line.work_location_id
            if not location:
                if not line.name:
                    continue
                location = Location.search([
                    ('name', '=', line.name),
                    ('company_id', '=', self.company_id.id)], limit=1)
                if not location:
                    location = Location.create({
                        'name': line.name,
                        'company_id': self.company_id.id,
                        'address_id': self.company_id.partner_id.id,
                    })
            vals = {
                'rate_overtime': line.rate_overtime,
                'rate_rest_day': line.rate_rest_day,
                'rate_holiday': line.rate_holiday,
                'hourly_rate': line.hourly_rate,
                'allowance_per_day': line.allowance_per_day,
            }
            rate = Rate._find(self.company_id, location, today)
            if rate:
                rate.write(vals)
            else:
                Rate.create(dict(vals, work_location_id=location.id,
                                 company_id=self.company_id.id))
            count += 1
        return count

    def _apply_template(self):
        Template = self.env['dotbd.salary.template']
        Component = self.env['dotbd.salary.component']
        if self.template_mode == 'none':
            return Template
        if self.template_mode == 'existing':
            if not self.template_id:
                raise UserError(_("Choose the salary template to update."))
            template = self.template_id
        else:
            name = self.new_template_name or 'Hourly + Overtime'
            template = Template.search([
                ('name', '=', name),
                ('company_id', 'in', [self.company_id.id, False])], limit=1)
            if not template:
                template = Template.create({
                    'name': name,
                    'wage_type': 'hourly',
                    'template_type': 'general',
                    'company_id': self.company_id.id,
                    'currency_id': self.company_id.currency_id.id,
                })
        for code, name, calculation, ot_type, sequence in COMPONENTS:
            vals = {
                'calculation_type': calculation,
                'ot_type': ot_type,
                'component_type': 'earning',
                'percentage': 0.0, 'fixed_amount': 0.0, 'daily_amount': 0.0,
            }
            existing = template.with_context(active_test=False).component_ids
            comp = existing.filtered(
                lambda c, cal=calculation, ot=ot_type:
                c.calculation_type == cal and (c.ot_type or False) == ot)[:1] \
                or existing.filtered(
                    lambda c, co=code: (c.code or '').upper() == co)[:1]
            if comp:
                comp.write(dict(vals, active=True))
            else:
                Component.create(dict(
                    vals, template_id=template.id, name=name, code=code,
                    sequence=sequence))
        return template

    def _apply_employees(self, ruleset):
        employees = self.employee_ids
        for employee in employees:
            version = employee.sudo().version_id
            vals = {'ruleset_id': ruleset.id}
            if self.default_location_id and not version.work_location_id:
                vals['work_location_id'] = self.default_location_id.id
            version.write(vals)
        if employees:
            domain = [('employee_id', 'in', employees.ids),
                      ('check_out', '!=', False)]
            if self.recompute_from:
                domain.append(('date', '>=', self.recompute_from))
            attendances = self.env['hr.attendance'].search(domain)
            if attendances:
                self.env.add_to_compute(
                    attendances._fields['dotbd_work_location_id'], attendances)
                attendances._update_overtime()
        return len(employees)

    def action_apply(self):
        self.ensure_one()
        if min(self.daily_hours, self.weekly_hours, self.rate_overtime,
               self.rate_rest_day, self.rate_holiday) <= 0:
            raise UserError(_("Hours and rates must be greater than zero."))
        self.company_id.attendance_overtime_validation = \
            'by_manager' if self.require_approval else 'no_validation'
        self._apply_weekend()
        ruleset = self._apply_ruleset()
        holidays = self._apply_holidays()
        locations = self._apply_locations()
        template = self._apply_template()
        employees = self._apply_employees(ruleset)
        message = _(
            "Rule set \"%(ruleset)s\" ready. %(holidays)s holiday(s) added, "
            "%(locations)s location rate(s) set, %(employees)s employee(s) "
            "assigned%(template)s.",
            ruleset=ruleset.name, holidays=holidays, locations=locations,
            employees=employees,
            template=_(", template \"%s\" updated", template.name)
            if template else '')
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Hourly overtime is set up"),
                'message': message,
                'type': 'success',
                'sticky': True,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }


class DotbdOvertimeSetupHoliday(models.TransientModel):
    _name = 'dotbd.overtime.setup.holiday'
    _description = 'Hourly Overtime Setup: Holiday'
    _order = 'date'

    wizard_id = fields.Many2one(
        'dotbd.overtime.setup.wizard', required=True, ondelete='cascade')
    selected = fields.Boolean(string='Add', default=True)
    date = fields.Date(required=True)
    name = fields.Char(string='Holiday', required=True)


class DotbdOvertimeSetupLocation(models.TransientModel):
    _name = 'dotbd.overtime.setup.location'
    _description = 'Hourly Overtime Setup: Location'

    wizard_id = fields.Many2one(
        'dotbd.overtime.setup.wizard', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='wizard_id.currency_id')
    work_location_id = fields.Many2one('hr.work.location', string='Existing Location')
    name = fields.Char(string='Location Name')
    rate_overtime = fields.Float(string='Overtime ×', default=1.5)
    rate_rest_day = fields.Float(string='Rest Day ×', default=2.0)
    rate_holiday = fields.Float(string='Holiday ×', default=2.0)
    hourly_rate = fields.Monetary(
        string='Hourly Rate', currency_field='currency_id',
        help="Leave 0 to use each employee's own hourly rate.")
    allowance_per_day = fields.Monetary(
        string='Allowance / Day', currency_field='currency_id')

    @api.onchange('work_location_id')
    def _onchange_work_location_id(self):
        if self.work_location_id:
            self.name = self.work_location_id.name
