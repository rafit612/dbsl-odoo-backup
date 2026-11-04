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

class ThirdPartyTariff(models.Model):
    _name = 'third.party.tariff'
    _description = 'Third Party Tariff'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _rec_name = 'container_kind'

    effective_date = fields.Date(string='Effective Date', required=True)
    container_kind = fields.Char(string='Container Kind')
    tariff_type = fields.Selection([
        ('ftl', 'FTL'),
        ('vehicle', 'Vehicle'),
        ('package', 'Package'),
        ('weight', 'Weight'),
    ], string='Tariff Type', tracking=True, required=True)
    contractor_id = fields.Many2one('res.partner',string='Contractor')

    remarks = fields.Text(string='Remarks')

    freight_charge_ids = fields.One2many(
        'tariff.charge', 'tariff_id', string='Copyright Charges')


class TariffCharge(models.Model):
    _name = 'tariff.charge'
    _description = 'Tariff Charge Lines'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    

    tariff_id = fields.Many2one('third.party.tariff', string='Tariff')
    container_size = fields.Char(string='Container Size')
    loading_type = fields.Selection([
        ('manual', 'Manual'),
        ('machine', 'Machine')
    ], string='Loading Type', required=True, tracking=True)

    from_amount = fields.Float(string='From', tracking=True)
    till_amount = fields.Float(string='Till', tracking=True)
    destination_id = fields.Many2one('dev.city.registered', string='Destination', required=True, tracking=True)
    route_id = fields.Many2one('route.planning', string='Route', required=True, tracking=True)
    rate = fields.Float(string='Rate', tracking=True)

    @api.constrains('from_amount', 'till_amount', 'rate')
    def _check_charge_constraints(self):
        """Ensure values are positive and from ≤ till."""
        for rec in self:
            if rec.from_amount <= 0:
                raise ValidationError(_("From Amount must be greater than zero."))
            if rec.till_amount <= 0:
                raise ValidationError(_("Till Amount must be greater than zero."))
            if rec.rate <= 0:
                raise ValidationError(_("Rate must be greater than zero."))
