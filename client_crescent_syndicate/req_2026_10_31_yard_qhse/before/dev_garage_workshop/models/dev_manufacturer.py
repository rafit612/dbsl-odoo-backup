# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields

class DevManufacturer(models.Model):
    _name = 'dev.manufacturer'
    _description = 'Manufacturer'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    name = fields.Char(string='Manufacturer', required=True)
