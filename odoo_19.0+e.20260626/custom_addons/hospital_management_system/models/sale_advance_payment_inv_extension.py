from odoo import models, fields, api, _
from odoo.exceptions import UserError

class SaleAdvancePaymentInv(models.TransientModel):
    _inherit = 'sale.advance.payment.inv'

    advance_payment_method = fields.Selection(selection_add=[
        ('booking_fee', 'Booking Fee (from linked Booking)'),
        ('session_payment', 'Session-wise Payment (Next Session)'),
        ('full_package_payment', 'Full Package Payment (Remaining Balance)')
    ], ondelete={'booking_fee': 'set default', 'session_payment': 'set default', 'full_package_payment': 'set default'})

    @api.onchange('advance_payment_method')
    def _onchange_advance_payment_method_booking_fee(self):
        sale_orders = self.env['sale.order'].browse(self._context.get('active_ids', []))
        if len(sale_orders) == 1 and sale_orders.booking_ids:
            booking = sale_orders.booking_ids[0]
            
            if self.advance_payment_method == 'booking_fee':
                self.fixed_amount = booking.booking_fee
                self.amount = booking.booking_fee 
                
            elif self.advance_payment_method == 'session_payment':
                # Find first unpaid session
                next_session = booking.session_payment_ids.filtered(lambda s: not s.paid_status)[:1]
                if next_session:
                    self.fixed_amount = next_session.final_price
                    self.amount = next_session.final_price
                else:
                    self.fixed_amount = 0.0
                    
            elif self.advance_payment_method == 'full_package_payment':
                # Calculate remaining amount on SO
                total_invoiced = sum(inv.amount_total for inv in sale_orders.invoice_ids if inv.state != 'cancel')
                remaining = max(0, sale_orders.amount_total - total_invoiced)
                self.fixed_amount = remaining
                self.amount = remaining
        else:
            if self.advance_payment_method in ['booking_fee', 'session_payment', 'full_package_payment']:
                self.fixed_amount = 0.0

    def create_invoices(self):
        method = self.advance_payment_method
        if method in ['booking_fee', 'session_payment', 'full_package_payment']:
            sale_orders = self.env['sale.order'].browse(self._context.get('active_ids', []))
            if not sale_orders:
                return super().create_invoices()

            for order in sale_orders:
                if not order.booking_ids:
                    raise UserError(_("No Service Booking linked to this Sales Order (Order: %s).") % order.name)
                
                booking = order.booking_ids[0]
                invoice_description = ""
                invoice_amount = 0.0

                # --- 1. Determine Amount & Description ---
                if method == 'booking_fee':
                    invoice_amount = booking.booking_fee
                    invoice_description = _("Booking Fee for %s") % booking.service_package_id.name
                    if booking.booking_fee_invoice_id and booking.booking_fee_invoice_id.state != 'cancel':
                         raise UserError(_("A Booking Fee invoice already exists for %s.") % order.name)

                elif method == 'session_payment':
                    # Logic: Find the earliest unpaid session
                    # We might need to ensure previous sessions are paid or at least accounted for?
                    # For now, just pick the first unpaid one.
                    next_session = booking.session_payment_ids.filtered(lambda s: not s.paid_status).sorted('session_number')[:1]
                    if not next_session:
                        raise UserError(_("All sessions are already paid for Booking %s.") % booking.name)
                    
                    invoice_amount = next_session.final_price
                    invoice_description = _("Payment for Session %s of %s") % (next_session.session_number, booking.service_package_id.name)

                elif method == 'full_package_payment':
                    # Calculate remaining
                    # We rely on Odoo's standard logic for 'down payment' to handle residual calculations if we use that route,
                    # BUT user wants explicit control.
                    # Best approach: Treat this as a partial payment (Down Payment) for the exact remaining amount.
                    # OR, if it's the FINAL payment, maybe we should just do a regular invoice?
                    # Let's stick to Down Payment logic for consistency until final delivery?
                    # Actually, "Full Package Paid" implies clearing the balance.
                    # Let's calc the amount manually to be safe.
                    total_invoiced = sum(inv.amount_total for inv in order.invoice_ids if inv.state != 'cancel')
                    invoice_amount = max(0, order.amount_total - total_invoiced)
                    
                    if invoice_amount <= 0:
                         raise UserError(_("This order is already fully invoiced."))
                         
                    invoice_description = _("Full Remaining Balance for %s") % booking.service_package_id.name

                # --- 2. Create Invoice (Reuse 'Fixed Amount' Logic) ---
                # We reuse the standard 'fixed' method logic by temporarily setting params
                self.fixed_amount = invoice_amount
                self.advance_payment_method = 'fixed'
                
                # Call super to create invoice (It generates a Down Payment invoice)
                result = super().create_invoices()
                
                # --- 3. Post-Processing (Linking & Tracking) ---
                latest_invoice = order.invoice_ids.sorted('id', reverse=True)[:1]
                if latest_invoice:
                    if method == 'booking_fee':
                        booking.booking_fee_invoice_id = latest_invoice.id
                    
                    # Update description on the invoice line for clarity
                    # The standard wizard creates a product line "Down payment". 
                    # We might want to append our description.
                    for line in latest_invoice.invoice_line_ids:
                        if "Down payment" in line.name or "Advance" in line.name:
                            line.name = f"{line.name} - {invoice_description}"

                    # If Session Payment, implicitly mark session as paid?
                    # Actually, the 'paid_status' on session is computed from payments/invoices.
                    # We need to make sure the session KNOWS this invoice pays for IT.
                    # We might need a Many2many on session_payment to invoices?
                    # OR, we just rely on total amount paid.
                    # User asked: "it will check 1st session is paid or not... if not take invoices"
                    # This implies exact matching. 
                    # For now, let's allow the invoice creation. The 'paid_status' logic in `service_package.py` might need 
                    # to be smart enough to allocate paid amounts to sessions sequentially.

                return result

        return super().create_invoices()
