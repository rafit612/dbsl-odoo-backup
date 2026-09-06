# -*- coding: utf-8 -*-

from odoo import models, fields, api


class AllopathicRetailPharmacy(models.Model):
    _name = 'allopathic.retail.pharmacy'
    _description = 'Allopathic Retail Pharmacy'
    _order = 'sl asc'
    _rec_name = 'pharmacy_name'

    sl = fields.Integer(string='SL', required=True)
    district = fields.Char(string='District', required=True, index=True)
    upazila_thana = fields.Char(string='Upazila/Thana', required=True, index=True)
    pharmacy_name = fields.Char(string='Pharmacy Name', required=True, index=True)
    license_no = fields.Char(string='License No', index=True)
    new_license_no = fields.Char(string='New License No', index=True)
    date_of_renewal = fields.Date(string='Date of Renewal')
    valid_upto = fields.Date(string='Valid Upto')

    # Pharmacist Information
    pharmacist_name = fields.Char(string='Pharmacist Name', index=True)
    proprietor_name = fields.Char(string='Proprietor Name', index=True)
    address = fields.Text(string='Address')
    national_id = fields.Char(string='National ID')
    phone = fields.Char(string='Phone')
    reg_no = fields.Char(string='Registration No', index=True)

    # Computed fields
    full_address = fields.Char(string='Full Address', compute='_compute_full_address', store=True)
    license_status = fields.Selection([
        ('valid', 'Valid'),
        ('expired', 'Expired'),
        ('expiring_soon', 'Expiring Soon')
    ], string='License Status', compute='_compute_license_status', store=True)

    @api.depends('address', 'upazila_thana', 'district')
    def _compute_full_address(self):
        for record in self:
            address_parts = []
            if record.address:
                address_parts.append(record.address)
            if record.upazila_thana:
                address_parts.append(record.upazila_thana)
            if record.district:
                address_parts.append(record.district)
            record.full_address = ', '.join(address_parts)

    @api.depends('valid_upto')
    def _compute_license_status(self):
        from datetime import datetime, timedelta
        today = fields.Date.today()
        for record in self:
            if not record.valid_upto:
                record.license_status = 'valid'
            elif record.valid_upto < today:
                record.license_status = 'expired'
            elif record.valid_upto <= (today + timedelta(days=90)):
                record.license_status = 'expiring_soon'
            else:
                record.license_status = 'valid'

    # Constraints and methods
    _unique_sl = models.Constraint(
        'unique(sl)',
        "SL number must be unique!",
    )