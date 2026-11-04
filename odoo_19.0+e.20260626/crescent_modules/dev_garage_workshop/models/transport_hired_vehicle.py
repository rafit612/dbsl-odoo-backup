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

class TransportHiredVehicle(models.Model):
    _name = 'transport.hired.vehicle'
    _description = 'Transport Hired Vehicle'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    vehicle_no = fields.Char(string="Vehicle #", required=True, tracking=True)
    city = fields.Char(string="City", required=True, tracking=True)
    segment = fields.Char(string="Segment", required=True, tracking=True)
    make = fields.Char(string="Make", required=True, tracking=True)
    colour = fields.Char(string="Colour", required=True, tracking=True)
    engine_number = fields.Char(string="Engine Number", required=True, tracking=True)
    chasis_number = fields.Char(string="Chasis Number", required=True, tracking=True)
    driver_id = fields.Many2one('res.partner', string="Driver Name", required=True, tracking=True)
    cell_no = fields.Char(string="Cell No", required=True, tracking=True)
    cnic_no = fields.Char(string="CNIC No", required=True, tracking=True)