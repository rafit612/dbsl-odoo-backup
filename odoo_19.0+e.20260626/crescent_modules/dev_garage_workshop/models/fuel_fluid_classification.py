# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
from odoo import models, fields

class FuelFluidClassification(models.Model):
    _name = 'fuel.fluid.classification'
    _description = 'Fuel And Fluid Classification'
    _rec_name = 'classification'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    classification = fields.Char(string="Classification")
    item_type = fields.Selection([
        ('fluid', 'Fluid'),
        ('fuel', 'Fuel'),
        ('other', 'Other'),
    ], string="Item Type")
    stock_account_code = fields.Char(string="Stock Account Code")
    consume_account_code = fields.Char(string="Consume Account Code")
    sales_account_code = fields.Char(string="Sales Account Code")
    sales_account_code_ext = fields.Char(string="Sales Account Code (Ext)")


class FuelFluidItem(models.Model):
    _name = 'fuel.fluid.item'
    _description = 'Fuel and Fluid'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'item_code'

    item_code = fields.Char("Item Code")
    active = fields.Boolean("Active", default=True)
    description = fields.Char("Description")
    item_type = fields.Selection([
        ('fuel', 'Fuel'),
        ('fluid', 'Fluid'),
        ('other', 'Other')
    ], string="Item Type")
    fluid_type = fields.Char("Fluid Type")
    classification = fields.Many2one('fuel.fluid.classification', string="Classification")
    unit_inventory = fields.Many2one('uom.uom', string="Unit of Inventory")
    turnover = fields.Char("Turnover")
    vendor_id = fields.Many2one('res.partner', string="Vendor (Primary)", domain="[('supplier_rank', '>', 0)]")
    cost_group = fields.Char("Cost Group")
    max_stock_level = fields.Float("Max Stock Level")
    reorder_level = fields.Float("Re-order Level")
    lead_time = fields.Integer("Lead Time (Days)")

