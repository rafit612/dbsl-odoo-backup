# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields, api


class hr_payslip(models.Model):
    _inherit = 'hr.payslip'

    late_salary_deduction = fields.Float(string="Late Salary Deduction")
    food_allowance = fields.Float(string="Food Allowance")
    
    def compute_sheet(self):
        for payslip in self:
            # Search for late history lines that should be deducted from salary
            lines = self.env['leave.allocation.line'].search([
                ('employee_id', '=', payslip.employee_id.id),
                ('salary_state', '=', 'dedcut_to_salary'),
                ('date', '>=', payslip.date_from),
                ('date', '<=', payslip.date_to),
            ])
            
            # Sum up the days (using deduction field which defaults to 1.0)
            total_days = sum(lines.mapped('deduction'))
            
            if payslip.version_id and payslip.version_id.wage:
                # Formula: (Wage / 24) * Total Days
                payslip.late_salary_deduction = (payslip.version_id.wage / 24) * total_days
            else:
                payslip.late_salary_deduction = 0.0

            # Food Allowance Calculation
            food_allowance_amount = 0.0
            employee = payslip.employee_id
            if employee.food_allowance > 0:
                if employee.food_duration == 'monthly':
                    food_allowance_amount = employee.food_allowance
                elif employee.food_duration == 'daily':
                    # Search for attendances that are not rejected in the period
                    attendances = self.env['hr.attendance'].search([
                        ('employee_id', '=', employee.id),
                        ('check_in', '>=', payslip.date_from),
                        ('check_in', '<=', payslip.date_to),
                        ('state', '!=', 'rejected'),
                    ])
                    # Count distinct days of check-in
                    attendance_days = set()
                    for attendance in attendances:
                        # Convert UTC check_in to employee timezone date if needed, 
                        # but simple date() is usually enough for daily count
                        attendance_days.add(attendance.check_in.date())
                    
                    food_allowance_amount = len(attendance_days) * employee.food_allowance
            
            payslip.food_allowance = food_allowance_amount
        return super(hr_payslip, self).compute_sheet()
    
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
