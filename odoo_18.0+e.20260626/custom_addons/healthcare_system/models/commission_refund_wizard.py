# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError

class CommissionRefundWizard(models.TransientModel):
    _name = 'commission.refund.wizard'
    _description = 'Commission Product Sale Refund Wizard'
    
    sale_id = fields.Many2one('hospital.commission.product.sale', string="Sale", required=True)

    # Currency
    currency_id = fields.Many2one(related='sale_id.currency_id', string='Currency', readonly=True)

    max_refund_amount = fields.Float(string="Maximum Refundable Amount", readonly=True)
    refund_amount = fields.Float(string="Refund Amount", required=True)
    refund_reason = fields.Text(string="Refund Reason", required=True)

    # Display fields for context
    customer_name = fields.Char(related='sale_id.final_customer_name', readonly=True)
    total_amount = fields.Monetary(related='sale_id.total_amount', currency_field='currency_id', readonly=True)
    paid_amount = fields.Float(related='sale_id.paid_amount', readonly=True)
    original_payment_method = fields.Selection(related='sale_id.payment_method', readonly=True)
    
    # Refund method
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
    
    @api.constrains('refund_amount')
    def _check_refund_amount(self):
        for wizard in self:
            if wizard.refund_amount <= 0:
                raise ValidationError("Refund amount must be greater than zero!")
            if wizard.refund_amount > wizard.max_refund_amount:
                raise ValidationError(f"Refund amount cannot exceed {wizard.sale_id.currency_id.symbol}{wizard.max_refund_amount:.2f}")
    
    def action_process_refund(self):
        """Process the refund"""
        if not self.sale_id:
            raise UserError("No sale record found!")
        
        # Update sale record with refund information
        self.sale_id.write({
            'refund_amount': self.refund_amount,
            'refund_reason': self.refund_reason,
            'refund_date': fields.Datetime.now(),
            'refund_by': self.env.user.id,
            'refund_method': self.refund_method,
            'state': 'refunded',
            'payment_status': 'cancelled',
            'paid_amount': self.sale_id.paid_amount - self.refund_amount,
        })
        
        # Return success action with form reload
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.commission.product.sale',
            'res_id': self.sale_id.id,
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'refund_processed': True,
            }
        }