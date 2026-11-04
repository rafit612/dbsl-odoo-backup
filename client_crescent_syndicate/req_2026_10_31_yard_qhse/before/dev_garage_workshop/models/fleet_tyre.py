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

class FleetTyre(models.Model):
    _name = 'fleet.tyre'
    _description = 'Fleet Tyre'

    unit_no = fields.Char(string="Unit Number", required=True)
    purchase_date = fields.Date(string="Date of Purchase", required=True)
    mfg_year = fields.Integer(string="Mfg Year")
    item = fields.Char(string="Item")
    tyre_size = fields.Char(string="Tyre Size")
    tyre_brand = fields.Char(string="Tyre Brand")
    remarks = fields.Text(string="Remarks")
    stock_status = fields.Selection([
        ('in_stock', 'In Stock'),
        ('used', 'Used'),
        ('scrap', 'Scrap')
    ], string="Stock Status")
    status = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive')
    ], string="Status")

    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle #")
    trailer_id = fields.Many2one('fleet.trailer', string="Trailer #")
    install_date = fields.Date(string="Install Date")
    position = fields.Char(string="Position")
    attach_km = fields.Float(string="Attach KM")
    workshop_id = fields.Many2one('fleet.workshop', string='Workshop')
    # Cost Detail
    purchase_value = fields.Float(string="Purchase Value")
    addon_cost = fields.Float(string="Addon Cost")
    depreciation = fields.Float(string="Depreciation")
    current_value = fields.Float(string="Current Value")
    sale_value = fields.Float(string="Sale Value")

    # Usage Detail
    usage_opening_km = fields.Float(string="Opening KM")
    usage_opening_month = fields.Char(string="Opening Month")
    usage_opening_tread = fields.Float(string="Opening Tread Depth")

    usage_current_km = fields.Float(string="Current KM")
    usage_current_month = fields.Char(string="Current Month")
    usage_current_tread = fields.Float(string="Current Tread Depth")
