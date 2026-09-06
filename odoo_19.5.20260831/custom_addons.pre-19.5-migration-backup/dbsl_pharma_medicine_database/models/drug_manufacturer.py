# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError

class DrugManufacturer(models.Model):
    _name = 'drug.manufacturer'
    _description = 'Drug Manufacturer Database'
    _rec_name = 'display_name'
    _order = 'name, database_type'

    # Computed display name field
    display_name = fields.Char(string="Display Name", compute='_compute_display_name', store=True)

    # Basic Information
    sl = fields.Integer(string="SL", readonly=True, copy=False)
    name = fields.Char(string="Pharmaceutical Name", required=True, index=True)
    address = fields.Text(string="Address Location", help="Complete address of the manufacturer")
    district = fields.Char(string="District", help="District where manufacturer is located")

    # Database Type
    database_type = fields.Selection([
        ('allopathic', 'Allopathic'),
        ('ayurvedic', 'Ayurvedic'),
        ('herbal', 'Herbal'),
        ('homeopathic', 'Homeopathic')
    ], string="Database Type", required=True, default='allopathic', index=True,
       help="Type of drug manufacturer - Allopathic, Ayurvedic, Herbal, or Homeopathic")

    # License Information
    license_biological = fields.Char(string="Biological License No.",
                                   help="Manufacturing License Number for Biological products")
    license_non_biological = fields.Char(string="Non-Biological License No.",
                                        help="Manufacturing License Number for Non-Biological products")
    license_general = fields.Char(string="General License No.",
                                 help="General Manufacturing License Number (for Ayurvedic, Herbal, Homeopathic)")
    license_valid_upto = fields.Date(string="License Valid Upto",
                                   help="Expiry date of the manufacturing license")

    # Status and Operational Info
    status = fields.Selection([
        ('functional', 'Functional'),
        ('non_functional', 'Non-Functional'),
        ('suspended', 'Suspended'),
        ('cancelled', 'Cancelled'),
        ('unknown', 'Unknown')
    ], string="Present Status", required=True, default='functional', index=True)

    # Additional Management Fields
    is_active = fields.Boolean(string="Active", default=True,
                              help="Uncheck to hide from searches")

    # Computed Fields
    license_status = fields.Selection([
        ('valid', 'Valid'),
        ('expiring_soon', 'Expiring Soon'),
        ('expired', 'Expired'),
        ('unknown', 'Unknown')
    ], string="License Status", compute='_compute_license_status', store=True)

    total_licenses = fields.Integer(string="Total Licenses", compute='_compute_total_licenses', store=True)

    # Notes and Additional Info
    notes = fields.Text(string="Notes")
    last_inspection_date = fields.Date(string="Last Inspection Date")

    @api.depends('name', 'database_type', 'district')
    def _compute_display_name(self):
        """Compute display name based on available fields"""
        for record in self:
            name_parts = [record.name]
            if record.database_type:
                name_parts.append(f"({record.database_type.title()})")
            if record.district:
                name_parts.append(f"- {record.district}")
            record.display_name = " ".join(name_parts)

    @api.depends('license_valid_upto')
    def _compute_license_status(self):
        """Compute license status based on expiry date"""
        from datetime import date, timedelta

        today = date.today()
        warning_period = timedelta(days=90)  # 90 days warning

        for record in self:
            if not record.license_valid_upto:
                record.license_status = 'unknown'
            elif record.license_valid_upto < today:
                record.license_status = 'expired'
            elif record.license_valid_upto <= (today + warning_period):
                record.license_status = 'expiring_soon'
            else:
                record.license_status = 'valid'

    @api.depends('license_biological', 'license_non_biological', 'license_general')
    def _compute_total_licenses(self):
        """Count total number of licenses"""
        for record in self:
            count = 0
            if record.license_biological:
                count += 1
            if record.license_non_biological:
                count += 1
            if record.license_general:
                count += 1
            record.total_licenses = count

    @api.model
    def create(self, vals):
        if isinstance(vals, list):
            # Bulk create - optimize SL generation
            return self._create_bulk_optimized(vals)
        else:
            # Single create - auto-generate SL number
            if not vals.get('sl'):
                last_record = self.search([], order='sl desc', limit=1)
                vals['sl'] = (last_record.sl or 0) + 1
            return super().create(vals)

    @api.model
    def _create_bulk_optimized(self, vals_list):
        """Optimized bulk create method for large imports"""
        # Get the starting SL number once
        last_record = self.search([], order='sl desc', limit=1)
        current_sl = (last_record.sl or 0)

        # Assign SL numbers to records that don't have them
        for i, vals in enumerate(vals_list):
            if not vals.get('sl'):
                current_sl += 1
                vals['sl'] = current_sl

        return super().create(vals_list)

    @api.constrains('name', 'database_type')
    def _check_duplicate_manufacturer(self):
        """Check for duplicate manufacturers"""
        # Skip duplicate check if we're in skip_duplicates mode (during import)
        if self.env.context.get('skip_duplicates', False):
            return

        for record in self:
            domain = [
                ('name', '=', record.name),
                ('database_type', '=', record.database_type),
                ('id', '!=', record.id)
            ]

            existing = self.search(domain)
            if existing:
                raise ValidationError(f"A manufacturer with name '{record.name}' and type '{record.database_type}' already exists!")

    def name_get(self):
        result = []
        for record in self:
            name = f"{record.name} ({record.database_type.title()})"
            if record.district:
                name += f" - {record.district}"
            result.append((record.id, name))
        return result

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search by name, district, or license numbers"""
        if args is None:
            args = []

        if name:
            # Search in name, district, and license fields
            domain = ['|', '|', '|', '|',
                     ('name', operator, name),
                     ('district', operator, name),
                     ('license_biological', operator, name),
                     ('license_non_biological', operator, name),
                     ('license_general', operator, name)]
            domain += args
            records = self.search(domain, limit=limit)
            return records.name_get()

        return super().name_search(name=name, args=args, operator=operator, limit=limit)

    @api.model
    def _load_records(self, data_list, update=False):
        """Override to handle duplicate records during import"""
        if self.env.context.get('skip_duplicates', False):
            # Filter out records that would cause duplicates
            filtered_data = []
            for data in data_list:
                if data.get('name') and data.get('database_type'):
                    domain = [
                        ('name', '=', data['name']),
                        ('database_type', '=', data['database_type'])
                    ]

                    existing = self.search(domain, limit=1)
                    if not existing:
                        filtered_data.append(data)
                    # If it exists, we skip it (no error)
                else:
                    # If missing required fields, still add to let normal validation handle it
                    filtered_data.append(data)

            return super()._load_records(filtered_data, update=update)
        else:
            return super()._load_records(data_list, update=update)

    @api.model
    def load(self, fields, data):
        """Override load method to provide skip_duplicates option"""
        # Check if we should skip duplicates (can be set via context or import options)
        skip_duplicates = self.env.context.get('skip_duplicates', False)

        if skip_duplicates:
            # Create new context with skip_duplicates flag
            self_with_context = self.with_context(skip_duplicates=True)
            return super(DrugManufacturer, self_with_context).load(fields, data)
        else:
            return super().load(fields, data)