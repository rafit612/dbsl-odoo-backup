# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields,api,_

class TariffMode(models.Model):
    _name = 'tariff.mode'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _description = 'Tariff Mode'
    _rec_name = 'tariff_mode'

    tariff_mode = fields.Char(string='Tariff Mode', tracking=True, required=True)
    tariff_type = fields.Selection([
        ('ftl', 'FTL'),
        ('vehicle', 'Vehicle'),
        ('package', 'Package'),
        ('weight', 'Weight'),
    ], string='Tariff Type', tracking=True, required=True)
