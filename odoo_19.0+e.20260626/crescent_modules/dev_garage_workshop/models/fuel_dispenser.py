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

class FuelDispenser(models.Model):
    _name = 'fuel.dispenser'
    _description = 'Fuel Dispenser Management'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Unit #', required=True, tracking=True)
    petrol_pump_id = fields.Many2one('petrol.pump', string='Petrol Pump', tracking=True)
    tank_id = fields.Many2one('fuel.tank', string='Tank', tracking=True)
    fuel_id = fields.Many2one('fuel.fluid.item', string="Fuel", required=True, tracking=True)
    current_meter_reading = fields.Float(string='Current Meter Reading', tracking=True)
    remarks = fields.Text(string='Remarks', tracking=True)
    dispenser_status = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('maintenance', 'Under Maintenance')],
        string='Dispenser Status', default='active', tracking=True)