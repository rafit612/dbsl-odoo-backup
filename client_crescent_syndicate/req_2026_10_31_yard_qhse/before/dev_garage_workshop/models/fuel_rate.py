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

class FuelRate(models.Model):
    _name = 'fuel.rate'
    _description = 'Fuel Rate'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'date'

    date = fields.Date(string="Date", required=True, tracking=True)
    rate_line_ids = fields.One2many('fuel.rate.line', 'fuel_rate_id', string="Petrol Pump Wise Fuel Rate")


class FuelRateLine(models.Model):
    _name = 'fuel.rate.line'
    _description = 'Fuel Rate Line'

    fuel_rate_id = fields.Many2one('fuel.rate', string="Fuel Rate", ondelete='cascade')
    petrol_pump_id = fields.Many2one('petrol.pump', string="Petrol Pump", required=True)
    city = fields.Char(string="City")
    fuel_item_id = fields.Many2one('fuel.fluid.item', string="Fuel Item", required=True)
    cash_rate = fields.Float(string="Cash Rate")

