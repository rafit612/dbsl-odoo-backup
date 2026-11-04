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


class service_product_lines(models.Model):
    _name = "service.product.lines"
    _description = "Service Product Lines"
    
    product_id = fields.Many2one('product.product', string='Product', required=True)
    name = fields.Text('Description', required=True)
    quantity = fields.Float('Quantity', default=1, required=True)
    uom_id = fields.Many2one('uom.uom', string='UOM')
    price = fields.Float('Price')
    price_subtotal = fields.Float('Subtotal', compute='_compute_price_subtotal')
    repair_request_id  = fields.Many2one('dev.repair.request', string='Repair Request')

    @api.depends('quantity', 'price')
    def _compute_price_subtotal(self):
        for rec in self:
            rec.price_subtotal = rec.quantity * rec.price
    
    
    @api.onchange('product_id')
    def onchange_product(self):
        if self.product_id:
            self.name = self.product_id.display_name
            self.quantity = 1
            self.uom_id = self.product_id.uom_id and self.product_id.uom_id.id or False
            self.price = self.product_id.standard_price or 0.0
        else:
            self.name = ''
            self.quantity = 0
            self.uom_id = False
            self.price = 0


class external_part_purchase(models.Model):
    _name = 'external.part.purchase'
    _description = 'External Part Purchase'
    
    sequence = fields.Integer(string='Part')
    model_id = fields.Many2one('fleet.vehicle', string='Model')
    product_id = fields.Many2one('product.product', string='Product')
    unit_id = fields.Many2one('uom.uom', string='Unit')
    quantity = fields.Float(string='Quantity')
    rate = fields.Float(string='Rate')
    currency_id = fields.Many2one('res.currency', string='Currency')
    repair_request_id = fields.Many2one('dev.repair.request', string='Repair Request')
    yard_expense_id = fields.Many2one('yard.expense', string='Yard Expense', readonly=True)
    total = fields.Float(string='Total', compute='_compute_total', store=True)
    
    @api.depends('quantity', 'rate')
    def _compute_total(self):
        for record in self:
            record.total = record.quantity * record.rate 

    @api.onchange('product_id')
    def onchange_product(self):
        if self.product_id:
            # self.name = self.product_id.display_name
            self.quantity = 1
            self.unit_id = self.product_id.uom_id and self.product_id.uom_id.id or False
            self.rate = self.product_id.lst_price or 0.0
        else:
            # self.name = ''
            self.quantity = 0
            self.unit_id = False
            self.rate = 0            
    

class external_repair(models.Model):
    _name = 'external.repair'
    _description = 'External Repair'
    
    maintenance_type = fields.Char(string='Maintenances Descriptions')
    maintenances_type = fields.Many2one('product.product', string='Maintenance Description')
    qty = fields.Float(string='Qty')
    lable_charge = fields.Float(string='Labor Charges')
    remarks = fields.Text(string='Remarks')
    repair_request_id = fields.Many2one('dev.repair.request', string='Repair Request')
    yard_expense_id = fields.Many2one('yard.expense', string='Yard Expense', readonly=True)
    total = fields.Float(string='Total', compute='_compute_total', store=True)
    
    @api.depends('lable_charge', 'qty')
    def _compute_total(self):
        for record in self:
            record.total = record.lable_charge * record.qty

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
