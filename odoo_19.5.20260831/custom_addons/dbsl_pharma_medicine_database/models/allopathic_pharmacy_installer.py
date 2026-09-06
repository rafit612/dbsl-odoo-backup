# -*- coding: utf-8 -*-

import csv
import os
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class AllopathicPharmacyInstaller(models.TransientModel):
    _name = 'allopathic.pharmacy.installer'
    _description = 'Allopathic Retail Pharmacy Database Installer'

    name = fields.Char(string='Installation Name', default='Allopathic Pharmacy Database Installation', readonly=True)
    state = fields.Selection([
        ('draft', 'Ready to Install'),
        ('installing', 'Installing...'),
        ('completed', 'Installation Completed'),
        ('error', 'Installation Failed')
    ], default='draft', readonly=True)

    total_records = fields.Integer(string='Total Records to Install', readonly=True)
    installed_records = fields.Integer(string='Records Installed', readonly=True)
    progress_percentage = fields.Float(string='Progress (%)', compute='_compute_progress', store=True)
    installation_log = fields.Text(string='Installation Log', readonly=True)

    @api.depends('total_records', 'installed_records')
    def _compute_progress(self):
        for record in self:
            if record.total_records > 0:
                record.progress_percentage = (record.installed_records / record.total_records) * 100
            else:
                record.progress_percentage = 0

    def action_install_pharmacy_database(self):
        """Install the complete allopathic pharmacy database"""
        self.ensure_one()

        try:
            self.state = 'installing'
            self.installation_log = "Starting installation...\n"

            # Get the CSV file path
            module_path = os.path.dirname(os.path.dirname(__file__))
            csv_file_path = os.path.join(module_path, 'document', 'allopathic_retail_pharmacy_list_data.csv')

            if not os.path.exists(csv_file_path):
                self.installation_log += f"CSV file not found at: {csv_file_path}\n"
                self.installation_log += f"Module path: {module_path}\n"
                # Try alternative path
                csv_file_path = os.path.join(os.path.dirname(__file__), '..', 'document', 'allopathic_retail_pharmacy_list_data.csv')
                csv_file_path = os.path.abspath(csv_file_path)
                self.installation_log += f"Trying alternative path: {csv_file_path}\n"

                if not os.path.exists(csv_file_path):
                    raise UserError("""🚫 PREMIUM PHARMACY DATABASE NOT AVAILABLE

❌ The comprehensive pharmacy database (168K+ records) is not available in this installation.

💰 This is a LICENSED DATASET available for purchase from:
   📧 Email: info@dotbdsolutions.com
   🌐 Website: https://www.dotbdsolutions.com
   📞 Contact: Dot BD Solutions Limited

🏥 What you get with pharmacy license:
   • Complete allopathic pharmacy database (168K+ records)
   • License validity tracking & expiry alerts
   • Geographic distribution across Bangladesh
   • Contact information & operational status
   • Integration with medicine & doctor databases

📋 Alternative: You can still use the FREE import wizards to add your own pharmacy data.

Purchase your license today to unlock the complete BHPD pharmacy network!""")

            # Read and count total records
            with open(csv_file_path, 'r', encoding='utf-8') as file:
                csv_reader = csv.DictReader(file)
                total_count = sum(1 for row in csv_reader)

            self.total_records = total_count
            self.installation_log += f"Found {total_count:,} pharmacy records to install\n"

            # Clear existing records if any (with sudo)
            pharmacy_model = self.env['allopathic.retail.pharmacy'].sudo()
            existing_count = pharmacy_model.search_count([])
            if existing_count > 0:
                pharmacy_model.search([]).unlink()
                self.installation_log += f"Cleared {existing_count:,} existing records\n"

            # Install records in batches
            batch_size = 1000
            installed_count = 0

            with open(csv_file_path, 'r', encoding='utf-8') as file:
                csv_reader = csv.DictReader(file)
                batch_records = []

                for row in csv_reader:
                    # Prepare record data
                    record_data = self._prepare_pharmacy_record(row)
                    batch_records.append(record_data)

                    if len(batch_records) >= batch_size:
                        # Create batch (with sudo)
                        pharmacy_model.create(batch_records)
                        installed_count += len(batch_records)
                        self.installed_records = installed_count

                        # Update log
                        self.installation_log += f"Installed batch: {installed_count:,} records\n"
                        self.env.cr.commit()

                        # Clear batch
                        batch_records = []

                # Install remaining records (with sudo)
                if batch_records:
                    pharmacy_model.create(batch_records)
                    installed_count += len(batch_records)
                    self.installed_records = installed_count

            # Mark as completed
            self.state = 'completed'
            self.installation_log += f"\n✅ Installation completed successfully!\n"
            self.installation_log += f"Total records installed: {installed_count:,}\n"

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Installation Complete'),
                    'message': _('Successfully installed %s pharmacy records!') % f"{installed_count:,}",
                    'type': 'success',
                    'sticky': True
                }
            }

        except Exception as e:
            _logger.error("Pharmacy installation failed: %s", str(e))
            self.state = 'error'
            self.installation_log += f"\n❌ Installation failed: {str(e)}\n"
            raise UserError(_("Installation failed: %s") % str(e))

    def _prepare_pharmacy_record(self, csv_row):
        """Prepare pharmacy record data from CSV row"""
        from datetime import datetime

        # Helper function to parse dates
        def parse_date(date_str):
            if not date_str or date_str.strip() == '':
                return False
            try:
                # Try different date formats
                for fmt in ['%d-%m-%Y', '%Y-%m-%d', '%m/%d/%Y']:
                    try:
                        return datetime.strptime(date_str.strip(), fmt).date()
                    except ValueError:
                        continue
                return False
            except:
                return False

        return {
            'sl': int(csv_row.get('sl', 0)) if csv_row.get('sl', '').strip() else 0,
            'district': csv_row.get('district', '').strip(),
            'upazila_thana': csv_row.get('upazila_thana', '').strip(),
            'pharmacy_name': csv_row.get('pharmacy_name', '').strip(),
            'license_no': csv_row.get('license_no', '').strip(),
            'new_license_no': csv_row.get('new_license_no', '').strip(),
            'date_of_renewal': parse_date(csv_row.get('date_of_renewal', '')),
            'valid_upto': parse_date(csv_row.get('valid_upto', '')),
            'pharmacist_name': csv_row.get('pharmacist_name', '').strip(),
            'proprietor_name': csv_row.get('proprietor_name', '').strip(),
            'address': csv_row.get('address', '').strip(),
            'national_id': csv_row.get('national_id', '').strip(),
            'phone': csv_row.get('phone', '').strip(),
            'reg_no': csv_row.get('reg_no', '').strip(),
        }