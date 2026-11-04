# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class ClientContainerTariff(models.Model):
    _name = 'client.container.tariff'
    _description = 'Client Container Tariff'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _rec_name = 'client_id'

    client_id = fields.Many2one('res.partner', string="Client", required=True, tracking=True)
    date = fields.Date(string="Date", tracking=True)
    sub_type = fields.Selection([
        ('export', 'Export'),
        ('import', 'Import'),
        ('domestic', 'Domestic'),
    ], string="Sub Type", required=True, tracking=True)
    expiry_date = fields.Date(string="Expiry Date", tracking=True)

    line_ids = fields.One2many('client.container.tariff.line', 'tariff_id', string="Tariff Lines")


class ClientContainerTariffLine(models.Model):
    _name = 'client.container.tariff.line'
    _description = 'Client Container Tariff Line'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    tariff_id = fields.Many2one('client.container.tariff', string="Tariff")
    origin = fields.Many2one('dev.city.registered', string="Origin", tracking=True,required=True)
    destination = fields.Many2one('dev.city.registered', string="Destination", tracking=True)
    size = fields.Char(string="Size", tracking=True)
    unit_id = fields.Many2one('uom.uom', string="Unit", tracking=True)
    rec_rate = fields.Float(string="Rec Rate", tracking=True)
    pay_rate = fields.Float(string="Pay Rate", tracking=True)

    @api.constrains('rec_rate', 'pay_rate')
    def _check_rates_positive(self):
        for record in self:
            if record.rec_rate <= 0:
                raise ValidationError(_("Rec Rate must be greater than zero."))
            if record.pay_rate <= 0:
                raise ValidationError(_("Pay Rate must be greater than zero."))
