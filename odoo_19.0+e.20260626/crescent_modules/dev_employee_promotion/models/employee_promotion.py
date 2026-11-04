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


class DevEmployeePromotion(models.Model):
    _name = 'dev.employee.promotion'
    _description = 'Employee Promotion'

    name = fields.Char(string='Name')
    employee_id = fields.Many2one('hr.employee', string='Employee')
    contract_id = fields.Many2one('hr.version', string='Contract')
    previous_job_id = fields.Many2one('hr.job', string='Previous Designation')
    new_job_id = fields.Many2one('hr.job', string='New Designation')
    previous_salary = fields.Float(string='Previous Salary')
    new_salary = fields.Float(string='New Salary')
    promotion_type = fields.Selection(selection=[('seniority', 'Seniority Based'),
                                                 ('merit', 'Merit Based')], default='seniority', string='Promotion Type')
    promotion_date = fields.Date(string='Promotion Date')
    description = fields.Text(string='Description')

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
