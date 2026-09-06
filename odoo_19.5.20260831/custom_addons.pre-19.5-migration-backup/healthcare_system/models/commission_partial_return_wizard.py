# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError

class CommissionPartialReturnWizard(models.TransientModel):
    _name = 'commission.partial.return.wizard'
    _description = 'Commission Product Sale Partial Return Wizard'
    
    sale_id = fields.Many2one('hospital.commission.product.sale', string="Sale", required=True)

    # Currency
    currency_id = fields.Many2one(related='sale_id.currency_id', string='Currency', readonly=True)

    max_return_amount = fields.Float(string="Maximum Returnable Amount", readonly=True)
    return_amount = fields.Float(string="Partial Return Amount", required=True)
    return_reason = fields.Text(string="Partial Return Reason", required=True)

    # Display fields for context
    customer_name = fields.Char(related='sale_id.final_customer_name', readonly=True)
    total_amount = fields.Monetary(related='sale_id.total_amount', currency_field='currency_id', readonly=True)
    paid_amount = fields.Float(related='sale_id.paid_amount', readonly=True)
    original_payment_method = fields.Selection(related='sale_id.payment_method', readonly=True)
    
    # Return method
    return_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('card', 'Card Payment'),
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('upay', 'Upay'),
        ('rocket', 'Rocket'),
        ('online', 'Online Payment'),
        ('others', 'Others')
    ], string="Return Method", default='cash', required=True)
    
    @api.constrains('return_amount')
    def _check_return_amount(self):
        for wizard in self:
            if wizard.return_amount <= 0:
                raise ValidationError("Return amount must be greater than zero!")
            if wizard.return_amount > wizard.max_return_amount:
                raise ValidationError(f"Return amount cannot exceed {wizard.sale_id.currency_id.symbol}{wizard.max_return_amount:.2f}")
    
    def action_process_partial_return(self):
        """Process the partial return"""
        if not self.sale_id:
            raise UserError("No sale record found!")
        
        # Update sale record with partial return information
        self.sale_id.write({
            'refund_amount': (self.sale_id.refund_amount or 0) + self.return_amount,
            'refund_reason': self.return_reason,
            'refund_date': fields.Datetime.now(),
            'refund_by': self.env.user.id,
            'refund_method': self.return_method,
            'state': 'partial_return',  # Always set to partial return
            'payment_status': 'partial',
            'paid_amount': self.sale_id.paid_amount - self.return_amount,
        })
        
        # Return success action with form reload
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.commission.product.sale',
            'res_id': self.sale_id.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'partial_return_processed': True,
            }
        }