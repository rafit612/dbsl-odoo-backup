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

class FleetVehicleTrailer(models.Model):
    _name = 'fleet.vehicle.trailer'
    _description = 'Fleet Vehicle Trailer'

    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle', ondelete='cascade')
    unit_no = fields.Char(string='Unit No')
    installed_on = fields.Date(string='Installed On')
    attached_kms = fields.Float(string='Attached KM(s)')
    detached_kms = fields.Float(string='Detached KM(s)')


class FleetVehicleTyre(models.Model):
    _name = 'fleet.vehicle.tyre'
    _description = 'Fleet Vehicle Tyre'

    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle', ondelete='cascade')
    unit_no = fields.Char(string='Unit No')
    position_no = fields.Char(string='Position No')  # You can also use Selection
    installed_on = fields.Date(string='Installed On')
    attached_kms = fields.Float(string='Attached KM(s)')
    detached_kms = fields.Float(string='Detached KM(s)')

