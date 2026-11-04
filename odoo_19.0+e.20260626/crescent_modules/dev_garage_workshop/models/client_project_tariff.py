# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields,api
from odoo.exceptions import ValidationError

class ClientProjectTariff(models.Model):
    _name = 'client.project.tariff'
    _description = 'Client Project Tariff'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _rec_name = 'client_id'

    client_id = fields.Many2one('res.partner', string="Client", required=True, tracking=True)
    sub_type = fields.Selection([('local', 'Local'), ('export', 'Export')], string="Sub Type", required=True, tracking=True)
    date = fields.Date(string="Date", tracking=True)
    expiry_date = fields.Date(string="Expiry Date", tracking=True)
    commodity_id = fields.Many2one('product.product', string="Commodity", required=True, tracking=True)
    shortage_exempt = fields.Float(string="Shortage Exempt", tracking=True)
    comission_percent = fields.Float(string="Commission %", tracking=True)

    tariff_line_ids = fields.One2many('client.project.tariff.line', 'tariff_id', string="Tariff Lines")


class ClientProjectTariffLine(models.Model):
    _name = 'client.project.tariff.line'
    _description = 'Client Project Tariff Line'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    tariff_id = fields.Many2one('client.project.tariff', string="Tariff")
    origin = fields.Many2one('dev.city.registered', string="Origin", tracking=True)
    destination = fields.Many2one('dev.city.registered', string="Destination", tracking=True)
    unit_id = fields.Many2one('uom.uom', string="Unit", tracking=True)
    apply_rec_on = fields.Char(string="ApplyRec On")
    rec_rate = fields.Float(string="Rec Rate", tracking=True)
    apply_pay_on = fields.Char(string="ApplyPay On")
    pay_rate = fields.Float(string="Pay Rate", tracking=True)
    shortage_pay_rate = fields.Float(string="Shortage Pay Rate")
    shortage_rec_rate = fields.Float(string="Shortage Rec Rate")

    @api.constrains('rec_rate', 'pay_rate', 'shortage_pay_rate', 'shortage_rec_rate')
    def _check_positive_rates(self):
        for rec in self:
            if any(rate < 0 for rate in [rec.rec_rate, rec.pay_rate, rec.shortage_pay_rate, rec.shortage_rec_rate]):
                raise ValidationError("Rates must be greater than or equal to 0.")
