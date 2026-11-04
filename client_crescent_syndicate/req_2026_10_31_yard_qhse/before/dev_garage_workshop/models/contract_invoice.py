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

class ContractInvoice(models.Model):
    _name = 'contract.invoice'
    _description = 'Contract Invoice'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']
    _rec_name = 'client_id'

    client_id = fields.Many2one('res.partner', string='Client')
    invoice_type = fields.Selection([
        ('monthly', 'Monthly'),
        ('adhoc', 'Adhoc')
    ], string='Invoice Type')

    month = fields.Selection([
        ('01', 'January'), ('02', 'February'), ('03', 'March'),
        ('04', 'April'), ('05', 'May'), ('06', 'June'),
        ('07', 'July'), ('08', 'August'), ('09', 'September'),
        ('10', 'October'), ('11', 'November'), ('12', 'December')
    ], string='Month')

    year = fields.Selection([(str(y), str(y)) for y in range(2020, 2031)], string='Year')

    charge_line_ids = fields.One2many('contract.invoice.charge', 'invoice_id', string='Charges')

class ContractInvoiceCharge(models.Model):
    _name = 'contract.invoice.charge'
    _description = 'Contract Invoice Charges'

    invoice_id = fields.Many2one('contract.invoice', string='Invoice')
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle')
    charges_id = fields.Many2one('product.product', string="Charges",domain="[('type', '=', 'service')]")
    qty = fields.Float(string='Qty')
    rate = fields.Float(string='Rate')
    amount = fields.Float(string='Amount', compute="_compute_amount", store=True)
    remarks = fields.Text(string='Remarks')

    @api.depends('qty', 'rate')
    def _compute_amount(self):
        for rec in self:
            rec.amount = rec.qty * rec.rate

    @api.constrains('qty', 'amount')
    def _check_qty_and_amount_positive(self):
        for record in self:
            if record.qty <= 0:
                raise ValidationError("Quantity must be greater than 0.")
            if record.amount <= 0:
                raise ValidationError("Amount must be greater than 0.")
