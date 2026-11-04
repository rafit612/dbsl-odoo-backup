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

class IncidentStatement(models.Model):
    _name = 'dev.incident.statement'
    _description = 'Incident Statement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'employee_id'


    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        tracking=True
    )
    emp_code = fields.Char(string='Emp Code')
    address = fields.Char(string='Address')
    nic = fields.Char(string='NIC',required=True,tracking=True)
    contact_no = fields.Char(string='Contact No')
    statement = fields.Html(string='Statement',required=True,tracking=True)
    incident_id = fields.Many2one(
        'dev.incident',
        string="Incident",
        ondelete="cascade"
    )

