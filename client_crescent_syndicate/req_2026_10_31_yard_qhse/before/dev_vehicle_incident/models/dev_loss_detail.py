# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from email.policy import default

from odoo import models, fields, api
from odoo.exceptions import ValidationError


class DevLossDetail(models.Model):
    _name = 'dev.loss.detail'
    _description = 'Loss Detail'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference',required=True,readonly=True,tracking=True,copy=False,default='NEW')

    loss_value = fields.Float(string='Loss Value', required=True, tracking=True)

    party_type = fields.Selection([
        ('internal', 'Internal'),
        ('external', 'External'),
        ('other', 'Other'),
    ], string='Party Type', required=True, tracking=True)

    loss_type = fields.Selection([
        ('minor', 'Minor'),
        ('major', 'Major'),
        ('critical', 'Critical'),
    ], string='Loss Type', required=True, tracking=True)

    loss_level = fields.Selection([
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ], string='Loss Level', required=True, tracking=True)

    loss_detail = fields.Text(string='Loss Detail / Remarks', tracking=True)

    insured = fields.Boolean(string='Insured?', tracking=True)
    estimated_loss_value = fields.Float(string='Estimated Loss Value', required=True, tracking=True)

    approved = fields.Boolean(string='Approved?', tracking=True)
    management_remarks = fields.Text(string='Management Remarks', tracking=True)

    repair_invoice_no = fields.Char(string='Repair Invoice No', tracking=True)
    repair_invoice_date = fields.Date(string='Repair Invoice Date', tracking=True)

    actual_loss_expenses = fields.Float(string='Actual Loss Expenses', required=True, tracking=True)

    difference = fields.Float( string='Difference',compute='_compute_difference', store=True, readonly=True, tracking=True)
    incident_id = fields.Many2one(
        'dev.incident',
        string="Incident",
        ondelete="cascade"
    )
    @api.model
    def create(self, vals):
      
        if isinstance(vals, list):
            for item in vals:
                if not item.get('name'):
                    item['name'] = self.env['ir.sequence'].next_by_code('dev.loss.detail') or 'New'
            return super(DevLossDetail, self).create(vals)

       
        if not vals.get('name'):
            vals['name'] = self.env['ir.sequence'].next_by_code('dev.loss.detail') or 'New'
        return super(DevLossDetail, self).create(vals)

    @api.depends('estimated_loss_value', 'actual_loss_expenses')
    def _compute_difference(self):
        """Compute difference between estimated and actual expenses"""
        for rec in self:
            rec.difference = (rec.estimated_loss_value or 0.0) - (rec.actual_loss_expenses or 0.0)

    @api.constrains('loss_value', 'estimated_loss_value', 'actual_loss_expenses')
    def _check_positive_values(self):
        """Validate that numeric fields must be positive"""
        for rec in self:
            if rec.loss_value <= 0:
                raise ValidationError("Loss Value must be greater than or equal to 0.")
            if rec.estimated_loss_value <= 0:
                raise ValidationError("Estimated Loss Value must be greater than or equal to 0.")
            if rec.actual_loss_expenses <= 0:
                raise ValidationError("Actual Loss Expenses must be greater than or equal to 0.")

    @api.constrains('repair_invoice_no', 'repair_invoice_date')
    def _check_invoice_fields(self):
        """If invoice no is provided, invoice date must also be filled"""
        for rec in self:
            if rec.repair_invoice_no and not rec.repair_invoice_date:
                raise ValidationError("Please enter Repair Invoice Date if Repair Invoice No is provided.")
            if rec.repair_invoice_date and not rec.repair_invoice_no:
                raise ValidationError("Please enter Repair Invoice No if Repair Invoice Date is provided.")
