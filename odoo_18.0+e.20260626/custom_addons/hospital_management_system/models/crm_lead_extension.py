# FILE: models/crm_lead_extension.py
# LOCATION: hospital_management_system/models/crm_lead_extension.py

from odoo import models, fields, api
from odoo.exceptions import UserError


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    # Link to Hospital Patient
    patient_id = fields.Many2one('hospital.patient', string='Patient Record')

    # Service Information
    service_type = fields.Selection([
        ('ht', 'Hair Transplant'),
        ('skin', 'Skin Treatment'),
        ('aesthetic', 'Aesthetic'),
        ('consultation', 'Consultation')
    ], string='Service Type')

    service_name = fields.Selection([
        ('hair_transplant', 'Hair Transplant'),
        ('laser_hair_removal', 'Laser Hair Removal'),
        ('skin_treatment', 'Skin Treatment'),
        ('botox', 'Botox'),
        ('filler', 'Filler'),
        ('prp', 'PRP'),
        ('mesotherapy', 'Mesotherapy'),
        ('chemical_peel', 'Chemical Peel'),
        ('microneedling', 'Microneedling'),
        ('body_contouring', 'Body Contouring'),
        ('consultation', 'Consultation'),
        ('others', 'Others')
    ], string='Service Name')

    # Bangladesh Location Fields for Address
    bangladesh_division_id = fields.Many2one('bangladesh.division', string="Division")
    bangladesh_district_id = fields.Many2one('bangladesh.district', string="District/City",
                                           domain="[('division_id', '=', bangladesh_division_id)]")
    bangladesh_thana_id = fields.Many2one('bangladesh.thana', string="Thana/Upazila",
                                        domain="[('district_id', '=', bangladesh_district_id)]")
    
    # Additional Address Fields
    detailed_address = fields.Text(string="Detailed Address", help="House/Flat, Road, Area details")
    
    # Contact Information
    patient_gender = fields.Selection([
        ('male', 'Male'),
        ('female', 'Female'),
        ('others', 'Others')
    ], string='Gender')
    
    patient_age = fields.Char(string='Age')
    patient_occupation = fields.Many2one('res.partner.category', 
                                       string="Occupation/Category", 
                                       domain="[('name', '!=', 'Supplier'), ('name', '!=', 'Customer')]",
                                       help="Patient's occupation or category")

    # Smart Button Counts
    appointment_count = fields.Integer(compute='_compute_hospital_counts')
    medical_history_count = fields.Integer(compute='_compute_hospital_counts')
    hair_assessment_count = fields.Integer(compute='_compute_hospital_counts')
    fee_total_count = fields.Float(compute='_compute_hospital_counts', string="Total Fee Paid")
    service_booking_count = fields.Integer(compute='_compute_hospital_counts')
    session_payment_count = fields.Integer(compute='_compute_hospital_counts')
    surgery_schedule_count = fields.Integer(compute='_compute_hospital_counts')
    missed_appointments_count = fields.Integer(compute='_compute_hospital_counts')
    unpaid_sessions_count = fields.Integer(compute='_compute_hospital_counts')
    missed_sessions_count = fields.Integer(compute='_compute_hospital_counts')
    
    # Smart button styling flags
    has_missed_appointments = fields.Boolean(compute='_compute_hospital_counts')
    has_unpaid_sessions = fields.Boolean(compute='_compute_hospital_counts')
    has_missed_sessions = fields.Boolean(compute='_compute_hospital_counts')

    @api.depends('patient_id')
    def _compute_hospital_counts(self):
        for lead in self:
            if lead.patient_id:
                # Count appointments
                lead.appointment_count = self.env['hospital.appointment'].search_count([
                    ('patient_id', '=', lead.patient_id.id)
                ])

                # Count medical history
                lead.medical_history_count = self.env['hospital.medical.history'].search_count([
                    ('patient_id', '=', lead.patient_id.id)
                ])


                # Count hair transplant assessments separately
                lead.hair_assessment_count = self.env['hospital.hair.transplant.vital'].search_count([
                    ('patient_id', '=', lead.patient_id.id)
                ])

                # Count surgery schedules
                lead.surgery_schedule_count = self.env['hospital.surgery.schedule'].search_count([
                    ('patient_id', '=', lead.patient_id.id)
                ])

                # Calculate total fee paid for this patient
                appointment_fees = self.env['hospital.appointment.fee'].search([
                    ('patient_id', '=', lead.patient_id.id)
                ])
                lead.fee_total_count = sum(appointment_fees.mapped('amount_paid'))
                
                # Count service bookings
                lead.service_booking_count = self.env['hospital.service.booking'].search_count([
                    ('patient_id', '=', lead.patient_id.id)
                ])
                
                # Count session payments
                lead.session_payment_count = self.env['hospital.service.session.payment'].search_count([
                    ('patient_id', '=', lead.patient_id.id)
                ])
                
                # Count missed appointments (past due appointments that are not done)
                from datetime import datetime
                current_datetime = datetime.now()
                missed_appointments = self.env['hospital.appointment'].search([
                    ('patient_id', '=', lead.patient_id.id),
                    ('appointment_date', '<', current_datetime),
                    ('state', 'not in', ['done', 'cancelled'])
                ])
                lead.missed_appointments_count = len(missed_appointments)
                lead.has_missed_appointments = len(missed_appointments) > 0
                
                # Count unpaid sessions (sessions where paid_status is False)
                unpaid_sessions = self.env['hospital.service.session.payment'].search([
                    ('patient_id', '=', lead.patient_id.id),
                    ('paid_status', '=', False)
                ])
                lead.unpaid_sessions_count = len(unpaid_sessions)
                lead.has_unpaid_sessions = len(unpaid_sessions) > 0
                
                # Count missed sessions (sessions with past session_date but not completed)
                missed_sessions = self.env['hospital.service.session.payment'].search([
                    ('patient_id', '=', lead.patient_id.id),
                    ('session_date', '<', current_datetime),
                    ('session_status', 'not in', ['completed', 'cancelled'])
                ])
                lead.missed_sessions_count = len(missed_sessions)
                lead.has_missed_sessions = len(missed_sessions) > 0

            else:
                lead.appointment_count = 0
                lead.medical_history_count = 0
                lead.hair_assessment_count = 0
                lead.fee_total_count = 0.0
                lead.service_booking_count = 0
                lead.session_payment_count = 0
                lead.surgery_schedule_count = 0
                lead.missed_appointments_count = 0
                lead.unpaid_sessions_count = 0
                lead.missed_sessions_count = 0
                lead.has_missed_appointments = False
                lead.has_unpaid_sessions = False
                lead.has_missed_sessions = False
    
    # Location field onchange methods
    @api.onchange('bangladesh_division_id')
    def _onchange_bangladesh_division(self):
        """Clear dependent fields when division changes"""
        if self.bangladesh_division_id:
            self.bangladesh_district_id = False
            self.bangladesh_thana_id = False
        return {
            'domain': {
                'bangladesh_district_id': [('division_id', '=', self.bangladesh_division_id.id)] if self.bangladesh_division_id else []
            }
        }
    
    @api.onchange('bangladesh_district_id') 
    def _onchange_bangladesh_district(self):
        """Clear thana when district changes"""
        if self.bangladesh_district_id:
            self.bangladesh_thana_id = False
        return {
            'domain': {
                'bangladesh_thana_id': [('district_id', '=', self.bangladesh_district_id.id)] if self.bangladesh_district_id else []
            }
        }

    # Smart Button Actions
    def action_create_patient(self):
        """Create a new patient from CRM lead"""
        # Force refresh the record to avoid cache issues
        self.env.cr.commit()
        fresh_record = self.browse(self.id)

        if fresh_record.patient_id:
            raise UserError("Patient already exists for this lead!")

        # Validate required fields first
        if not fresh_record.partner_name and not fresh_record.contact_name:
            raise UserError(
                "Cannot create patient: Missing patient name!\n\n"
                "Please update the opportunity with:\n"
                "• Customer name, or\n"
                "• Contact name\n\n"
                "Then try creating the patient again."
            )

        # Clean and validate phone number
        phone = fresh_record.phone or fresh_record.mobile or ''
        clean_phone = self._clean_phone_number(phone)

        # If we have a phone but couldn't clean it, show helpful error
        if phone and not clean_phone:
            raise UserError(
                f"Invalid phone number format: '{phone}'\n\n"
                "Please update the phone number in CRM to Bangladesh format:\n"
                "• 01XXXXXXXXX (11 digits)\n"
                "• +8801XXXXXXXXX (international)\n"
                "• 8801XXXXXXXXX (without +)\n\n"
                "Or leave phone empty to create patient without phone number."
            )

        # Get patient name - ensure it's not empty
        patient_name = fresh_record.partner_name or fresh_record.contact_name
        if not patient_name or not patient_name.strip():
            raise UserError(
                "Cannot create patient: Patient name is empty!\n\n"
                "Please refresh the page and try again, or\n"
                "go back to the pipeline and reopen this opportunity."
            )

        # Use CRM location data if available, otherwise use defaults
        division_id = fresh_record.bangladesh_division_id.id if fresh_record.bangladesh_division_id else None
        district_id = fresh_record.bangladesh_district_id.id if fresh_record.bangladesh_district_id else None
        thana_id = fresh_record.bangladesh_thana_id.id if fresh_record.bangladesh_thana_id else None
        
        # If no CRM location data, use Dhaka as default
        if not division_id:
            default_division = self.env['bangladesh.division'].search([('name', 'ilike', 'dhaka')], limit=1)
            if not default_division:
                default_division = self.env['bangladesh.division'].search([], limit=1)
            division_id = default_division.id if default_division else None
        
        if not district_id and division_id:
            default_district = self.env['bangladesh.district'].search([
                ('division_id', '=', division_id),
                ('name', 'ilike', 'dhaka')
            ], limit=1)
            if not default_district:
                default_district = self.env['bangladesh.district'].search([
                    ('division_id', '=', division_id)
                ], limit=1)
            district_id = default_district.id if default_district else None
        
        if not thana_id and district_id:
            default_thana = self.env['bangladesh.thana'].search([
                ('district_id', '=', district_id)
            ], limit=1)
            thana_id = default_thana.id if default_thana else None

        # Get patient category from CRM or use default
        patient_category_id = fresh_record.patient_occupation.id if fresh_record.patient_occupation else None
        if not patient_category_id:
            default_category = self.env['res.partner.category'].search([
                ('name', 'ilike', 'patient')
            ], limit=1)
            if not default_category:
                default_category = self.env['res.partner.category'].search([], limit=1)
            patient_category_id = default_category.id if default_category else None

        # Build comprehensive address from CRM fields
        address_parts = []
        if fresh_record.detailed_address:
            address_parts.append(fresh_record.detailed_address.strip())
        if fresh_record.street:
            address_parts.append(fresh_record.street.strip())
        if fresh_record.street2:
            address_parts.append(fresh_record.street2.strip())
        if fresh_record.city:
            address_parts.append(fresh_record.city.strip())
        
        full_address = ', '.join(filter(None, address_parts)) or 'Address to be updated'

        # Prepare patient data from lead with CRM data prioritized
        patient_data = {
            'name': patient_name.strip(),
            'address': full_address,
            'source': 'refer',  # FIXED: Use valid source value
            'refer_by': f"CRM Lead: {fresh_record.name or 'Unknown Lead'}",  # Add reference to lead
            'primary_service_type': 'ht' if fresh_record.service_type == 'ht' else 'aesthetic',
            'service_name': fresh_record.service_name,
            'register_by': self.env.user.id,
            
            # Required fields - use CRM data if available, otherwise defaults
            'division_id': division_id,
            'district_id': district_id,
            'thana_id': thana_id,
            'gender': fresh_record.patient_gender or 'others',  # Use CRM gender or default
            'patient_category': patient_category_id,
            'contact_number': clean_phone or '00000000000',  # Temp phone if none provided
        }

        # Remove empty values to avoid issues
        patient_data = {k: v for k, v in patient_data.items() if v}

        # Double-check name field before creating
        if not patient_data.get('name'):
            raise UserError(
                "Critical Error: Patient name became empty during processing!\n\n"
                "Please:\n"
                "1. Go back to CRM pipeline\n"
                "2. Reopen this opportunity\n"
                "3. Ensure Customer/Contact name is filled\n"
                "4. Try again"
            )

        try:
            # Create patient with defaults
            patient = self.env['hospital.patient'].create(patient_data)

            # Link patient to lead with fresh record
            fresh_record.patient_id = patient.id

            # Commit the transaction
            self.env.cr.commit()

            # Open patient form directly for completion
            return {
                'name': 'Complete Patient Registration (Created from CRM)',
                'type': 'ir.actions.act_window',
                'res_model': 'hospital.patient',
                'res_id': patient.id,
                'view_mode': 'form',
                'target': 'current',
                'context': {
                    'from_crm': True,
                    'default_message': 'Patient created from CRM. Please update all required fields with correct information.'
                }
            }

        except Exception as e:
            # If creation fails, show error and don't link
            raise UserError(
                f"Failed to create patient: {str(e)}\n\n"
                "Please check all fields and try again.\n"
                "If the problem persists, go back to the pipeline and reopen this opportunity."
            )

    def action_view_patient(self):
        """View linked patient record"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': 'Patient Record',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.patient',
            'res_id': self.patient_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_appointments(self):
        """View patient appointments"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': 'Patient Appointments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
                'default_service_type': self.service_type,
                'default_service_name': self.service_name,
            },
            'target': 'current',
        }

    def action_view_medical_history(self):
        """View patient medical history"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': 'Medical Prescription',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.medical.history',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }


    def action_view_hair_assessments(self):
        """View patient hair transplant assessments"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': 'Hair Transplant Assessments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.hair.transplant.vital',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }

    def action_view_fees(self):
        """View patient appointment fees"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': f'{self.patient_id.name} - Appointment Fees',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.appointment.fee',
            'view_mode': 'list,form,graph,pivot',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
                'search_default_group_month': 1,
            },
            'target': 'current',
        }

    def action_view_ht_assessment(self):
        """Create/View Hair Transplant Assessment"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': 'Hair Transplant Assessment',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.hair.transplant.vital',
            'view_mode': 'form',
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }

    def action_view_skin_assessment(self):
        """Create/View Skin Assessment"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': 'Skin Assessment',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.skin.vital',
            'view_mode': 'form',
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }
    
    def action_view_service_bookings(self):
        """View patient service bookings"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': f'{self.patient_id.name} - Service Bookings',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form,kanban',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
            },
            'target': 'current',
        }
    
    def action_create_service_booking(self):
        """Create a new service booking for this patient"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': f'New Service Booking - {self.patient_id.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'form',
            'context': {
                'default_patient_id': self.patient_id.id,
                'default_service_type': self.service_type,
                'default_service_name': self.service_name,
            },
            'target': 'current',
        }
    
    def action_view_session_payments(self):
        """View patient session payments"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': f'{self.patient_id.name} - Session Payments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.session.payment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
            },
            'target': 'current',
        }
    
    def action_view_missed_appointments(self):
        """View missed appointments for this patient"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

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
            'context': {
                'default_patient_id': self.patient_id.id,
            },
            'target': 'current',
        }
    
    def action_view_unpaid_sessions(self):
        """View unpaid session payments"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        return {
            'name': f'{self.patient_id.name} - Unpaid Sessions',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.session.payment',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.patient_id.id),
                ('paid_status', '=', False)
            ],
            'context': {
                'default_patient_id': self.patient_id.id,
            },
            'target': 'current',
        }
    
    def action_view_missed_sessions(self):
        """View missed session payments"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")

        from datetime import datetime
        return {
            'name': f'{self.patient_id.name} - Missed Sessions',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.session.payment',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.patient_id.id),
                ('session_date', '<', datetime.now().date()),
                ('completion_status', '!=', True)
            ],
            'context': {
                'default_patient_id': self.patient_id.id,
            },
            'target': 'current',
        }

    def action_view_surgery_schedules(self):
        """View patient surgery schedules"""
        if not self.patient_id:
            raise UserError("No patient linked to this lead!")
        return {
            'name': f'{self.patient_id.name} - Surgery Schedules',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.surgery.schedule',
            'view_mode': 'list,form,calendar,kanban',
            'domain': [('patient_id', '=', self.patient_id.id)],
            'context': {'default_patient_id': self.patient_id.id},
            'target': 'current',
        }

    # Auto-link patient if phone/email matches
    @api.model_create_multi
    def create(self, vals_list):
        leads = super().create(vals_list)
        for lead in leads:
            # Try to find existing patient by phone
            if lead.phone or lead.mobile:
                phone = lead.phone or lead.mobile
                clean_phone = lead._clean_phone_number(phone)
                if clean_phone:
                    existing_patient = self.env['hospital.patient'].search([
                        ('contact_number', '=', clean_phone)
                    ], limit=1)
                    if existing_patient:
                        lead.patient_id = existing_patient.id
        return leads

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