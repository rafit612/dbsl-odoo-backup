from odoo import models, fields, api

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    hospital_session_auto_complete_id = fields.Many2one('hospital.service.session.payment', string="Auto-Complete Session")

    def _action_done(self):
        """Override to trigger session completion if field is set"""
        # Call super first to actually mark picking as done
        res = super(StockPicking, self)._action_done()
        
        # Check if we need to auto-complete a session
        # We iterate because _action_done works on a recordset
        for picking in self:
            if picking.hospital_session_auto_complete_id:
                # Only proceed if state is done (should be after super)
                if picking.state == 'done':
                    session = picking.hospital_session_auto_complete_id
                    if session.exists() and session.session_status != 'completed':
                        session.action_complete_session(trigger_delivery=False)
            
            # If no manual link, check for bulk delivery for a Service Booking
            elif picking.state == 'done' and picking.sale_id:
                # Find bookings related to this Sale Order
                bookings = self.env['hospital.service.booking'].search([
                    ('sale_order_id', '=', picking.sale_id.id),
                    ('manual_state', '!=', 'cancelled')
                ])
                
                for booking in bookings:
                    # Identify the product for this booking
                    # If variant is set on booking (ideal)
                    target_product = booking.service_package_id.product_variant_id
                    
                    # Find Done moves for this product
                    moves = picking.move_ids.filtered(
                        lambda m: m.state == 'done' and (
                            m.product_id == target_product or 
                            m.product_id.product_tmpl_id == booking.service_package_id
                        )
                    )
                    
                    if moves:
                        # Calculate total quantity delivered in this picking
                        qty_delivered = sum(moves.mapped('quantity'))
                        if qty_delivered > 0:
                            booking.complete_next_sessions(qty_delivered)
        
        return res
