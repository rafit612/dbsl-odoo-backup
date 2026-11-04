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
from odoo import fields, models, api, _


class fleet_vehicle_log_contract(models.Model):
    _inherit = 'fleet.vehicle.log.services'

    trip_id = fields.Many2one('fleet.vehicle.log.contract', string='Trip')
    service_location = fields.Char(string='Service Location')
    image_128 = fields.Binary(string='Bill Photo')
    date = fields.Datetime(string='Date', required=True)
    amount = fields.Integer(string='Cost', required=True)
    service_type_id = fields.Many2one('fleet.service.type', string='Service Type', required=False)
    user_id = fields.Many2one('res.users', string='User', default=lambda self: self.env.user)
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')

    @api.constrains('amount')
    def onchange_of_amount(self):
        if self.amount <= 0:
            raise ValidationError(_("Cost must be greater than Zero."))

    @api.onchange('trip_id')
    def onchange_trip_id(self):
        if self.trip_id:
            self.vehicle_id = self.trip_id.vehicle_id and self.trip_id.vehicle_id.id or False

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4: