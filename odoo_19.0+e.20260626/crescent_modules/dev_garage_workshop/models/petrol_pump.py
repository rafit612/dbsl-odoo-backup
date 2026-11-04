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

class PetrolPump(models.Model):
    _name = 'petrol.pump'
    _description = 'Petrol Pump'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    sub_code = fields.Char("Sub Code", tracking=True)
    name = fields.Char("Petrol Pump", required=True, tracking=True)
    vendor_id = fields.Many2one('res.partner', string="Vendor", required=True, tracking=True)
    city_id = fields.Many2one('dev.city.registered', string="City", required=True, tracking=True)
    cost_center_id = fields.Many2one('account.analytic.account', string="Cost Center", required=True, tracking=True)
    address = fields.Text("Address", tracking=True)
    phone = fields.Char("Phone", tracking=True)
    fax = fields.Char("Fax", tracking=True)
    email = fields.Char("Email", tracking=True)
    remarks = fields.Text("Remarks", tracking=True)