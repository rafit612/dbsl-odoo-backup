# -*- coding: utf-8 -*-
from collections import defaultdict
from datetime import date, datetime, timedelta

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'dotbd_overtime')
class TestDotbdOvertime(TransactionCase):
    """Hourly work rules: 8 h a day, 40 h a week, rest day, public holiday.

    Working schedule Monday to Saturday, 08:00-16:00, timezone UTC.
    Monday 2026-06-01 is a public holiday, Sunday is the rest day.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Mon-Sat 8h',
            'tz': 'UTC',
            'company_id': cls.company.id,
            'attendance_ids': [(5, 0, 0)] + [(0, 0, {
                'name': 'Day %s' % day, 'dayofweek': str(day),
                'hour_from': 8, 'hour_to': 16, 'day_period': 'morning',
            }) for day in range(6)],
        })
        cls.company.resource_calendar_id = cls.calendar
        cls.loc_a = cls.env['hr.work.location'].create({
            'name': 'Location A', 'company_id': cls.company.id,
            'address_id': cls.company.partner_id.id})
        cls.loc_b = cls.env['hr.work.location'].create({
            'name': 'Location B', 'company_id': cls.company.id,
            'address_id': cls.company.partner_id.id})
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Hourly Worker',
            'tz': 'UTC',
            'company_id': cls.company.id,
            'resource_calendar_id': cls.calendar.id,
            'work_location_id': cls.loc_a.id,
            'wage': 100.0,
        })
        # the schedule applies from the start date of the employee record
        cls.employee.version_id.write({
            'date_version': date(2026, 1, 1),
            'contract_date_start': date(2026, 1, 1),
        })
        cls.template = cls.env['dotbd.salary.template'].create({
            'name': 'Contractor', 'wage_type': 'hourly',
            'company_id': cls.company.id,
            'currency_id': cls.company.currency_id.id,
        })

    # ── helpers ──────────────────────────────────────────────────────────────
    def _wizard(self, **vals):
        wizard = self.env['dotbd.overtime.setup.wizard'].create(dict({
            'company_id': self.company.id,
            'holiday_preset': 'none',
            'template_mode': 'existing',
            'template_id': self.template.id,
            'employee_ids': [(6, 0, self.employee.ids)],
            'recompute_from': date(2026, 5, 1),
        }, **vals))
        wizard.holiday_line_ids.unlink()
        wizard.write({'holiday_line_ids': [(0, 0, {
            'date': date(2026, 6, 1), 'name': 'Test Holiday',
            'selected': True})], 'holiday_preset': 'jamaica'})
        wizard.location_line_ids.unlink()
        return wizard

    def _punch(self, day, hours, start=8):
        check_in = datetime.combine(day, datetime.min.time()) + timedelta(hours=start)
        return self.env['hr.attendance'].create({
            'employee_id': self.employee.id,
            'check_in': check_in,
            'check_out': check_in + timedelta(hours=hours),
        })

    def _week_one(self):
        """Mon (holiday) 6 h, Tue-Sat 10 h, Sun (rest day) 5 h = 61 h."""
        self._punch(date(2026, 6, 1), 6)
        for offset in range(1, 6):
            self._punch(date(2026, 6, 1) + timedelta(days=offset), 10)
        self._punch(date(2026, 6, 7), 5)

    def _totals(self, date_from, date_to, field='duration'):
        lines = self.env['hr.attendance.overtime.line'].search([
            ('employee_id', '=', self.employee.id),
            ('date', '>=', date_from), ('date', '<=', date_to)])
        totals = defaultdict(float)
        for line in lines:
            totals[line.dotbd_ot_type] += line[field]
        return {key: round(value, 2) for key, value in totals.items()}, lines

    # ── tests ────────────────────────────────────────────────────────────────
    def test_01_classification_no_hour_twice(self):
        self._wizard(require_approval=False).action_apply()
        self._week_one()
        totals, lines = self._totals(date(2026, 6, 1), date(2026, 6, 7))
        self.assertEqual(totals, {'holiday': 6.0, 'overtime': 10.0, 'rest_day': 5.0})
        rates = {line.dotbd_ot_type: line.amount_rate for line in lines}
        self.assertEqual(rates, {'holiday': 2.0, 'overtime': 1.5, 'rest_day': 2.0})
        worked = sum(self.env['hr.attendance'].search(
            [('employee_id', '=', self.employee.id)]).mapped('worked_hours'))
        self.assertAlmostEqual(worked - sum(totals.values()), 40.0, 2)

    def test_02_weekly_rule_counts_regular_hours_only(self):
        """Six normal days of 10 h: 60 h worked, 40 regular, 20 overtime."""
        self._wizard(require_approval=False).action_apply()
        for offset in range(6):
            self._punch(date(2026, 6, 8) + timedelta(days=offset), 10)
        totals, _lines = self._totals(date(2026, 6, 8), date(2026, 6, 14))
        self.assertEqual(totals, {'overtime': 20.0})

    def test_03_five_days_of_ten_hours_is_ten_overtime(self):
        self._wizard(require_approval=False).action_apply()
        for offset in range(5):
            self._punch(date(2026, 6, 8) + timedelta(days=offset), 10)
        totals, _lines = self._totals(date(2026, 6, 8), date(2026, 6, 14))
        self.assertEqual(totals, {'overtime': 10.0})

    def test_04_location_rates(self):
        wizard = self._wizard(require_approval=False)
        wizard.write({'location_line_ids': [(0, 0, {
            'work_location_id': self.loc_b.id, 'name': 'Location B',
            'rate_overtime': 1.75, 'rate_rest_day': 2.0, 'rate_holiday': 2.5,
            'allowance_per_day': 50.0})]})
        wizard.action_apply()
        self.employee.work_location_id = self.loc_b
        self._week_one()
        _totals, lines = self._totals(date(2026, 6, 1), date(2026, 6, 7))
        rates = {line.dotbd_ot_type: line.amount_rate for line in lines}
        self.assertEqual(rates, {'holiday': 2.5, 'overtime': 1.75, 'rest_day': 2.0})
        self.assertEqual(lines.dotbd_work_location_id, self.loc_b)
        # one attendance corrected by hand to Location A: rule rates again
        tuesday = self.env['hr.attendance'].search([
            ('employee_id', '=', self.employee.id), ('date', '=', date(2026, 6, 2))])
        tuesday.dotbd_work_location_id = self.loc_a
        line = self.env['hr.attendance.overtime.line'].search([
            ('employee_id', '=', self.employee.id), ('date', '=', date(2026, 6, 2))])
        self.assertEqual(line.amount_rate, 1.5)
        self.assertEqual(line.dotbd_work_location_id, self.loc_a)

    def test_05_approval_survives_new_punches(self):
        self._wizard(require_approval=True).action_apply()
        self._punch(date(2026, 6, 2), 10)
        line = self.env['hr.attendance.overtime.line'].search([
            ('employee_id', '=', self.employee.id)])
        self.assertEqual(line.status, 'to_approve')
        line.action_dotbd_approve()
        self.assertEqual(line.dotbd_approved_by, self.env.user)
        self._punch(date(2026, 6, 3), 10)  # core rebuilds the whole week
        tuesday = self.env['hr.attendance.overtime.line'].search([
            ('employee_id', '=', self.employee.id), ('date', '=', date(2026, 6, 2))])
        wednesday = self.env['hr.attendance.overtime.line'].search([
            ('employee_id', '=', self.employee.id), ('date', '=', date(2026, 6, 3))])
        self.assertEqual(tuesday.status, 'approved')
        self.assertEqual(tuesday.dotbd_approved_by, self.env.user)
        self.assertEqual(wednesday.status, 'to_approve')

    def test_06_payslip_pays_approved_hours_once(self):
        self._wizard(require_approval=True).action_apply()
        self.assertTrue(self.template.uses_overtime)
        self._week_one()
        salary = self.env['dotbd.employee.salary'].create({
            'employee_id': self.employee.id,
            'template_id': self.template.id,
        })
        if 'state' in salary._fields and salary.state != 'active':
            salary.action_activate()
        Payslip = self.env['dotbd.payslip']
        slip = Payslip.generate_for_employee(
            self.employee, date(2026, 6, 1), date(2026, 6, 7), salary=salary)
        # nothing approved yet: regular hours only, 21 h pending
        self.assertAlmostEqual(slip.ot_pending_hours, 21.0, 2)
        self.assertAlmostEqual(slip.gross_amount, 4000.0, 2)

        self.env['hr.attendance.overtime.line'].search([
            ('employee_id', '=', self.employee.id)]).action_dotbd_approve()
        slip.action_recalculate()
        amounts = defaultdict(float)
        for line in slip.line_ids:
            amounts[line.code] += line.amount
        self.assertAlmostEqual(amounts['REG'], 4000.0, 2)   # 40 h x 100
        self.assertAlmostEqual(amounts['OT'], 1500.0, 2)    # 10 h x 100 x 1.5
        self.assertAlmostEqual(amounts['RDOT'], 1000.0, 2)  # 5 h x 100 x 2
        self.assertAlmostEqual(amounts['HOT'], 1200.0, 2)   # 6 h x 100 x 2
        self.assertAlmostEqual(slip.gross_amount, 7700.0, 2)
        self.assertAlmostEqual(slip.ot_pending_hours, 0.0, 2)
        self.assertAlmostEqual(slip.ot_regular_hours, 40.0, 2)

        # a later rate change does not alter the generated payslip
        self.env['hr.attendance.overtime.rule'].search(
            [('name', '=', 'Daily overtime')]).amount_rate = 3.0
        self.assertAlmostEqual(slip.gross_amount, 7700.0, 2)

    def test_07_wizard_twice_no_duplicates(self):
        self._wizard().action_apply()
        self._wizard().action_apply()
        rulesets = self.env['hr.attendance.overtime.ruleset'].search(
            [('name', '=', 'Hourly Work Rules')])
        self.assertEqual(len(rulesets), 1)
        self.assertEqual(len(rulesets.rule_ids), 4)
        self.assertEqual(len(self.template.component_ids.filtered(
            lambda c: c.calculation_type in ('overtime', 'location_allowance'))), 4)
        holidays = self.env['resource.calendar.leaves'].search([
            ('resource_id', '=', False), ('name', '=', 'Test Holiday')])
        self.assertEqual(len(holidays), 1)

    def test_08_client_template_is_converted(self):
        """His own 'Overtime 150 % of basic' component becomes hour-based."""
        component = self.env['dotbd.salary.component'].create({
            'template_id': self.template.id, 'name': 'Overtime', 'code': 'OT',
            'component_type': 'earning', 'calculation_type': 'percentage',
            'percentage': 150.0})
        self._wizard().action_apply()
        self.assertEqual(component.calculation_type, 'overtime')
        self.assertEqual(component.ot_type, 'overtime')

    def test_09_wizard_form_and_jamaica_holidays(self):
        from odoo.tests import Form
        form = Form(self.env['dotbd.overtime.setup.wizard'])
        form.holiday_year = 2026
        form.template_mode = 'none'
        wizard = form.save()
        days = dict(wizard.holiday_line_ids.mapped(lambda l: (l.name, l.date)))
        self.assertEqual(len(days), 10)
        self.assertEqual(days['Ash Wednesday'], date(2026, 2, 18))
        self.assertEqual(days['Good Friday'], date(2026, 4, 3))
        self.assertEqual(days['Easter Monday'], date(2026, 4, 6))
        # 23 May 2026 is a Saturday: Labour Day is kept on Monday 25 May
        self.assertEqual(days['Labour Day'], date(2026, 5, 25))
        self.assertEqual(days["National Heroes' Day"], date(2026, 10, 19))
        self.assertIn('Hourly Work Rules', wizard.preview)
        wizard.action_apply()
        self.assertEqual(self.env['resource.calendar.leaves'].search_count([
            ('resource_id', '=', False), ('name', '=', 'Labour Day')]), 1)

    def test_10_predefined_rules_and_template(self):
        """Shipped with the module: usable without running the wizard."""
        ruleset = self.env.ref(
            'dotbd_hr_zk_attendance_suite.dotbd_overtime_ruleset_hourly')
        self.assertEqual(ruleset.rate_combination_mode, 'max')
        self.assertEqual(
            sorted(ruleset.rule_ids.mapped(lambda r: (r.name, r.amount_rate))),
            [('Daily overtime', 1.5), ('Public-holiday work', 2.0),
             ('Rest-day work', 2.0), ('Weekly overtime', 1.5)])
        template = self.env.ref(
            'dotbd_hr_zk_attendance_suite.tmpl_hourly_overtime')
        self.assertTrue(template.uses_overtime)
        self.assertEqual(sorted(template.component_ids.mapped('code')),
                         ['HOT', 'LOC', 'OT', 'RDOT'])
        # an edit by the administrator is used as it is
        ruleset.rule_ids.filtered(
            lambda r: r.name == 'Daily overtime').amount_rate = 1.75
        self.employee.version_id.ruleset_id = ruleset
        self._punch(date(2026, 6, 9), 10)
        line = self.env['hr.attendance.overtime.line'].search([
            ('employee_id', '=', self.employee.id)])
        self.assertEqual((line.duration, line.amount_rate, line.dotbd_ot_type),
                         (2.0, 1.75, 'overtime'))
        # the wizard starts from the edited value and reuses the same records
        wizard = self.env['dotbd.overtime.setup.wizard'].create({})
        self.assertEqual(wizard.rate_overtime, 1.75)
        self.assertEqual(wizard.template_id, template)
        self.assertEqual(wizard._existing_ruleset(), ruleset)

    def test_11_jamaica_template_statutory_deductions(self):
        """NIS 3 %, NHT 2 %, Education Tax 2.25 % of (gross less NIS)."""
        template = self.env.ref(
            'dotbd_hr_zk_attendance_suite.tmpl_jamaica_hourly_overtime')
        self.assertEqual(template.template_type, 'jamaica')
        self._wizard(require_approval=False, template_id=template.id).action_apply()
        self._week_one()
        salary = self.env['dotbd.employee.salary'].create({
            'employee_id': self.employee.id, 'template_id': template.id})
        salary.action_activate()
        slip = self.env['dotbd.payslip'].generate_for_employee(
            self.employee, date(2026, 6, 1), date(2026, 6, 7), salary=salary)
        amounts = {line.code: line.amount for line in slip.line_ids}
        # gross 7,700 = 40 h regular + 10 h x 1.5 + 5 h x 2 + 6 h x 2, at 100/h
        self.assertAlmostEqual(slip.gross_amount, 7700.0, 2)
        self.assertAlmostEqual(amounts['NIS'], -231.0, 2)      # 3 %
        self.assertAlmostEqual(amounts['NHT'], -154.0, 2)      # 2 %
        # 2.25 % of (7,700 - 231) = 168.05
        self.assertAlmostEqual(amounts['EDTAX'], -168.05, 2)
        self.assertAlmostEqual(slip.net_amount, 7146.95, 2)
        # recalculating must not duplicate the deductions
        slip.action_recalculate()
        self.assertEqual(len(slip.line_ids.filtered(lambda l: l.code == 'NIS')), 1)
        self.assertAlmostEqual(slip.net_amount, 7146.95, 2)
