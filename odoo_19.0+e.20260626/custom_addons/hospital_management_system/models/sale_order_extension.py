from odoo import models, fields, api

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    booking_ids = fields.One2many('hospital.service.booking', 'sale_order_id', string="Service Bookings")
    hospital_referral_code_id = fields.Many2one('hospital.referral.code', string="Referral Code", tracking=True)
    referral_code_input = fields.Char(string="Enter Referral Code")
    
    # New Fields for Hospital Management
    hospital_patient_id = fields.Many2one('hospital.patient', string="Hospital Patient", compute='_compute_hospital_patient', store=True, readonly=False)
    patient_id_display = fields.Char(related='hospital_patient_id.patient_id', string="Patient ID")
    
    hospital_department = fields.Selection([
        ('aesthetic', 'Aesthetic'),
        ('face_aesthetic', 'Face Aesthetic'),
        ('skin_aesthetic', 'Skin Aesthetic'),
        ('hair_transplant', 'Hair Transplant'),
        ('hair_aesthetic', 'Hair Aesthetic'),
        ('commission_product', 'Commission Product'),
        ('other', 'Other')
    ], string="Department")
    
    cashier_id = fields.Many2one('hr.employee', string="Cashier")
    service_provider_id = fields.Many2one('hr.employee', string="Provider/Consultant", domain="['|', ('job_title', 'ilike', 'Doctor'), '|', ('job_title', 'ilike', 'Consultant'), ('category_ids.name', 'in', ['Doctor', 'Consultant'])]")
    
    branch_id = fields.Selection([
        ('chittagong', 'Chittagong'),
        ('dhaka', 'Dhaka'),
        ('other', 'Other')
    ], string="Branch", default='chittagong')
    
    session_count = fields.Integer(string="Number of Sessions", compute='_compute_session_count', store=True)

    # Manual Discount on SO (Syncs to Booking)
    hospital_manual_discount_amount = fields.Monetary(string="Manual Discount Amount", currency_field='currency_id', tracking=True)
    hospital_manual_discount_reason = fields.Char(string="Discount Reason", tracking=True)
    hospital_manual_discount_authorized_by = fields.Many2one('res.users', string="Authorized By", tracking=True)
    hospital_manual_discount_applied = fields.Boolean(string="Manual Discount Applied", default=False, tracking=True)

    @api.depends('partner_id')
    def _compute_hospital_patient(self):
        for order in self:
            if order.partner_id:
                patient = self.env['hospital.patient'].search([('partner_id', '=', order.partner_id.id)], limit=1)
                order.hospital_patient_id = patient
            else:
                order.hospital_patient_id = False

    @api.depends('booking_ids', 'booking_ids.sessions_included')
    def _compute_session_count(self):
        for order in self:
            order.session_count = sum(booking.sessions_included for booking in order.booking_ids)

    def write(self, vals):
        res = super().write(vals)
        if 'amount_untaxed' in vals or 'order_line' in vals: 
             self._sync_discounts_to_booking()
        return res

    def _sync_discounts_to_booking(self):
        """Sync total discount amount to linked bookings"""
        for order in self:
             if order.booking_ids:
                 total_discount = 0.0
                 for line in order.order_line:
                      # Skip Manual Discount lines (handled separately)
                      if line.name.startswith("Manual Discount:"):
                          continue
                          
                      if line.price_unit < 0:
                           # Fixed discount line (like Referral Discount or Promo Code reward)
                           # The entire net amount (after any potential % discount on the line itself) is a discount
                           net_amount = line.price_unit * line.product_uom_qty * (1 - (line.discount or 0.0)/100)
                           total_discount += abs(net_amount)
                      elif line.discount:
                           # Positive line with discount
                           # Calculate discount amount from %
                           # Price Unit * Qty * Discount / 100
                           amount_before_discount = line.price_unit * line.product_uom_qty
                           discount_amt = (amount_before_discount * line.discount) / 100
                           total_discount += discount_amt
                 
                 for booking in order.booking_ids:
                      # Avoid infinite loop if booking writes back?
                      # Booking writes shouldn't trigger SO write ideally.
                      booking.sudo().write({'discount_amount': total_discount})
    
    def action_view_service_bookings(self):
        self.ensure_one()
        return {
            'name': 'Service Bookings',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'domain': [('id', 'in', self.booking_ids.ids)],
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_view_patient_details(self):
        self.ensure_one()
        if self.hospital_patient_id:
            return {
                'name': 'Patient Details',
                'type': 'ir.actions.act_window',
                'res_model': 'hospital.patient',
                'res_id': self.hospital_patient_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        elif self.partner_id:
             # Try to find patient again or fallback to partner
             patient = self.env['hospital.patient'].search([('partner_id', '=', self.partner_id.id)], limit=1)
             if patient:
                 return {
                    'name': 'Patient Details',
                    'type': 'ir.actions.act_window',
                    'res_model': 'hospital.patient',
                    'res_id': patient.id,
                    'view_mode': 'form',
                    'target': 'current',
                }
             else:
                 # Open partner form if no patient found? Or show warning?
                 # User request: "it will take me to patient detail page"
                 return {
                     'type': 'ir.actions.client',
                     'tag': 'display_notification',
                     'params': {
                        'title': 'No Patient Record',
                        'message': 'No Hospital Patient record found for this customer.',
                        'type': 'warning',
                     }
                 }

    def action_apply_referral(self):
        """Apply referral code to the Sales Order"""
        self.ensure_one()
        code = self.referral_code_input
        if not code:
            return
        
        # Find referral code
        referral = self.env['hospital.referral.code'].find_by_code(code)
        if not referral:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Invalid Code',
                    'message': f'Referral code "{code}" not found or inactive.',
                    'type': 'danger',
                    'sticky': False,
                }
            }
            
        # Validate
        try:
            # We can pass the first booking's service package if available for specific checks
            service_package = self.booking_ids[:1].service_package_id if self.booking_ids else None
            referral.validate_referral(service_package)
        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Validation Error',
                    'message': str(e),
                    'type': 'danger',
                    'sticky': True,
                }
            }
            
        # Calculate Discount
        # Use total amount for calculation basis
        base_amount = self.amount_untaxed
        discount_amount = referral.calculate_discount(base_amount, service_package)
        
        # Apply as a Discount Line
        # Check if discount line already exists
        discount_product = self.env.ref('hospital_management_system.product_product_appointment_fee', raise_if_not_found=False) 
        # Ideally we should have a specific discount product. For now, assuming we add a negative line.
        # OR use percentage discount on lines if preferred.
        # User requirement: "all record will also store trigger in offerings" 
        
        # Let's create a dedicated service for Referral Discount if it doesn't exist?
        # For simplicity, we create a negative line with the discount amount.
        
        # Remove existing referral discount lines
        self.order_line.filtered(lambda l: l.name.startswith('Referral Discount:')).unlink()
        
        self.env['sale.order.line'].create({
            'order_id': self.id,
            'name': f'Referral Discount: {referral.name}',
            'product_id': self.env['product.product'].search([('name', '=', 'Referral Discount')], limit=1).id or self.booking_ids[:1].service_package_id.product_variant_id.id, # Fallback
            'price_unit': -discount_amount,
            'product_uom_qty': 1.0,
            'tax_id': False, # No tax on discount?
        })
        
        self.hospital_referral_code_id = referral.id
        self.referral_code_input = False # Clear input
        
        # Sync with Booking
        self._sync_referral_to_booking(referral, discount_amount)
        
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_remove_referral(self):
        """Remove applied referral code"""
        self.ensure_one()
        
        # 1. Remove Referral Discount Lines
        self.order_line.filtered(lambda l: l.name.startswith('Referral Discount:')).unlink()
        
        # 2. Clear Fields
        self.hospital_referral_code_id = False
        self.referral_code_input = False
        
        # 3. Sync to Booking (Clear referral info)
        for booking in self.booking_ids:
             booking.sudo().write({
                 'referral_code_id': False,
                 'discount_amount': 0.0,
                 'discount_type': False
             })
             
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def _sync_referral_to_booking(self, referral, discount_amount):
        """Sync referral info back to linked booking"""
        for booking in self.booking_ids:
            booking.sudo().write({
                'referral_code_id': referral.id,
                'discount_amount': discount_amount, # Note: if multiple bookings, logic might need adjustment
                'discount_type': 'referral',
                # 'referrer_reward_amount': ... # Logic triggers on confirmation usually
            })

    def action_apply_manual_discount_so(self):
        """Apply manual discount from SO to linked Booking(s)"""
        self.ensure_one()
        if not self.booking_ids:
             raise models.ValidationError("No Service Booking linked to this Sales Order.")

        if self.hospital_manual_discount_amount < 0:
             raise models.ValidationError("Discount amount cannot be negative.")

        # Sync to bookings
        # Assumption: If multiple bookings, we might split the discount? 
        # For now, to keep strict control, we only allow if 1 booking, or we apply to the first/main one.
        # OR we assume the discount is "Total" and we apply it to the first booking (simplest for now).
        
        target_booking = self.booking_ids[0]
        
        try:
            # Find employee for current user for 'Given By' field
            employee = self.env['hr.employee'].search([('user_id', '=', self.env.user.id)], limit=1)
            
            # write to booking (will trigger validation constraints in booking model)
            target_booking.write({
                'manual_discount_amount': self.hospital_manual_discount_amount,
                'manual_discount_reason': self.hospital_manual_discount_reason,
                'manual_discount_authorized_by': self.hospital_manual_discount_authorized_by.id if self.hospital_manual_discount_authorized_by else False,
                'manual_discount_given_by': employee.id if employee else False,
                'manual_discount_date': fields.Datetime.now()
            })
            
            self.hospital_manual_discount_applied = True
            
            # Update/Create Manual Discount Line
            # We do NOT update the service line price anymore.
            # We create a new line with negative amount.
            
            # 1. Remove existing Manual Discount lines
            self.order_line.filtered(lambda l: l.name.startswith('Manual Discount:')).unlink()
            
            # 2. Add new Manual Discount line (Only if amount > 0)
            if self.hospital_manual_discount_amount > 0:
                discount_product = self.env.ref('hospital_management_system.product_product_appointment_fee', raise_if_not_found=False)
                fallback_product = self.booking_ids[:1].service_package_id.product_variant_id
                
                self.env['sale.order.line'].create({
                    'order_id': self.id,
                    'name': f'Manual Discount: {self.hospital_manual_discount_reason or "Applied"}',
                    'product_id': discount_product.id if discount_product else fallback_product.id,
                    'price_unit': -self.hospital_manual_discount_amount,
                    'product_uom_qty': 1.0,
                    'tax_id': False, # No tax on discount usually
                })
            else:
                 # If amount is 0, we are effectively removing the discount
                 self.hospital_manual_discount_applied = False
                 # Also clear the fields on the booking to reflect removal
                 target_booking.write({
                    'manual_discount_amount': 0.0,
                    'manual_discount_reason': False,
                    'manual_discount_authorized_by': False
                 })

            return {
                'type': 'ir.actions.client',
                'tag': 'reload',
            }

        except Exception as e:
            raise models.ValidationError(f"Failed to apply discount: {str(e)}")

    def action_remove_manual_discount_so(self):
        """Action to remove applied manual discount"""
        self.ensure_one()
        
        # 1. Remove Manual Discount Lines
        self.order_line.filtered(lambda l: l.name.startswith('Manual Discount:')).unlink()
        
        # 2. Reset Fields on SO
        self.hospital_manual_discount_applied = False
        self.hospital_manual_discount_amount = 0.0
        self.hospital_manual_discount_reason = False
        self.hospital_manual_discount_authorized_by = False
        
        # 3. Sync to Booking (Clear manual discount info)
        for booking in self.booking_ids:
             booking.sudo().write({
                'manual_discount_amount': 0.0,
                'manual_discount_reason': False,
                'manual_discount_authorized_by': False,
                'manual_discount_given_by': False,
                'manual_discount_date': False
             })
             
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }



    def action_confirm(self):
        res = super().action_confirm()
        for order in self:
            for booking in order.booking_ids:
                if booking.discount_code_id:
                    # Check if already processed to avoid duplicates
                    existing_usage = self.env['hospital.discount.customer.usage'].search([
                        ('booking_id', '=', booking.id),
                        ('discount_code_id', '=', booking.discount_code_id.id)
                    ], limit=1)
                    
                    if not existing_usage:
                        booking.discount_code_id.process_discount_payment(booking, payment_type='sale_order')
                
                # Process Referral Reward
                # Process Referral Reward
                # Ensure we use SO's referral code if set
                referral = order.hospital_referral_code_id or booking.referral_code_id
                
                if referral:
                    # Check if already processed to avoid duplicates
                    existing_reward = self.env['hospital.referral.reward.history'].search([
                        ('booking_id', '=', booking.id),
                        ('referral_id', '=', referral.id),
                        ('payment_type', '=', 'sale_order')
                    ], limit=1)
                    
                    if not existing_reward:
                        referral.process_referral_reward(booking, payment_type='sale_order')
        return res

    def action_print_service_package_receipt(self):
        """Print Service Package Receipt for all linked bookings (Triplicate)"""
        self.ensure_one()
        if not self.booking_ids:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'No Bookings',
                    'message': 'No Service Bookings linked to this Sales Order.',
                    'type': 'warning',
                    'sticky': False,
                }
            }
        # Try to find the report by XML ID first, then fallback to search
        print(f"DEBUG: Printing Service Receipt for Booking IDs: {self.booking_ids.ids}")
        action = self.env.ref('hospital_management_system.action_report_service_pkt_receipt_triplicate', raise_if_not_found=False)
        print(f"DEBUG: Lookup 1 (Triplicate ID): {action}")
        if not action:
            action = self.env.ref('hospital_management_system.action_report_service_package_receipt_full', raise_if_not_found=False)
            print(f"DEBUG: Lookup 2 (Old Full ID): {action}")
        if not action:
            # Fallback: Search by report name and model
            action = self.env['ir.actions.report'].search([
                ('report_name', '=', 'hospital_management_system.service_package_receipt_full_template'),
                ('model', '=', 'hospital.service.booking'),
                ('report_type', '=', 'qweb-pdf')
            ], limit=1)
            print(f"DEBUG: Lookup 3 (Search): {action}")
            
        if not action:
            print("DEBUG: All lookups failed!")
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Report Not Found',
                    'message': 'The Service Package Receipt report definition could not be found. Please upgrade the module.',
                    'type': 'danger',
                }
            }
        
        print(f"DEBUG: Returning report action for {len(self.booking_ids)} bookings")
        return action.report_action(self.booking_ids)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def write(self, vals):
        res = super().write(vals)
        if 'discount' in vals or 'price_unit' in vals or 'product_uom_qty' in vals:
            for line in self:
                if line.order_id:
                     line.order_id._sync_discounts_to_booking()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines:
             if line.order_id:
                  line.order_id._sync_discounts_to_booking()
        return lines

    def unlink(self):
        orders = self.mapped('order_id')
        res = super().unlink()
        for order in orders:
             order._sync_discounts_to_booking()
        return res
