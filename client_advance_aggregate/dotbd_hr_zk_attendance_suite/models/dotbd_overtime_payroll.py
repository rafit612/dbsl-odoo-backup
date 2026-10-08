# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#
################################################################################
"""Approved overtime on the DotBD payslip.

Pay = eligible hours × hourly rate × multiplier.

The payslip keeps its own copy of hours, rate and multiplier
(``dotbd.payslip.hour.line``), so a later change of rates or a recomputed
overtime line never alters a payslip that was already generated.
"""
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from .dotbd_overtime import OT_TYPES

HOUR_TYPES = [('regular', 'Regular Hours')] + OT_TYPES


class DotbdSalaryTemplate(models.Model):
    _inherit = 'dotbd.salary.template'

    template_type = fields.Selection(
        selection_add=[('jamaica', 'Jamaica')],
        ondelete={'jamaica': 'set default'})

    uses_overtime = fields.Boolean(
        compute='_compute_uses_overtime', store=True,
        help="Set when the template has an overtime or location component.")
    ot_hours_per_month = fields.Float(
        string='Hours per Month', default=173.33,
        help="Monthly and fixed wage: hourly rate for overtime = "
             "monthly wage ÷ this number. 173.33 = 40 h × 52 weeks ÷ 12.")
    ot_hours_per_day = fields.Float(
        string='Hours per Day', default=8.0,
        help="Daily wage: hourly rate for overtime = daily wage ÷ this number.")

    @api.depends('component_ids.calculation_type', 'component_ids.active')
    def _compute_uses_overtime(self):
        for rec in self:
            rec.uses_overtime = any(
                comp.active and comp.calculation_type in (
                    'overtime', 'location_allowance')
                for comp in rec.component_ids)


class DotbdSalaryComponent(models.Model):
    _inherit = 'dotbd.salary.component'

    calculation_type = fields.Selection(
        selection_add=[
            ('overtime', 'Approved Overtime Hours'),
            ('location_allowance', 'Location Allowance'),
            ('percentage_gross', 'Percentage of Gross Earnings'),
        ],
        ondelete={'overtime': 'cascade', 'location_allowance': 'cascade',
                  'percentage_gross': 'cascade'})
    # four decimals: some statutory rates need them (e.g. 2.1825 %)
    percentage = fields.Float(digits=(7, 4))
    ot_type = fields.Selection(
        OT_TYPES, string='Overtime Type',
        help="Which approved hours this component pays. The multiplier comes "
             "from the overtime rules and the location rate table.")

    @api.constrains('calculation_type', 'ot_type')
    def _check_ot_type(self):
        for rec in self:
            if rec.calculation_type == 'overtime' and not rec.ot_type:
                raise ValidationError(_(
                    "Component '%s': choose the overtime type it pays.",
                    rec.name))

    @api.constrains('calculation_type', 'percentage', 'component_type')
    def _check_percentage_gross(self):
        for rec in self:
            if rec.calculation_type != 'percentage_gross':
                continue
            if rec.percentage <= 0:
                raise ValidationError(_(
                    "Component '%s': percentage must be greater than 0.",
                    rec.name))
            if rec.component_type != 'deduction':
                raise ValidationError(_(
                    "Component '%s': 'Percentage of Gross Earnings' is for "
                    "deductions only.", rec.name))

    def get_amount(self, basic_wage, attendance_days=0):
        self.ensure_one()
        if self.calculation_type in ('overtime', 'location_allowance',
                                     'percentage_gross'):
            # Depends on the hours of one payslip: computed on the payslip.
            return 0.0
        return super().get_amount(basic_wage, attendance_days=attendance_days)


class DotbdPayslipHourLine(models.Model):
    """Hours of one day, one type, one location, as paid on a payslip."""
    _name = 'dotbd.payslip.hour.line'
    _description = 'Payslip Hours Breakdown'
    _order = 'payslip_id, date, hour_type, id'

    payslip_id = fields.Many2one(
        'dotbd.payslip', required=True, ondelete='cascade', index=True)
    date = fields.Date(required=True)
    hour_type = fields.Selection(HOUR_TYPES, string='Type', required=True)
    work_location_id = fields.Many2one('hr.work.location', string='Location')
    hours = fields.Float(digits=(6, 2))
    hourly_rate = fields.Monetary(currency_field='currency_id')
    multiplier = fields.Float(string='×', default=1.0, digits=(4, 2))
    amount = fields.Monetary(
        compute='_compute_amount', store=True, currency_field='currency_id')
    paid = fields.Boolean(
        default=True,
        help="Unticked for regular hours of a salaried employee: shown for "
             "information, already covered by the salary.")
    allowance = fields.Monetary(
        string='Location Allowance', currency_field='currency_id')
    manual = fields.Boolean(string='Edited', readonly=True)
    currency_id = fields.Many2one(related='payslip_id.currency_id')

    @api.depends('hours', 'hourly_rate', 'multiplier', 'paid')
    def _compute_amount(self):
        for line in self:
            line.amount = round(
                line.hours * line.hourly_rate * line.multiplier, 2) \
                if line.paid else 0.0

    def write(self, vals):
        tracked = {'hours', 'hourly_rate', 'multiplier', 'hour_type',
                   'allowance', 'work_location_id'} & set(vals)
        if not tracked or self.env.context.get('dotbd_hours_auto'):
            return super().write(vals)
        labels = dict(HOUR_TYPES)
        before = {line.id: (line.hours, line.hourly_rate, line.multiplier)
                  for line in self}
        res = super().write(dict(vals, manual=True))
        for line in self:
            old = before[line.id]
            line.payslip_id.message_post(body=_(
                "Hours adjusted by %(user)s: %(date)s %(type)s "
                "%(oh).2f h × %(or).2f × %(om).2f → "
                "%(nh).2f h × %(nr).2f × %(nm).2f",
                user=self.env.user.name, date=line.date,
                type=labels.get(line.hour_type, ''),
                oh=old[0], om=old[2], nh=line.hours, nm=line.multiplier,
                **{'or': old[1], 'nr': line.hourly_rate}))
        return res


