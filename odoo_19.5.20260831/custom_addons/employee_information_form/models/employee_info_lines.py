# -*- coding: utf-8 -*-

from odoo import fields, models


class HrEmployeeEducationLine(models.Model):
    _name = 'hr.employee.education.line'
    _description = 'Employee Educational Background'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    employee_id = fields.Many2one(
        'hr.employee', string='Employee', required=True, ondelete='cascade',
        index=True)
    degree = fields.Char(string='Degree/Exam', required=True)
    institute = fields.Char(string='Institute/Board')
    major = fields.Char(string='Major/Group')
    passing_year = fields.Char(string='Passing Year')
    result = fields.Char(string='Result/GPA')


class HrEmployeePreviousJob(models.Model):
    _name = 'hr.employee.previous.job'
    _description = 'Employee Previous Employment'
    _order = 'date_from desc, id'

    employee_id = fields.Many2one(
        'hr.employee', string='Employee', required=True, ondelete='cascade',
        index=True)
    organization = fields.Char(string='Organization', required=True)
    designation = fields.Char(string='Designation')
    date_from = fields.Date(string='From')
    date_to = fields.Date(string='To')
    remarks = fields.Char(string='Responsibilities/Remarks')


class HrEmployeeNominee(models.Model):
    _name = 'hr.employee.nominee'
    _description = 'Employee Nominee'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    employee_id = fields.Many2one(
        'hr.employee', string='Employee', required=True, ondelete='cascade',
        index=True)
    name = fields.Char(string='Nominee Name', required=True)
    relation = fields.Char(string='Relation')
    nid_number = fields.Char(string='NID No.')
    phone = fields.Char(string='Phone')
    address = fields.Char(string='Address')
    share_percentage = fields.Float(string='Share (%)', default=100.0)


class HrEmployeeReference(models.Model):
    _name = 'hr.employee.reference'
    _description = 'Employee Reference'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    employee_id = fields.Many2one(
        'hr.employee', string='Employee', required=True, ondelete='cascade',
        index=True)
    name = fields.Char(string='Reference Name', required=True)
    designation = fields.Char(string='Designation')
    organization = fields.Char(string='Organization')
    relation = fields.Char(string='Relation')
    phone = fields.Char(string='Phone')
    email = fields.Char(string='Email')
    address = fields.Char(string='Address')
