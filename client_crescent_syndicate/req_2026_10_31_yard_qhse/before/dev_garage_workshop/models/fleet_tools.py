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

class FleetTools(models.Model):
    _name = 'fleet.tools'
    _description = 'Fleet Tools'
    _inherit = ['portal.mixin', 'product.catalog.mixin', 'mail.thread', 'mail.activity.mixin', 'utm.mixin']
    _rec_name = "item"

    unit_no = fields.Char(string='Unit No', required=True)
    purchase_date = fields.Date(string='Date of Purchase', required=True)
    mfg_year = fields.Char(string='Mfg Year')
    workshop_id = fields.Many2one('fleet.workshop', string='Workshop')
    item = fields.Char(string='Item')
    stock_status = fields.Selection([
        ('in_stock', 'In Stock'),
        ('issued', 'Issued'),
        ('damaged', 'Damaged'),
    ], string='Stock Status')
    status = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive'),
    ], string='Status')
    remarks = fields.Text(string='Remarks')

    # Currently Attached With
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle', required=True)
    install_date = fields.Date(string='Install Date')
    attach_km = fields.Float(string='Attach KM')

    # Cost Details
    purchase_value = fields.Float(string='Purchase Value')
    addon_cost = fields.Float(string='Addon Cost')
    depreciation = fields.Float(string='Depreciation')
    current_value = fields.Float(string='Current Value')
    sale_value = fields.Float(string='Sale Value')

    # Usage Details
    usage_opening_month = fields.Char(string='Opening Month')
    usage_opening_value = fields.Float(string='Opening')
    usage_current_month = fields.Char(string='Current Month')
    usage_current_value = fields.Float(string='Current')

