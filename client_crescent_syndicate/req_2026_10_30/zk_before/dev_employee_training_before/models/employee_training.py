# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import fields, models,_
from odoo.exceptions import ValidationError


class DevEmployeeTraining(models.Model):
    _name = 'dev.employee.training'
    _description = 'Employee Training'

    def start_training(self):
        self.state = 'running'

    def hold_training(self):
        self.state = 'on_hold'

    def restart_training(self):
        self.state = 'running'

    def complete_training(self):
        if not self.end_date:
            raise ValidationError(_("Please enter End Date"))
        self.state = 'completed'

    def cancel_training(self):
        self.state = 'cancelled'

    def draft_training(self):
        self.state = 'to_start'

    name = fields.Char(string='Name')
    employee_id = fields.Many2one('hr.employee', string='Employee')
    start_date = fields.Date(string='Start Date')
    end_date = fields.Date(string='End Date')
    state = fields.Selection(selection=[('to_start', 'To Start'),
                                        ('running', 'Running'),
                                        ('on_hold', 'On Hold'),
                                        ('completed', 'Completed'),
                                        ('cancelled', 'Cancelled')], default='to_start', string='State')
    course_id = fields.Many2one('training.course',  string='Course')
    program_id = fields.Many2one('training.program',  string='Training Program')
    description = fields.Text(string='Description')
    course_detail_ids = fields.One2many('dev.employee.training.line', 'training_id', string='Course Details')

class DevEmployeeTrainingLine(models.Model):
    _name = 'dev.employee.training.line'
    _description = 'Employee Training Line'

    training_id = fields.Many2one('dev.employee.training', string='Training')
    subject_id = fields.Many2one('training.subject', string='Course Subject')
    start_date = fields.Date(string='Start Date')
    end_date = fields.Date(string='End Date')
    
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
