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

class FleetPartsClassification(models.Model):
    _name = 'fleet.parts.classification'
    _description = 'Parts Classification'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    name = fields.Char(string='Classification', required=True, tracking=True)
    item_type = fields.Selection([
        ('accessories', 'Accessories'),
        ('fluid', 'Fluid'),
        ('parts', 'Parts'),
    ], string='Item Type', required=True, tracking=True)
    stock_account_code = fields.Char(string='Stock Account Code', required=True, tracking=True)
    consumption_account_code = fields.Char(string='Consumption Account Code', required=True, tracking=True)
    sales_account_code = fields.Char(string='Sales Account Code', tracking=True)
    sales_account_code_ext = fields.Char(string='Sales Account Code (Ext)', tracking=True)

