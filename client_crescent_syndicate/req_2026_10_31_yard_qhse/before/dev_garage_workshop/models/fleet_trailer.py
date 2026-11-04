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

class FleetTrailer(models.Model):
    _name = 'fleet.trailer'
    _description = 'Fleet Trailer'

    unit_no = fields.Char(string='Unit #', required=True)
    purchase_date = fields.Date(string='Date of Purchase', required=True)
    mfg_year = fields.Char(string='Mfg Year')
    owner_id = fields.Many2one('res.partner', string='Owner')
    item = fields.Char(string='Item')
    size_id = fields.Many2one('dev.trailer.size', string='Trailer Size', required=True)
    trailer_type_id = fields.Many2one('dev.trailer.type', string='Trailer Type', required=True)
    vendor_id = fields.Many2one('res.partner', string='Vendor')
    no_of_xls = fields.Integer(string='No of Xls')
    no_of_wheels = fields.Integer(string='No of Wheels')
    no_of_spare_wheels = fields.Integer(string='No of Spare Wheels')
    remarks = fields.Text(string='Remarks')
    stock_status = fields.Selection([
        ('in_stock', 'In Stock'),
        ('issued', 'Issued'),
        ('repair', 'Under Repair')
    ], string='Stock Status')
    status = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive'),
    ], string='Status')
    gl_cost_center = fields.Many2one('account.analytic.account', string='GL Cost Center')
    workshop_id = fields.Many2one('fleet.workshop', string='Workshop')
    # Currently Attached With
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle')
    install_date = fields.Date(string='Install Date')
    attach_km = fields.Float(string='Attach KM')

    # Cost Detail
    purchase_value = fields.Float()
    addon_cost = fields.Float()
    depreciation = fields.Float()
    current_value = fields.Float()
    sale_value = fields.Float()

    # Usage Detail
    usage_opening_km = fields.Float(string="Opening KM")
    usage_opening_month = fields.Char(string="Opening Month")
    usage_current_km = fields.Float(string="Current KM")
    usage_current_month = fields.Char(string="Current Month")

    opening_ids = fields.One2many("fleet.pm.opening.line",'trailer_id',string="Opening")

