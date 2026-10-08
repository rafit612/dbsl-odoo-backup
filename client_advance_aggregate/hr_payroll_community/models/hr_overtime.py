# -*- coding: utf-8 -*-
#############################################################################
#    Overtime on the payslip - added by Dot BD Solutions Limited.
#
#    Reads the approved overtime prepared by the attendance application
#    (dotbd_hr_zk_attendance_suite). Without that application this file does
#    nothing: payslips behave exactly as before.
#############################################################################
from collections import defaultdict

from odoo import fields, models, _

# hour type of the attendance application -> (code, label, sequence)
OVERTIME_LINES = {
    'regular': ('REG', 'Regular Hours', 2),
    'overtime': ('OT', 'Overtime', 3),
    'rest_day': ('RDOT', 'Rest-Day Overtime', 4),
    'holiday': ('HOT', 'Holiday Overtime', 5),
}
CODE_LOCATION = 'LOC'
CODE_PENDING = 'OTPEND'
OVERTIME_CODES = [v[0] for v in OVERTIME_LINES.values()] + [
    CODE_LOCATION, CODE_PENDING]


class HrVersion(models.Model):
    _inherit = 'hr.version'

    overtime_wage_type = fields.Selection(
        [('monthly', 'Monthly salary'), ('hourly', 'Hourly rate')],
        string='Wage Is', default='monthly', required=True,
        help="Monthly salary: the wage is paid in full and overtime is added, "
             "at wage / hours per month.\n"
             "Hourly rate: the wage is the rate of one hour; regular hours "
             "worked are paid at this rate and overtime is added.")
    overtime_hours_per_month = fields.Float(
        string='Hours per Month', default=173.33,
        help="Monthly salary only: hourly rate for overtime = wage / this "
             "number. 173.33 = 40 h x 52 weeks / 12.")


class HrPayslipWorkedDays(models.Model):
    _inherit = 'hr.payslip.worked.days'

    overtime_amount = fields.Float(
        string='Amount', digits='Payroll',
        help="Hours x hourly rate x multiplier, as fixed when the payslip "
             "was computed.")


class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    def _get_overtime_worked_day_lines(self, contracts, date_from, date_to):
        """Worked-day lines REG / OT / RDOT / HOT / LOC from approved overtime.

        One line per code, because salary rules address a line by its code.
        Different rates of the same type are added up and listed in the name.
        """
        res = []
        date_from = fields.Date.to_date(date_from)
        date_to = fields.Date.to_date(date_to)
        for contract in contracts:
            employee = contract.employee_id
            if not hasattr(employee, '_dotbd_hour_breakdown'):
                continue  # attendance application not installed
            rows, pending = employee._dotbd_hour_breakdown(date_from, date_to)
            if not rows and not pending:
                continue
            hourly_paid = contract.overtime_wage_type == 'hourly'
            hours = defaultdict(float)
            amounts = defaultdict(float)
            parts = defaultdict(lambda: defaultdict(float))
            allowance, allowance_days = 0.0, 0
            for row in rows:
                if hourly_paid:
                    rate = row['location_rate'].hourly_rate or contract.wage
                else:
                    rate = contract.wage / (
                        contract.overtime_hours_per_month or 173.33)
                hour_type = row['hour_type']
                hours[hour_type] += row['hours']
                if hour_type != 'regular' or hourly_paid:
                    amounts[hour_type] += \
                        row['hours'] * rate * row['multiplier']
                    parts[hour_type][(round(rate, 2), row['multiplier'])] += \
                        row['hours']
                if row['allowance']:
                    allowance += row['allowance']
                    allowance_days += 1
            for hour_type, (code, label, sequence) in OVERTIME_LINES.items():
                if not hours[hour_type]:
                    continue
                detail = '; '.join(
                    '%.2f h x %.2f x %g' % (qty, rate, multiplier)
                    for (rate, multiplier), qty in sorted(
                        parts[hour_type].items()))
                if hour_type == 'regular' and not hourly_paid:
                    detail = _('covered by the salary')
                res.append({
                    'name': '%s (%s)' % (_(label), detail),
                    'sequence': sequence,
                    'code': code,
                    'number_of_days': 0.0,
                    'number_of_hours': round(hours[hour_type], 2),
                    'overtime_amount': round(amounts[hour_type], 2),
                    'contract_id': contract.id,
                })
            if allowance:
                res.append({
                    'name': _('Location Allowance (%s day(s))', allowance_days),
                    'sequence': 6,
                    'code': CODE_LOCATION,
                    # Must stay 0: the payslip engine also exposes each
                    # worked-day line to the rules under its code, valued at
                    # number_of_days, and subtracts it from a rule that has
                    # the same code.
                    'number_of_days': 0.0,
                    'number_of_hours': 0.0,
                    'overtime_amount': round(allowance, 2),
                    'contract_id': contract.id,
                })
            if pending:
                res.append({
                    'name': _('Overtime awaiting approval (not paid)'),
                    'sequence': 7,
                    'code': CODE_PENDING,
                    'number_of_days': 0.0,
                    'number_of_hours': pending,
                    'overtime_amount': 0.0,
                    'contract_id': contract.id,
                })
        return res

    def get_worked_day_lines(self, contracts, date_from, date_to):
        res = super().get_worked_day_lines(contracts, date_from, date_to)
        return res + self._get_overtime_worked_day_lines(
            contracts, date_from, date_to)

    def _refresh_overtime_worked_days(self):
        """Bring the overtime lines of a draft payslip up to date.

        Worked days are otherwise only filled when the employee is chosen on
        the form, so overtime approved afterwards would be missed.
        """
        for payslip in self.filtered(
                lambda p: p.state == 'draft' and p.contract_id):
            payslip.worked_days_line_ids.filtered(
                lambda l: l.code in OVERTIME_CODES).unlink()
            lines = payslip._get_overtime_worked_day_lines(
                payslip.contract_id, payslip.date_from, payslip.date_to)
            if lines:
                payslip.write({
                    'worked_days_line_ids': [(0, 0, vals) for vals in lines]})

    def action_compute_sheet(self):
        self._refresh_overtime_worked_days()
        return super().action_compute_sheet()
