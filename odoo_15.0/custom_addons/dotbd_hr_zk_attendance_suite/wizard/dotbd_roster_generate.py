# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Plan 1: Roster generator (weekly pattern + rotating cycle)
#
################################################################################
import datetime
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DotbdRosterGenerate(models.TransientModel):
    _name = 'dotbd.roster.generate'
    _description = 'Generate Roster'

    employee_ids = fields.Many2many('hr.employee', string='Employees', required=True)
    date_from = fields.Date(required=True, default=fields.Date.context_today)
    date_to = fields.Date(required=True)
    pattern_type = fields.Selection([
        ('template', 'By Shift Template Days (use each shift\'s own weekdays)'),
        ('weekly', 'Weekly Pattern (a shift per weekday)'),
        ('rotation', 'Rotating Cycle (A/B/… every N days)'),
    ], required=True, default='template')

    # "By Shift Template Days" mode: pick one or more templates (static or
    # flexible); each is applied on the weekdays ticked on the template itself.
    template_ids = fields.Many2many(
        'dotbd.shift.template', 'dotbd_roster_gen_tpl_rel', 'wiz_id', 'tpl2_id',
        string='Shift Templates')

    # weekly pattern
    mon_id = fields.Many2one('dotbd.shift.template', string='Monday')
    tue_id = fields.Many2one('dotbd.shift.template', string='Tuesday')
    wed_id = fields.Many2one('dotbd.shift.template', string='Wednesday')
    thu_id = fields.Many2one('dotbd.shift.template', string='Thursday')
    fri_id = fields.Many2one('dotbd.shift.template', string='Friday')
    sat_id = fields.Many2one('dotbd.shift.template', string='Saturday')
    sun_id = fields.Many2one('dotbd.shift.template', string='Sunday')

    # rotation
    rotation_template_ids = fields.Many2many(
        'dotbd.shift.template', 'dotbd_roster_gen_rot_rel', 'wiz_id', 'tpl_id',
        string='Rotation Shifts (in order)')
    days_per_shift = fields.Integer(default=7, help='How many days each rotation '
                                    'shift lasts before switching to the next. 7 = weekly rotation.')

    skip_weekends = fields.Boolean(default=False, help='Skip Saturday & Sunday.')
    overwrite = fields.Boolean(string='Replace existing shifts in range', default=False)
    sync_calendar = fields.Boolean(
        string='Also update employee Working Schedule', default=False,
        help='Generate/refresh a PER-EMPLOYEE working schedule from this roster '
             '(never touches shared calendars).')

    def _weekly_template_for(self, weekday):
        return {0: self.mon_id, 1: self.tue_id, 2: self.wed_id, 3: self.thu_id,
                4: self.fri_id, 5: self.sat_id, 6: self.sun_id}.get(weekday)

    def _template_for(self, day):
        if self.pattern_type == 'template':
            wd = day.weekday()
            for tpl in self.template_ids:
                if wd in tpl._active_weekdays():
                    return tpl
            return self.env['dotbd.shift.template']
        if self.pattern_type == 'weekly':
            return self._weekly_template_for(day.weekday())
        cycle = self.rotation_template_ids
        if not cycle:
            return self.env['dotbd.shift.template']
        n = max(1, self.days_per_shift or 1)
        idx = (day - self.date_from).days
        return cycle[(idx // n) % len(cycle)]

    def _involved_templates(self):
        """The shift template(s) this wizard run uses, per pattern."""
        if self.pattern_type == 'template':
            return self.template_ids
        if self.pattern_type == 'weekly':
            return (self.mon_id | self.tue_id | self.wed_id | self.thu_id
                    | self.fri_id | self.sat_id | self.sun_id)
        return self.rotation_template_ids

    def _sync_assignments(self):
        """Add the selected employees to each involved shift's Assigned Employees
        (with this wizard's date range), so the shift template stays in sync.
        Blocks with a clear warning if an employee is already on that shift —
        those must be changed from the shift template, not re-added here."""
        templates = self._involved_templates()
        if not templates:
            return
        Assign = self.env['dotbd.shift.assignment'].sudo()
        dupes = []
        for tpl in templates:
            for emp in self.employee_ids:
                if Assign.search_count([('template_id', '=', tpl.id),
                                        ('employee_id', '=', emp.id)]):
                    dupes.append('• %s → %s' % (tpl.name, emp.name))
        if dupes:
            raise UserError(_(
                'These employees are already on the shift — they were already '
                'created. Change their Start/End dates from the shift\'s '
                '"Assigned Employees" tab instead of adding them again:\n\n%s'
            ) % '\n'.join(dupes))
        vals = [{'template_id': tpl.id, 'employee_id': emp.id,
                 'date_from': self.date_from, 'date_to': self.date_to}
                for tpl in templates for emp in self.employee_ids]
        if vals:
            # create without per-row sync, then sync each template once
            Assign.with_context(dotbd_shift_sync=True).create(vals)
            templates._sync_shift()

    def action_generate(self):
        self.ensure_one()
        if self.date_to < self.date_from:
            raise UserError(_('End date must be on or after start date.'))
        if (self.date_to - self.date_from).days > 366:
            raise UserError(_('Please generate at most one year at a time.'))
        if self.pattern_type == 'template' and not self.template_ids:
            raise UserError(_('Select at least one Shift Template to generate from.'))
        # Keep the shift templates' Assigned Employees in sync (dedup + warn).
        self._sync_assignments()
        Line = self.env['dotbd.roster.line'].sudo()
        if self.overwrite:
            Line.search([
                ('employee_id', 'in', self.employee_ids.ids),
                ('date', '>=', self.date_from), ('date', '<=', self.date_to),
            ]).unlink()

        created = 0
        for emp in self.employee_ids:
            day = self.date_from
            while day <= self.date_to:
                if self.skip_weekends and day.weekday() >= 5:
                    day += datetime.timedelta(days=1)
                    continue
                tpl = self._template_for(day)
                if tpl:
                    exists = Line.search([('employee_id', '=', emp.id),
                                          ('date', '=', day)], limit=1)
                    if not exists:
                        vals = {
                            'employee_id': emp.id, 'date': day,
                            'shift_template_id': tpl.id,
                            'is_flexible': tpl.is_flexible,
                        }
                        if tpl.is_flexible:
                            vals.update(hour_from=0.0, hour_to=0.0,
                                        flex_hours=tpl.flex_hours)
                        else:
                            vals.update(hour_from=tpl.hour_from, hour_to=tpl.hour_to)
                        Line.create(vals)
                        created += 1
                day += datetime.timedelta(days=1)

        if self.sync_calendar:
            helper = self.env['biometric.device.details']
            if hasattr(helper, '_sync_roster_calendars'):
                helper._sync_roster_calendars(self.employee_ids)

        return {
            'type': 'ir.actions.act_window',
            'name': _('Roster'),
            'res_model': 'dotbd.roster.line',
            'view_mode': 'tree,calendar,form',
            'domain': [('employee_id', 'in', self.employee_ids.ids),
                       ('date', '>=', self.date_from), ('date', '<=', self.date_to)],
        }
