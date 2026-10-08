# -*- coding: utf-8 -*-
"""Six employees, six situations, from punch to payslip.

Company in Jamaica (UTC-5), schedule Monday-Friday 08:00-16:00, hourly pay
850/h. Pay period 18-31 May 2026; Labour Day is observed on Monday 25 May.
Site B has its own rates: 900/h, overtime 1.75x, holiday 2.5x, 500 a day.

Every expected amount below was worked out by hand.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta

import pytz

from odoo.tests import TransactionCase, tagged

TZ = pytz.timezone('America/Jamaica')
MON1, MON2 = date(2026, 5, 18), date(2026, 5, 25)
PERIOD = (date(2026, 5, 18), date(2026, 5, 31))

# name: (present, absent, late, {code: amount}, gross, deductions, net)
EXPECTED = {
    # 9 normal days of 8 h. 5 % performance bonus on 80,700.
    'Alicia': (9, 0, 0, {'REG': 61200, 'TRN': 5000, 'MEAL': 4500,
                         'XMAS': 10000, 'PERF': 4035, 'NIS': -1836},
               84735, 1836, 82899),
    # week 1: five days of 10 h -> 10 h overtime at 1.5
    'Brian': (9, 0, 0, {'REG': 61200, 'OT': 12750, 'TRN': 5000, 'MEAL': 4500,
                        'XMAS': 10000, 'NIS': -1836},
              93450, 1836, 91614),
    # Saturday 8 h and Sunday 5 h -> 13 h rest-day at 2.0
    'Carla': (11, 0, 0, {'REG': 61200, 'RDOT': 22100, 'TRN': 5000,
                         'MEAL': 5500, 'XMAS': 10000, 'NIS': -1836},
              103800, 1836, 101964),
    # works Labour Day 8 h at 2.0; 2 h overtime refused -> not paid
    'Devon': (10, 0, 0, {'REG': 61200, 'HOT': 13600, 'TRN': 5000,
                         'MEAL': 5000, 'XMAS': 10000, 'NIS': -1836},
              94800, 1836, 92964),
    # Site B; Thursday at Quarry A; Friday overtime approved for 1 h of 2
    'Erica': (10, 0, 0, {'REG': 64400, 'OT': 13575, 'HOT': 13500,
                         'LOC': 4500, 'TRN': 5000, 'MEAL': 5000,
                         'XMAS': 10000, 'NIS': -1932},
              115975, 1932, 114043),
    # three late arrivals (30 min each), one absent day
    'Fabian': (8, 1, 3, {'REG': 53125, 'TRN': 5000, 'MEAL': 4000,
                         'XMAS': 10000, 'NIS': -1593.75, 'LATE': -900,
                         'ABSENT': -1000},
               72125, 3493.75, 68631.25),
}
# pay that comes from hours: must be identical on both payslip applications
HOUR_CODES = ('REG', 'OT', 'RDOT', 'HOT', 'LOC')


@tagged('post_install', '-at_install', 'dotbd_overtime', 'dotbd_scenarios')
class TestDotbdOvertimeScenarios(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # Scheduled jobs run without a timezone: results must not depend on it.
        env.user.tz = False
        co = cls.company = env.company
        cls.calendar = env['resource.calendar'].create({
            'name': 'Mon-Fri 8h', 'tz': 'America/Jamaica',
            'company_id': co.id,
            'attendance_ids': [(5, 0, 0)] + [(0, 0, {
                'name': 'D%s' % d, 'dayofweek': str(d), 'hour_from': 8,
                'hour_to': 16, 'day_period': 'morning'}) for d in range(5)],
        })
        co.resource_calendar_id = cls.calendar
        env['ir.config_parameter'].sudo().set_param(
            'dotbd_hr_zk_attendance_suite.late_check_in_after', '0')
        Location = env['hr.work.location']
        cls.loc_a = Location.create({
            'name': 'Quarry A', 'company_id': co.id,
            'address_id': co.partner_id.id})
        cls.loc_b = Location.create({
            'name': 'Site B', 'company_id': co.id,
            'address_id': co.partner_id.id})
        # the client's own template, with his percentage overtime components
        cls.template = env['dotbd.salary.template'].create({
            'name': 'Contractor', 'wage_type': 'hourly', 'company_id': co.id,
            'currency_id': co.currency_id.id,
            'component_ids': [
                (0, 0, {'name': 'Overtime', 'code': 'OT',
                        'component_type': 'earning',
                        'calculation_type': 'percentage', 'percentage': 150}),
                (0, 0, {'name': 'Holiday overtime', 'code': 'HOT',
                        'component_type': 'earning',
                        'calculation_type': 'percentage', 'percentage': 200}),
                (0, 0, {'name': 'Transport Allowance', 'code': 'TRN',
                        'component_type': 'allowance',
                        'calculation_type': 'fixed', 'fixed_amount': 5000}),
                (0, 0, {'name': 'Meal Allowance', 'code': 'MEAL',
                        'component_type': 'allowance',
                        'calculation_type': 'per_working_day',
                        'daily_amount': 500}),
                (0, 0, {'name': 'NIS', 'code': 'NIS',
                        'component_type': 'deduction',
                        'calculation_type': 'percentage', 'percentage': 3}),
            ],
            'fine_rule_ids': [
                (0, 0, {'name': 'Late Fine', 'rule_type': 'fixed_per_late',
                        'amount': 300}),
                (0, 0, {'name': 'Absent Deduction',
                        'rule_type': 'per_day_absent', 'amount': 1000}),
            ],
        })
        cls.emps = {}
        for name in EXPECTED:
            employee = env['hr.employee'].create({
                'name': name, 'tz': 'America/Jamaica', 'company_id': co.id,
                'resource_calendar_id': cls.calendar.id,
                'work_location_id': (
                    cls.loc_b if name == 'Erica' else cls.loc_a).id,
                'wage': 850,
            })
            employee.version_id.write({
                'date_version': date(2026, 1, 1),
                'contract_date_start': date(2026, 1, 1)})
            cls.emps[name] = employee
        cls.xmas = env['dotbd.festive.bonus'].create({
            'name': 'Christmas Bonus', 'bonus_type': 'fixed',
            'fixed_amount': 10000, 'apply_to': 'template',
            'salary_template_ids': [(6, 0, cls.template.ids)],
            'active': True})
        cls.perf = env['dotbd.festive.bonus'].create({
            'name': 'Performance Bonus 5%', 'bonus_type': 'percentage_gross',
            'percentage': 5, 'apply_to': 'employee',
            'employee_ids': [(6, 0, cls.emps['Alicia'].ids)], 'active': True})

        wizard = env['dotbd.overtime.setup.wizard'].create({
            'company_id': co.id, 'holiday_preset': 'jamaica',
            'holiday_year': 2026, 'template_mode': 'existing',
            'template_id': cls.template.id,
            'employee_ids': [(6, 0, [e.id for e in cls.emps.values()])],
            'recompute_from': date(2026, 5, 1)})
        wizard.location_line_ids.unlink()
        wizard.write({'location_line_ids': [(0, 0, {
            'work_location_id': cls.loc_b.id, 'name': 'Site B',
            'rate_overtime': 1.75, 'rate_rest_day': 2.0, 'rate_holiday': 2.5,
            'hourly_rate': 900, 'allowance_per_day': 500})]})
        wizard.action_apply()

        week = cls._week
        week('Alicia', MON1, {0: 8, 1: 8, 2: 8, 3: 8, 4: 8})
        week('Alicia', MON2, {1: 8, 2: 8, 3: 8, 4: 8})
        week('Brian', MON1, {0: 10, 1: 10, 2: 10, 3: 10, 4: 10})
        week('Brian', MON2, {1: 8, 2: 8, 3: 8, 4: 8})
        week('Carla', MON1, {0: 8, 1: 8, 2: 8, 3: 8, 4: 8, 5: 8})
        week('Carla', MON2, {1: 8, 2: 8, 3: 8, 4: 8, 6: 5})
        week('Devon', MON1, {0: 8, 1: 8, 2: 10, 3: 8, 4: 8})
        week('Devon', MON2, {0: 8, 1: 8, 2: 8, 3: 8, 4: 8})
        week('Erica', MON1, {0: 10, 1: 10, 2: 10, 3: 10, 4: 10})
        week('Erica', MON2, {0: 6, 1: 8, 2: 8, 3: 8, 4: 8})
        week('Fabian', MON1, {0: 7.5, 1: 7.5, 2: 7.5, 3: 8, 4: 8},
             {0: 8.5, 1: 8.5, 2: 8.5})
        week('Fabian', MON2, {1: 8, 2: 8, 4: 8})
        # Erica worked Thursday at Quarry A: HR corrects the attendance
        env['hr.attendance'].search([
            ('employee_id', '=', cls.emps['Erica'].id),
            ('date', '=', date(2026, 5, 21))]).dotbd_work_location_id = cls.loc_a

        cls.Overtime = env['hr.attendance.overtime.line']
        cls.pending_before = cls.Overtime.search_count(
            [('status', '=', 'to_approve')])
        for line in cls.Overtime.search([]):
            if line.employee_id == cls.emps['Devon'] \
                    and line.dotbd_ot_type == 'overtime':
                line.action_dotbd_refuse()
            elif line.employee_id == cls.emps['Erica'] \
                    and line.date == date(2026, 5, 22):
                line.manual_duration = 1.0
                line.action_dotbd_approve()
            else:
                line.action_dotbd_approve()

    @classmethod
    def _week(cls, name, monday, hours_by_day, start_by_day=None):
        for offset, hours in hours_by_day.items():
            start = (start_by_day or {}).get(offset, 8.0)
            local = datetime.combine(
                monday + timedelta(days=offset), datetime.min.time()
            ) + timedelta(hours=start)
            check_in = TZ.localize(local).astimezone(pytz.utc).replace(
                tzinfo=None)
            cls.env['hr.attendance'].create({
                'employee_id': cls.emps[name].id,
                'check_in': check_in,
                'check_out': check_in + timedelta(hours=hours)})

    def _code(self, line):
        """Map a payslip line to the short code used in EXPECTED."""
        if line.code == 'FBONUS%s' % self.xmas.id:
            return 'XMAS'
        if line.code == 'FBONUS%s' % self.perf.id:
            return 'PERF'
        return {'DED_FIXED_PER_LATE': 'LATE',
                'DED_PER_DAY_ABSENT': 'ABSENT'}.get(line.code, line.code)

    def test_01_setup_and_overtime_lines(self):
        self.assertEqual(self.pending_before, 15)
        self.assertEqual(self.company.attendance_overtime_validation,
                         'by_manager')
        # reports use the same rest days as overtime: Saturday and Sunday
        self.assertEqual(self.emps['Alicia']._dotbd_weekend_weekdays(), {5, 6})
        found = {(l.employee_id.name, l.date, l.dotbd_ot_type): (
            l.duration, l.amount_rate) for l in self.Overtime.search([])}
        self.assertEqual(found[('Carla', date(2026, 5, 23), 'rest_day')], (8.0, 2.0))
        self.assertEqual(found[('Devon', date(2026, 5, 25), 'holiday')], (8.0, 2.0))
        self.assertEqual(found[('Erica', date(2026, 5, 25), 'holiday')], (6.0, 2.5))
        self.assertEqual(found[('Erica', date(2026, 5, 20), 'overtime')], (2.0, 1.75))
        self.assertEqual(found[('Erica', date(2026, 5, 21), 'overtime')], (2.0, 1.5))

    def test_02_dotbd_payslips(self):
        Payslip = self.env['dotbd.payslip']
        for name, (present, absent, late, amounts, gross, deductions, net) \
                in EXPECTED.items():
            with self.subTest(employee=name):
                employee = self.emps[name]
                salary = self.env['dotbd.employee.salary'].create({
                    'employee_id': employee.id,
                    'template_id': self.template.id})
                salary.action_activate()
                slip = Payslip.generate_for_employee(
                    employee, *PERIOD, salary=salary)
                self.assertEqual(slip.total_working_days, 9)
                self.assertEqual(slip.public_holiday_count, 1)
                self.assertEqual(slip.attendance_days, present)
                self.assertEqual(slip.absent_days, absent)
                self.assertEqual(slip.late_count, late)
                got = defaultdict(float)
                for line in slip.line_ids:
                    got[self._code(line)] += line.amount
                self.assertEqual(
                    {code: round(value, 2) for code, value in got.items()},
                    {code: float(value) for code, value in amounts.items()})
                self.assertAlmostEqual(slip.gross_amount, gross, 2)
                self.assertAlmostEqual(slip.total_deductions, deductions, 2)
                self.assertAlmostEqual(slip.net_amount, net, 2)
                self.assertEqual(slip.ot_pending_hours, 0.0)
                # confirming must not change anything
                slip.action_confirm()
                self.assertAlmostEqual(slip.net_amount, net, 2)

    def test_03_refused_and_partial_overtime_is_not_paid(self):
        rows, _pending = self.emps['Devon']._dotbd_hour_breakdown(*PERIOD)
        self.assertFalse([r for r in rows if r['hour_type'] == 'overtime'])
        rows, _pending = self.emps['Erica']._dotbd_hour_breakdown(*PERIOD)
        friday = [r for r in rows if r['date'] == date(2026, 5, 22)
                  and r['hour_type'] == 'overtime']
        self.assertEqual(friday[0]['hours'], 1.0)

    def test_04_cybrosys_payslip_matches(self):
        """hr.payslip (Odoo 19 HR Payroll) pays the same hours and amounts."""
        if 'hr.payslip' not in self.env \
                or 'overtime_wage_type' not in self.env['hr.version']._fields:
            self.skipTest('hr_payroll_community with overtime is not installed')
        structure = self.env.ref('hr_payroll_community.structure_hourly_overtime')
        for name, (_p, _a, _l, amounts, _g, _d, _n) in EXPECTED.items():
            with self.subTest(employee=name):
                employee = self.emps[name]
                version = employee.version_id
                version.write({'struct_id': structure.id,
                               'overtime_wage_type': 'hourly'})
                slip = self.env['hr.payslip'].create({
                    'name': 'Slip %s' % name,
                    'employee_id': employee.id,
                    'contract_id': version.id,
                    'struct_id': structure.id,
                    'date_from': PERIOD[0], 'date_to': PERIOD[1],
                })
                slip.action_compute_sheet()
                got = {line.code: round(line.total, 2) for line in slip.line_ids}
                expected = {code: float(amounts[code])
                            for code in HOUR_CODES if code in amounts}
                self.assertEqual(
                    {code: got[code] for code in HOUR_CODES if code in got},
                    expected)
                self.assertAlmostEqual(got['GROSS'], sum(expected.values()), 2)
                self.assertNotIn('BASIC', got)
                # computing twice does not duplicate the hour lines
                slip.action_compute_sheet()
                codes = slip.worked_days_line_ids.mapped('code')
                self.assertEqual(len(codes), len(set(codes)))
