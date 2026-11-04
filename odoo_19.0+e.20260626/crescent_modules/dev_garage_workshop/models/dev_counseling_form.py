# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields,api

class DevCounselingForm(models.Model):
    _name = 'dev.counseling.form'
    _description = 'Counseling Warning Form and Reward'
    _rec_name = 'employee_id'

    record_no = fields.Char(string="Record #")
    date = fields.Date(string="Date", required=True)
    employee_id = fields.Many2one('hr.employee', string="Employee Name", required=True)
    # employee_code = fields.Char(string="Employee Code")
    vehicle_no = fields.Many2one('fleet.vehicle',string="Vehicle #")
    department_id = fields.Many2one('hr.department', string="Department")
    location_id = fields.Many2one('dev.location',string="Location")
    attempt = fields.Integer(string="Attempt",compute='_compute_attempt',store=True)

    activity_type = fields.Selection([
        ('achievement', 'Achievement'),
        ('appreciations', 'Appreciations'),
        ('backlist_from_segment', 'Backlist from segment'),
        ('counseling', 'Counseling'),
        ('customer_complaint', 'Customer Complaint'),
        ('fine', 'Fine'),
        ('harsh_breaking', 'Harsh Breaking'),
        ('late_coming', 'Late Coming or attendance'),
        ('night_time_driving', 'Night Time Driving'),
        ('others', 'Others'),
        ('ppes_violation', "PPE's Violation"),
        ('suspension', 'Suspension'),
        ('recalcitrant_behavior', 'Recalcitrant Behavior'),
        ('rewards', 'Rewards'),
        ('speed_violation', 'Speed Violation'),
        ('termination', 'Termination'),
        ('warning', 'Warning'),], string="Activity Type")
    activity_detail = fields.Text(string="Activity Detail")

    result = fields.Selection([
        ('achievement', 'Achievement'),
        ('appreciations', 'Appreciations'),
        ('backlist_from_segment', 'Back List from Segment'),
        ('cannot_do_this', 'Can not do this'),
        ('counseling', 'Counseling'),
        ('fail_to_remember', 'Fail to Remember'),
        ('fatigue_factor', 'Fatigue Factor'),
        ('fine', 'Fine'),
        ('other', 'Other'),
        ('personal_habit', 'Personal Habit'),
        ('reward', 'Reward'),
        ('suspension', 'Suspension'),
        ('termination', 'Termination'),
        ('warning', 'Warning'),
    ], string="Result")
    
    
    
    supervisor_comments = fields.Text(string="Comments (by Activity Supervisor)")

    assurance = fields.Selection([
        ('accept', 'Accept and Will not do again'),
        ('cannot_do', 'Can not do this'),
        ('other', 'Other'),
    ], string="Assurance")
    
    assurance_comments = fields.Text(string="Assurance Comments")

    counselor_remarks = fields.Text(string="Counselor Remarks")
    corrective_action = fields.Text(string="Corrective Action by QHSE Dept / Management")
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals['record_no'] = self.env['ir.sequence'].next_by_code('dev.counseling.form') or '/'
        return super(DevCounselingForm, self).create(vals_list)

        
    
    @api.depends('employee_id')
    def _compute_attempt(self):
        for rec in self:
            if rec.employee_id:
                # count old records of this employee (excluding current)
                count = self.env['dev.counseling.form'].search_count([
                    ('employee_id', '=', rec.employee_id.id),
                    ('id', '!=', rec.id)
                ])
                rec.attempt = count + 1
            else:
                rec.attempt = 0
    
    
    
    
    
    

