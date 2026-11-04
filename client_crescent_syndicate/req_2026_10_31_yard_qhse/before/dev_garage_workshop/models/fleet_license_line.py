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


class FleetWarrantyLine(models.Model):
    _name = 'fleet.warranty.line'
    _description = 'Fleet Warranty Line'

    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle", ondelete='cascade')
    warranty = fields.Char(string="Warranty")
    vendor_id = fields.Many2one('res.partner', string="Vendor")
    start_date = fields.Date(string="Start Date")
    start_reading = fields.Float(string="Start Reading")
    term = fields.Char(string="Term")
