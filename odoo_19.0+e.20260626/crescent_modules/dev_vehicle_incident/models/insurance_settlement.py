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
from odoo.exceptions import ValidationError

class InsuranceSettlement(models.Model):
    _name = 'insurance.settlement'
    _description = 'Insurance Settlement'
    _order = 'id desc'
    _rec_name = 'insurance_company'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    insurance_company = fields.Char(
        string="Insurance Company",
        required=True,
        tracking=True
    )
    net_payable = fields.Float(
        string="Net Payable by Insurance",
        required=True,
        tracking=True
    )
    received = fields.Float(
        string="Received Amount",
        tracking=True
    )
    cheque_no = fields.Char(
        string="Cheque No",
        tracking=True,
        copy=False
    )
    bank = fields.Char(
        string="Bank",
        tracking=True
    )
    final_remark = fields.Text(
        string="Final Remark",
        tracking=True
    )
    claim_status = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('settled', 'Settled'),
    ], string="Claim Status",
       default='draft',
       required=True,
       tracking=True)
    incident_id = fields.Many2one(
        'dev.incident',
        string="Incident",
        ondelete="cascade"
    )
    @api.constrains('received', 'net_payable')
    def _check_received_amount(self):
        for rec in self:
            if rec.received and rec.net_payable and rec.received > rec.net_payable:
                raise ValidationError("Received amount cannot exceed Net Payable.")

    @api.constrains('cheque_no')
    def _check_unique_cheque_no(self):
        for rec in self:
            if rec.cheque_no:
                existing = self.search([
                    ('cheque_no', '=', rec.cheque_no),
                    ('id', '!=', rec.id)
                ], limit=1)
                if existing:
                    raise ValidationError("Cheque No must be unique.")

    @api.onchange('net_payable')
    def _onchange_net_payable(self):
        if self.net_payable and self.net_payable < 0:
            raise ValidationError("Net Payable cannot be negative.")


