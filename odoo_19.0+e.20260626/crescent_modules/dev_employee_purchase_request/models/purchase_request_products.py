# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import fields, models, api

class PurchaseRequestProducts(models.Model):
    _name = 'purchase.request.products'
    _description = 'Products for Purchase Request'
    _rec_name = 'product_id'

    def get_product_uom(self):
        for record in self:
            if record.product_id and record.product_id.uom_id:
                record.uom_id = record.product_id.uom_id.id
            else:
                record.uom_id = False

    purchase_request_id = fields.Many2one('purchase.request', string='Purchase Request', copy=False) # link of employee purchase request
    product_id = fields.Many2one('product.product', string='Product', required=True, domain=[('purchase_ok', '=', True)])
    description = fields.Char(string='Description')
    uom_id = fields.Many2one('uom.uom', string='UOM', related='product_id.uom_id', readonly=True)
    quantity = fields.Integer(string='Quantity')
    purchase_id = fields.Many2one('purchase.order', string='Request for Quotation', readonly=True, copy=False)

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
