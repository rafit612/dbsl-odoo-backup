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

class DevMaintenanceEquipment(models.Model):
    _name = 'dev.maintenance.equipment'
    _description = 'Maintenance Equipment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'equipment_id'

    equipment_id = fields.Many2one(
        'maintenance.equipment',
        string="Equipment",
        required=True,
        tracking=True
    )
    transporter_id = fields.Many2one(
        'res.users',
        string="Transporter",
        tracking=True
    )
    partner_id = fields.Many2one(
        'res.partner',
        string="Client",
        tracking=True
    )
    job_no = fields.Char("Job No", tracking=True)
    cost_center_id = fields.Many2one('account.analytic.account', string="Cost Center", tracking=True)
    vehicle_id = fields.Many2one('fleet.vehicle',"Vehicle #", required=True, tracking=True)
    token_number = fields.Char("Token #", tracking=True)
    oil_tanker_extended = fields.Boolean("Oil Tanker Extended", tracking=True)
    trailer_type_id = fields.Many2one('dev.trailer.type', string="Trailer Type", tracking=True)
    manual = fields.Boolean("Manual", tracking=True)
    mob_demob_payable = fields.Boolean("Mob / DeMob Payable", tracking=True)
    commodity_id = fields.Many2one('product.product', string="Commodity", tracking=True)
    loading = fields.Float("Loading", tracking=True)
    unloading = fields.Float("Un-Loading", tracking=True)
    arrival_date = fields.Date("Arrival Date", tracking=True)
    arrival_time = fields.Float("Arrival Time", tracking=True)
    vehicle_type = fields.Selection([
        ('owned', 'Owned'),
        ('hired', 'Hired'),
    ], string="Vehicle Type", default='owned', tracking=True)
    freight_payable = fields.Float("Freight Payables", tracking=True)
    freight_receivable = fields.Float("Freight Receivable", tracking=True)
    mob = fields.Float("Mob", tracking=True)
    trip_rate = fields.Monetary(
        string="Trip Rate",
        tracking=True,
        currency_field="currency_id"
    )
    no_of_trip = fields.Integer("No. of Trip", tracking=True)
    cnic = fields.Char("CNIC No", tracking=True)
    cell_no = fields.Char("Cell No", tracking=True)
    image = fields.Binary(string="Image")
    note = fields.Html(string="Note")
    color = fields.Integer("Color Index")
    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id.id
    )

    receivable_line_ids = fields.One2many(
        'maintenance.receivable.line', 'equipment_id', string="Receivable Lines"
    )
    payable_line_ids = fields.One2many(
        'maintenance.payable.line', 'equipment_id', string="Payable Lines"
    )
    project_id = fields.Many2one(
        "project.project",
        string="Contract"
    )

    @api.onchange("equipment_id")
    def _onchange_equipment_id(self):
        for rec in self:
            if rec.equipment_id:
                rec.vehicle_id = rec.equipment_id.vehicle_id.id or False
                rec.transporter_id = rec.equipment_id.technician_user_id.id or False

    @api.constrains('arrival_time')
    def _check_arrival_time(self):
        for rec in self:
            if rec.arrival_time < 0.0 or rec.arrival_time >= 24.0:
                raise ValidationError(_("Arrival time must be between 0 and 24."))


class MaintenanceReceivableLine(models.Model):
    _name = 'maintenance.receivable.line'
    _description = 'Maintenance Receivable Line'
    _inherit = ['mail.thread']

    equipment_id = fields.Many2one('maintenance.equipment', string="Equipment", required=True, ondelete='cascade')
    charges_id = fields.Many2one('product.product', string="Charges", domain="[('type', '=', 'service')]")
    particulars = fields.Char("Particulars", required=True, tracking=True)
    qty = fields.Float("Qty", required=True, tracking=True)
    rate = fields.Float("Rate", required=True, tracking=True)
    unit_id = fields.Many2one('uom.uom', string="Unit")
    amount = fields.Float("Amount", compute="_compute_amount", store=True, tracking=True)
    to_pay = fields.Boolean("To Pay", tracking=True)
    status = fields.Selection([
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected')
    ], string="Status", default='draft', tracking=True)
    approved_log = fields.Text("Approved Log", tracking=True)
    approved_on = fields.Datetime("Approved On", tracking=True)

    @api.depends('qty', 'rate')
    def _compute_amount(self):
        for line in self:
            line.amount = (line.qty or 0.0) * (line.rate or 0.0)

    @api.constrains('qty', 'rate')
    def _check_qty_rate(self):
        for line in self:
            if line.qty <= 0 or line.rate <= 0:
                raise ValidationError(_("Qty and Rate must be positive numbers."))


class MaintenancePayableLine(models.Model):
    _name = 'maintenance.payable.line'
    _description = 'Maintenance Payable Line'
    _inherit = ['mail.thread']

    equipment_id = fields.Many2one('maintenance.equipment', string="Equipment", required=True, ondelete='cascade')
    charges_id = fields.Many2one('product.product', string="Charges", domain="[('type', '=', 'service')]")
    particulars = fields.Char("Particulars", required=True, tracking=True)
    qty = fields.Float("Qty", required=True, tracking=True)
    rate = fields.Float("Rate", required=True, tracking=True)
    unit_id = fields.Many2one('uom.uom', string="Unit")
    amount = fields.Float("Amount", compute="_compute_amount", store=True, tracking=True)
    status = fields.Selection([
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected')
    ], string="Status", default='draft', tracking=True)
    approved_log = fields.Text("Approved Log", tracking=True)
    approved_on = fields.Datetime("Approved On", tracking=True)

    @api.depends('qty', 'rate')
    def _compute_amount(self):
        for line in self:
            line.amount = (line.qty or 0.0) * (line.rate or 0.0)

    @api.constrains('qty', 'rate')
    def _check_qty_rate(self):
        for line in self:
            if line.qty <= 0 or line.rate <= 0:
                raise ValidationError(_("Qty and Rate must be positive numbers."))



class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    vehicle_id = fields.Many2one(
        "fleet.vehicle",
        string="Vehicle"
    )

