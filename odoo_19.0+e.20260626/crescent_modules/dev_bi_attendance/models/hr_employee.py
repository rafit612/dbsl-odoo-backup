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


class hr_employee(models.Model):
    _inherit = 'hr.employee'

    food_allowance = fields.Float(string="Food Allowance")
    food_duration = fields.Selection([
        ('daily', 'Daily'),
        ('monthly', 'Monthly'),
    ], string="Food Duration")