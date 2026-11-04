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

class RoutePlanning(models.Model):
    _name = 'route.planning'
    _description = 'Route Planning'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _rec_name = "route"

    route = fields.Char(string='Route', tracking=True)
    cost_center_id = fields.Many2one('account.analytic.account', string='Cost Center', tracking=True)
    vendor_id = fields.Many2one('res.partner', string='Vendor', tracking=True)
    category = fields.Many2one('fleet.vehicle.model.category', string='Category', tracking=True)
    make = fields.Char(string='Make', tracking=True)
    model_id = fields.Many2one('fleet.vehicle.model',string='Model', tracking=True)
    total_km = fields.Float(string='Total KM', tracking=True)
    total_expense = fields.Float(string='Total Expense', tracking=True)
    fuel_avg = fields.Float(string='Fuel Consumption Avg', tracking=True)
    expense_line_ids = fields.One2many('route.planning.expense', 'route_planning_id', string='Expenses')


class RoutePlanningExpense(models.Model):
    _name = 'route.planning.expense'
    _description = 'Route Planning Expense'

    route_planning_id = fields.Many2one('route.planning', string='Route Planning', ondelete='cascade')
    sr_no = fields.Char(string='S No')
    particulars = fields.Char(string='Particulars')
    route_type = fields.Selection([
        ('local', 'Local'),
        ('long', 'Long'),
    ], string='Route Type')
    amount = fields.Float(string='Amount')
    remarks = fields.Char(string='Remarks')

