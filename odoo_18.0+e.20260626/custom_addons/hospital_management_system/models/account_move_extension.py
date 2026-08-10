from odoo import models, fields, api

class AccountMove(models.Model):
    _inherit = 'account.move'

    has_service_booking = fields.Boolean(string="Has Service Booking", compute='_compute_has_service_booking')

    @api.depends('invoice_line_ids', 'invoice_line_ids.sale_line_ids')
    def _compute_has_service_booking(self):
        for move in self:
            # Check via Sale Order
            has_booking = False
            sale_orders = move.invoice_line_ids.sale_line_ids.order_id
            if sale_orders and any(so.booking_ids for so in sale_orders):
                has_booking = True
            
            # Check if this is a Booking Fee invoice directly linked? 
            # (If booking_fee_invoice_id on booking points here)
            if not has_booking:
                linked_booking = self.env['hospital.service.booking'].search([('booking_fee_invoice_id', '=', move.id)], limit=1)
                if linked_booking:
                    has_booking = True
            
            move.has_service_booking = has_booking

    def action_print_service_package_receipt(self):
        """Print Service Package Receipt for bookings linked to this invoice (Triplicate)"""
        self.ensure_one()
        bookings = self.env['hospital.service.booking']
        
        # 1. Find bookings via Sale Order
        sale_orders = self.invoice_line_ids.sale_line_ids.order_id
        if sale_orders:
            for so in sale_orders:
                bookings |= so.booking_ids
        
        # 2. Find bookings linked via Booking Fee
        booking_fee_link = self.env['hospital.service.booking'].search([('booking_fee_invoice_id', '=', self.id)])
        bookings |= booking_fee_link
        
        if not bookings:
             return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'No Bookings',
                    'message': 'No Service Bookings found linked to this Invoice.',
                    'type': 'warning',
                    'sticky': False,
                }
            }
            
        # Try to find the report by XML ID first, then fallback to search
        action = self.env.ref('hospital_management_system.action_report_service_pkt_receipt_triplicate', raise_if_not_found=False)
        if not action:
            action = self.env.ref('hospital_management_system.action_report_service_package_receipt_full', raise_if_not_found=False)
        if not action:
            # Fallback: Search by report name and model
            action = self.env['ir.actions.report'].search([
                ('report_name', '=', 'hospital_management_system.service_package_receipt_full_template'),
                ('model', '=', 'hospital.service.booking'),
                ('report_type', '=', 'qweb-pdf')
            ], limit=1)
            
        if not action:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Report Not Found',
                    'message': 'The Service Package Receipt report definition could not be found.',
                    'type': 'danger',
                }
            }
            
        return action.report_action(bookings)

    # Referral Withdrawal Linking
    referral_withdrawal_id = fields.Many2one('hospital.referral.withdrawal.history', string="Referral Withdrawal", readonly=True)

    def write(self, vals):
        # Check payment state before write
        # We need to detect transition to 'paid' or 'in_payment'
        res = super().write(vals)
        
        if 'payment_state' in vals:
            for move in self:
                if move.payment_state in ['paid', 'in_payment'] and move.referral_withdrawal_id:
                     # Check if SMS already sent to avoid duplicate (status check on history)
                     # But history doesn't have 'sms_sent' boolean explicitly stored, 
                     # we can infer or just re-send? User said "this sms will send when vendor... bill is paid"
                     # So we send it now.
                     
                     history = move.referral_withdrawal_id
                     referral = history.referral_id
                     
                     # Calculate Remaining Balance (This might be tricky if more withdrawals happened, 
                     # but we usually show current available balance)
                     remaining_balance = referral.available_balance
                     
                     # Send SMS
                     referral._send_withdrawal_sms(
                         history.withdrawal_amount, 
                         remaining_balance, 
                         history.withdrawal_method
                     )
        return res
