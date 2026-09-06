# -*- coding: utf-8 -*-

import csv
import os
import pandas as pd
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class PharmaMedicineComprehensiveInstaller(models.TransientModel):
    _name = 'pharma.medicine.comprehensive.installer'
    _description = 'Comprehensive Medicine Database Installer (All Types)'

    name = fields.Char(string='Installation Name', default='Complete Medicine Database Installation', readonly=True)
    state = fields.Selection([
        ('draft', 'Ready to Install'),
        ('installing', 'Installing...'),
        ('completed', 'Installation Completed'),
        ('error', 'Installation Failed')
    ], default='draft', readonly=True)

    # Statistics
    total_records = fields.Integer(string='Total Records to Install', readonly=True)
    installed_records = fields.Integer(string='Records Installed', readonly=True)
    allopathic_count = fields.Integer(string='Allopathic Medicines', readonly=True)
    ayurvedic_count = fields.Integer(string='Ayurvedic Medicines', readonly=True)
    herbal_count = fields.Integer(string='Herbal Medicines', readonly=True)
    homeopathic_count = fields.Integer(string='Homeopathic Medicines', readonly=True)

    progress_percentage = fields.Float(string='Progress (%)', compute='_compute_progress', store=True)
    installation_log = fields.Text(string='Installation Log', readonly=True)

    # Installation Options
    skip_duplicates = fields.Boolean(string='Skip Duplicate Records', default=True,
                                   help='Skip records that already exist in the database')
    batch_size = fields.Integer(string='Batch Size', default=500,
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
        return """🌟 COMPREHENSIVE MEDICINE DATABASE INSTALLER

📋 WHAT WILL BE INSTALLED:
   • 💊 Allopathic Medicine Database (35.5K+ records)
   • 🌿 Ayurvedic Medicine Database (5.2K+ records)
   • 🌱 Herbal Medicine Database (926+ records)
   • ⚗️ Homeopathic Medicine Database (2.5K+ records)

📂 DATA SOURCE:
   • Single Combined File: combined_medicine_database.csv
   • Total Records: 44,161+ medicines
   • File Size: ~5.4 MB

🎯 FEATURES:
   • Unified database from single optimized CSV file
   • Pre-categorized by database type (allopathic, ayurvedic, herbal, homeopathic)
   • Sequential SL numbering across all medicine types
   • Memory-efficient single-file processing
   • Progress tracking and batch processing
   • Comprehensive manufacturer and drug information

⚙️ INSTALLATION OPTIONS:
   • Skip Duplicates: Recommended for clean installation
   • Batch Processing: Optimized for large datasets
   • Real-time Progress: Track installation status

⚠️ IMPORTANT:
   • This will install 44K+ medicine records from all database types
   • Installation time: 10-15 minutes (faster with single file)
   • Existing duplicates will be handled based on settings
   • Database will be organized by medicine types

✅ Ready to install the complete medicine database?"""

    def action_install_comprehensive_database(self):
        """Install comprehensive medicine database from single combined CSV file"""
        self.ensure_one()

        try:
            self.state = 'installing'
            self.installation_log = "🚀 Starting comprehensive medicine database installation...\n\n"

            # Get the combined CSV file path
            module_path = os.path.dirname(os.path.dirname(__file__))
            csv_file_path = os.path.join(module_path, 'document', 'combined_medicine_database.csv')

            if not os.path.exists(csv_file_path):
                raise UserError("""🚫 PREMIUM DATABASE NOT AVAILABLE

❌ The comprehensive medicine database (44K+ records) is not available in this installation.

💰 This is a LICENSED DATASET available for purchase from:
   📧 Email: info@dotbdsolutions.com
   🌐 Website: https://www.dotbdsolutions.com
   📞 Contact: Dot BD Solutions Limited

🎯 What you get with license:
   • Complete medicine database (44K+ records)
   • All pharmacy data (177K+ records)
   • Hospital & clinic registry (38.8K+ records)
   • Doctor database (673+ records)
   • Medical test database (738+ records)
   • Regular updates & technical support

📋 Alternative: You can still use the FREE import wizards to add your own data.

Purchase your license today to unlock the complete BHPD ecosystem!""")

            # Count total records in the combined file
            with open(csv_file_path, 'r', encoding='utf-8') as file:
                csv_reader = csv.DictReader(file)
                total_count = sum(1 for row in csv_reader)

            self.total_records = total_count
            self.installation_log += f"📊 Combined database loaded successfully!\n"
            self.installation_log += f"📊 Total records to install: {total_count:,}\n\n"

            # Clear existing records if needed
            existing_count = self.env['pharma.medicine.database'].sudo().search_count([])
            if existing_count > 0:
                self.installation_log += f"🗑️ Found {existing_count:,} existing records\n"
                if not self.skip_duplicates:
                    self.env['pharma.medicine.database'].sudo().search([]).unlink()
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
                    # Prepare record data (SL numbers are already in the CSV)
                    record_data = {
                        'sl': int(row['sl']),
                        'database_type': row['database_type'],
                        'manufacturer_name': row['manufacturer_name'],
                        'brand_name': row['brand_name'] if row['brand_name'] else False,
                        'generic_name': row['generic_name'],
                        'strength': row['strength'],
                        'dosage_description': row['dosage_description'],
                        'medicine_type': row['medicine_type'],
                        'price': float(row['price']) if row['price'] else 0.0,
                        'use_for': row['use_for'] if row['use_for'] else False,
                        'dar': row['dar'] if row['dar'] else False,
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
                        self.installation_log += f"✅ Batch {batch_num}: {len(created_records):,} medicines installed\n"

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
   💊 Allopathic: {type_counts.get('allopathic', 0):,} medicines
   🌿 Ayurvedic: {type_counts.get('ayurvedic', 0):,} medicines
   🌱 Herbal: {type_counts.get('herbal', 0):,} medicines
   ⚗️ Homeopathic: {type_counts.get('homeopathic', 0):,} medicines

   📋 Total Installed: {installed_count:,} medicines

✨ Your comprehensive medicine database is now ready!
   Navigate to All Medicines menu to explore by database type.

🚀 Benefits of Single Combined File:
   • Faster installation (10-15 minutes vs 20-30 minutes)
   • Sequential SL numbering across all types
   • Simplified data management
   • Reduced memory usage during installation"""

            self.installation_log += final_message

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Installation Complete'),
                    'message': _('Successfully installed %s medicine records from combined database!') % f"{installed_count:,}",
                    'type': 'success',
                    'sticky': True
                }
            }

        except Exception as e:
            _logger.error("Comprehensive medicine installation failed: %s", str(e))
            self.state = 'error'
            self.installation_log += f"\n❌ Installation failed: {str(e)}\n"
            raise UserError(_(f"Installation failed: {str(e)}"))


    def _create_batch(self, batch_records):
        """Create batch of records with proper context"""
        context = {
            'skip_duplicates': self.skip_duplicates,
            'bulk_import_mode': True
        }

        return self.env['pharma.medicine.database'].sudo().with_context(**context).create(batch_records)