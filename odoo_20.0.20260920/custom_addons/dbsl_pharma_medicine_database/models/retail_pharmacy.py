# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError
from datetime import date, timedelta


class RetailPharmacy(models.Model):
    _name = 'retail.pharmacy'
    _description = 'Retail Pharmacy Database (All Types)'
    _rec_name = 'display_name'
    _order = 'pharmacy_name, district, pharmacy_type'

    # Computed display name field
    display_name = fields.Char(string="Display Name", compute='_compute_display_name', store=True)

    # Basic Information
    sl = fields.Char(string="SL No", index=True)
    district = fields.Char(string="District", required=True, index=True)
    upazila = fields.Char(string="Upazila", index=True)
    pharmacy_name = fields.Char(string="Pharmacy Name", required=True, index=True)

    # License Information
    license_no = fields.Char(string="License No", index=True)
    new_license = fields.Char(string="New License", index=True)
    date_of_renewal = fields.Date(string="Date of Renewal")
    valid_upto = fields.Date(string="Valid Up To")

    # Pharmacy Type
    pharmacy_type = fields.Selection([
        ('ayurvedic', 'Ayurvedic'),
        ('herbal', 'Herbal'),
        ('homeopathic', 'Homeopathic'),
        ('unani', 'Unani'),
        ('wholesale', 'Wholesale')
    ], string="Pharmacy Type", required=True, default='ayurvedic', index=True)

    # Professional Information
    doctor_name = fields.Char(string="Doctor/Hakim/Kabiraj Name", index=True,
                             help="Name of the practicing doctor, hakim, or kabiraj")
    proprietor_name = fields.Char(string="Proprietor Name", index=True,
                                 help="Name of the pharmacy proprietor/owner")

    # Contact Information
    address = fields.Text(string="Address", help="Complete address of the pharmacy")
    phone = fields.Char(string="Phone Number", help="Contact phone number")
    national_id = fields.Char(string="National ID", help="National ID of proprietor/doctor")

    # Registration Information
    reg_no = fields.Char(string="Registration Number", index=True,
                        help="Professional registration number")

    # Additional Information (legacy field for compatibility)
    additional_info = fields.Text(string="Additional Information")

    # Status and Management
    is_active = fields.Boolean(string="Active", default=True)
    active = fields.Boolean(string="Archive", default=True, help="Uncheck to archive this pharmacy record")

    # Computed Fields
    license_status = fields.Selection([
        ('valid', 'Valid'),
        ('expiring_soon', 'Expiring Soon'),
        ('expired', 'Expired'),
        ('unknown', 'Unknown')
    ], string="License Status", compute='_compute_license_status', store=True)

    days_until_expiry = fields.Integer(string="Days Until Expiry", compute='_compute_days_until_expiry', store=True)

    # Notes
    notes = fields.Text(string="Notes")

    @api.depends('pharmacy_name', 'district', 'pharmacy_type', 'doctor_name', 'proprietor_name')
    def _compute_display_name(self):
        """Compute display name"""
        for record in self:
            name_parts = [record.pharmacy_name or '']
            if record.district:
                name_parts.append(f"({record.district})")
            if record.pharmacy_type:
                name_parts.append(f"[{record.pharmacy_type.title()}]")

            # Add doctor/proprietor name if available
            professional_name = record.doctor_name or record.proprietor_name
            if professional_name:
                name_parts.append(f"- {professional_name}")

            record.display_name = " ".join(filter(None, name_parts))

    @api.depends('valid_upto')
    def _compute_license_status(self):
        """Compute license status based on expiry date"""
        today = date.today()
        warning_period = timedelta(days=90)  # 90 days warning

        for record in self:
            if not record.valid_upto:
                record.license_status = 'unknown'
            elif record.valid_upto < today:
                record.license_status = 'expired'
            elif record.valid_upto <= (today + warning_period):
                record.license_status = 'expiring_soon'
            else:
                record.license_status = 'valid'

    @api.depends('valid_upto')
    def _compute_days_until_expiry(self):
        """Compute days until license expiry"""
        today = date.today()
        for record in self:
            if record.valid_upto:
                delta = record.valid_upto - today
                record.days_until_expiry = delta.days
            else:
                record.days_until_expiry = 0

    def name_get(self):
        result = []
        for record in self:
            name = f"{record.pharmacy_name}"
            if record.district:
                name += f" ({record.district})"
            if record.pharmacy_type:
                name += f" [{record.pharmacy_type.title()}]"

            # Add doctor/proprietor name if available
            professional_name = record.doctor_name or record.proprietor_name
            if professional_name:
                name += f" - {professional_name}"

            result.append((record.id, name))
        return result

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search by name, district, license, doctor, proprietor, etc."""
        if args is None:
            args = []

        if name:
            domain = ['|', '|', '|', '|', '|', '|', '|', '|',
                     ('pharmacy_name', operator, name),
                     ('district', operator, name),
                     ('upazila', operator, name),
                     ('license_no', operator, name),
                     ('new_license', operator, name),
                     ('doctor_name', operator, name),
                     ('proprietor_name', operator, name),
                     ('reg_no', operator, name)]
            domain += args
            records = self.search(domain, limit=limit)
            return records.name_get()

        return super().name_search(name=name, args=args, operator=operator, limit=limit)

    @api.model
    def create(self, vals):
        """Override create to auto-generate display name"""
        record = super().create(vals)
        record._compute_display_name()
        return record

    def write(self, vals):
        """Override write to update display name if needed"""
        result = super().write(vals)
        if any(field in vals for field in ['pharmacy_name', 'district', 'pharmacy_type']):
            self._compute_display_name()
        return result

    # Utility methods for different pharmacy types
    @api.model
    def get_ayurvedic_pharmacies(self):
        return self.search([('pharmacy_type', '=', 'ayurvedic')])

    @api.model
    def get_herbal_pharmacies(self):
        return self.search([('pharmacy_type', '=', 'herbal')])

    @api.model
    def get_homeopathic_pharmacies(self):
        return self.search([('pharmacy_type', '=', 'homeopathic')])

    @api.model
    def get_unani_pharmacies(self):
        return self.search([('pharmacy_type', '=', 'unani')])

    @api.model
    def get_wholesale_pharmacies(self):
        return self.search([('pharmacy_type', '=', 'wholesale')])

    @api.model
    def get_valid_licenses(self):
        return self.search([('license_status', '=', 'valid')])

    @api.model
    def get_expiring_licenses(self):
        return self.search([('license_status', '=', 'expiring_soon')])

    @api.model
    def get_expired_licenses(self):
        return self.search([('license_status', '=', 'expired')])