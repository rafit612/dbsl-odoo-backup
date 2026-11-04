# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##########################################################################

from odoo import fields, models, api


class create_purchase(models.TransientModel):
    _name = 'create.purchase'
    _description = 'Create Purchase Order'
    
    
    def get_product(self):
        active_ids = self._context.get('active_ids')
        task = self.env['project.task'].browse(active_ids)
        product_lines = task.product_lines.mapped('product_id').filtered(lambda product: product.type != 'service')
        products = self.product_ids = [(6, 0, product_lines.ids)] if product_lines else False
        return products
        
    
#    partner_id = fields.Many2one('res.partner', string='Vendor',required=True)
    product_ids = fields.Many2many('product.product',string="Products",default=get_product)
    # one time used 
    def action_create_purchase_order_request(self):
        active_ids = self._context.get('active_ids')
        record = self.env['project.task'].browse(active_ids)
        
        if not record.product_lines:
            raise ValidationError(_('Please Add Estimation Lines.'))
        vals={
            'company_id':record.company_id and record.company_id.id or False,
            'date':fields.Date.today(),
            'repair_request_id':record.repair_request_id and record.repair_request_id.id or False,
            'vehicle_id':record.vehicle_id and record.vehicle_id.id or False,
            # 'project_task_id': record.id,
        }
        purchase_requ_id = self.env['purchase.request'].sudo().create(vals)
        if purchase_requ_id:
           line_val = []
           for line in self.product_ids:
                   pro_req_line = self.env['dev.repair.request.product.lines'].search([('task_id', '=', record.id),('product_id', '=', line.id)])
                   line_val.append((0,0,{
                       'product_id':line.id or False,
                       'description':line.name or '',
                       'quantity': pro_req_line.quantity,
                       'uom_id':line.uom_id and line.uom_id.id or False,
                    #    'price_unit':line.standard_price,
                   }))
           purchase_requ_id.product_ids = line_val
           purchase_requ_id.task_id = record.id
           record.create_rfq_button = True
           return {
                'name': 'Purchase Request',
                'type': 'ir.actions.act_window',
                'view_type': 'form',
                'view_mode': 'form',
                'res_model': 'purchase.request',
                'res_id': purchase_requ_id.id,
                
                }

    

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
