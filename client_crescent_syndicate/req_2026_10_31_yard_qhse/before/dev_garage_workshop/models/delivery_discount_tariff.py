# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields, api

class DeliveryDiscountTariffPetrolPump(models.Model):
    _name = 'delivery.discount.tariff'
    _description = 'Delivery / Discount Tariff - Petrol Pump'
    _inherit = ['mail.thread', 'mail.activity.mixin']


    tran_no = fields.Char(string='Tran #', required=True, tracking=True)
    date = fields.Date(string='Date', required=True, tracking=True)
    petrol_pump_id = fields.Many2one('petrol.pump', string='Petrol Pump', required=True, tracking=True)
    client_id = fields.Many2one('res.partner', string='Client', required=True, tracking=True)
    part_code = fields.Char(string='Part', tracking=True)
    charges_id = fields.Many2one(
        'product.product',
        string="Charges",
        domain="[('type', '=', 'service')]",
        tracking=True
    )
    rate = fields.Float(string='Rate', default=0.0, tracking=True)