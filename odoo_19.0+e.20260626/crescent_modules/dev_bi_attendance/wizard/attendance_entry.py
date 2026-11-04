# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import fields, models
from odoo.exceptions import ValidationError

class AttendanceEntry(models.TransientModel):
    _name = 'attendance.entry'
    _description = 'Attendance Entry'

    start_date = fields.Datetime(string='Check In', default=fields.Datetime.now, required=True)
    end_date = fields.Datetime(string='Check Out', default=fields.Datetime.now, required=True)
    employee_id = fields.Many2many('hr.employee', string='Employee', required=True)
    technical_issue = fields.Boolean(string='Approval Required')
    reason = fields.Text(string='Reason')

    # def create_attendance_entry(self):
    #     attendance_ids = []
    #     for rec in self:
    #         attendance_date = fields.Date.to_date(rec.start_date)

    #         for employee in rec.employee_id:
    #             attendance = self.env['hr.attendance'].search([
    #                 ('employee_id', '=', employee.id),
    #                 ('date', '=', attendance_date),
    #             ], limit=1)

    #             if not attendance:
    #                 attendance = self.env['hr.attendance'].create({
    #                     'employee_id': employee.id,
    #                     'date': attendance_date,
    #                     'check_in': rec.start_date,
    #                     'check_out': rec.end_date,
    #                 })
    #             if attendance:
    #                 attendance_ids.append(attendance.id)
        
    #     return {
    #         'name': 'Attendances',
    #         'type': 'ir.actions.act_window',
    #         'res_model': 'hr.attendance',
    #         'view_mode': 'list,form',
    #         'domain': [('id', 'in', attendance_ids)],
    #         'target': 'current',
    #     }




    def create_attendance_entry(self):
        attendance_ids = []
        issue_ids = []

        for rec in self:
            attendance_date = fields.Date.to_date(rec.start_date)

            for employee in rec.employee_id:

                # If Technical Issue → create issue record
                if rec.technical_issue:
                    # issue = self.env['employee.attendance.issue'].create({
                    #     'employee_id': employee.id,
                    #     'attendance_date': attendance_date,
                    #     'check_in': rec.start_date,
                    #     'check_out': rec.end_date,
                    #     'state': 'draft',
                    # })
                    # issue_ids.append(issue.id)
                    issue = self.env['employee.attendance.issue'].create({
                        'employee_id': employee.id,
                        'department_id': employee.department_id.id,
                        'manager_id': employee.parent_id.id,
                        'attendance_date': attendance_date,
                        'check_in': rec.start_date,
                        'check_out': rec.end_date,
                        'reason': rec.reason,
                    })
                    issue_ids.append(issue.id)

                else:
                    # Normal attendance creation
                    attendance_vals = {
                        'employee_id': employee.id,
                        'check_in': rec.start_date,
                        'check_out': rec.end_date,
                        'department_id': employee.department_id.id,
                        'job_id': employee.job_id.id,
                        'work_location_id': employee.work_location_id.id,
                    }
                    # if 'late_check' in employee._fields:
                    #     attendance_vals['late_check'] = employee.late_check
                    
                    attendance = self.env['hr.attendance'].create(attendance_vals)
                    attendance_ids.append(attendance.id)

        if rec.technical_issue:
            return {
                'name': 'Attendance Issues',
                'type': 'ir.actions.act_window',
                'res_model': 'employee.attendance.issue',
                'view_mode': 'list,form',
                'domain': [('id', 'in', issue_ids)],
                'target': 'current',
            }
        else:
            return {
                'name': 'Attendances',
                'type': 'ir.actions.act_window',
                'res_model': 'hr.attendance',
                'view_mode': 'list,form',
                'domain': [('id', 'in', attendance_ids)],
                'target': 'current',
            }



# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
