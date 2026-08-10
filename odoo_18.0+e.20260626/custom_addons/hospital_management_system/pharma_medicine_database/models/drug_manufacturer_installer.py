# -*- coding: utf-8 -*-

import csv
import os
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from datetime import datetime

_logger = logging.getLogger(__name__)


class DrugManufacturerInstaller(models.TransientModel):
    _name = 'drug.manufacturer.installer'
    _description = 'Drug Manufacturer Database Installer'

    name = fields.Char(string='Installation Name', default='Drug Manufacturer Database Installation', readonly=True)
    state = fields.Selection([
        ('draft', 'Ready to Install'),
        ('installing', 'Installing...'),
        ('completed', 'Installation Completed'),
        ('error', 'Installation Failed')
    ], default='draft', readonly=True)

    # Statistics
    total_records = fields.Integer(string='Total Records to Install', readonly=True)
    installed_records = fields.Integer(string='Records Installed', readonly=True)
    allopathic_count = fields.Integer(string='Allopathic Manufacturers', readonly=True)
    ayurvedic_count = fields.Integer(string='Ayurvedic Manufacturers', readonly=True)
    herbal_count = fields.Integer(string='Herbal Manufacturers', readonly=True)
    homeopathic_count = fields.Integer(string='Homeopathic Manufacturers', readonly=True)

    progress_percentage = fields.Float(string='Progress (%)', compute='_compute_progress', store=True)
    installation_log = fields.Text(string='Installation Log', readonly=True)

    # Installation Options
    skip_duplicates = fields.Boolean(string='Skip Duplicate Records', default=True,
                                   help='Skip records that already exist in the database')
    batch_size = fields.Integer(string='Batch Size', default=200,
                               help='Number of records to process in each batch')

    @api.depends('total_records', 'installed_records')
    def _compute_progress(self):
        for record in self:
            if record.total_records > 0:
                record.progress_percentage = (record.installed_records / record.total_records) * 100
            else:
                record.progress_percentage = 0

    @api.model
    def default_get(self, fields_list):
        result = super().default_get(fields_list)
        result['installation_log'] = self._get_installation_info()
        return result

    def _get_installation_info(self):
        """Get installation information"""
        return """🏭 DRUG MANUFACTURER DATABASE INSTALLER

📋 WHAT WILL BE INSTALLED:
   • 🏭 Allopathic Manufacturers (315+ records)
   • 🌿 Ayurvedic Manufacturers (206+ records)
   • 🌱 Herbal Manufacturers (44+ records)
   • ⚗️ Homeopathic Manufacturers (71+ records)

📂 DATA SOURCE:
   • Single Combined File: combined_drug_manufacturers.csv
   • Total Records: 636+ manufacturers
   • File Size: ~65 KB

🎯 FEATURES:
   • Complete manufacturer database from single optimized CSV file
   • Pre-categorized by database type (allopathic, ayurvedic, herbal, homeopathic)
   • Sequential SL numbering across all manufacturer types
   • License information and status tracking
   • Address and district information
   • Operational status (Functional, Suspended, etc.)

⚙️ INSTALLATION OPTIONS:
   • Skip Duplicates: Recommended for clean installation
   • Batch Processing: Optimized for fast installation
   • Real-time Progress: Track installation status

⚠️ IMPORTANT:
   • This will install 636+ manufacturer records from all database types
   • Installation time: 2-5 minutes (very fast with small dataset)
   • Existing duplicates will be handled based on settings
   • Database will be organized by manufacturer types

✅ Ready to install the complete manufacturer database?"""

    def action_install_manufacturer_database(self):
        """Install drug manufacturer database from combined CSV file"""
        self.ensure_one()

        try:
            self.state = 'installing'
            self.installation_log = "🚀 Starting drug manufacturer database installation...\n\n"

            # Get the combined CSV file path
            module_path = os.path.dirname(os.path.dirname(__file__))
            csv_file_path = os.path.join(module_path, 'document', 'combined_drug_manufacturers.csv')

            if not os.path.exists(csv_file_path):
                raise UserError(f"Combined drug manufacturers file not found at: {csv_file_path}\n"
                               f"Please run the combine_drug_manufacturers.py script first.")

            # Count total records in the combined file
            with open(csv_file_path, 'r', encoding='utf-8') as file:
                csv_reader = csv.DictReader(file)
                total_count = sum(1 for row in csv_reader)

            self.total_records = total_count
            self.installation_log += f"📊 Combined manufacturer database loaded successfully!\n"
            self.installation_log += f"📊 Total records to install: {total_count:,}\n\n"

            # Clear existing records if needed
            existing_count = self.env['drug.manufacturer'].sudo().search_count([])
            if existing_count > 0:
                self.installation_log += f"🗑️ Found {existing_count:,} existing records\n"
                if not self.skip_duplicates:
                    self.env['drug.manufacturer'].sudo().search([]).unlink()
                    self.installation_log += f"✅ Cleared existing records\n\n"

            # Install records from combined CSV in batches
            batch_size = self.batch_size
            installed_count = 0
            type_counts = {'allopathic': 0, 'ayurvedic': 0, 'herbal': 0, 'homeopathic': 0}

            self.installation_log += f"🔄 Starting batch installation (batch size: {batch_size})...\n\n"

            with open(csv_file_path, 'r', encoding='utf-8') as file:
                csv_reader = csv.DictReader(file)
                batch_records = []

                for row in csv_reader:
                    # Parse license valid date
                    license_valid_upto = self._parse_date(row.get('license_valid_upto', ''))

                    # Prepare record data (SL numbers are already in the CSV)
                    record_data = {
                        'sl': int(row['sl']),
                        'database_type': row['database_type'],
                        'name': row['name'],
                        'address': row['address'] if row['address'] else False,
                        'status': row['status'],
                        'license_biological': row['license_biological'] if row['license_biological'] else False,
                        'license_non_biological': row['license_non_biological'] if row['license_non_biological'] else False,
                        'license_general': row['license_general'] if row['license_general'] else False,
                        'license_valid_upto': license_valid_upto,
                        'district': row['district'] if row['district'] else False,
                        'is_active': True
                    }

                    batch_records.append(record_data)
                    type_counts[row['database_type']] = type_counts.get(row['database_type'], 0) + 1

                    if len(batch_records) >= batch_size:
                        # Create batch with sudo
                        created_records = self._create_batch(batch_records)
                        installed_count += len(created_records)
                        self.installed_records = installed_count

                        # Update log
                        batch_num = installed_count // batch_size
                        self.installation_log += f"✅ Batch {batch_num}: {len(created_records):,} manufacturers installed\n"

                        # Commit periodically to prevent timeout
                        self.env.cr.commit()

                        # Clear batch
                        batch_records = []

                # Install remaining records
                if batch_records:
                    created_records = self._create_batch(batch_records)
                    installed_count += len(created_records)
                    self.installed_records = installed_count

            # Final update
            self.write({
                'state': 'completed',
                'installed_records': installed_count,
                'allopathic_count': type_counts.get('allopathic', 0),
                'ayurvedic_count': type_counts.get('ayurvedic', 0),
                'herbal_count': type_counts.get('herbal', 0),
                'homeopathic_count': type_counts.get('homeopathic', 0)
            })

            final_message = f"""🎉 INSTALLATION COMPLETED SUCCESSFULLY!

📊 FINAL STATISTICS:
   🏭 Allopathic: {type_counts.get('allopathic', 0):,} manufacturers
   🌿 Ayurvedic: {type_counts.get('ayurvedic', 0):,} manufacturers
   🌱 Herbal: {type_counts.get('herbal', 0):,} manufacturers
   ⚗️ Homeopathic: {type_counts.get('homeopathic', 0):,} manufacturers

   📋 Total Installed: {installed_count:,} manufacturers

✨ Your comprehensive drug manufacturer database is now ready!
   Navigate to Drug Manufacturers menu to explore by type.

🚀 Benefits of Combined Database:
   • Fast installation (2-5 minutes)
   • Sequential SL numbering across all types
   • Comprehensive license tracking
   • Status monitoring and filtering"""

            self.installation_log += final_message

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Installation Complete'),
                    'message': _('Successfully installed %s drug manufacturer records!') % f"{installed_count:,}",
                    'type': 'success',
                    'sticky': True
                }
            }

        except Exception as e:
            _logger.error("Drug manufacturer installation failed: %s", str(e))
            self.state = 'error'
            self.installation_log += f"\n❌ Installation failed: {str(e)}\n"
            raise UserError(_(f"Installation failed: {str(e)}"))

    def _create_batch(self, batch_records):
        """Create batch of records with proper context"""
        context = {
            'skip_duplicates': self.skip_duplicates,
            'bulk_import_mode': True
        }

        return self.env['drug.manufacturer'].sudo().with_context(**context).create(batch_records)

    def _parse_date(self, date_str):
        """Parse date from string"""
        if not date_str or date_str.strip() == '':
            return False
        try:
            # Try different date formats
            for fmt in ['%d-%m-%Y', '%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y']:
                try:
                    return datetime.strptime(date_str.strip(), fmt).date()
                except ValueError:
                    continue
            return False
        except:
            return False