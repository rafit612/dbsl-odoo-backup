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


class FleetMeterLine(models.Model):
    _name = 'fleet.meter.line'
    _description = 'Fleet Meter Line'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    meter_number = fields.Char(string="Meter #")
    is_primary = fields.Boolean(string="Primary")
    start_reading = fields.Float(string="Start Reading")
    start_date = fields.Date(string="Start Date")
    current_reading = fields.Float(string="Current Reading")
    current_date = fields.Date(string="Current Date")
    closed_date = fields.Date(string="Closed Date")
    status = fields.Selection([
        ('opened', 'Opened'),
        ('closed', 'Closed')
    ], string="Status", default='opened')

    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle")

    uom_id = fields.Many2one('uom.uom', string="Measurement", tracking=True)
