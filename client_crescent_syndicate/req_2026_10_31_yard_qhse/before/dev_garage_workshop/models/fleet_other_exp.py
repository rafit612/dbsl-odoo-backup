# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo.exceptions import ValidationError
from odoo import fields, models,api,_
from datetime import datetime, timedelta

class fleetOtherExpense(models.Model):
    _name = 'fleet.other.expense'
    _description='Fleet Other Expense'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    vehicle_id=fields.Many2one('fleet.vehicle',string='Vehicle Name',tracking=1, required=True)
    driver_id=fields.Many2one('res.partner',string='Driver')
    name=fields.Char(string='Name', tracking=2)
    location=fields.Char(string='Location', required=True)
    image_128 = fields.Binary(string='Image')
    # charge_id=fields.Many2one('other.charge.type',string='Type')
    date=fields.Date(string='Date', required=True)
    user_id = fields.Many2one('res.users', string='User', default=lambda self: self.env.user)
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    trip_id = fields.Many2one('fleet.vehicle.log.contract',string='Trip')
    other_charge=fields.Float(string='Charges', required=True)
    state = fields.Selection([('submitted', 'Submitted'), ('paid', 'Paid'), ('cancel', 'Cancel')],
                             default='submitted', string='Status', tracking=3)

    def action_cancel(self):
        self.state = 'cancel'

    @api.constrains('other_charge')
    def onchange_of_charge_amount(self):
        if self.other_charge <= 0:
            raise ValidationError(_("Charges must be greater than Zero."))    


    def action_fuel_paid(self):
        self.state = 'paid'
    
    
    @api.onchange('vehicle_id')
    def onchange_on_vehicle_id(self):
        self.driver_id = self.vehicle_id and self.vehicle_id.driver_id.id or False    
        
    @api.onchange('trip_id')        
    def onchange_trip_id(self):
        if self.trip_id:
            self.vehicle_id = self.trip_id.vehicle_id and self.trip_id.vehicle_id.id or False    
        
        
        
        
        
        
        
        
        
        
        
        
