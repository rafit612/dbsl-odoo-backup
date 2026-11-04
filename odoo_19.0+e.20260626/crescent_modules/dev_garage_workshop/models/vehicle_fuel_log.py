# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo.exceptions import UserError, ValidationError
from odoo import models, fields, api, _, tools


class VehicleFuelLog(models.Model):
    _name = 'vehicle.fuel.log'
    _description = 'Vehicle Fuel Log'
    _rec_name = 'vehicle_id'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    contract_id = fields.Many2one('fleet.vehicle.log.contract', string="Trip")
    vehicle_id = fields.Many2one('fleet.vehicle', string="Vehicle", required=True)
    liter = fields.Float(string="Liter", required=True)
    price_per_liter = fields.Monetary(string="Price Per Liter")
    currency_id = fields.Many2one('res.currency',string="Currency",default=lambda self: self.env.company.currency_id.id)
    amount = fields.Monetary(string='Amount',compute='calculate_amount',store=True,currency_field='currency_id')
    odometer = fields.Float(string="Odometer Value")
    date = fields.Date(string="Date", default=fields.Date.context_today)
    purchaser_id = fields.Many2one('res.partner', string="Driver")
    driver_id = fields.Many2one('hr.employee', string="Drivers")
    vendor_id = fields.Many2one('res.partner', string="Vendor", required=True)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company)
    notes = fields.Text(string="Notes")
    image_128 = fields.Binary(string='Bill Photo')
    user_id = fields.Many2one('res.users', string='User', default=lambda self: self.env.user)
    state = fields.Selection([('submitted', 'Submitted'), ('to_approve', 'To Manager Approval'),
                              ('approved', 'Approved'),
                              ('bill_created', 'Bill Created'),
                              ('not_paid', 'Not Paid'),
                              ('paid', 'Paid'), ('cancel', 'Cancel')],
                             default='submitted', string='Status', tracking=3)
    fuel_type = fields.Selection([('petrol', 'Petrol'),
                                  ('diesel', 'Diesel'),
                                  ('gasoline', 'Gasoline'),
                                  ('full_hybrid', 'Full Hybrid'),
                                  ('plug_in_hybrid_diesel', 'Plug-in Hybrid Diesel'),
                                  ('plug_in_hybrid_gasoline', 'Plug-in Hybrid Gasoline'),
                                  ('cng', 'CNG'),
                                  ('lpg', 'LPG'),
                                  ('hydrogen', 'Hydrogen'),
                                  ('electric', 'Electric')], string='Fuel Type', required=True)
    vendor_bill_id = fields.Many2one('account.move', string="Vendor Bill", readonly=True)

    # compute amount
    @api.depends('liter', 'price_per_liter')
    def calculate_amount(self):
        for rec in self:
            rec.amount = rec.liter * rec.price_per_liter

    @api.constrains('liter')
    def _check_liter_positive(self):
        for rec in self:
            if rec.liter <= 0:
                raise ValidationError("Liter value must be greater than zero.")

    # validation constraint for Price Per Liter
    @api.constrains('price_per_liter')
    def _check_price_per_liter(self):
        for rec in self:
            if rec.price_per_liter <= 0:
                raise ValidationError("Price per Liter must be greater than zero.")

    def action_fuel_paid(self):
        self.state = 'paid'

    def action_cancel(self):
        self.state = 'cancel'

    def action_to_approve(self):
        self.state = 'to_approve'

    def action_approve(self):
        self.state = 'approved'

    def action_not_paid(self):
        self.state = 'not_paid'


    @api.onchange('contract_id')
    def _onchange_contract_id(self):
        if self.contract_id:
            # Sync vehicle immediately
            if self.contract_id.vehicle_id:
                self.vehicle_id = self.contract_id.vehicle_id.id
                self.fuel_type = self.contract_id.vehicle_id.fuel_type or False
            
            # Sync driver from the trip record
            if hasattr(self.contract_id, 'employee_id') and self.contract_id.employee_id:
                self.driver_id = self.contract_id.employee_id.id
            elif self.vehicle_id and hasattr(self.vehicle_id, 'employee_id') and self.vehicle_id.employee_id:
                self.driver_id = self.vehicle_id.employee_id.id
        
        # Odometer sync if vehicle newly populated
        if self.vehicle_id and not self.odometer:
             self.odometer = self.vehicle_id.odometer or 0.0

    @api.onchange('vehicle_id')
    def _onchange_vehicle_id(self):
        # Base domain excluding closed and cancel
        base_domain = [('status', 'not in', ['closed', 'cancel'])]
        
        if self.vehicle_id:
            if self.contract_id and self.contract_id.vehicle_id != self.vehicle_id:
                self.contract_id = False
            
            # Sync driver if available
            self.driver_id = self.vehicle_id.employee_id.id if hasattr(self.vehicle_id, 'employee_id') else False
            self.fuel_type = self.vehicle_id.fuel_type if hasattr(self.vehicle_id, 'fuel_type') else False
            
            # Refine domain to current vehicle
            return {'domain': {'contract_id': base_domain + [('vehicle_id', '=', self.vehicle_id.id)]}}
        
        # Reset domain to show all active trips if vehicle is cleared
        return {'domain': {'contract_id': base_domain}}
    
    def action_create_vendor_bill(self):
        for rec in self:
            if not rec.vendor_id:
                raise UserError(_("Please select a Vendor."))

            bill = self.env['account.move'].create({
                'move_type': 'in_invoice',
                'partner_id': rec.vendor_id.id,
                'invoice_date': rec.date,
                'company_id': rec.company_id.id,
                'invoice_line_ids': [(0, 0, {
                    'name': f'Fuel ({rec.vehicle_id.name})',
                    'quantity': rec.liter,
                    'price_unit': rec.price_per_liter,
                })],
            })
            rec.vendor_bill_id = bill.id
            rec.state = 'bill_created'
            return bill
