# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields,api,_
from odoo.exceptions import ValidationError

class ProjectJob(models.Model):
    _name = 'project.job'
    _description = 'Project Job'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    name = fields.Char("Job No", required=True)
    job_date = fields.Date("Job Date", required=True)
    sub_type = fields.Selection([('call_out', 'Call out'), ('other', 'Other')], string="Sub Type", required=True)
    cost_center_id = fields.Many2one('account.analytic.account', string="Cost Center", tracking=True)
    client_id = fields.Many2one('res.partner', string="Client", required=True)
    work_order = fields.Char("Work Order #")
    project_ref = fields.Many2one('project.project', string="Project Ref #")
    origin = fields.Many2one('dev.city.registered', string="Origin", required=True)
    destination = fields.Many2one('dev.city.registered', string="Destination", required=True)
    start_date = fields.Date("Start Date")
    completion_date = fields.Date("Completion Date")
    status = fields.Selection([('active', 'Active'), ('completed', 'Completed')], string="Status")
    order_by = fields.Char("Order By")
    image = fields.Binary(string="Image")
    job_charge_line_ids = fields.One2many('project.job.charge.line', 'job_id', string="Job Charges")
    equipment_charge_line_ids = fields.One2many('project.job.equipment.line', 'job_id', string="Equipment Charges")
    activity_line_ids = fields.One2many(
        'project.job.activity', 'project_job_id', string='Job Activities'
    )
    document_line_ids = fields.One2many(
        'project.job.document.line', 'project_job_id', string="Documents"
    )


class ProjectJobChargeLine(models.Model):
    _name = 'project.job.charge.line'
    _description = 'Project Job Charge Line'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    job_id = fields.Many2one('project.job', string="Project Job")
    charge_id = fields.Many2one(
        'product.product',
        string="Charges",
        domain="[('type', '=', 'service')]"
    , tracking=True)
    receivable_from = fields.Many2one('dev.city.registered',string="Receivable From")
    particulars = fields.Text(string="Particulars")
    qty = fields.Float(string="Qty")
    rate = fields.Float(string="Rate")
    unit_id = fields.Many2one('uom.uom', string="Unit", tracking=True)
    amount = fields.Float(string="Amount")
    status = fields.Selection([('draft', 'Draft'), ('approved', 'Approved')], string="Status", default='draft')
    approved_log = fields.Many2one('res.partner', string="Approved By", tracking=True)
    approved_on = fields.Date(string="Approved On")

    @api.depends('qty', 'rate')
    def _compute_amount(self):
        for rec in self:
            rec.amount = rec.qty * rec.rate

    @api.constrains('qty', 'rate', 'amount')
    def _check_positive_values(self):
        for rec in self:
            if rec.qty <= 0:
                raise ValidationError("Quantity must be greater than zero.")
            if rec.rate <= 0:
                raise ValidationError("Rate must be greater than zero.")
            if rec.amount <= 0:
                raise ValidationError("Amount must be greater than zero.")

class ProjectJobEquipmentLine(models.Model):
    _name = 'project.job.equipment.line'
    _description = 'Project Job Equipment Line'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    job_id = fields.Many2one('project.job', string="Project Job")
    equip_number = fields.Char(string="Equip #")
    vehicle_id = fields.Many2one(
        'fleet.vehicle',
        string="Vehicle #"
    )
    charge_id = fields.Many2one(
        'product.product',
        string="Charges",
        domain="[('type', '=', 'service')]"
    , tracking=True)
    receivable_from = fields.Many2one('dev.city.registered', string="Receivable From")
    particulars = fields.Text(string="Particulars")
    qty = fields.Float(string="Qty")
    rate = fields.Float(string="Rate")
    unit_id = fields.Many2one('uom.uom', string="Unit", tracking=True)
    amount = fields.Float(string="Amount")
    status = fields.Selection([('draft', 'Draft'), ('approved', 'Approved')], string="Status", default='draft')
    approved_log = fields.Many2one('res.partner', string="Approved By", tracking=True)
    approved_on = fields.Date(string="Approved On")

    @api.depends('qty', 'rate')
    def _compute_amount(self):
        for rec in self:
            rec.amount = rec.qty * rec.rate

    @api.constrains('qty', 'rate', 'amount')
    def _check_positive_values(self):
        for rec in self:
            if rec.qty <= 0:
                raise ValidationError("Quantity must be greater than zero.")
            if rec.rate <= 0:
                raise ValidationError("Rate must be greater than zero.")
            if rec.amount <= 0:
                raise ValidationError("Amount must be greater than zero.")


class ProjectJobActivity(models.Model):
    _name = 'project.job.activity'
    _description = 'Project Job Activity'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    project_job_id = fields.Many2one('project.job', string='Project Job', ondelete='cascade')
    activity = fields.Char(string='Activity', required=True)
    date = fields.Date(string='Date')
    time = fields.Float(string='Time')  # or use fields.Char if not numerical
    remarks = fields.Text(string='Remarks')

class ProjectJobDocumentLine(models.Model):
    _name = 'project.job.document.line'
    _description = 'Project Job Document Line'
    _inherit = ['mail.thread.cc', 'mail.activity.mixin']

    project_job_id = fields.Many2one('project.job', string="Project Job")
    received_date = fields.Date(string="Received Date", required=True)
    remarks = fields.Text(string="Remarks")


