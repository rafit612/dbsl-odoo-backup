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

class FleetPmOpeningLine(models.Model):
    _name = 'fleet.pm.opening.line'
    _description = 'Fleet PM Opening Line'

    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle", ondelete='cascade')
    pm_item = fields.Char(string="Item")
    last_performed_date = fields.Date(string="Last Performed")
    last_km = fields.Float(string="KM")
    remarks = fields.Text(string="Remarks")
    trailer_id = fields.Many2one("fleet.trailer",string="Trailer")