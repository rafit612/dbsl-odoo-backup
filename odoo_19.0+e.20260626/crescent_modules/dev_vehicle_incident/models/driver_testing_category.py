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

class DriverTestingCategory(models.Model):
    _name = 'driver.testing.category'
    _description = 'Driver Testing Category'

    name = fields.Char(string='Name',required=True)
    number = fields.Char(string='Code')
    template_id = fields.Many2one("driver.testing.template",string='Template')

class DriverTestingTemplate(models.Model):
    _name = 'driver.testing.template'
    _description = 'Driver Testing Template'

    name = fields.Char(string='Name')
    category_id = fields.One2many("driver.testing.category",'template_id',string='Category')

