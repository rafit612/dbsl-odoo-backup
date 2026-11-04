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
from odoo.exceptions import UserError
from datetime import datetime


class hr_leave(models.Model):
    _inherit = 'hr.leave'

    leave = fields.Boolean(string="Leave")




class hr_leave_allocation(models.Model):
    _inherit = 'hr.leave.allocation'

    leave_ids = fields.One2many('leave.allocation.line', 'allocation_id', string="Late History")

    _duration_check = models.Constraint(
        "CHECK(1=1)",
        "The duration must be positive.",
    )

    # description = fields.Text(string="Description")

    def _auto_init(self):
        # Explicitly drop the old constraint to ensure it's gone
        self.env.cr.execute("ALTER TABLE hr_leave_allocation DROP CONSTRAINT IF EXISTS hr_leave_allocation_duration_check")
        
        # Call super to let Odoo handle other things (Odoo might try to re-add constraint here)
        result = super()._auto_init()
        
        # After super, force our relaxed constraint again to be absolutely sure
        # We use a permissive check to allow 0 days
        self.env.cr.execute("ALTER TABLE hr_leave_allocation DROP CONSTRAINT IF EXISTS hr_leave_allocation_duration_check")
        self.env.cr.execute("""
            ALTER TABLE hr_leave_allocation 
            ADD CONSTRAINT hr_leave_allocation_duration_check 
            CHECK ((number_of_days >= 0 AND allocation_type='regular') OR (allocation_type != 'regular'))
        """)
        return result

    # def action_refuse(self):
    #     for rec in self:
    #         if not rec.description:
    #             raise UserError("Please enter a reason for refusal in the 'Reason' tab before proceeding.")
        
    #     res = super(hr_leave_allocation, self).action_refuse()
    #     for rec in self:
    #         if rec.leave_ids:
    #             rec.leave_ids.unlink()
    #     return res



class leave_allocation_line(models.Model):
    _name = 'leave.allocation.line'
    _description = 'Leave Allocation Line'

    allocation_id = fields.Many2one('hr.leave.allocation', string="Allocation")
    employee_id = fields.Many2one('hr.employee', string="Employee")
    date = fields.Date(string="Date")
    attendance_id = fields.Many2one('hr.attendance', string="Attendance")
    deduction = fields.Float(string="Deduction", default=1.0)
    late_deduct_salary_days = fields.Float(string="Late Deduct Salary Days")
    salary_state = fields.Selection([
        ('deduct_to_allocation', 'Deduct To Allocation'),
        ('dedcut_to_salary', 'Deduct To Salary')], 
        string="Salary State", default="dedcut_to_salary")

    def action_deduct_to_allocation(self):
        self.salary_state = 'deduct_to_allocation'

    def action_deduct_to_salary(self):
        self.salary_state = 'dedcut_to_salary'

    # def unlink(self):
    #     for rec in self:
    #         if rec.attendance_id:
    #             rec.attendance_id.is_late_counted = False
    #         if rec.salary_state == 'deduct_to_allocation' and rec.allocation_id:
    #             self.env.cr.execute("UPDATE hr_leave_allocation SET number_of_days = number_of_days + %s WHERE id = %s", (rec.deduction, rec.allocation_id.id))
    #     return super(leave_allocation_line, self).unlink()
