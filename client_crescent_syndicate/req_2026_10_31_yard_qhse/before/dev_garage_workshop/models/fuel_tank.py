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

class FuelTank(models.Model):
    _name = 'fuel.tank'
    _description = 'Fuel Tank'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char("Tank Code", required=True, tracking=True)
    description = fields.Char("Description", required=True, tracking=True)
    fuel_id = fields.Many2one('fuel.fluid.item', string="Fuel", required=True, tracking=True)
    petrol_pump_id = fields.Many2one('petrol.pump', string="Petrol Pump", required=True, tracking=True)
    capacity_id = fields.Many2one("dev.fuel.tank.capacity", string='Capacity (Liters)', required=True, tracking=True)
    tank_type = fields.Selection([
        ('tank', 'Tank'),
        ('bowser', 'Bowser')
    ], string="Tank Type", default='tank', required=True, tracking=True)

    calibration_line_ids = fields.One2many('fuel.tank.calibration', 'tank_id', string="Calibration Chart")


class FuelTankCalibration(models.Model):
    _name = 'fuel.tank.calibration'
    _description = 'Tank Calibration Line'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    tank_id = fields.Many2one('fuel.tank', string="Tank", tracking=True)
    dip_mm = fields.Float("DIP (mm)", tracking=True)
    volume_liters = fields.Float("Vol (Liters)", tracking=True)

