# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 Devintelle Software Solutions (<http://devintellecs.com>).
#
##############################################################################
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class EmployeeAttendanceIssue(models.Model):
    _name = 'employee.attendance.issue'
    _description = 'Employee Attendance Issue'

    employee_id = fields.Many2one('hr.employee', required=True)
    department_id = fields.Many2one('hr.department', string="Department")
    manager_id = fields.Many2one('hr.employee', string="Manager")
    attendance_date = fields.Date(required=True)
    check_in = fields.Datetime(required=True)
    check_out = fields.Datetime(required=True)
    reason = fields.Text(string='Reason')
    hr_responsible_id = fields.Many2one(
    'hr.employee',
    string="HR Responsible"
)


    state = fields.Selection([
        ('draft', 'Draft'),
        ('manager_approved', 'Manager Approved'),
        ('hr_approved', 'HR Approved'),
        ('rejected', 'Rejected'),
    ], default='draft')

    attendance_id = fields.Many2one('hr.attendance', string="Generated Attendance")

    # Manager Approval tracking
    manager_approved_by_id = fields.Many2one('res.users', string="Manager Approved By", readonly=True)
    manager_approval_time = fields.Datetime(string="Manager Approval Date/Time", readonly=True)
    
    # HR Approval tracking
    hr_approved_by_id = fields.Many2one('res.users', string="HR Approved By", readonly=True)
    hr_approval_time = fields.Datetime(string="HR Approval Date/Time", readonly=True)
    
    # Rejection tracking
    rejected_by_id = fields.Many2one('res.users', string="Rejected By", readonly=True)
    rejection_time = fields.Datetime(string="Rejection Date/Time", readonly=True)

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        for rec in self:
            if rec.employee_id:
                rec.department_id = rec.employee_id.department_id
                rec.manager_id = rec.employee_id.parent_id


    # def action_manager_approve(self):
    #     for rec in self:
    #         if rec.state != 'draft':
    #             return

    #         # Only manager can approve
    #         if self.env.user.employee_id != rec.manager_id:
    #             raise ValidationError("Only the assigned Manager can approve this request.")

    #         rec.state = 'manager_approved'


    # def action_hr_approve(self):
    #     for rec in self:
    #         if rec.state != 'manager_approved':
    #             return

    #         # Only HR can approve
    #         if not self.env.user.has_group('hr.group_hr_manager'):
    #             raise ValidationError("Only HR Manager can approve this request.")

    #         attendance = self.env['hr.attendance'].create({
    #             'employee_id': rec.employee_id.id,
    #             'check_in': rec.check_in,
    #             'check_out': rec.check_out,
    #         })

    #         rec.attendance_id = attendance.id
    #         rec.state = 'hr_approved'



    def action_manager_approve(self):
        for rec in self:
            if int(self.env.user.id) != int(rec.manager_id and rec.manager_id.user_id.id) or 0 :
                raise ValidationError("Only the assigned Manager can approve this request.")
            rec.state = 'manager_approved'
            rec.manager_approved_by_id = self.env.user.id
            rec.manager_approval_time = fields.Datetime.now()


    def action_hr_approve(self):
        for rec in self:
            if int(self.env.user.id )!= int(rec.employee_id and rec.employee_id.hr_responsible_id.id) or 0:
                raise ValidationError("Only the assigned HR can approve this request.")
            

        attendance = self.env['hr.attendance'].create({
            'employee_id': rec.employee_id.id,
            'check_in': rec.check_in,
            'check_out': rec.check_out,
        })

        rec.attendance_id = attendance.id
        rec.state = 'hr_approved'
        rec.hr_approved_by_id = self.env.user.id
        rec.hr_approval_time = fields.Datetime.now()


    def action_reject(self):
        for rec in self:
            if rec.state == 'draft':
                if (int(self.env.user.id ) != int(rec.manager_id and rec.manager_id.user_id.id or 0)):
                    raise ValidationError("Only Manager can reject this request.")
            if self.state == 'manager_approved':
                if (int(self.env.user.id )!= int(rec.employee_id and rec.employee_id.hr_responsible_id.id or 0)) :
                    raise ValidationError("Only HR can reject this request.")
                 
            rec.state = 'rejected'
            rec.rejected_by_id = self.env.user.id
            rec.rejection_time = fields.Datetime.now()


            # if self.env.user.id not in [
            #     rec.manager_id.user_id.id,
            #     rec.hr_responsible_id.user_id.id
            # ]:
            #     raise ValidationError(
            #         "Only the assigned Manager or HR Responsible can reject this request."
            #     )

           





    def action_draft(self):
        self.state = 'draft'


# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
