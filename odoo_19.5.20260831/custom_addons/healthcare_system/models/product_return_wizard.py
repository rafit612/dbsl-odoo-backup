# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError

class ProductReturnWizard(models.TransientModel):
    _name = 'product.return.wizard'
    _description = 'Product Return Wizard'
    
    sale_id = fields.Many2one('hospital.commission.product.sale', string="Sale", required=True)

    # Currency
    currency_id = fields.Many2one(related='sale_id.currency_id', string='Currency', readonly=True)

    return_reason = fields.Text(string="Return Reason", required=True)
    refund_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('card', 'Card Payment'),
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('upay', 'Upay'),
        ('rocket', 'Rocket'),
        ('online', 'Online Payment'),
        ('others', 'Others')
    ], string="Refund Method", default='cash', required=True)

    # Display fields for context
    customer_name = fields.Char(related='sale_id.final_customer_name', readonly=True)
    total_amount = fields.Monetary(related='sale_id.total_amount', currency_field='currency_id', readonly=True)
    paid_amount = fields.Float(related='sale_id.paid_amount', readonly=True)
    
    # Return lines
    return_line_ids = fields.One2many('product.return.wizard.line', 'wizard_id', string="Products to Return")
    
    # Calculated fields
    total_return_amount = fields.Float(string="Total Return Amount", compute='_compute_totals', store=True)
    total_return_commission = fields.Float(string="Total Return Commission", compute='_compute_totals', store=True)
    
    @api.depends('return_line_ids.return_quantity', 'return_line_ids.unit_price', 'return_line_ids.commission_amount_per_unit')
    def _compute_totals(self):
        for wizard in self:
            wizard.total_return_amount = sum(line.return_subtotal for line in wizard.return_line_ids)
            wizard.total_return_commission = sum(line.return_commission_amount for line in wizard.return_line_ids)
    
    @api.model
    def default_get(self, fields):
        """Populate return lines from sale"""
        res = super().default_get(fields)
        
        if 'sale_id' in self.env.context:
            sale_id = self.env.context['sale_id']
            sale = self.env['hospital.commission.product.sale'].browse(sale_id)
            
            return_lines = []
            for line in sale.sale_line_ids:
                return_lines.append((0, 0, {
                    'sale_line_id': line.id,
                    'product_id': line.product_id.id,
                    'sold_quantity': line.quantity,
                    'unit_price': line.unit_price,
                    'commission_amount_per_unit': line.commission_amount / line.quantity if line.quantity > 0 else 0,
                    'return_quantity': 0,  # User will set this
                }))
            
            res.update({
                'sale_id': sale_id,
                'return_line_ids': return_lines,
            })
        
        return res
    
    def action_process_return(self):
        """Process the selective product return"""
        if not self.return_line_ids:
            raise UserError("No products selected for return!")
        
        # Check if any products are selected for return
        return_lines = self.return_line_ids.filtered(lambda l: l.return_quantity > 0)
        if not return_lines:
            raise UserError("Please specify quantities to return!")
        
        # Validate return quantities
        for line in return_lines:
            if line.return_quantity > line.available_quantity:
                raise UserError(f"Cannot return {line.return_quantity} {line.product_id.name}. Only {line.available_quantity} available!")
        
        # Process returns line by line
        for line in return_lines:
            line.sale_line_id.write({
                'returned_quantity': (line.sale_line_id.returned_quantity or 0) + line.return_quantity,
            })
        
        # Update sale record with return information
        self.sale_id.write({
            'refund_amount': (self.sale_id.refund_amount or 0) + self.total_return_amount,
            'refund_reason': self.return_reason,
            'refund_date': fields.Datetime.now(),
            'refund_by': self.env.user.id,
            'refund_method': self.refund_method,
            'paid_amount': self.sale_id.paid_amount - self.total_return_amount,
        })
        
        # Check if all products are fully returned
        all_returned = True
        for line in self.sale_id.sale_line_ids:
            if (line.returned_quantity or 0) < line.quantity:
                all_returned = False
                break
        
        # Update sale status
        if all_returned:
            self.sale_id.write({
                'state': 'refunded',
                'payment_status': 'cancelled',
            })
        else:
            # Check if any products are returned
            any_returned = any(line.returned_quantity > 0 for line in self.sale_id.sale_line_ids)
            if any_returned:
                self.sale_id.write({
                    'state': 'partial_return',
                    'payment_status': 'partial',
                })
        
        # Show success message and reload form
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.commission.product.sale',
            'res_id': self.sale_id.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'return_processed': True,
            }
        }


class ProductReturnWizardLine(models.TransientModel):
    _name = 'product.return.wizard.line'
    _description = 'Product Return Wizard Line'
    
    wizard_id = fields.Many2one('product.return.wizard', string="Wizard", required=True, ondelete='cascade')
    sale_line_id = fields.Many2one('hospital.commission.product.sale.line', string="Sale Line", required=True)
    
    # Product info
    product_id = fields.Many2one('product.product', string="Product", required=True)
    product_name = fields.Char(related='product_id.name', readonly=True)
    
    # Quantities
    sold_quantity = fields.Float(string="Sold Qty", readonly=True)
    returned_quantity = fields.Float(related='sale_line_id.returned_quantity', string="Already Returned", readonly=True)
    available_quantity = fields.Float(string="Available for Return", compute='_compute_available_quantity')
    return_quantity = fields.Float(string="Return Qty", default=0)
    
    # Pricing
    unit_price = fields.Float(string="Unit Price", readonly=True)
    commission_amount_per_unit = fields.Float(string="Commission per Unit", readonly=True)
    
    # Calculated amounts
    return_subtotal = fields.Float(string="Return Amount", compute='_compute_amounts', store=True)
    return_commission_amount = fields.Float(string="Return Commission", compute='_compute_amounts', store=True)
    
    @api.depends('sold_quantity', 'returned_quantity')
    def _compute_available_quantity(self):
        for line in self:
            line.available_quantity = line.sold_quantity - (line.returned_quantity or 0)
    
    @api.depends('return_quantity', 'unit_price', 'commission_amount_per_unit')
    def _compute_amounts(self):
        for line in self:
            line.return_subtotal = line.return_quantity * line.unit_price
            line.return_commission_amount = line.return_quantity * line.commission_amount_per_unit
    
    @api.constrains('return_quantity')
    def _check_return_quantity(self):
        for line in self:
            if line.return_quantity < 0:
                raise ValidationError("Return quantity cannot be negative!")
            if line.return_quantity > line.available_quantity:
                raise ValidationError(f"Cannot return {line.return_quantity} {line.product_id.name}. Only {line.available_quantity} available!")