# FILE: models/patient.py - Enhanced with mobile search
import re
import logging
from datetime import date, timedelta, datetime
from pytz import timezone, UTC

from odoo import fields, models, api
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class Patient(models.Model):
    _name = 'hospital.patient'
    _description = 'Hospital Management'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'

    appointment_count = fields.Integer(compute='_compute_hospital_counts')
    medical_history_count = fields.Integer(compute='_compute_hospital_counts')
    skin_vital_count = fields.Integer(compute='_compute_hospital_counts')
    hair_assessment_count = fields.Integer(compute='_compute_hospital_counts')
    opportunity_count = fields.Integer(compute='_compute_hospital_counts')
    surgery_schedule_count = fields.Integer(compute='_compute_hospital_counts')
    fee_paid_total = fields.Float(compute='_compute_hospital_counts', string="Total Fee Paid")
    appointment_fee_count = fields.Integer(compute='_compute_hospital_counts')
    service_booking_count = fields.Integer(compute='_compute_hospital_counts')
    session_payment_count = fields.Integer(compute='_compute_hospital_counts')
    sale_order_count = fields.Integer(compute='_compute_hospital_counts', string="Sale Order Count")
    invoice_count = fields.Integer(compute='_compute_hospital_counts', string="Invoice Count")
    delivery_count = fields.Integer(compute='_compute_hospital_counts', string="Deliveries")
    
    # Booking Payment Information
    booking_total_amount = fields.Float(compute='_compute_hospital_counts', string="Total Booking Amount")
    booking_paid_amount = fields.Float(compute='_compute_hospital_counts', string="Total Paid Amount")
    booking_remaining_amount = fields.Float(compute='_compute_hospital_counts', string="Remaining Amount")
    
    # Manual Discount Information
    manual_discount_count = fields.Integer(compute='_compute_hospital_counts', string="Manual Discount Count")
    manual_discount_total_amount = fields.Float(compute='_compute_hospital_counts', string="Total Manual Discount Amount")
    
    # Referral and Discount Code Information
    referral_booking_count = fields.Integer(compute='_compute_hospital_counts', string="Referral Usage Count")
    referral_total_discount = fields.Float(compute='_compute_hospital_counts', string="Total Referral Discount Amount")
    discount_code_booking_count = fields.Integer(compute='_compute_hospital_counts', string="Discount Code Usage Count")
    discount_code_total_discount = fields.Float(compute='_compute_hospital_counts', string="Total Discount Code Discount Amount")
    total_savings_amount = fields.Float(compute='_compute_hospital_counts', string="Total Savings Amount")
    
    # Payment Cancellation Information
    payment_cancellation_count = fields.Integer(compute='_compute_hospital_counts', string="Payment Cancellations")
    
    # Commission Product Sales Information
    commission_sale_count = fields.Integer(compute='_compute_hospital_counts', string="Commission Sales")
    commission_sale_total_amount = fields.Float(compute='_compute_hospital_counts', string="Total Commission Sales Amount")
    
    
    # Contact Integration
    has_contact = fields.Boolean(compute='_compute_contact_info', compute_sudo=True, store=True, string="Has Contact")
    partner_id = fields.Many2one('res.partner', string='Contact Record',
                                compute='_compute_contact_info', compute_sudo=True, store=True)

    patient_id = fields.Char(string="Patient ID", required=True, copy=False, readonly=True, default='New')
    date_of_birth = fields.Date(string='Date of Birth', tracking=True)
    age_in_years = fields.Integer(string='Age (Years)', tracking=True, help="Enter age if date of birth is unknown")
    registration_date = fields.Datetime(string='Registration Date', tracking=True)
    name = fields.Char(string="Name", required=True, tracking=True)

    # Patient Photo
    image = fields.Image(string='Patient Photo', max_width=300, max_height=300, help="Upload patient photo for identification")
    image_medium = fields.Image(string='Patient Photo (Medium)', related='image', max_width=150, max_height=150, store=True)
    image_small = fields.Image(string='Patient Photo (Small)', related='image', max_width=64, max_height=64, store=True)

    division_id = fields.Many2one('bangladesh.division', string="Division", required=True, tracking=True)
    district_id = fields.Many2one('bangladesh.district', string="District/City",
                                  domain="[('division_id', '=', division_id)]", required=True, tracking=True)
    thana_id = fields.Many2one('bangladesh.thana', string="Thana/Upazila",
                               domain="[('district_id', '=', district_id)]", required=True, tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('admitted', 'Admitted'),
        ('discharged', 'Discharged')
    ], string="Status", default='draft', tracking=True)

    gender = fields.Selection([
        ('male', 'Male'),
        ('female', 'Female'),
        ('others', 'Others')
    ], string='Gender', required=True, tracking=True)

    age = fields.Char(string='Age', compute='_compute_age_display')
    contact_number = fields.Char(string="Contact Number", size=11, required=True, tracking=True)
    patient_category = fields.Many2one('res.partner.category', string="Patient Category (Occupation)", 
                                       help="Select patient's occupation/category", required=True, tracking=True)

    blood_group = fields.Selection([
        ('a+', 'A+'),
        ('a-', 'A-'),
        ('b+', 'B+'),
        ('b-', 'B-'),
        ('ab+', 'AB+'),
        ('ab-', 'AB-'),
        ('o+', 'O+'),
        ('o-', 'O-'),
    ], string='Blood Group', tracking=True)

    martial_statu = fields.Selection([
        ('single', 'Single'),
        ('married', 'Married'),
        ('divorce', 'Divorce')
    ], tracking=True)
    address = fields.Text(string="Address", required=True, tracking=True)
    case_description = fields.Text(string='Case Description', tracking=True)

    # New fields for registration source and service
    source = fields.Selection([
        ('facebook', 'Facebook'),
        ('instagram', 'Instagram'),
        ('walking', 'Walking'),
        ('whatsapp', 'WhatsApp'),
        ('refer', 'Refer'),
        ('incoming_call', 'In Coming Call'),
        ('others', 'Others')
    ], string='Source (How did you hear about us)', required=True, tracking=True)

    refer_by = fields.Char(string='Refer By (Name)', tracking=True)
    refer_by_contact = fields.Many2one('res.partner', string='Refer by Contact', 
                                       domain="[('is_company', '=', False)]", tracking=True)
    refer_contact_id = fields.Many2one('res.partner', string='Refer Contact ID', readonly=True)
    register_by = fields.Many2one('res.users', string='Register By (Employee)')

    primary_service_type = fields.Selection([
        ('ht', 'HT'),
        ('aesthetic', 'Aesthetic')
    ], string='Primary Service Type', tracking=True)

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
        ('others', 'Others')
    ], string='Service Name', tracking=True)

    registration_day_label = fields.Char(
        string="Registration Day",
        compute="_compute_registration_day_label",
        store=True
    )

    # ============================================================================
    # ENHANCED SEARCH FUNCTIONALITY FOR APPOINTMENTS
    # ============================================================================

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """
        ENHANCED: Search patients by NAME, MOBILE NUMBER, or PATIENT ID
        MODIFIED: Exclude mobile search when in medical prescription context

        Examples of what users can type in appointment patient field:
        - "John" -> finds all patients named John
        - "01712345678" -> finds patient with this exact mobile (not in prescription)
        - "PAT0001" -> finds patient with this ID
        - "John 0171" -> finds John with mobile containing 0171 (not in prescription)
        """
        if args is None:
            args = []

        # If no search term, return standard search
        if not name:
            return super().name_search(name=name, args=args, operator=operator, limit=limit)

        # Check if this is called from medical prescription context (exclude mobile search)
        exclude_mobile_search = self.env.context.get('exclude_mobile_search', False)

        # Clean the search term
        search_term = name.strip()

        # Build search domain with multiple criteria
        search_domains = []

        # 1. Search by patient name (case-insensitive)
        search_domains.append(('name', 'ilike', search_term))

        # 2. Search by Patient ID
        search_domains.append(('patient_id', 'ilike', search_term))

        # 3. Search by mobile number ONLY if not excluded
        if not exclude_mobile_search:
            # Extract only digits for mobile search
            mobile_digits = ''.join(filter(str.isdigit, search_term))

            if mobile_digits:
                # Search for mobile in different ways
                search_domains.extend([
                    ('contact_number', 'ilike', search_term),  # Original search term
                    ('contact_number', 'ilike', mobile_digits),  # Only digits
                    ('contact_number', '=', mobile_digits),  # Exact match
                ])

                # If it looks like a partial mobile number, add more flexible search
                if len(mobile_digits) >= 4:
                    search_domains.append(('contact_number', 'ilike', f'%{mobile_digits}%'))

        # 4. Combined search for cases like "John 0171" (only if mobile search is allowed)
        if ' ' in search_term and not exclude_mobile_search:
            parts = search_term.split()
            name_part = parts[0]
            mobile_part = ''.join(filter(str.isdigit, ' '.join(parts[1:])))

            if name_part and mobile_part:
                # Search for patients matching both name and mobile parts
                combined_domain = [
                    '&',
                    ('name', 'ilike', name_part),
                    ('contact_number', 'ilike', mobile_part)
                ]
                search_domains.extend(combined_domain)

        # Combine all search criteria with OR
        if len(search_domains) > 1:
            domain = []
            for i in range(len(search_domains) - 1):
                domain.append('|')
            domain.extend(search_domains)
        else:
            domain = search_domains

        # Add any additional domain args
        if args:
            domain = domain + args

        # Execute search
        records = self.search(domain, limit=limit, order='name, contact_number')

        return records.name_get()

    def name_get(self):
        """
        ENHANCED: Display format for patient selection dropdown
        Format:
        - Normal context: "Patient Name (📱 01712345678) [PAT0001]"
        - Medical prescription context: "Patient Name [PAT0001]" (no mobile)

        This helps users easily identify patients while respecting privacy in prescriptions
        """
        result = []
        # Check if this is called from medical prescription context (exclude mobile display)
        exclude_mobile_display = self.env.context.get('exclude_mobile_search', False)

        for record in self:
            # Start with patient name
            display_parts = []

            # Main name
            name = record.name or 'Unnamed Patient'
            display_parts.append(name)

            # Add mobile number ONLY if not in medical prescription context
            if not exclude_mobile_display and record.contact_number:
                display_parts.append(f"(📱 {record.contact_number})")

            # Add patient ID in brackets
            if record.patient_id and record.patient_id != 'New':
                display_parts.append(f"[{record.patient_id}]")

            # Join all parts
            display_name = ' '.join(display_parts)

            result.append((record.id, display_name))

        return result

    @api.model
    def search_read(self, domain=None, fields=None, offset=0, limit=None, order=None):
        """
        Enhanced search_read for better patient search experience
        """
        # If searching by name context, enhance the domain
        if self._context.get('search_by_mobile'):
            mobile = self._context.get('search_by_mobile')
            if domain is None:
                domain = []
            domain.append(('contact_number', 'ilike', mobile))

        return super().search_read(domain=domain, fields=fields, offset=offset, limit=limit, order=order)

    # ============================================================================
    # VALIDATION AND OTHER METHODS (Keep existing ones)
    # ============================================================================

    @api.constrains('contact_number')
    def _validate_contact_number(self):
        """Validate Bangladesh mobile number format (11 digits)"""
        for record in self:
            if record.contact_number:
                contact = record.contact_number.strip()

                # Check if it's exactly 11 digits
                if not re.match(r'^\d{11}$', contact):
                    raise ValidationError(
                        'Contact number must be exactly 11 digits. '
                        'Bangladesh mobile format: 01XXXXXXXXX (11 digits total)'
                    )

                # Check if it starts with valid Bangladesh mobile prefixes
                if not re.match(r'^01[3-9]\d{8}$', contact):
                    raise ValidationError(
                        'Invalid Bangladesh mobile number format. '
                        'Must start with 013, 014, 015, 016, 017, 018, or 019 '
                        'followed by 8 more digits (01XXXXXXXXX)'
                    )

    @api.constrains('date_of_birth')
    def _validate_date_of_birth(self):
        """Validate date of birth - must be in the past (not today or future)"""
        for record in self:
            if record.date_of_birth:
                today = date.today()

                # Check if date is today or in the future
                if record.date_of_birth >= today:
                    raise ValidationError(
                        'Date of birth must be in the past. '
                        'Please enter a date before today.'
                    )

    @api.constrains('age_in_years')
    def _validate_age_in_years(self):
        """Validate age in years - must be positive and reasonable"""
        for record in self:
            if record.age_in_years:
                if record.age_in_years < 0:
                    raise ValidationError('Age cannot be negative.')
                if record.age_in_years > 150:
                    raise ValidationError('Age cannot be more than 150 years.')

    @api.onchange('date_of_birth')
    def _onchange_date_of_birth(self):
        """Clear age_in_years when date_of_birth is set"""
        if self.date_of_birth:
            self.age_in_years = 0

    @api.onchange('age_in_years')
    def _onchange_age_in_years(self):
        """Clear date_of_birth when age_in_years is set"""
        if self.age_in_years and self.age_in_years > 0:
            self.date_of_birth = False

    def write(self, vals):
        """Override write to track photo changes manually"""
        # Track photo changes manually since binary fields don't support tracking
        for record in self:
            if 'image' in vals:
                old_has_photo = bool(record.image)
                new_has_photo = bool(vals['image'])

                # Call parent write first
                result = super(Patient, record).write(vals)

                # Log photo change in chatter
                if not old_has_photo and new_has_photo:
                    record.message_post(
                        body="📷 Patient photo uploaded",
                        message_type='notification'
                    )
                elif old_has_photo and new_has_photo:
                    record.message_post(
                        body="📷 Patient photo updated",
                        message_type='notification'
                    )
                elif old_has_photo and not new_has_photo:
                    record.message_post(
                        body="📷 Patient photo removed",
                        message_type='notification'
                    )

                return result

        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        # Ensure sequence exists first
        sequence = self.env['ir.sequence'].sudo().search([('code', '=', 'hospital.patient')], limit=1)
        if not sequence:
            sequence = self.env['ir.sequence'].sudo().create({
                'name': 'Patient ID',
                'code': 'hospital.patient',
                'prefix': 'AVN',
                'padding': 4,
                'number_next': 1,
                'number_increment': 1,
            })

        # Process each record in vals_list
        for vals in vals_list:
            # Check for duplicate contact number
            contact_number = vals.get('contact_number')
            if contact_number:
                existing_patient = self.env['hospital.patient'].sudo().search([
                    ('contact_number', '=', contact_number)
                ], limit=1)
                if existing_patient:
                    raise ValidationError(
                        f"A patient with contact number {contact_number} already exists: {existing_patient.name}.")

            # Set registration date if not provided
            if not vals.get('registration_date'):
                vals['registration_date'] = fields.Datetime.now()

            # Generate patient ID if it's 'New'
            if vals.get('patient_id', 'New') == 'New':
                vals['patient_id'] = self.env['ir.sequence'].next_by_code('hospital.patient') or 'New'

        # Process refer_by contact creation
        for vals in vals_list:
            if vals.get('source') == 'refer' and vals.get('refer_by'):
                self._create_refer_contact(vals)
        
        # Create the patient records first
        patients = super().create(vals_list)
        
        # Create corresponding res.partner (contact) for each patient
        for patient in patients:
            self._create_patient_contact(patient)
            
        # Send WhatsApp welcome messages for new patients
        for patient in patients:
            self._send_whatsapp_welcome_message(patient)
            
        # Send SMS welcome messages for new patients
        for patient in patients:
            patient._send_registration_sms()
        
        # Log patient registration activities
        for patient in patients:
            self.env['hospital.user.activity.log'].log_activity(
                user_id=self.env.user.id,
                activity_type='registration',
                patient_id=patient.id,
                description=f"New patient registered: {patient.name} (ID: {patient.patient_id})"
            )

        # Log photo upload during registration
        for patient in patients:
            if patient.image:
                patient.message_post(
                    body="📷 Patient photo uploaded during registration",
                    message_type='notification'
                )

        return patients

    def _create_refer_contact(self, vals):
        """Create or find contact for referrer"""
        if vals.get('source') == 'refer':
            # If refer_by_contact is selected, use it
            if vals.get('refer_by_contact'):
                vals['refer_contact_id'] = vals.get('refer_by_contact')
            # If only refer_by (text) is provided, create/find contact
            elif vals.get('refer_by'):
                refer_name = vals.get('refer_by', '').strip()
                if refer_name:
                    # Check if contact already exists
                    existing_contact = self.env['res.partner'].search([
                        ('name', '=', refer_name),
                        ('is_company', '=', False)
                    ], limit=1)
                    
                    if existing_contact:
                        vals['refer_contact_id'] = existing_contact.id
                        vals['refer_by_contact'] = existing_contact.id
                    else:
                        # Create new contact
                        referrer_category = self.env.ref('hospital_management_system.partner_category_referrer', raise_if_not_found=False)
                        contact_vals = {
                            'name': refer_name,
                            'is_company': False,
                            'customer_rank': 1,
                            'supplier_rank': 0,
                            'category_id': [(4, referrer_category.id)] if referrer_category else [],
                            'comment': f'Referrer contact created from patient registration on {fields.Date.today()}'
                        }
                        new_contact = self.env['res.partner'].create(contact_vals)
                        vals['refer_contact_id'] = new_contact.id
                        vals['refer_by_contact'] = new_contact.id

    def _create_patient_contact(self, patient):
        """Create a res.partner contact for the patient"""
        # Check if contact already exists
        existing_contact = self.env['res.partner'].search([
            '|', 
            ('name', '=', patient.name),
            ('phone', '=', patient.contact_number)
        ], limit=1)
        
        if not existing_contact:
            # Get patient category for contact
            patient_category = self.env.ref('hospital_management_system.partner_category_patient', raise_if_not_found=False)
            
            # Create patient contact
            contact_vals = {
                'name': patient.name,
                'phone': patient.contact_number,
                'image_1920': patient.image,  # Copy patient photo to contact
                'is_company': False,
                'customer_rank': 1,
                'supplier_rank': 0,
                'category_id': [(4, patient_category.id)] if patient_category else [],
                'comment': f'Patient contact created automatically from patient registration {patient.patient_id} on {fields.Date.today()}',
                'street': patient.address if hasattr(patient, 'address') else '',
            }
            
            # Add additional info if available
            if hasattr(patient, 'division_id') and patient.division_id:
                contact_vals['state_id'] = patient.division_id.id if hasattr(patient.division_id, 'id') else False
            if hasattr(patient, 'district_id') and patient.district_id:
                contact_vals['city'] = patient.district_id.name if hasattr(patient.district_id, 'name') else ''
                
            self.env['res.partner'].create(contact_vals)

    @api.onchange('refer_by_contact', 'refer_by', 'source')
    def _onchange_refer_by(self):
        """Handle refer_by changes"""
        if self.source == 'refer':
            # If contact is selected, update refer_by text and refer_contact_id
            if self.refer_by_contact:
                self.refer_by = self.refer_by_contact.name
                self.refer_contact_id = self.refer_by_contact.id
                
                # Add referrer category if not already present
                referrer_category = self.env.ref('hospital_management_system.partner_category_referrer', raise_if_not_found=False)
                if referrer_category and referrer_category.id not in self.refer_by_contact.category_id.ids:
                    self.refer_by_contact.category_id = [(4, referrer_category.id)]
            # If only text is provided, clear contact selection
            elif self.refer_by:
                # Look for existing contact with same name
                existing_contact = self.env['res.partner'].search([
                    ('name', '=', self.refer_by.strip()),
                    ('is_company', '=', False)
                ], limit=1)
                if existing_contact:
                    self.refer_by_contact = existing_contact.id
                    self.refer_contact_id = existing_contact.id
                else:
                    self.refer_by_contact = False
                    self.refer_contact_id = False
            else:
                self.refer_by_contact = False
                self.refer_contact_id = False
        else:
            self.refer_by_contact = False
            self.refer_contact_id = False

    def _send_whatsapp_welcome_message(self, patient=None):
        """
        Send simple WhatsApp welcome message to newly registered patient
        Using simplified approach without custom templates
        """
        if patient is None:
            patient = self
            
        try:
            # Get the default WhatsApp service
            whatsapp_service = self.env['hospital.whatsapp.service'].get_default_service()
            
            if whatsapp_service:
                # Use simple SMS method instead of complex template
                success = whatsapp_service.send_simple_sms(patient)
                if success:
                    _logger.info(f"Simple SMS sent successfully to {patient.name}")
                else:
                    _logger.warning(f"Simple SMS failed for {patient.name}")
            else:
                _logger.info("No active WhatsApp service found, skipping welcome message")
                
        except Exception as e:
            # Don't fail patient registration if WhatsApp fails
            _logger.error(f"Failed to send simple SMS to {patient.name}: {str(e)}")

    @api.depends('date_of_birth', 'age_in_years')
    def _compute_age_display(self):
        for record in self:
            # Priority 1: If date of birth is provided, calculate exact age
            if record.date_of_birth:
                today = date.today()
                dob = record.date_of_birth

                if dob <= today:
                    delta_years = today.year - dob.year
                    delta_months = today.month - dob.month
                    delta_days = today.day - dob.day

                    if delta_days < 0:
                        delta_months -= 1
                        prev_month = (today.month - 1) or 12
                        prev_month_year = today.year if today.month != 1 else today.year - 1
                        days_in_prev_month = (
                                date(today.year, today.month, 1) - date(prev_month_year, prev_month, 1)
                        ).days
                        delta_days += days_in_prev_month

                    if delta_months < 0:
                        delta_years -= 1
                        delta_months += 12

                    record.age = f"{delta_years} year(s), {delta_months} month(s), {delta_days} day(s) old"
                else:
                    delta = dob - today
                    record.age = f"Will be born in {delta.days} day(s)"
            # Priority 2: If only age in years is provided, show that
            elif record.age_in_years and record.age_in_years > 0:
                record.age = f"{record.age_in_years} year(s) old (approximate)"
            # Priority 3: Neither is provided
            else:
                record.age = "Age not provided"

    def action_save(self):
        """Save patient record and return to form view"""
        # The record will be automatically saved by Odoo's ORM
        return {
            'type': 'ir.actions.act_window',
            'name': 'Patient Registration',
            'res_model': 'hospital.patient',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def print_patient_id_card(self):
        """Print Patient ID Card - Printer Ready Format"""
        self.ensure_one()
        return self.env.ref('hospital_management_system.action_report_patient_id_card_printer').report_action(self)

    def send_whatsapp_message(self):
        """Manual action to send simple WhatsApp welcome message"""
        self.ensure_one()
        try:
            whatsapp_service = self.env['hospital.whatsapp.service'].get_default_service()
            if whatsapp_service:
                # Use simple SMS instead of complex template message
                success = whatsapp_service.send_simple_sms(self)
                if success:
                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': 'Simple SMS Sent',
                            'message': f'Simple welcome SMS sent successfully to {self.name}',
                            'type': 'success',
                            'sticky': False,
                        }
                    }
                else:
                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': 'Message Failed',
                            'message': f'Failed to send simple SMS to {self.name}. Check logs for details.',
                            'type': 'warning',
                            'sticky': True,
                        }
                    }
            else:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Service Not Configured',
                        'message': 'WhatsApp service is not configured or not active.',
                        'type': 'warning',
                        'sticky': True,
                    }
                }
        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Error',
                    'message': f'Error sending simple SMS: {str(e)}',
                    'type': 'danger',
                    'sticky': True,
                }
            }


    def _compute_hospital_counts(self):
        for patient in self:
            # Count appointments
            patient.appointment_count = self.env['hospital.appointment'].search_count([
                ('patient_id', '=', patient.id)
            ])


            # Count medical history
            patient.medical_history_count = self.env['hospital.medical.history'].search_count([
                ('patient_id', '=', patient.id)
            ])

            # Count skin vitals
            patient.skin_vital_count = self.env['hospital.skin.vital'].search_count([
                ('patient_id', '=', patient.id)
            ])

            # Count hair transplant assessments
            patient.hair_assessment_count = self.env['hospital.hair.transplant.vital'].search_count([
                ('patient_id', '=', patient.id)
            ])

            # Count surgery schedules
            patient.surgery_schedule_count = self.env['hospital.surgery.schedule'].search_count([
                ('patient_id', '=', patient.id)
            ])

            # Count CRM opportunities for this patient
            # First, try to find a res.partner record linked to this patient
            partner_id = self.env['res.partner'].search([
                '|', 
                ('name', '=', patient.name),
                ('phone', '=', patient.contact_number)
            ], limit=1)
            
            if partner_id:
                patient.opportunity_count = self.env['crm.lead'].search_count([
                    ('partner_id', '=', partner_id.id)
                ])
            else:
                patient.opportunity_count = 0
            
            # Count appointment fees and calculate total paid amount
            appointment_fees = self.env['hospital.appointment.fee'].search([
                ('patient_id', '=', patient.id)
            ])
            patient.appointment_fee_count = len(appointment_fees)
            patient.fee_paid_total = sum(appointment_fees.mapped('amount_paid'))
            
            # Count service bookings
            patient.service_booking_count = self.env['hospital.service.booking'].search_count([
                ('patient_id', '=', patient.id)
            ])
            
            # Count session payments
            patient.session_payment_count = self.env['hospital.service.session.payment'].search_count([
                ('patient_id', '=', patient.id)
            ])
            
            # Calculate booking payment totals
            service_bookings = self.env['hospital.service.booking'].search([
                ('patient_id', '=', patient.id)
            ])
            
            # Calculate booking payment totals (excluding session payments - only full package payments)
            booking_payments = self.env['hospital.booking.payment'].search([
                ('patient_id', '=', patient.id),
                ('payment_type', 'in', ['booking_fee', 'advance', 'partial', 'full'])  # Exclude session payments
            ])
            
            # Calculate booking fee totals specifically
            booking_fees = booking_payments.filtered(lambda x: x.payment_type == 'booking_fee')
            
            patient.booking_total_amount = sum(booking_fees.mapped('amount'))  # Sum of booking fees only
            patient.booking_paid_amount = sum(booking_payments.mapped('amount'))  # All booking payment amounts
            patient.booking_remaining_amount = patient.booking_paid_amount - patient.booking_total_amount
            
            # Calculate manual discount statistics
            manual_discount_bookings = service_bookings.filtered(lambda x: x.manual_discount_amount > 0)
            patient.manual_discount_count = len(manual_discount_bookings)
            patient.manual_discount_total_amount = sum(manual_discount_bookings.mapped('manual_discount_amount'))
            
            # Calculate referral usage statistics from Referral Reward History
            referral_rewards = self.env['hospital.referral.reward.history'].search([
                ('booking_id.patient_id', '=', patient.id)
            ])
            patient.referral_booking_count = len(referral_rewards)
            patient.referral_total_discount = sum(referral_rewards.mapped('customer_discount'))
            
            # Calculate discount code usage statistics
            discount_code_bookings = service_bookings.filtered(lambda x: x.discount_code_id)
            patient.discount_code_booking_count = len(discount_code_bookings)
            patient.discount_code_total_discount = sum(discount_code_bookings.mapped('discount_amount'))
            
            # Calculate total savings (referral + discount codes + manual discounts)
            patient.total_savings_amount = (
                patient.referral_total_discount + 
                patient.discount_code_total_discount + 
                patient.manual_discount_total_amount
            )
            
            # Count payment cancellations
            patient.payment_cancellation_count = self.env['hospital.payment.cancellation'].search_count([
                ('patient_id', '=', patient.id)
            ])

            # Count Sales Orders and Invoices via Partner
            if patient.partner_id:
                patient.sale_order_count = self.env['sale.order'].search_count([
                    ('partner_id', '=', patient.partner_id.id)
                ])
                patient.invoice_count = self.env['account.move'].search_count([
                    ('partner_id', '=', patient.partner_id.id),
                    ('move_type', 'in', ['out_invoice', 'out_refund']),
                    ('move_type', 'in', ['out_invoice', 'out_refund']),
                    ('state', '!=', 'cancel')
                ])
                patient.delivery_count = self.env['stock.picking'].search_count([
                    ('partner_id', '=', patient.partner_id.id)
                ])
            else:
                patient.sale_order_count = 0
                patient.invoice_count = 0
                patient.delivery_count = 0


            
            # Count commission product sales
            commission_sales = self.env['hospital.commission.product.sale'].search([
                ('patient_id', '=', patient.id),
                ('customer_type', '=', 'registered')
            ])
            patient.commission_sale_count = len(commission_sales)
            patient.commission_sale_total_amount = sum(commission_sales.mapped('total_amount'))

    def action_view_sale_orders(self):
        self.ensure_one()
        return {
            'name': 'Sales Orders',
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.partner_id.id)],
            'context': {'default_partner_id': self.partner_id.id}
        }

    def action_view_invoices(self):
        self.ensure_one()
        return {
            'name': 'Invoices',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.partner_id.id), ('move_type', 'in', ['out_invoice', 'out_refund'])],
            'context': {'default_partner_id': self.partner_id.id, 'default_move_type': 'out_invoice'}
        }

    def action_view_deliveries(self):
        self.ensure_one()
        return {
            'name': 'Deliveries',
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.partner_id.id)],
            'context': {'default_partner_id': self.partner_id.id}
        }

    @api.depends('contact_number')
    def _compute_contact_info(self):
        """Compute contact integration fields"""
        for patient in self:
            if patient.contact_number:
                partner = self.env['res.partner'].search([
                    ('phone', '=', patient.contact_number)
                ], limit=1)
                if partner:
                    patient.has_contact = True
                    patient.partner_id = partner.id
                else:
                    patient.has_contact = False
                    patient.partner_id = False
            else:
                patient.has_contact = False
                patient.partner_id = False

    # Smart Button Action Methods
    def action_view_appointments(self):
        """View patient appointments"""
        return {
            'name': 'Patient Appointments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.appointment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.id)],
            'context': {'default_patient_id': self.id},
            'target': 'current',
        }


    def action_view_medical_history(self):
        """View patient medical history"""
        return {
            'name': 'Medical Prescription',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.medical.history',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.id)],
            'context': {'default_patient_id': self.id},
            'target': 'current',
        }

    def action_view_skin_vitals(self):
        """View patient skin vitals"""
        return {
            'name': 'Skin Vitals',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.skin.vital',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.id)],
            'context': {'default_patient_id': self.id},
            'target': 'current',
        }

    def action_view_hair_assessments(self):
        """View hair transplant assessments"""
        return {
            'name': 'Hair Transplant Assessments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.hair.transplant.vital',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.id)],
            'context': {'default_patient_id': self.id},
            'target': 'current',
        }

    def action_view_surgery_schedules(self):
        """View patient surgery schedules"""
        return {
            'name': f'{self.name} - Surgery Schedules',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.surgery.schedule',
            'view_mode': 'list,form,calendar,kanban',
            'domain': [('patient_id', '=', self.id)],
            'context': {'default_patient_id': self.id},
            'target': 'current',
        }


    def action_view_opportunities(self):
        """View patient CRM opportunities"""
        # Find the partner linked to this patient
        partner_id = self.env['res.partner'].search([
            '|', 
            ('name', '=', self.name),
            ('phone', '=', self.contact_number)
        ], limit=1)
        
        if not partner_id:
            # Create a partner if doesn't exist
            partner_id = self.env['res.partner'].create({
                'name': self.name,
                'phone': self.contact_number,
                'is_company': False,
                'customer_rank': 1,
            })
        
        return {
            'name': 'CRM Opportunities',
            'type': 'ir.actions.act_window',
            'res_model': 'crm.lead',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', partner_id.id)],
            'context': {
                'default_partner_id': partner_id.id,
                'default_name': f"Consultation - {self.name}",
                'default_description': f"Patient: {self.name}\nPhone: {self.contact_number}\nRegistration: {self.registration_date}",
                'search_default_partner_id': partner_id.id,
            },
            'target': 'current',
        }

    def action_create_opportunity(self):
        """Create new CRM opportunity for this patient"""
        # Find or create partner
        partner_id = self.env['res.partner'].search([
            '|', 
            ('name', '=', self.name),
            ('phone', '=', self.contact_number)
        ], limit=1)
        
        if not partner_id:
            partner_id = self.env['res.partner'].create({
                'name': self.name,
                'phone': self.contact_number,
                'is_company': False,
                'customer_rank': 1,
            })
        
        # Create opportunity
        opportunity_vals = {
            'name': f"Consultation - {self.name}",
            'partner_id': partner_id.id,
            'description': f"""
Patient Information:
- Name: {self.name}
- Phone: {self.contact_number}
- Age: {self.age}
- Gender: {dict(self._fields['gender'].selection).get(self.gender, '')}
- Registration Date: {self.registration_date}
- Patient Category: {self.patient_category.name if self.patient_category else 'Not specified'}

Address: {self.division_id.name if self.division_id else ''}, {self.district_id.name if self.district_id else ''}, {self.thana_id.name if self.thana_id else ''}
            """,
        }
        
        opportunity = self.env['crm.lead'].create(opportunity_vals)
        
        return {
            'name': 'New Opportunity',
            'type': 'ir.actions.act_window',
            'res_model': 'crm.lead',
            'view_mode': 'form',
            'res_id': opportunity.id,
            'target': 'current',
        }
    
    def action_view_appointment_fees(self):
        """View patient appointment fees"""
        return {
            'name': f'{self.name} - Appointment Fees',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.appointment.fee',
            'view_mode': 'list,form,graph,pivot',
            'domain': [('patient_id', '=', self.id)],
            'context': {
                'default_patient_id': self.id,
                'search_default_group_month': 1,  # Auto-group by month
            },
            'target': 'current',
        }
    
    def action_view_service_bookings(self):
        """View patient service bookings"""
        return {
            'name': f'{self.name} - Service Bookings',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form,kanban',
            'domain': [('patient_id', '=', self.id)],
            'context': {
                'default_patient_id': self.id,
            },
            'target': 'current',
        }

    def action_view_manual_discounts(self):
        """View patient manual discounts"""
        return {
            'name': f'{self.name} - Manual Discounts',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.id),
                ('manual_discount_amount', '>', 0)
            ],
            'context': {
                'default_patient_id': self.id,
                'search_default_group_by_authorized_by': 1,
            },
            'target': 'current',
        }
    
    def action_view_booking_payments(self):
        """View patient booking payments overview"""
        return {
            'name': f'{self.name} - Booking Payments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.booking.payment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.id)],
            'context': {
                'default_patient_id': self.id,
            },
            'target': 'current',
        }
    
    def action_view_booking_fees(self):
        """View patient booking fees only"""
        return {
            'name': f'{self.name} - Booking Fees',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.booking.payment',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.id),
                ('payment_type', '=', 'booking_fee')
            ],
            'context': {
                'default_patient_id': self.id,
                'default_payment_type': 'booking_fee',
            },
            'target': 'current',
        }

    def action_view_session_payments(self):
        """View patient session payments"""
        return {
            'name': f'{self.name} - Session Payments',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.session.payment',
            'view_mode': 'list,form',
            'domain': [('patient_id', '=', self.id)],
            'context': {
                'default_patient_id': self.id,
            },
            'target': 'current',
        }
    
    def action_view_referral_bookings(self):
        """View patient referral reward history"""
        return {
            'name': f'{self.name} - Referral Reward History',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.referral.reward.history',
            'view_mode': 'list,form',
            'domain': [
                ('booking_id.patient_id', '=', self.id)
            ],
            'context': {
                'default_patient_id': self.id,
            },
            'target': 'current',
        }
    
    def action_view_discount_bookings(self):
        """View patient bookings that used discount codes"""
        return {
            'name': f'{self.name} - Discount Code Usage',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.id),
                ('discount_code_id', '!=', False)
            ],
            'context': {
                'default_patient_id': self.id,
            },
            'target': 'current',
        }
    
    def action_view_all_savings(self):
        """View all patient bookings that have any kind of discount/savings"""
        return {
            'name': f'{self.name} - All Savings & Discounts',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.service.booking',
            'view_mode': 'list,form',
            'domain': [
                ('patient_id', '=', self.id),
                '|', '|',
                ('referral_code_id', '!=', False),
                ('discount_code_id', '!=', False),
                ('manual_discount_amount', '>', 0)
            ],
            'context': {
                'default_patient_id': self.id,
                'search_default_group_by_discount_type': 1,
            },
            'target': 'current',
        }
    
    def action_view_payment_cancellations(self):
        """View patient payment cancellations"""
        return {
            'name': f'{self.name} - Payment Cancellations',
            'type': 'ir.actions.act_window',
            'res_model': 'hospital.payment.cancellation',
            'view_mode': 'list,form,kanban',
            'domain': [('patient_id', '=', self.id)],
            'context': {
                'default_patient_id': self.id,
                'search_default_group_payment_type': 1,
            },
            'target': 'current',
        }

    def action_view_commission_sales(self):
        """View commission product sales for this patient"""
        action = self.env.ref('hospital_management_system.action_commission_product_sale_all').read()[0]
        action['domain'] = [('patient_id', '=', self.id), ('customer_type', '=', 'registered')]
        action['context'] = {
            'default_patient_id': self.id,
            'default_customer_type': 'registered',
        }
        return action

    def _send_registration_sms(self):
        """Send registration welcome SMS to patient"""
        if not self.contact_number:
            return False
        
        try:
            # Get active SMS service
            sms_service = self.env['hospital.mutho.sms'].get_active_service()
            if not sms_service:
                return False
            
            # Get registration template
            template = self.env['hospital.sms.template'].search([
                ('template_type', '=', 'patient_registration'),
                ('is_active', '=', True)
            ], limit=1)
            
            if not template:
                # Create default template if none exists
                template = self.env['hospital.sms.template'].create({
                    'name': 'Default Patient Registration',
                    'template_type': 'patient_registration',
                    'message_template': 'Welcome to {company_name}! Dear {patient_name}, your registration is successful. Patient ID: {patient_id}. Thank you!',
                    'is_active': True
                })
            
            # Prepare template variables
            template_vars = {
                'patient_name': self.name or 'Patient',
                'patient_id': self.patient_id or '',
                'contact_number': self.contact_number or '',
                'registration_date': self.registration_date.strftime('%d/%m/%Y') if self.registration_date else '',
                'company_name': self.env.company.name or 'Hospital',
                'address': self.address or '',
                'current_date': fields.Date.today().strftime('%d/%m/%Y'),
                'current_time': fields.Datetime.now().strftime('%I:%M %p')
            }
            
            # Format message
            message = template.format_message(**template_vars)
            
            # Send SMS
            result = sms_service.send_sms(self.contact_number, message)
            
            if result['success']:
                # Update SMS log with patient reference
                sms_log = self.env['hospital.sms.log'].search([
                    ('mobile_number', '=', result['mobile']),
                    ('message_body', '=', message)
                ], limit=1)
                if sms_log:
                    sms_log.patient_id = self.id
                
                return True
            else:
                return False
                
        except Exception as e:
            # Log error but don't break patient registration
            import logging
            _logger = logging.getLogger(__name__)
            _logger.error(f"SMS sending failed for patient {self.id}: {str(e)}")
            return False
    
    def action_send_sms_manually(self):
        """Manual action to send SMS to patient"""
        if not self.contact_number:
            raise UserError("Patient mobile number is required to send SMS.")
        
        result = self._send_registration_sms()
        
        if result:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '✅ SMS Sent!',
                    'message': f'SMS sent successfully to {self.name}',
                    'type': 'success'
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ SMS Failed!',
                    'message': 'Failed to send SMS. Please check SMS service configuration.',
                    'type': 'danger'
                }
            }

    # Contact Smart Button Actions
    def action_view_contact(self):
        """View linked contact record"""
        if self.partner_id:
            return {
                'name': f'Contact: {self.name}',
                'type': 'ir.actions.act_window',
                'res_model': 'res.partner',
                'res_id': self.partner_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '⚠️ No Contact Found',
                    'message': 'No contact record found for this patient.',
                    'type': 'warning'
                }
            }

    def action_create_contact(self):
        """Create contact record for patient"""
        if self.has_contact:
            return self.action_view_contact()
        
        # Create new contact
        contact_vals = {
            'name': self.name,
            'phone': self.contact_number,
            'email': self.email_address or False,
            'is_company': False,
            'customer_rank': 1,
            'comment': f'Contact created from patient registration {self.patient_id} on {fields.Date.today()}',
        }
        
        # Add address if available
        if hasattr(self, 'district_id') and self.district_id:
            contact_vals['city'] = self.district_id.name
        if hasattr(self, 'division_id') and self.division_id:
            contact_vals['state_id'] = self.division_id.id if hasattr(self.division_id, 'id') else False
            
        new_contact = self.env['res.partner'].create(contact_vals)
        
        # Refresh computed fields
        self._compute_hospital_counts()
        
        return {
            'name': f'New Contact: {self.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'res_id': new_contact.id,
            'view_mode': 'form',
            'target': 'current',
        }

