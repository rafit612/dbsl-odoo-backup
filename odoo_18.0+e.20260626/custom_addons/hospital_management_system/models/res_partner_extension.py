# FILE: models/res_partner_extension.py
# LOCATION: hospital_management_system/models/res_partner_extension.py

from odoo import models, fields, api
from odoo.exceptions import UserError


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Link to Hospital Patient
    patient_id = fields.Many2one('hospital.patient', string='Patient Record', ondelete='set null')

    # Computed fields needed by partner views
    appointment_count = fields.Integer(compute='_compute_hospital_counts')
    medical_history_count = fields.Integer(compute='_compute_hospital_counts')
    hair_assessment_count = fields.Integer(compute='_compute_hospital_counts')
    skin_vital_count = fields.Integer(compute='_compute_hospital_counts')
    fee_total_count = fields.Float(compute='_compute_hospital_counts', string="Total Fee Paid")
    service_booking_count = fields.Integer(compute='_compute_hospital_counts')
    booking_payment_count = fields.Integer(compute='_compute_hospital_counts')
    booking_total_amount = fields.Float(compute='_compute_hospital_counts')
    booking_paid_amount = fields.Float(compute='_compute_hospital_counts')
    booking_remaining_amount = fields.Float(compute='_compute_hospital_counts')
    session_payment_count = fields.Integer(compute='_compute_hospital_counts')
    missed_appointments_count = fields.Integer(compute='_compute_hospital_counts')
    unpaid_sessions_count = fields.Integer(compute='_compute_hospital_counts')
    missed_sessions_count = fields.Integer(compute='_compute_hospital_counts')
    manual_discount_count = fields.Integer(compute='_compute_hospital_counts')
    manual_discount_total_amount = fields.Float(compute='_compute_hospital_counts')
    payment_cancellation_count = fields.Integer(compute='_compute_hospital_counts')
    referral_booking_count = fields.Integer(compute='_compute_hospital_counts')
    referral_total_discount = fields.Float(compute='_compute_hospital_counts')
    discount_code_booking_count = fields.Integer(compute='_compute_hospital_counts')
    discount_code_total_discount = fields.Float(compute='_compute_hospital_counts')
    total_savings_amount = fields.Float(compute='_compute_hospital_counts')
    
    # Smart button styling flags
    has_missed_appointments = fields.Boolean(compute='_compute_hospital_counts')
    has_unpaid_sessions = fields.Boolean(compute='_compute_hospital_counts')
    has_missed_sessions = fields.Boolean(compute='_compute_hospital_counts')

    @api.depends('patient_id')
    def _compute_hospital_counts(self):
        for partner in self:
            if partner.patient_id:
                # Count appointments
                partner.appointment_count = self.env['hospital.appointment'].search_count([
                    ('patient_id', '=', partner.patient_id.id)
                ])

                # Count medical history
                partner.medical_history_count = self.env['hospital.medical.history'].search_count([
                    ('patient_id', '=', partner.patient_id.id)
                ])

                # Count hair transplant assessments
                partner.hair_assessment_count = self.env['hospital.hair.transplant.vital'].search_count([
                    ('patient_id', '=', partner.patient_id.id)
                ])
                
                # Skin vitals count
                partner.skin_vital_count = self.env['hospital.skin.vital'].search_count([
                    ('patient_id', '=', partner.patient_id.id)
                ])

                # Calculate total fee paid for this patient
                appointment_fees = self.env['hospital.appointment.fee'].search([
                    ('patient_id', '=', partner.patient_id.id)
                ])
                partner.fee_total_count = sum(appointment_fees.mapped('amount_paid'))
                
                # Count service bookings
                partner.service_booking_count = self.env['hospital.service.booking'].search_count([
                    ('patient_id', '=', partner.patient_id.id)
                ])
                
                # Booking payments
                booking_payments = self.env['hospital.booking.payment'].search([
                    ('patient_id', '=', partner.patient_id.id)
                ])
                partner.booking_payment_count = len(booking_payments)
                partner.booking_paid_amount = sum(booking_payments.mapped('amount_paid'))
                
                # Service bookings financial summary
                service_bookings = self.env['hospital.service.booking'].search([
                    ('patient_id', '=', partner.patient_id.id)
                ])
                partner.booking_total_amount = sum(service_bookings.mapped('total_amount'))
                partner.booking_remaining_amount = sum(service_bookings.mapped('remaining_amount'))
                
                # Count session payments
                partner.session_payment_count = self.env['hospital.service.session.payment'].search_count([
                    ('patient_id', '=', partner.patient_id.id)
                ])
                
                # Count missed appointments (past due appointments that are not done)
                from datetime import datetime
                current_datetime = datetime.now()
                missed_appointments = self.env['hospital.appointment'].search([
                    ('patient_id', '=', partner.patient_id.id),
                    ('appointment_date', '<', current_datetime),
                    ('state', 'not in', ['done', 'cancelled'])
                ])
                partner.missed_appointments_count = len(missed_appointments)
                partner.has_missed_appointments = len(missed_appointments) > 0
                
                # Count unpaid sessions (sessions where paid_status is False)
                unpaid_sessions = self.env['hospital.service.session.payment'].search([
                    ('patient_id', '=', partner.patient_id.id),
                    ('paid_status', '=', False)
                ])
                partner.unpaid_sessions_count = len(unpaid_sessions)
                partner.has_unpaid_sessions = len(unpaid_sessions) > 0
                
                # Count missed sessions (sessions with past session_date but not completed)
                missed_sessions = self.env['hospital.service.session.payment'].search([
                    ('patient_id', '=', partner.patient_id.id),
                    ('session_date', '<', current_datetime),
                    ('session_status', 'not in', ['completed', 'cancelled'])
                ])
                partner.missed_sessions_count = len(missed_sessions)
                partner.has_missed_sessions = len(missed_sessions) > 0
                
                # Manual discounts
                manual_discount_bookings = service_bookings.filtered(lambda b: b.manual_discount_amount > 0)
                partner.manual_discount_count = len(manual_discount_bookings)
                partner.manual_discount_total_amount = sum(manual_discount_bookings.mapped('manual_discount_amount'))
                
                # Payment cancellations
                partner.payment_cancellation_count = self.env['hospital.payment.cancellation'].search_count([
                    ('patient_id', '=', partner.patient_id.id)
                ])
                
                # Referral bookings
                referral_bookings = service_bookings.filtered(lambda b: b.referral_code_id)
                partner.referral_booking_count = len(referral_bookings)
                partner.referral_total_discount = sum(referral_bookings.mapped('referral_discount_amount'))
                
                # Discount code bookings
                discount_bookings = service_bookings.filtered(lambda b: b.discount_code_id)
                partner.discount_code_booking_count = len(discount_bookings)
                partner.discount_code_total_discount = sum(discount_bookings.mapped('discount_amount'))
                
                # Total savings
                partner.total_savings_amount = (
                    partner.referral_total_discount + 
                    partner.discount_code_total_discount + 
                    partner.manual_discount_total_amount
                )

            else:
                # Set all counts to 0 when no patient is linked
                partner.appointment_count = 0
                partner.medical_history_count = 0
                partner.hair_assessment_count = 0
                partner.skin_vital_count = 0
                partner.fee_total_count = 0.0
                partner.service_booking_count = 0
                partner.booking_payment_count = 0
                partner.booking_total_amount = 0.0
                partner.booking_paid_amount = 0.0
                partner.booking_remaining_amount = 0.0
                partner.session_payment_count = 0
                partner.missed_appointments_count = 0
                partner.unpaid_sessions_count = 0
                partner.missed_sessions_count = 0
                partner.has_missed_appointments = False
                partner.has_unpaid_sessions = False
                partner.has_missed_sessions = False
                partner.manual_discount_count = 0
                partner.manual_discount_total_amount = 0.0
                partner.payment_cancellation_count = 0
                partner.referral_booking_count = 0
                partner.referral_total_discount = 0.0
                partner.discount_code_booking_count = 0
                partner.discount_code_total_discount = 0.0
                partner.total_savings_amount = 0.0

    def _clean_phone_number(self, phone):
        """Clean and validate Bangladesh phone number format"""
        if not phone:
            return ''

        # Remove all non-digit characters
        digits_only = ''.join(filter(str.isdigit, phone))

        # Handle different input formats
        if len(digits_only) == 11 and digits_only.startswith('01'):
            # Already in correct format: 01XXXXXXXXX
            return digits_only
        elif len(digits_only) == 10 and digits_only.startswith('1'):
            # Missing leading 0: 1XXXXXXXXX -> 01XXXXXXXXX
            return '0' + digits_only
        elif len(digits_only) == 13 and digits_only.startswith('880'):
            # International format: 8801XXXXXXXXX -> 01XXXXXXXXX
            return '0' + digits_only[3:]
        elif len(digits_only) == 14 and digits_only.startswith('+880'):
            # International format with +: +8801XXXXXXXXX -> 01XXXXXXXXX
            return '0' + digits_only[4:]
        else:
            # Invalid format - return empty string
            return ''

    # Action methods needed by partner views
    def action_create_patient(self):
        """Create a patient from this contact"""
        if self.patient_id:
            raise UserError(f"This contact is already linked to patient: {self.patient_id.name}")
        
        # Clean phone number
        clean_phone = ''
        if self.phone or self.mobile:
            clean_phone = self._clean_phone_number(self.phone or self.mobile)
            if not clean_phone:
                raise UserError("Please provide a valid Bangladesh mobile number (11 digits starting with 01)")
        
        # Create patient record
        patient_vals = {
            'name': self.name or 'New Patient',
            'contact_number': clean_phone,
            'gender': 'male',  # Default, can be changed later
            'source': 'refer',  # Default source
            'address': self._get_full_address(),
        }
        
        # Add location data if available
        if hasattr(self, 'state_id') and self.state_id:
            # Try to find corresponding Bangladesh division
            division = self.env['bangladesh.division'].search([('name', 'ilike', self.state_id.name)], limit=1)
            if division:
                patient_vals['division_id'] = division.id
                
        if self.city:
            # Try to find corresponding Bangladesh district
            district = self.env['bangladesh.district'].search([('name', 'ilike', self.city)], limit=1)
            if district:
                patient_vals['district_id'] = district.id

        new_patient = self.env['hospital.patient'].create(patient_vals)
        
        # Force recomputation of patient link
        self._compute_patient_link()
        
        return {
            'name': f'Patient Created: {new_patient.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.patient',
            'res_id': new_patient.id,
            'view_mode': 'form',
            'target': 'current',
        }
    
    def action_view_patient(self):
        """View linked patient record"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'Patient: {self.patient_id.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.patient',
            'res_id': self.patient_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_appointments(self):
        """View patient appointments"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Appointments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_medical_history(self):
        """View patient medical history"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Medical History',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.medical.history',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_skin_vitals(self):
        """View patient skin vitals/aesthetic history"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Aesthetic History',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.skin.vital',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_hair_assessments(self):
        """View hair transplant assessments"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Hair Transplant Assessments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.hair.transplant.vital',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_fees(self):
        """View patient fees"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Fees',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.appointment.fee',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_service_bookings(self):
        """View service bookings"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Service Bookings',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_session_payments(self):
        """View session payments"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Session Payments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.session.payment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_missed_appointments(self):
        """View missed appointments"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        from datetime import datetime
        return {
            'name': f'{self.patient_id.name} - Missed Appointments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.patient_id.id),
                ('appointment_date', '<', datetime.now()),
                ('state', 'not in', ['done', 'cancelled'])
            ],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_unpaid_sessions(self):
        """View unpaid sessions"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Unpaid Sessions',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.session.payment',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.patient_id.id),
                ('paid_status', '=', False)
            ],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_missed_sessions(self):
        """View missed sessions"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        from datetime import datetime
        return {
            'name': f'{self.patient_id.name} - Missed Sessions',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.session.payment',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.patient_id.id),
                ('session_date', '<', datetime.now()),
                ('session_status', 'not in', ['completed', 'cancelled'])
            ],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_booking_payments(self):
        """View patient booking payments"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Booking Payments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.booking.payment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
        
    def action_view_booking_fees(self):
        """View booking fees summary"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return self.action_view_booking_payments()  # Redirect to booking payments
    
    def action_view_manual_discounts(self):
        """View manual discounts given to patient"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Manual Discounts',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.patient_id.id),
                ('manual_discount_amount', '>', 0)
            ],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_payment_cancellations(self):
        """View patient payment cancellations"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Payment Cancellations',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.payment.cancellation',
            'view_mode': 'list,form,kanban',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_referral_bookings(self):
        """View referral bookings"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Referral Bookings',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.patient_id.id),
                ('referral_code_id', '!=', False)
            ],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_discount_bookings(self):
        """View discount code bookings"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - Discount Code Usage',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.patient_id.id),
                ('discount_code_id', '!=', False)
            ],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_all_savings(self):
        """View all patient savings and discounts"""
        if not self.patient_id:
            raise UserError("No linked patient record found!")
        
        return {
            'name': f'{self.patient_id.name} - All Savings & Discounts',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.patient_id.id),
                '|', '|',
                ('referral_code_id', '!=', False),
                ('discount_code_id', '!=', False),
                ('manual_discount_amount', '>', 0)
            ],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }

    def _get_full_address(self):
        """Get full formatted address"""
        address_parts = []
        if self.street:
            address_parts.append(self.street)
        if self.street2:
            address_parts.append(self.street2)
        if self.city:
            address_parts.append(self.city)
        if self.state_id:
            address_parts.append(self.state_id.name)
        if self.country_id:
            address_parts.append(self.country_id.name)
        
        return ', '.join(address_parts)