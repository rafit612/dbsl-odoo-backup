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


class project_task(models.Model):
    _inherit = "project.task"
    
    task_type = fields.Selection([('diagnosys','Diagnosys'),('work_order','Work Order')], string='Type')
    repair_request_id = fields.Many2one('dev.repair.request', string='Repair Request')
    product_lines = fields.One2many('dev.repair.request.product.lines','task_id', string='Product Lines')
    sale_id = fields.Many2one('sale.order', string='Sales')
    purchase_id = fields.Many2one('purchase.order', string='Purchases')
    sale_count = fields.Integer('Sales Count', compute='get_sale_count')
    purchase_count = fields.Integer('Purchase Count', compute='get_purchase_count')
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle')
    # source_warehouse_id = fields.Many2one('stock.warehouse',string='Source Warehouse', required="1")
    # dest_warehouse_id = fields.Many2one('stock.warehouse',string='Dest Warehouse', required="1")
    move_ids = fields.Many2many('stock.move',string='Moves')
    employee_id = fields.Many2one('hr.employee', string='Employee')

    internla_transfer_location = fields.Many2one('stock.location', string='Internal Transfer Location')
    create_rfq_button = fields.Boolean(
        string='PO Created',
        default=False,
        tracking=True
    )
    is_internal_transfer_created = fields.Boolean(
        string="Internal Transfer Created",
        default=False
    )
    
    
    def get_purchase_count(self):
        for task in self:
            purchase_ids = task.env['purchase.order'].search([('project_task_id', '=', task.id)])
            list_id = purchase_ids.ids
            counter = len(list_id)
        self.purchase_count = counter
        
    def action_view_all_purchase(self):
        purchase_ids = self.env['purchase.order'].search([('project_task_id', '=', self.id)])
        list_id = purchase_ids.ids
        action = self.env.ref('purchase.purchase_rfq').sudo().read()[0]
        if len(list_id) > 1:
            action['domain'] = [('id', 'in', list_id)]
        elif len(list_id) == 1:
            action['views'] = [(self.env.ref('purchase.purchase_order_form').id, 'form')]
            action['res_id'] = list_id[0]
        else:
            action = {'type': 'ir.actions.act_window_close'}
        return action
    
    def action_create_internal_transfer(self):
#        or self.internla_transfer_location.usage != 'internal'
        if not self.internla_transfer_location :
            raise ValidationError(_('Please select a location'))
        else:

            picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'internal')
        ], limit=1)
            purchase_location = self.env['stock.picking.type'].search([
            ('code', '=', 'incoming')
        ], limit=1)

            picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': purchase_location.default_location_dest_id.id,
            'location_dest_id': self.internla_transfer_location.id,
            'origin': 'Internal Transfer API',
            })
            for product in self.product_lines:
                # if product.type == 'product':
                move = self.env['stock.move'].create({
                # 'name': 'Internal Transfer API',
                'product_id': product.product_id.id,
                'product_uom_qty': product.quantity,
                'product_uom': product.uom_id.id,
                'picking_id': picking.id,
                'location_id': purchase_location.default_location_dest_id.id,
                'location_dest_id': self.internla_transfer_location.id,
            })
            picking.action_confirm()
            picking.action_assign()
            picking.button_validate()
            self.move_ids = picking.move_ids
            move_ids = self.mapped('move_ids')
            self.is_internal_transfer_created = True
            action = self.env.ref('stock.stock_move_action').read()[0]
            if len(move_ids) >= 1:
                action['views'] = [(self.env.ref('stock.view_move_tree').id,'list')]
                action['domain'] = [('id', 'in', move_ids.ids)]
                action['context'] = {'group_by':'product_id'}
            return action    
    
    def action_internal_transfer_moves(self):
        move_ids = self.mapped('move_ids')
        action = self.env.ref('stock.stock_move_action').read()[0]
        if len(move_ids) >= 1:
            action['views'] = [(self.env.ref('stock.view_move_tree').id,'list')]
            action['domain'] = [('id', 'in', move_ids.ids)]
            action['context'] = {'group_by':'product_id'}
        else:
            action = {'type': 'ir.actions.act_window_close'}
        return action
    
    def action_view_rfq_order(self):
        po_id = self.env['purchase.request'].search([('task_id', '=', self.id)])
        action = self.env.ref('dev_employee_purchase_request.action_purchase_request').read()[0]
        action['domain'] = [('id', 'in', po_id and po_id.ids or [])]
        return action

    @api.depends('sale_id')
    def get_sale_count(self):
        for task in self:
            if task.sale_id:
                task.sale_count = 1
            else:
                task.sale_count = 0
                
    def action_view_sale_order(self):
        action = self.env["ir.actions.actions"]._for_xml_id("sale.action_quotations_with_onboarding")
        if self.sale_id:
            form_view = [(self.env.ref('sale.view_order_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state,view) for state,view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = self.sale_id.id
        else:
            action = {'type': 'ir.actions.act_window_close'}

        context = {
            'create': 0,
        }
        action['context'] = context
        return action
        
    
    def action_create_sale_order(self):
        if not self.product_lines:
            raise ValidationError(_('Please Add Estimation Lines.'))
        if not self.partner_id:
            raise ValidationError(_('Please Select Customer.'))
        vals={
            'partner_id':self.partner_id and self.partner_id.id,
            'pricelist_id':self.partner_id.property_product_pricelist and self.partner_id.property_product_pricelist.id or False,
            'company_id':self.company_id and self.company_id.id or False,
            'payment_term_id':self.partner_id and self.partner_id.property_payment_term_id and self.partner_id.property_payment_term_id.id or False,
        }
        sale_id = self.env['sale.order'].sudo().create(vals)
        if sale_id:
            line_val = []
            for line in self.product_lines:
                line_val.append((0,0,{
                    'product_id':line.product_id and line.product_id.id or False,
                    'name':line.name or '',
                    'product_uom_qty':line.quantity or 1,
                    'product_uom_id':line.uom_id and line.uom_id.id or False,
                    'price_unit':line.price,
                }))
            sale_id.order_line = line_val
            self.sale_id = sale_id and sale_id.id or False
            
            # LINK TO PROJECT: Automate the project's sale order link
            if self.project_id:
                # Set the sale_line_id on project if possible (Odoo 17/19 standard)
                # Or set a custom sale_order_id if it exists
                if hasattr(self.project_id, 'sale_line_id') and sale_id.order_line:
                    self.project_id.sudo().sale_line_id = sale_id.order_line[0].id
                elif hasattr(self.project_id, 'sale_order_id'):
                    self.project_id.sudo().sale_order_id = sale_id.id
            
            return self.action_view_sale_order()
            
    def action_view_purchase_order(self):
        action = self.env["ir.actions.actions"]._for_xml_id("purchase.purchase_rfq")
        if self.purchase_id:
            form_view = [(self.env.ref('purchase.purchase_order_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state,view) for state,view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = self.purchase_id.id
        else:
            action = {'type': 'ir.actions.act_window_close'}

        context = {
            'create': 0,
        }
        action['context'] = context
        return action
            
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
