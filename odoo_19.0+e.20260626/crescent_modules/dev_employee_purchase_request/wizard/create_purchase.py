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
from datetime import datetime


class CreatePurchase(models.TransientModel):
    _name = 'create.purchase.new'
    _description = 'Create Request for Quotation from Employee Purchase Request'

    def create_purchase_order(self):
        if not self.product_ids:
            raise ValidationError(_('''Please select Products'''))
        if not self.partner_id:
            raise ValidationError(_('''Please select Vendor'''))
        if self.product_ids and self.partner_id:
            purchase_order_id = self.env['purchase.order'].create({'partner_id': self.partner_id.id,
                                                                   'state': 'draft'
                                                                   })
            date_time = datetime.strptime(datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                          "%Y-%m-%d %H:%M:%S")
            if purchase_order_id:
                purchase_line_pool = self.env['purchase.order.line']
                for line in self.product_ids:
                    purchase_line_pool.create({'order_id': purchase_order_id.id,
                                               'date_planned': date_time,
                                               'product_id': line.product_id.id,
                                               'name': line.description or line.product_id.name,
                                               'price_unit': line.product_id.lst_price,
                                               'product_qty': line.quantity,
                                               'product_uom_id': line.product_id.uom_id.id
                                               })
                if purchase_order_id.order_line:
                    for line in self.product_ids:
                        line.purchase_id = purchase_order_id.id
                form_id = self.env.ref('purchase.purchase_order_form').id
                return {'name': 'Request for Quotation',
                        'type': 'ir.actions.act_window',
                        'view_type': 'form',
                        'view_mode': 'form',
                        'res_model': 'purchase.order',
                        'res_id': purchase_order_id.id,
                        'views': [(form_id, 'form')],
                        'target': 'current'
                        }

    product_ids = fields.Many2many('purchase.request.products', string='Products', required=True)
    partner_id = fields.Many2one('res.partner', string='Vendor')

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