class DotbdPayslip(models.Model):
    _inherit = 'dotbd.payslip'

    hour_line_ids = fields.One2many(
        'dotbd.payslip.hour.line', 'payslip_id', string='Hours Breakdown')
    ot_regular_hours = fields.Float(
        string='Regular Hours', compute='_compute_ot_hours', store=True)
    ot_overtime_hours = fields.Float(
        string='Overtime Hours', compute='_compute_ot_hours', store=True)
    ot_rest_day_hours = fields.Float(
        string='Rest-Day Hours', compute='_compute_ot_hours', store=True)
    ot_holiday_hours = fields.Float(
        string='Holiday Hours', compute='_compute_ot_hours', store=True)
    ot_pending_hours = fields.Float(
        string='Overtime Awaiting Approval', readonly=True,
        help="Overtime hours in this period that HR has not approved yet. "
             "They are not paid on this payslip.")
    uses_overtime = fields.Boolean(related='template_id.uses_overtime')

    @api.depends('hour_line_ids.hours', 'hour_line_ids.hour_type')
    def _compute_ot_hours(self):
        for rec in self:
            totals = defaultdict(float)
            for line in rec.hour_line_ids:
                totals[line.hour_type] += line.hours
            rec.ot_regular_hours = totals['regular']
            rec.ot_overtime_hours = totals['overtime']
            rec.ot_rest_day_hours = totals['rest_day']
            rec.ot_holiday_hours = totals['holiday']

    # ── hours collection ─────────────────────────────────────────────────────
    def _dotbd_hourly_rate(self, template, location_rate):
        self.ensure_one()
        wage_type = self.wage_type or 'monthly'
        if wage_type == 'hourly':
            return location_rate.hourly_rate or self.basic_wage
        if wage_type == 'daily':
            return self.basic_wage / (template.ot_hours_per_day or 8.0)
        return self.basic_wage / (template.ot_hours_per_month or 173.33)

    def _dotbd_collect_hours(self, template):
        """Rebuild the hours breakdown from attendance and approved overtime."""
        self.ensure_one()
        self.hour_line_ids.unlink()
        rows, pending = self.employee_id._dotbd_hour_breakdown(
            self.date_from, self.date_to)
        hourly_paid = (self.wage_type or 'monthly') == 'hourly'
        self.env['dotbd.payslip.hour.line'].with_context(
            dotbd_hours_auto=True).create([{
                'payslip_id': self.id,
                'date': row['date'],
                'hour_type': row['hour_type'],
                'work_location_id': row['location'].id,
                'hours': row['hours'],
                'hourly_rate': self._dotbd_hourly_rate(
                    template, row['location_rate']),
                'multiplier': row['multiplier'],
                'paid': hourly_paid or row['hour_type'] != 'regular',
                'allowance': row['allowance'],
            } for row in rows])
        self.ot_pending_hours = pending

    def _fetch_attendance_stats_for(self, employee, date_from, date_to):
        """A public holiday that was actually worked counts as a present day.

        The attendance summary reports such a day as "public holiday" with no
        hours, which would drop per-day allowances for someone who worked it.
        """
        stats = super()._fetch_attendance_stats_for(employee, date_from, date_to)
        calendar = employee.resource_calendar_id \
            or employee.company_id.resource_calendar_id
        leaves = self.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('calendar_id', 'in', [False, calendar.id]),
            ('date_from', '<=', fields.Datetime.to_datetime(date_to) + timedelta(days=2)),
            ('date_to', '>=', fields.Datetime.to_datetime(date_from) - timedelta(days=2)),
        ])
        holidays = set()
        for leave in leaves:
            day, last = self._dotbd_leave_local_dates(leave, calendar)
            while day <= last:
                holidays.add(day)
                day += timedelta(days=1)
        if holidays:
            worked = set(self.env['hr.attendance'].sudo().search([
                ('employee_id', '=', employee.id),
                ('date', 'in', [d for d in holidays if date_from <= d <= date_to]),
                ('check_out', '!=', False),
            ]).mapped('date'))
            stats['present_days'] += len(worked)
        return stats

    # ── payslip engine hooks ─────────────────────────────────────────────────
    def _dotbd_overtime_template(self):
        template_id = self.env.context.get('dotbd_ot_template_id')
        return self.env['dotbd.salary.template'].browse(template_id) \
            if template_id else self.template_id

    def _get_effective_basic(self):
        template = self._dotbd_overtime_template()
        if template.uses_overtime and (self.wage_type or 'monthly') == 'hourly':
            # Regular hours only: overtime hours are paid by their own lines.
            return round(sum(self.hour_line_ids.filtered(
                lambda l: l.hour_type == 'regular').mapped('amount')), 2)
        return super()._get_effective_basic()

    def _create_earning_lines(self, template):
        if not template.uses_overtime:
            return super()._create_earning_lines(template)
        if not (self.manual_override and self.hour_line_ids):
            self._dotbd_collect_hours(template)
        self_ctx = self.with_context(dotbd_ot_template_id=template.id)
        super(DotbdPayslip, self_ctx)._create_earning_lines(template)
        self._dotbd_create_overtime_lines(template)

    def _dotbd_create_overtime_lines(self, template):
        self.ensure_one()
        Line = self.env['dotbd.payslip.line']
        symbol = self.currency_id.symbol or ''
        hours = self.hour_line_ids

        if (self.wage_type or 'monthly') == 'hourly':
            basic = self.line_ids.filtered(lambda l: l.code == 'BASIC')[:1]
            regular = hours.filtered(lambda l: l.hour_type == 'regular')
            if basic:
                rates = sorted(set(regular.mapped('hourly_rate')))
                rate_text = ' / '.join(
                    f"{symbol}{rate:,.2f}" for rate in rates) or '-'
                basic.write({
                    'name': _('Regular Hours'),
                    'code': 'REG',
                    'note': _("%(hours).2f regular h × %(rate)s/h",
                              hours=sum(regular.mapped('hours')),
                              rate=rate_text),
                })

        seq = 300  # after allowances (10+) and leave lines (200+), before bonuses (500+)
        labels = dict(OT_TYPES)
        for comp in template.component_ids.filtered(
                lambda c: c.active and c.calculation_type == 'overtime'):
            groups = defaultdict(lambda: [0.0, 0.0])
            for line in hours.filtered(
                    lambda l, t=comp.ot_type: l.hour_type == t and l.paid):
                key = (round(line.multiplier, 4), round(line.hourly_rate, 4))
                groups[key][0] += line.hours
                groups[key][1] += line.amount
            for (multiplier, hourly), (qty, amount) in sorted(groups.items()):
                if amount <= 0:
                    continue
                Line.create({
                    'payslip_id': self.id,
                    'sequence': seq,
                    'name': f"{comp.name or labels[comp.ot_type]} {multiplier:g}×",
                    'code': comp.code,
                    'line_type': 'earning',
                    'amount': round(amount, 2),
                    'note': f"{qty:.2f} h × {symbol}{hourly:,.2f}/h × {multiplier:g}",
                })
                seq += 1

        for comp in template.component_ids.filtered(
                lambda c: c.active and c.calculation_type == 'location_allowance'):
            groups = defaultdict(lambda: [0, 0.0])
            for line in hours.filtered('allowance'):
                groups[line.work_location_id][0] += 1
                groups[line.work_location_id][1] += line.allowance
            for location, (days, amount) in groups.items():
                Line.create({
                    'payslip_id': self.id,
                    'sequence': seq,
                    'name': f"{comp.name} - {location.name or _('No location')}",
                    'code': comp.code,
                    'line_type': 'earning',
                    'amount': round(amount, 2),
                    'note': _("%(days)s day(s) at %(location)s", days=days,
                              location=location.name or '-'),
                })
                seq += 1

    # ── deductions on gross earnings (statutory contributions) ───────────────
    def _create_festive_bonus_lines(self):
        """Bonuses are the last earnings to be added, so deductions that are
        a percentage of gross earnings are computed right after them."""
        res = super()._create_festive_bonus_lines()
        for rec in self:
            rec._dotbd_create_gross_deductions()
        return res

    def _dotbd_create_gross_deductions(self):
        self.ensure_one()
        components = self.template_id.component_ids.filtered(
            lambda c: c.active and c.component_type == 'deduction'
            and c.calculation_type == 'percentage_gross')
        if not components:
            return
        self.line_ids.filtered(
            lambda l: l.line_type == 'deduction'
            and l.code in components.mapped('code')).unlink()
        gross = sum(self.line_ids.filtered(
            lambda l: l.line_type == 'earning').mapped('amount'))
        symbol = self.currency_id.symbol or ''
        seq = 150
        for comp in components:
            amount = round(gross * comp.percentage / 100.0, 2)
            if amount <= 0:
                continue
            self.env['dotbd.payslip.line'].create({
                'payslip_id': self.id,
                'sequence': seq,
                'name': comp.name,
                'code': comp.code,
                'line_type': 'deduction',
                'amount': -amount,
                'note': f"{comp.percentage:g}% of gross {symbol}{gross:,.2f}",
            })
            seq += 1
