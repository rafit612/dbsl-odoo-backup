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


class VehicleRentalContract(models.Model):
    _name = 'fleet.vehicle.rental.contract'
    _description = 'Vehicle Rental Contract'

    name = fields.Char("Contract #", required=True, copy=False, readonly=True, default='New')
    date = fields.Date("Date", required=True)
    client_id = fields.Many2one('res.partner', string="Client")
    contract_po = fields.Char("Contract PO #")
    department_id = fields.Many2one('hr.department', string="Department")
    cost_center_id = fields.Many2one('account.analytic.account', string="Cost Center", required=True)
    group = fields.Char("Group")
    supervisor_id = fields.Many2one('res.partner', string="Supervisor")
    status = fields.Selection([
        ('draft', 'Draft'),
        ('running', 'Running'),
        ('closed', 'Closed')
    ], string="Status")
    advance_monthly_rental = fields.Boolean("Advance Monthly Rental")
    continue_mode = fields.Boolean("Continue Mode")

    line_ids = fields.One2many(
        'fleet.vehicle.rental.line', 'contract_id', string="Rental Lines")

    # @api.model
    # def create(self, vals):
    #     if vals.get('name', 'New') == 'New':
    #         vals['name'] = self.env['ir.sequence'].next_by_code('fleet.vehicle.rental.contract') or 'New'
    #     return super(VehicleRentalContract, self).create(vals)
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('fleet.vehicle.rental.contract') or 'New'
        return super().create(vals_list)

class VehicleRentalLine(models.Model):
    _name = 'fleet.vehicle.rental.line'
    _description = 'Vehicle Rental Line'

    contract_id = fields.Many2one('fleet.vehicle.rental.contract', string="Contract")
    vehicle_number = fields.Char("Vehicle #")
    category = fields.Char("Category")
    vehicle_type = fields.Char("Vehicle Type")
    shift = fields.Char("Shift")
    monthly_rent = fields.Float("Monthly Rent")
    fuel_km = fields.Float("Fuel/Km")
    maint_km = fields.Float("Maint/Km")
    maint_type = fields.Char("Maint/Type")
    admin_km = fields.Float("Admin/Km")
    admin_type = fields.Char("Admin/Type")
    wh_paid = fields.Boolean("WH Paid")
    gh_paid = fields.Boolean("GH Paid")
    vot_wd_hr = fields.Float("VOT/WD/HR")
    vot_wh_d = fields.Float("VOT-WH/D")
    vot_gh_d = fields.Float("VOT-GH/D")
    dot_wd_hr = fields.Float("DOT-WD/HR")


