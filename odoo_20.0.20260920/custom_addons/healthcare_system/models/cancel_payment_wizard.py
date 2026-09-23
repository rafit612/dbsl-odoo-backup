# models/cancel_payment_wizard.py - Payment Cancellation Wizard
from odoo import models, fields, api
from odoo.exceptions import UserError


class CancelPaymentWizard(models.TransientModel):
    _name = 'hospital.cancel.payment.wizard'
    _description = 'Cancel Payment Wizard'

    payment_id = fields.Many2one('hospital.booking.payment', string="Payment Record", required=True)
    payment_name = fields.Char(string="Payment Reference", readonly=True)
    payment_amount = fields.Float(string="Payment Amount", readonly=True)
    payment_type = fields.Selection([
        ('booking_fee', 'Booking Fee'),
        ('advance', 'Advance Payment'),
        ('partial', 'Partial Payment'),
        ('full', 'Full Package Payment')
    ], string="Payment Type", readonly=True)
    booking_id = fields.Many2one('hospital.service.booking', string="Service Booking", readonly=True)
    
    # Cancellation Details
    reason = fields.Text(string="Cancellation Reason", required=False, 
                        help="Please specify the reason for cancelling this payment...")
    
    # Warning Message
    warning_message = fields.Html(string="Warning", compute='_compute_warning_message')
    
    @api.depends('payment_type', 'payment_amount')
    def _compute_warning_message(self):
        for record in self:
            if record.payment_type == 'full':
                record.warning_message = """
                <div style="background-color: #fff3cd; border: 1px solid #ffeaa7; padding: 15px; border-radius: 5px;">
                    <h4 style="color: #856404; margin-top: 0;">⚠️ Full Package Payment Cancellation</h4>
                    <p style="color: #856404; margin: 0;">
                        <strong>This action will:</strong><br/>
                        • Mark ALL sessions as unpaid<br/>
                        • Revert booking status to draft (if no booking fee paid)<br/>
                        • Delete this payment record permanently<br/>
                        • Recalculate all booking totals<br/><br/>
                        <strong>This action cannot be undone!</strong>
                    </p>
                </div>
                """
            elif record.payment_type == 'booking_fee':
                record.warning_message = """
                <div style="background-color: #fff3cd; border: 1px solid #ffeaa7; padding: 15px; border-radius: 5px;">
                    <h4 style="color: #856404; margin-top: 0;">⚠️ Booking Fee Cancellation</h4>
                    <p style="color: #856404; margin: 0;">
                        <strong>This action will:</strong><br/>
                        • Mark booking fee as unpaid<br/>
                        • Revert booking status to draft<br/>
                        • Delete this payment record permanently<br/><br/>
                        <strong>This action cannot be undone!</strong>
                    </p>
                </div>
                """
            else:
                record.warning_message = """
                <div style="background-color: #fff3cd; border: 1px solid #ffeaa7; padding: 15px; border-radius: 5px;">
                    <h4 style="color: #856404; margin-top: 0;">⚠️ Payment Cancellation</h4>
                    <p style="color: #856404; margin: 0;">
                        <strong>This action will delete this payment record permanently.</strong><br/>
                        This action cannot be undone!
                    </p>
                </div>
                """
    
    def action_confirm_cancellation(self):
        """Confirm and execute payment cancellation"""
        if not self.reason.strip():
            raise UserError("Please provide a reason for cancelling this payment.")
        
        # Check if payment record still exists
        if not self.payment_id.exists():
            raise UserError("The payment record no longer exists. It may have already been cancelled.")
        
        # Store booking ID before cancellation (in case payment is deleted)
        booking_id = self.booking_id.id
        
        try:
            # Execute the cancellation
            result = self.payment_id.cancel_payment_confirmed(self.reason)
            
            # If cancellation returns a notification, show it
            if result and result.get('type') == 'ir.actions.client':
                return result
            
        except Exception as e:
            raise UserError(f"Failed to cancel payment: {str(e)}")
        
        # Return to booking form
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'res_id': booking_id,
            'view_mode': 'form',
            'target': 'current',
        }
    
    def action_cancel_wizard(self):
        """Cancel wizard without doing anything"""
        return {'type': 'ir.actions.act_window_close'}
    
    @api.constrains('payment_id')
    def _check_payment_exists(self):
        """Check if the payment record still exists"""
        for record in self:
            if record.payment_id and not record.payment_id.exists():
                raise UserError("The payment record no longer exists. Please close this dialog and try again.")
    
    @api.model_create_multi
    def create(self, vals_list):
        """Override create to validate payment exists"""
        wizards = super().create(vals_list)
        for wizard in wizards:
            if wizard.payment_id and not wizard.payment_id.exists():
                raise UserError("Cannot create cancellation wizard: Payment record no longer exists.")
        return wizards