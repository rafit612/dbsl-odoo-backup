# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError

class PharmaMedicineDatabase(models.Model):
    _name = 'pharma.medicine.database'
    _description = 'Pharma Medicine Database'
    _rec_name = 'display_name'
    _order = 'generic_name, brand_name'

    # Computed display name field
    display_name = fields.Char(string="Display Name", compute='_compute_display_name', store=True)

    # Basic Information
    sl = fields.Integer(string="SL", readonly=True, copy=False)
    manufacturer_name = fields.Char(string="Name of the Manufacturer", required=True)
    brand_name = fields.Char(string="Brand Name", index=True, help="Commercial brand name (Optional)")
    generic_name = fields.Char(string="Generic Name", required=True, index=True)
    strength = fields.Char(string="Strength", required=True, help="e.g., 500mg, 250mg/5ml")

    # Dosage and Pricing
    dosage_description = fields.Text(string="Dosage Description",
                                   help="Detailed dosage instructions and form (tablet, capsule, syrup, etc.)")
    price = fields.Float(string="Price", digits=(10, 2),
                        help="Price per unit/pack in local currency (Optional)")

    # Usage Information
    use_for = fields.Text(string="Use For",
                         help="Medical conditions and therapeutic uses (Optional)")
    dar = fields.Text(string="DAR", help="Drug Administration Record / Additional Notes (Optional)")

    # Additional Fields for Better Management
    medicine_type = fields.Selection([
        ('tablet', 'Tablet'),
        ('capsule', 'Capsule'),
        ('syrup', 'Syrup/Liquid'),
        ('injection', 'Injection'),
        ('ointment', 'Ointment/Cream'),
        ('drops', 'Drops'),
        ('inhaler', 'Inhaler'),
        ('suppository', 'Suppository'),
        ('patch', 'Patch'),
        ('other', 'Other')
    ], string="Medicine Type", required=True, default='tablet')

    # Medicine Database Type
    database_type = fields.Selection([
        ('allopathic', 'Allopathic'),
        ('ayurvedic', 'Ayurvedic'),
        ('herbal', 'Herbal'),
        ('homeopathic', 'Homeopathic')
    ], string="Database Type", required=True, default='allopathic', index=True,
       help="Type of medicine database - Allopathic, Ayurvedic, Herbal, or Homeopathic")

    category = fields.Selection([
        ('antibiotic', 'Antibiotic'),
        ('analgesic', 'Analgesic/Pain Relief'),
        ('antacid', 'Antacid'),
        ('vitamin', 'Vitamin/Supplement'),
        ('cardiac', 'Cardiac'),
        ('diabetic', 'Diabetic'),
        ('respiratory', 'Respiratory'),
        ('neurological', 'Neurological'),
        ('gastrointestinal', 'Gastrointestinal'),
        ('dermatological', 'Dermatological'),
        ('ophthalmological', 'Eye Care'),
        ('gynecological', 'Gynecological'),
        ('pediatric', 'Pediatric'),
        ('other', 'Other')
    ], string="Medicine Category")

    is_prescription_required = fields.Boolean(string="Prescription Required", default=True)
    is_controlled_substance = fields.Boolean(string="Controlled Substance", default=False)
    is_active = fields.Boolean(string="Active", default=True, help="Uncheck to hide from searches")

    # Notes and Warnings
    side_effects = fields.Text(string="Common Side Effects")
    contraindications = fields.Text(string="Contraindications")
    warnings = fields.Text(string="Warnings and Precautions")

    # Usage Statistics
    usage_count = fields.Integer(string="Usage Count", default=0, readonly=True,
                                help="Number of times this medicine was prescribed")

    @api.depends('brand_name', 'generic_name', 'strength')
    def _compute_display_name(self):
        """Compute display name based on available fields"""
        for record in self:
            if record.brand_name:
                # If brand name exists: "Brand Name (Generic Name) - Strength"
                record.display_name = f"{record.brand_name} ({record.generic_name}) - {record.strength}"
            else:
                # If no brand name: "Generic Name - Strength"
                record.display_name = f"{record.generic_name} - {record.strength}"

    @api.model
    def create(self, vals):
        if isinstance(vals, list):
            # Bulk create - optimize SL generation
            return self._create_bulk_optimized(vals)
        else:
            # Single create - auto-generate SL number
            if not vals.get('sl'):
                # Check if we have a cached SL counter in context (for bulk operations)
                if self.env.context.get('bulk_import_mode') and self.env.context.get('current_sl_counter'):
                    current_sl = self.env.context.get('current_sl_counter') + 1
                    vals['sl'] = current_sl
                    # Update context with new counter
                    self.env.context = dict(self.env.context, current_sl_counter=current_sl)
                elif hasattr(self.env, '_medicine_sl_counter'):
                    self.env._medicine_sl_counter += 1
                    vals['sl'] = self.env._medicine_sl_counter
                else:
                    # Only query database if not in bulk import mode
                    if not self.env.context.get('bulk_import_mode'):
                        last_record = self.search([], order='sl desc', limit=1)
                        vals['sl'] = (last_record.sl or 0) + 1
                    else:
                        # In bulk mode but no counter - get max SL once
                        self.env.cr.execute("""
                            SELECT COALESCE(MAX(sl), 0) FROM dbsl_pharma_medicine_database
                        """)
                        max_sl_result = self.env.cr.fetchone()
                        vals['sl'] = (max_sl_result[0] if max_sl_result else 0) + 1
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

        # Set counter in context for any subsequent single creates
        self.env._medicine_sl_counter = current_sl

        return super().create(vals_list)

    @api.constrains('brand_name', 'generic_name', 'strength')
    def _check_duplicate_medicine(self):
        # Skip duplicate check if we're in skip_duplicates mode (during import)
        if self.env.context.get('skip_duplicates', False):
            return

        for record in self:
            # Build domain based on whether brand_name exists
            domain = [
                ('generic_name', '=', record.generic_name),
                ('strength', '=', record.strength),
                ('id', '!=', record.id)
            ]

            # Add brand name condition only if both records have brand names
            if record.brand_name:
                domain.append(('brand_name', '=', record.brand_name))
            else:
                # If current record has no brand name, check for others with same generic+strength but no brand
                domain.append(('brand_name', 'in', [False, '']))

            existing = self.search(domain)
            if existing:
                brand_info = f"Brand: {record.brand_name}, " if record.brand_name else "No Brand, "
                raise ValidationError(f"A medicine with {brand_info}Generic: {record.generic_name}, Strength: {record.strength} already exists!")

    def name_get(self):
        result = []
        for record in self:
            if record.brand_name:
                name = f"{record.brand_name} ({record.generic_name}) - {record.strength}"
            else:
                name = f"{record.generic_name} - {record.strength}"
            result.append((record.id, name))
        return result

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search by brand name, generic name, or manufacturer"""
        if args is None:
            args = []

        if name:
            # Search in brand_name, generic_name, and manufacturer_name
            domain = ['|', '|',
                     ('brand_name', operator, name),
                     ('generic_name', operator, name),
                     ('manufacturer_name', operator, name)]
            domain += args
            records = self.search(domain, limit=limit)
            return records.name_get()

        return super().name_search(name=name, args=args, operator=operator, limit=limit)

    def increment_usage(self):
        """Increment usage counter when medicine is prescribed"""
        self.usage_count += 1

    @api.model
    def _load_records(self, data_list, update=False):
        """Override to handle duplicate records during import"""
        if self.env.context.get('skip_duplicates', False):
            # Filter out records that would cause duplicates
            filtered_data = []
            for data in data_list:
                if data.get('generic_name') and data.get('strength'):
                    # Build domain based on whether brand_name exists
                    domain = [
                        ('generic_name', '=', data['generic_name']),
                        ('strength', '=', data['strength'])
                    ]

                    # Add brand name condition
                    if data.get('brand_name'):
                        domain.append(('brand_name', '=', data['brand_name']))
                    else:
                        domain.append(('brand_name', 'in', [False, '']))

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
            return super(PharmaMedicineDatabase, self_with_context).load(fields, data)
        else:
            return super().load(fields, data)