# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError

class MedicalFacility(models.Model):
    _name = 'medical.facility'
    _description = 'Medical Facility Database (Hospitals, Clinics, Health Centers)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'display_name'
    _order = 'name, district, division'

    # Computed display name field
    display_name = fields.Char(string="Display Name", compute='_compute_display_name', store=True)

    # Basic Information from CSV
    facility_id = fields.Char(string="Facility ID", index=True)
    name = fields.Char(string="Facility Name", required=True, index=True)
    name_bangla = fields.Char(string="Name (Bangla)", index=True)
    code = fields.Char(string="Code", index=True)
    email = fields.Char(string="Email")
    agency = fields.Char(string="Agency", index=True)
    facility_type = fields.Char(string="Facility Type", index=True)

    # Location Information
    division = fields.Char(string="Division", required=True, index=True)
    district = fields.Char(string="District", required=True, index=True)
    city_corporation = fields.Char(string="City Corporation")
    upazila = fields.Char(string="Upazila", index=True)
    paurasava = fields.Char(string="Paurasava")
    union = fields.Char(string="Union")

    # Facility Classification
    is_private = fields.Boolean(string="Private Facility", default=False)

    # Enhanced Information (User Requested)
    total_doctors = fields.Integer(string="Total Doctors", default=0, tracking=True)
    total_nurses = fields.Integer(string="Total Nurses", default=0, tracking=True)
    total_employees = fields.Integer(string="Total Employees", default=0, tracking=True)

    # Contact Information (Multiple)
    contact_numbers = fields.Text(string="Contact Numbers", help="Multiple contact numbers separated by commas", tracking=True)
    primary_contact = fields.Char(string="Primary Contact Number", tracking=True)

    # Management Information
    hospital_management_name = fields.Char(string="Hospital Management Name", tracking=True)
    management_contact = fields.Char(string="Management Contact Number", tracking=True)

    # Medicine and Pharmacy Relations (Text fields for now, will be converted to Many2many later)
    mostly_used_medicines_text = fields.Text(
        string="Mostly Used Medicines",
        help="List of mostly used medicines (comma-separated)"
    )

    suggested_pharmacies_text = fields.Text(
        string="Suggested Pharmacy List",
        help="List of suggested pharmacies (comma-separated)"
    )

    # Hospital Pharmacy Details
    has_internal_pharmacy = fields.Boolean(string="Has Internal Pharmacy", default=False)
    internal_pharmacy_details = fields.Text(string="Hospital Pharmacy Details")

    # Doctor Relations
    assigned_doctors = fields.One2many('medical.doctor', 'working_facility_id', string="Assigned Doctors")
    doctor_count = fields.Integer(string="Doctor Count", compute='_compute_doctor_count', store=True)

    # Additional Information
    bed_capacity = fields.Integer(string="Bed Capacity", default=0, tracking=True)
    specialization = fields.Text(string="Specialization/Services", help="List of medical specializations offered", tracking=True)
    established_year = fields.Integer(string="Established Year")
    license_number = fields.Char(string="License Number", tracking=True)
    accreditation = fields.Char(string="Accreditation Status", tracking=True)

    # Operational Status
    operational_status = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('under_construction', 'Under Construction'),
        ('renovation', 'Under Renovation'),
        ('temporary_closed', 'Temporarily Closed')
    ], string="Operational Status", default='active', index=True, tracking=True)

    # Status and Management
    is_active = fields.Boolean(string="Active", default=True)
    active = fields.Boolean(string="Archive", default=True, help="Uncheck to archive this facility record")

    # Additional Information
    notes = fields.Text(string="Notes")
    last_updated = fields.Datetime(string="Last Updated", default=fields.Datetime.now)

    @api.depends('name', 'district', 'division', 'facility_type')
    def _compute_display_name(self):
        """Compute display name"""
        for record in self:
            name_parts = [record.name or '']
            if record.district:
                name_parts.append(f"({record.district})")
            if record.facility_type:
                name_parts.append(f"[{record.facility_type}]")
            record.display_name = " ".join(filter(None, name_parts))

    @api.depends('assigned_doctors')
    def _compute_doctor_count(self):
        """Compute number of assigned doctors"""
        for record in self:
            record.doctor_count = len(record.assigned_doctors)

    def name_get(self):
        result = []
        for record in self:
            name = f"{record.name}"
            if record.district:
                name += f" ({record.district})"
            if record.facility_type:
                name += f" [{record.facility_type}]"
            result.append((record.id, name))
        return result

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search by name, district, type, etc."""
        if args is None:
            args = []

        if name:
            domain = ['|', '|', '|', '|', '|',
                     ('name', operator, name),
                     ('name_bangla', operator, name),
                     ('district', operator, name),
                     ('upazila', operator, name),
                     ('facility_type', operator, name),
                     ('code', operator, name)]
            domain += args
            records = self.search(domain, limit=limit)
            return records.name_get()

        return super().name_search(name=name, args=args, operator=operator, limit=limit)

    # Utility methods for different facility types
    @api.model
    def get_hospitals(self):
        return self.search([('facility_type', 'ilike', 'hospital')])

    @api.model
    def get_clinics(self):
        return self.search([('facility_type', 'ilike', 'clinic')])

    @api.model
    def get_health_centers(self):
        return self.search([('facility_type', 'ilike', 'health center')])

    @api.model
    def get_private_facilities(self):
        return self.search([('is_private', '=', True)])

    @api.model
    def get_government_facilities(self):
        return self.search([('is_private', '=', False)])

    @api.model
    def get_facilities_by_division(self, division):
        return self.search([('division', '=', division)])

    @api.model
    def get_facilities_by_district(self, district):
        return self.search([('district', '=', district)])

    @api.constrains('email')
    def _check_email_format(self):
        """Validate email format"""
        for record in self:
            if record.email and '@' not in record.email:
                raise ValidationError("Invalid email format")

    @api.constrains('established_year')
    def _check_established_year(self):
        """Validate established year"""
        current_year = fields.Date.today().year
        for record in self:
            if record.established_year and (record.established_year < 1800 or record.established_year > current_year):
                raise ValidationError(f"Established year must be between 1800 and {current_year}")