# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields,api


class FleetPart(models.Model):
    _name = 'fleet.part'
    _description = 'Fleet Parts'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = "part_code"

    part_code = fields.Char("Part Code", readonly=True, required=True, copy=False, default='New')
    part_number = fields.Char("Part Number")
    description = fields.Char("Description")

    item_type = fields.Selection([('accessory', 'Accessory'), ('fluid', 'Fluid'), ('part', 'Part')], string="Item Type")
    fluid_type = fields.Char("Fluid Type")
    tyre_brand = fields.Many2one('fleet.tyre.brand', string="Tyre Brand")
    tyre_size = fields.Many2one('dev.tire.size', string="Tyre Size")
    life_km = fields.Integer("Life (Km)")
    life_month = fields.Integer("Life (Month)")

    # classification = fields.Many2one('fleet.part.classification', string="Classification")
    manufacturer = fields.Many2one('res.partner', string="Manufacturer")
    unit_inventory = fields.Many2one('uom.uom', string="Unit of Inventory")
    vendor_id = fields.Many2one('res.partner', string="Vendor (Primary)")
    cost_group = fields.Char("Cost Group")

    sales_tax_slab = fields.Char("Sales Tax Slab")
    turnover = fields.Selection([('high', 'High'), ('medium', 'Medium'), ('low', 'Low')], string="Turnover")

    max_stock_level = fields.Integer("Max Stock Level")
    reorder_level = fields.Integer("Re-order Level")
    lead_time = fields.Integer("Lead Time (Days)")

    image = fields.Image("Image")
    opening_line_ids = fields.One2many(
        'fleet.part.opening.line',
        'part_id',
        string='Opening Lines'
    )
    price_ids = fields.One2many('parts.price', 'part_id', string='Price')
    part_location_ids = fields.One2many('part.location', 'parts_id', string="Locations")
    part_vendor_ids = fields.One2many('part.vendor', 'part_id', string='Vendors')

    # @api.model_create_multi
    # def create(self, vals_list):
    #     for vals in vals_list:
    #         if vals.get('part_code', 'New') == 'New':
    #             vals['part_code'] = self.env['ir.sequence'].next_by_code('fleet.part') or 'New'
    #     return super(FleetPart, self).create(vals_list)
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('part_code', 'New') == 'New':
                vals['part_code'] = self.env['ir.sequence'].next_by_code('fleet.part') or 'New'
        return super().create(vals_list)


class FleetPartOpeningLine(models.Model):
    _name = 'fleet.part.opening.line'
    _description = 'Fleet Part Opening Line'

    part_id = fields.Many2one('fleet.part', string='Part')
    opening_date = fields.Date(string='Opening Date')
    location_id = fields.Many2one('stock.location', string='Location')
    quantity = fields.Float(string='Qty')
    rate = fields.Float(string='Rate')
    amount = fields.Float(string='Amount', compute='_compute_amount', store=True)
    unit = fields.Many2one('uom.uom', string='Unit')

    @api.depends('quantity', 'rate')
    def _compute_amount(self):
        for rec in self:
            rec.amount = rec.quantity * rec.rate


class Parts(models.Model):
    _name = 'parts.price'
    _description = 'Parts Price'

    last_purchase_price = fields.Float(string='Last Purchase Price', default=0.00)
    minimum_price = fields.Float(string='Minimum Price', default=0.00)
    opening_rate = fields.Float(string='Opening Rate', default=0.00)
    current_price = fields.Float(string='Current Price', default=0.00)
    maximum_price = fields.Float(string='Maximum Price', default=0.00)
    sale_rate = fields.Float(string='Sale Rate', default=0.00)
    current_stock = fields.Float(string='Current Stock', default=0.00)
    part_id = fields.Many2one('fleet.part', string='Part')
    location_id = fields.Many2one('stock.location', string='Location')
    date = fields.Date(string='Date')
    purchase_date = fields.Date(string='Purchase Date')
    purchase_rate = fields.Float(string='Purchase Rate', default=0.00)
    remarks = fields.Text(string='Remarks')

class PartLocation(models.Model):
    _name = 'part.location'
    _description = 'Part Location'

    location_id = fields.Many2one('stock.location', string='Location')
    building = fields.Char(string='Building')
    room = fields.Char(string='Room')
    aisle = fields.Char(string='Aisle')
    shelf = fields.Char(string='Shelf')
    row = fields.Char(string='Row')
    bin = fields.Char(string='Bin')

    parts_id = fields.Many2one('parts.price', string='Part')

class PartVendor(models.Model):
    _name = 'part.vendor'
    _description = 'Part Vendor'

    vendor_id = fields.Many2one('res.partner', string="Vendor")
    preferred = fields.Boolean("Preferred")
    part_id = fields.Many2one('fleet.part', string='Part')

