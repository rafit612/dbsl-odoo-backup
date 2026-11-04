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

class FleetTrackerLine(models.Model):
    _name = 'fleet.tracker.line'
    _description = 'Fleet Tracker Line'

    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle", ondelete="cascade")
    tracker_company = fields.Char(string="Tracker Company")
    installed_on = fields.Date(string="Installed On")
    status = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('removed', 'Removed')
    ], string="Status", default="active")
    removed_on = fields.Date(string="Removed On")
    remark = fields.Text(string="Remark")