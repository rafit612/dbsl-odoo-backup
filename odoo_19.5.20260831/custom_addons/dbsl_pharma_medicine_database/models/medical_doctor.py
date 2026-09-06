# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError

class MedicalDoctor(models.Model):
    _name = 'medical.doctor'
    _description = 'Medical Doctor Database (Comprehensive Doctor Information)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'display_name'
    _order = 'name, designation, working_facility_id'

    # Computed display name field
    display_name = fields.Char(string="Display Name", compute='_compute_display_name', store=True)

    # Basic Information
    name = fields.Char(string="Doctor Name", required=True, index=True, tracking=True)
    name_bangla = fields.Char(string="Name (Bangla)")
    designation = fields.Char(string="Designation", required=True, index=True, tracking=True)
    bmdc_reg_no = fields.Char(string="BMDC Registration Number", index=True, tracking=True)

    # Professional Information
    specialization = fields.Char(string="Specialization", index=True, tracking=True)
    qualification = fields.Text(string="Educational Qualification", tracking=True)
    experience_years = fields.Integer(string="Years of Experience", default=0, tracking=True)

    # Working Place Information
    working_facility_id = fields.Many2one('medical.facility', string="Working Facility", index=True, tracking=True)
    chamber_address = fields.Text(string="Chamber Address", tracking=True)
    hospital_address = fields.Text(string="Hospital Address")

    # Multiple Working Places
    working_places = fields.Text(string="All Working Places",
                                help="List all places where doctor works (chambers, hospitals, clinics)", tracking=True)

    # Contact Information
    phone = fields.Char(string="Phone Number", tracking=True)
    mobile = fields.Char(string="Mobile Number", tracking=True)
    email = fields.Char(string="Email Address", tracking=True)
    alternative_contact = fields.Char(string="Alternative Contact")

    # Appointment & Financial Information
    average_appointment_fee = fields.Float(string="Average Appointment Fee", default=0.0, tracking=True)
    chamber_fee = fields.Float(string="Chamber Consultation Fee", default=0.0, tracking=True)
    hospital_fee = fields.Float(string="Hospital Consultation Fee", default=0.0, tracking=True)
    home_visit_fee = fields.Float(string="Home Visit Fee", default=0.0, tracking=True)

    # Income Tracking
    total_income = fields.Float(string="Total Income", default=0.0, help="Monthly/Annual income estimation", tracking=True)
    income_period = fields.Selection([
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('annually', 'Annually')
    ], string="Income Period", default='monthly', tracking=True)

    # Appointment Schedule
    appointment_days = fields.Text(string="Appointment Days",
                                  help="Days available for appointment (e.g., Sat-Thu)")
    appointment_time = fields.Text(string="Appointment Time",
                                  help="Time slots for appointments")

    # Top Referrals and Preferences (Text fields for now, will be converted to Many2many later)
    top_refer_medicines_text = fields.Text(
        string="Top Referred Medicines",
        help="Most frequently prescribed medicines (comma-separated)"
    )

    top_refer_hospitals_text = fields.Text(
        string="Top Referred Hospitals",
        help="Hospitals most frequently referred to (comma-separated)"
    )

    top_refer_pharmacies_text = fields.Text(
        string="Top Referred Retail Pharmacies",
        help="Pharmacies most frequently recommended (comma-separated)"
    )

    # Patient Statistics
    total_patients_monthly = fields.Integer(string="Monthly Patients", default=0)
    total_patients_weekly = fields.Integer(string="Weekly Patients", default=0)

    # Professional Status
    practice_status = fields.Selection([
        ('active', 'Active Practice'),
        ('inactive', 'Inactive'),
        ('retired', 'Retired'),
        ('abroad', 'Practicing Abroad'),
        ('suspended', 'License Suspended')
    ], string="Practice Status", default='active', index=True, tracking=True)

    # Chamber Information
    has_chamber = fields.Boolean(string="Has Private Chamber", default=False)
    chamber_name = fields.Char(string="Chamber Name")
    chamber_phone = fields.Char(string="Chamber Phone")

    # Hospital Affiliation
    hospital_affiliation = fields.Text(string="Hospital Affiliations",
                                      help="List of hospitals where doctor is affiliated")

    # Additional Professional Info
    medical_license_no = fields.Char(string="Medical License Number")
    license_expiry_date = fields.Date(string="License Expiry Date")

    # Personal Information
    date_of_birth = fields.Date(string="Date of Birth")
    gender = fields.Selection([
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other')
    ], string="Gender")

    blood_group = fields.Selection([
        ('A+', 'A+'), ('A-', 'A-'),
        ('B+', 'B+'), ('B-', 'B-'),
        ('AB+', 'AB+'), ('AB-', 'AB-'),
        ('O+', 'O+'), ('O-', 'O-')
    ], string="Blood Group")

    # Emergency Contact
    emergency_contact_name = fields.Char(string="Emergency Contact Name")
    emergency_contact_phone = fields.Char(string="Emergency Contact Phone")
    emergency_contact_relation = fields.Char(string="Emergency Contact Relation")

    # Professional Development
    training_courses = fields.Text(string="Training Courses & Certifications")
    conferences_attended = fields.Text(string="Conferences & Seminars Attended")
    research_publications = fields.Text(string="Research Publications")

    # Ratings and Reviews
    average_rating = fields.Float(string="Average Rating", default=0.0)
    total_reviews = fields.Integer(string="Total Reviews", default=0)

    # Status and Management
    is_active = fields.Boolean(string="Active", default=True)
    active = fields.Boolean(string="Archive", default=True, help="Uncheck to archive this doctor record")

    # Additional Information
    notes = fields.Text(string="Notes")
    last_updated = fields.Datetime(string="Last Updated", default=fields.Datetime.now)

    # Computed Fields
    age = fields.Integer(string="Age", compute='_compute_age', store=True)

    @api.depends('name', 'designation', 'specialization', 'working_facility_id')
    def _compute_display_name(self):
        """Compute display name"""
        for record in self:
            name_parts = [record.name or '']
            if record.designation:
                name_parts.append(f"- {record.designation}")
            if record.specialization:
                name_parts.append(f"({record.specialization})")
            if record.working_facility_id:
                name_parts.append(f"@ {record.working_facility_id.name}")
            record.display_name = " ".join(filter(None, name_parts))

    @api.depends('date_of_birth')
    def _compute_age(self):
        """Compute age from date of birth"""
        today = fields.Date.today()
        for record in self:
            if record.date_of_birth:
                age = today.year - record.date_of_birth.year
                if today.month < record.date_of_birth.month or \
                   (today.month == record.date_of_birth.month and today.day < record.date_of_birth.day):
                    age -= 1
                record.age = age
            else:
                record.age = 0


    def name_get(self):
        result = []
        for record in self:
            name = f"{record.name}"
            if record.designation:
                name += f" - {record.designation}"
            if record.specialization:
                name += f" ({record.specialization})"
            result.append((record.id, name))
        return result

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search by name, designation, specialization, etc."""
        if args is None:
            args = []

        if name:
            domain = ['|', '|', '|', '|', '|',
                     ('name', operator, name),
                     ('name_bangla', operator, name),
                     ('designation', operator, name),
                     ('specialization', operator, name),
                     ('bmdc_reg_no', operator, name),
                     ('medical_license_no', operator, name)]
            domain += args
            records = self.search(domain, limit=limit)
            return records.name_get()

        return super().name_search(name=name, args=args, operator=operator, limit=limit)

    # Utility methods for different doctor categories
    @api.model
    def get_active_doctors(self):
        return self.search([('practice_status', '=', 'active')])

    @api.model
    def get_doctors_by_specialization(self, specialization):
        return self.search([('specialization', 'ilike', specialization)])

    @api.model
    def get_doctors_by_facility(self, facility_id):
        return self.search([('working_facility_id', '=', facility_id)])

    @api.model
    def get_doctors_with_chamber(self):
        return self.search([('has_chamber', '=', True)])

    @api.model
    def get_top_rated_doctors(self, min_rating=4.0):
        return self.search([('average_rating', '>=', min_rating)])

    @api.constrains('email')
    def _check_email_format(self):
        """Validate email format"""
        for record in self:
            if record.email and '@' not in record.email:
                raise ValidationError("Invalid email format")

    @api.constrains('average_appointment_fee', 'chamber_fee', 'hospital_fee')
    def _check_fees(self):
        """Validate fee amounts"""
        for record in self:
            if record.average_appointment_fee < 0:
                raise ValidationError("Appointment fee cannot be negative")
            if record.chamber_fee < 0:
                raise ValidationError("Chamber fee cannot be negative")
            if record.hospital_fee < 0:
                raise ValidationError("Hospital fee cannot be negative")

    @api.constrains('experience_years')
    def _check_experience_years(self):
        """Validate experience years"""
        for record in self:
            if record.experience_years < 0 or record.experience_years > 70:
                raise ValidationError("Experience years must be between 0 and 70")

    @api.constrains('average_rating')
    def _check_rating(self):
        """Validate rating"""
        for record in self:
            if record.average_rating < 0 or record.average_rating > 5:
                raise ValidationError("Rating must be between 0 and 5")