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

class FleetDriverDriven(models.Model):
    _name = 'fleet.driver.driven'
    _description = 'Driven Detail'

    driver_id = fields.Many2one(
        'res.partner',
        string="Driver",
        domain="[('is_driver', '=', True)]",
        ondelete='cascade'
    )
    vehicle_id = fields.Many2one('fleet.vehicle', string="Fleet Vehicle")  # updated
    start_date = fields.Date("Start Date")
    end_date = fields.Char("End Date")
    notes = fields.Text("Notes")