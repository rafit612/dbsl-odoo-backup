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

class InsuranceClaim(models.Model):
    _name = 'insurance.claim'
    _description = 'Insurance Claim'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'loss_claim_no'

    loss_details = fields.Text(string="Loss Details", tracking=True, required=True)
    insurance_company = fields.Char(string="Insurance Company", tracking=True, required=True)
    policy_limit = fields.Float(string="Policy Limit", tracking=True, required=True)
    policy_type = fields.Selection([
        ('health', 'Health'),
        ('vehicle', 'Vehicle'),
        ('property', 'Property'),
        ('life', 'Life'),
        ('other', 'Other'),
    ], string="Policy Type", tracking=True, required=True)
    insurance_policy_no = fields.Char(string="Insurance Policy No", tracking=True, required=True)
    estimated_loss = fields.Float(string="Estimated Loss", tracking=True)
    insured = fields.Char(string="Insured", tracking=True, required=True)
    loss_claim_no = fields.Char(string="Loss Claim No", required=True, tracking=True, copy=False)
    salvage_no = fields.Char(string="Salvage No", tracking=True)

    # Financial Fields
    deductible = fields.Float(string="Deductible", tracking=True, required=True)
    depreciation = fields.Float(string="Depreciation", tracking=True)
    tax_deduction = fields.Float(string="Tax Deduction", tracking=True)
    total_deductible = fields.Float(string="Total Deductible", compute="_compute_total_deductible", store=True,
                                    tracking=True)
    final_settlement = fields.Float(string="Final Settlement", tracking=True)
    incident_id = fields.Many2one(
        'dev.incident',
        string="Incident",
        ondelete="cascade"
    )

    @api.depends('deductible', 'depreciation', 'tax_deduction')
    def _compute_total_deductible(self):
        for rec in self:
            rec.total_deductible = (rec.deductible or 0.0) + (rec.depreciation or 0.0) + (rec.tax_deduction or 0.0)

    @api.constrains('policy_limit', 'estimated_loss', 'final_settlement', 'deductible', 'depreciation', 'tax_deduction')
    def _check_non_negative(self):
        for rec in self:
            fields_to_check = {
                "Policy Limit": rec.policy_limit,
                "Estimated Loss": rec.estimated_loss,
                "Final Settlement": rec.final_settlement,
                "Deductible": rec.deductible,
                "Depreciation": rec.depreciation,
                "Tax Deduction": rec.tax_deduction,
            }
            for field_name, value in fields_to_check.items():
                if value < 0:
                    raise ValidationError("%s cannot be negative!") % field_name

    @api.constrains('final_settlement', 'policy_limit', 'estimated_loss')
    def _check_final_settlement(self):
        for rec in self:
            if rec.final_settlement > rec.policy_limit:
                raise ValidationError("Final Settlement cannot exceed Policy Limit.")
            if rec.final_settlement > rec.estimated_loss:
                raise ValidationError("Final Settlement cannot exceed Estimated Loss.")