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
from datetime import time, date, datetime
from odoo.exceptions import UserError

import pytz
# from datetime import date
from dateutil.relativedelta import relativedelta



class HrAttendance(models.Model):
    _inherit = 'hr.attendance'

    late = fields.Boolean(
        compute="_compute_late_rules",
        store=True,
        string="Late Check"
    )
    half_day = fields.Boolean(
        compute="_compute_late_rules",
        store=True,
        string="Half Day"
    )
    leave = fields.Boolean(
        compute="_compute_late_rules",
        store=True,
        string="Leave"
    )

    state = fields.Selection([
        ('draft', 'Regular'),
        ('late_approve', 'Late Approved'),
        ('rejected', 'Late Rejected')], 
        string="Status", default="draft", tracking=True)
    
    is_late_counted = fields.Boolean(string="Late Counted", default=False)
    
    description = fields.Text(string="Description")

    late_hours = fields.Float(
        string="Late Hours",
        compute="_compute_late_hours",
        store=True,
        default=0.0
    )

    department_id = fields.Many2one('hr.department', string="Department", store=True)
    job_id = fields.Many2one('hr.job', string="Job Position", store=True)
    late_check = fields.Boolean(string="Late Check", store=True)
    work_location_id = fields.Many2one('hr.work.location', string="Work Location", store=True)
    
    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        for rec in self:
            if rec.employee_id:
                rec.department_id = rec.employee_id.department_id.id
                rec.job_id = rec.employee_id.job_id.id
                rec.work_location_id = rec.employee_id.work_location_id.id
                # if 'late_check' in rec.employee_id._fields:
                #     rec.late_check = rec.employee_id.late_check

    
    # def action_draft(self):
    #     line = self.env['leave.allocation.line'].search([('attendance_id', '=', self.id)], limit=1)
    #     if line:
    #         line.unlink()
    #     self.state = "draft"
    
    def action_draft(self):
        for rec in self:
            line = self.env['leave.allocation.line'].search([('attendance_id', '=', rec.id)], limit=1)
            if line:
                line.unlink()
            rec.is_late_counted = False
            rec.state = "draft"
    
    def action_late_approve(self):
        self.state = 'late_approve'
        employee_attendance_ids = self.search([
            ('employee_id', '=', self.employee_id.id),
            ('state', '=', 'late_approve')
        ])
        if len(employee_attendance_ids) % 4 == 0:
            self.is_late_counted = True
            
            # Check if line already exists for this attendance to avoid duplicates
            existing_line = self.env['leave.allocation.line'].search([
                ('attendance_id', '=', self.id)
            ], limit=1)
            
            if not existing_line:
                # Ensure 'Annual' leave type exists
                annual_leave = self.env['hr.leave.type'].search([('name', '=', 'Annual')], limit=1)
                if not annual_leave:
                    annual_leave = self.env['hr.leave.type'].create({
                        'name': 'Annual',
                        'requires_allocation': 'yes',
                        'leave_validation_type': 'no_validation',
                        'request_unit': 'day',
                    })

                # Find valid leave types (Annual or Casual)
                target_leave_types = self.env['hr.leave.type'].search([('name', 'in', ['Annual', 'Casual'])])
                if annual_leave and annual_leave.id not in target_leave_types.ids:
                    target_leave_types += annual_leave

                allocation = self.env['hr.leave.allocation'].search([
                    ('employee_id', '=', self.employee_id.id),
                    ('state', '=', 'validate'),
                    ('number_of_days', '>=', 1.0),
                    ('holiday_status_id', 'in', target_leave_types.ids),
                ], limit=1, order='create_date desc')
                
                attendance_date = self.check_in.date()
                if self.employee_id.tz:
                    tz = pytz.timezone(self.employee_id.tz)
                    attendance_date = pytz.utc.localize(self.check_in).astimezone(tz).date() if not self.check_in.tzinfo else self.check_in.astimezone(tz).date()

                vals = {
                    'employee_id': self.employee_id.id,
                    'date': attendance_date,
                    'attendance_id': self.id,
                }
                
                if allocation:
                    vals.update({
                        'allocation_id': allocation.id,
                        'salary_state': 'deduct_to_allocation',
                        'deduction': 1.0,
                        'late_deduct_salary_days': 0.0,
                    })
                    # allocation.sudo().write({'number_of_days': allocation.number_of_days - 1})
                    self.env.cr.execute("UPDATE hr_leave_allocation SET number_of_days = number_of_days - 1 WHERE id = %s", (allocation.id,))
                else:
                    vals.update({
                        'salary_state': 'dedcut_to_salary',
                        'deduction': 1.0,
                        # 'late_deduct_salary_days': 1.0,
                    })
                
                self.env['leave.allocation.line'].create(vals)

    def action_rejected(self):
        for rec in self:
            if not rec.description:
                raise UserError("Please enter a reason for refusal in the 'Reason' tab before proceeding.")
            line = self.env['leave.allocation.line'].search([('attendance_id', '=', rec.id)], limit=1)
            if line:
                line.unlink()
            rec.is_late_counted = False
            rec.state = 'rejected'
    
    # def action_rejected(self):
    #     self.state = 'rejected'
    #     # Remove associated entry when rejected
    #     line = self.env['leave.allocation.line'].search([('attendance_id', '=', self.id)], limit=1)
    #     if line:
    #         if line.allocation_id:
    #             # Reverse the update to hr_leave_allocation
    #             self.env.cr.execute("UPDATE hr_leave_allocation SET number_of_days = number_of_days + 1 WHERE id = %s", (line.allocation_id.id,))
    #         line.unlink()
    #     self.is_late_counted = False

    
    # ========================
    
    @api.depends('check_in', 'employee_id', 'employee_id.resource_calendar_id')
    def _compute_late_rules(self):
        for rec in self:
            # Reset flags
            rec.late = False
            rec.half_day = False
            rec.leave = False

            if not rec.check_in or not rec.employee_id:
                continue

            calendar = rec.employee_id.resource_calendar_id
            if not calendar:
                continue

            # --------------------------------------------------
            # Convert check_in (stored in UTC) to employee TZ
            # --------------------------------------------------
            tz_name = rec.employee_id.tz or 'UTC'
            tz = pytz.timezone(tz_name)
            check_in_local_dt = rec.check_in.astimezone(tz)

            # Extract local time only
            check_in_time = check_in_local_dt.time()

            # --------------------------------------------------
            # Calendar rule times (float → time)
            # --------------------------------------------------
            late_time = self._float_to_time(calendar.first_half_late)
            half_day_time = self._float_to_time(calendar.second_half_late)
            leave_time = self._float_to_time(calendar.third_half_late)

            # --------------------------------------------------
            # Apply rules (most severe first)
            # --------------------------------------------------
            if leave_time != time(0, 0) and check_in_time > leave_time:
                rec.leave = True

            elif half_day_time != time(0, 0) and check_in_time > half_day_time:
                rec.half_day = True

            elif late_time != time(0, 0) and check_in_time > late_time:
                rec.late = True

    # ------------------------------------------------------
    # Helper: convert float hour → datetime.time
    # Example: 8.5 → 08:30
    # ------------------------------------------------------
    def _float_to_time(self, value):
        if not value:
            return time(0, 0)

        hours = int(value)
        minutes = int(round((value - hours) * 60))

        if minutes >= 60:
            hours += 1
            minutes = 0

        return time(min(hours, 23), minutes)

    # @api.depends('check_in', 'employee_id', 'employee_id.resource_calendar_id')
    # def _compute_late_hours(self):
    #     for rec in self:
    #         rec.late_hours = 0.0
    #         if not rec.check_in or not rec.employee_id or not rec.employee_id.resource_calendar_id:
    #             continue

    #         calendar = rec.employee_id.resource_calendar_id
            
    #         # Convert check_in (stored in UTC) to employee TZ
    #         # tz_name = rec.employee_id.tz or 'UTC'
    #         # tz = pytz.timezone(tz_name)
    #         # check_in_local_dt = rec.check_in.astimezone(tz)

    #         user_tz = pytz.timezone(self.env.user.tz or 'UTC')

    #         local_time = rec.check_in

    #         utc_time = user_tz.localize(local_time).astimezone(pytz.utc)


    #         # Check-in time as float
    #         # check_in_float = check_in_local_dt.hour + check_in_local_dt.minute / 60.0 + check_in_local_dt.second / 3600.0
    #         # late_time_float = calendar.first_half_late

    #         if late_time_float and check_in_float > late_time_float:
    #             rec.late_hours = check_in_float - late_time_float

    @api.depends('check_in', 'employee_id.resource_calendar_id')
    def _compute_late_hours(self):
        for rec in self:
            rec.late_hours = 0.0

            if not rec.check_in or not rec.employee_id.resource_calendar_id:
                continue

            # USER timezone
            user_tz = pytz.timezone(self.env.user.tz or 'UTC')

            # UTC → User local time
            check_in_local = rec.check_in.astimezone(user_tz)

            # convert to simple float hour
            check_in_hour = check_in_local.hour + check_in_local.minute / 60.0

            # allowed time from calendar
            allowed_hour = rec.employee_id.resource_calendar_id.first_half_late

            # late calculation
            if check_in_hour > allowed_hour:
                rec.late_hours = check_in_hour - allowed_hour


    

