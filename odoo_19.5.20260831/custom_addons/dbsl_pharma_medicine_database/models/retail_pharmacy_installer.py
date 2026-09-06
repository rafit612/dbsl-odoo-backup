# -*- coding: utf-8 -*-

import base64
import csv
import os
from datetime import datetime
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class RetailPharmacyInstaller(models.TransientModel):
    _name = 'retail.pharmacy.installer'
    _description = 'Retail Pharmacy Database Installer (All Types)'

    # Status tracking
    state = fields.Selection([
        ('start', 'Ready to Install'),
        ('installing', 'Installing'),
        ('done', 'Installation Complete'),
        ('error', 'Installation Error')
    ], string='Status', default='start', readonly=True)

    # Progress tracking
    total_records = fields.Integer(string='Total Records', readonly=True)
    processed_records = fields.Integer(string='Processed Records', readonly=True)
    created_records = fields.Integer(string='Created Records', readonly=True)
    skipped_records = fields.Integer(string='Skipped Records', readonly=True)
    error_records = fields.Integer(string='Error Records', readonly=True)

    # Statistics by type
    ayurvedic_count = fields.Integer(string='Ayurvedic Pharmacies', readonly=True)
    herbal_count = fields.Integer(string='Herbal Pharmacies', readonly=True)
    homeopathic_count = fields.Integer(string='Homeopathic Pharmacies', readonly=True)
    unani_count = fields.Integer(string='Unani Pharmacies', readonly=True)
    wholesale_count = fields.Integer(string='Wholesale Pharmacies', readonly=True)

    # Log
    installation_log = fields.Text(string='Installation Log', readonly=True)
    error_log = fields.Text(string='Error Log', readonly=True)

    # Options
    update_existing = fields.Boolean(string='Update Existing Records', default=False,
                                   help="Update existing records if they match by pharmacy name and district")
    skip_duplicates = fields.Boolean(string='Skip Duplicates', default=True,
                                   help="Skip records that already exist")

    def action_install_database(self):
        """Install the retail pharmacy database"""
        self.write({
            'state': 'installing',
            'processed_records': 0,
            'created_records': 0,
            'skipped_records': 0,
            'error_records': 0,
            'installation_log': 'Starting installation...\n',
            'error_log': ''
        })

        try:
            self._install_pharmacy_data()
            self.write({'state': 'done'})

            return {
                'type': 'ir.actions.act_window',
                'res_model': 'retail.pharmacy.installer',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
                'context': {'installation_completed': True}
            }

        except Exception as e:
            self.write({
                'state': 'error',
                'error_log': str(e)
            })
            raise UserError(_('Installation failed: %s') % str(e))

    def _install_pharmacy_data(self):
        """Install pharmacy data from CSV file"""
        # Path to the combined CSV file
        csv_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'document', 'retail_pharmacy_list',
            'improved_combined_retail_pharmacy_list.csv'
        )

        if not os.path.exists(csv_path):
            raise UserError(_('Combined pharmacy data file not found at: %s') % csv_path)

        log_lines = [f"Loading data from: {csv_path}"]

        # Read and process CSV data
        pharmacy_data = []
        type_counts = {
            'ayurvedic': 0,
            'herbal': 0,
            'homeopathic': 0,
            'unani': 0,
            'wholesale': 0
        }

        with open(csv_path, 'r', encoding='utf-8') as file:
            csv_reader = csv.DictReader(file)

            for row in csv_reader:
                try:
                    # Parse dates
                    date_of_renewal = None
                    valid_upto = None

                    if row.get('date_of_renewal'):
                        date_of_renewal = self._parse_date(row['date_of_renewal'])

                    if row.get('valid_upto'):
                        valid_upto = self._parse_date(row['valid_upto'])

                    pharmacy_record = {
                        'sl': row.get('sl', '').strip(),
                        'district': row.get('district', '').strip(),
                        'upazila': row.get('upazila', '').strip(),
                        'pharmacy_name': row.get('pharmacy_name', '').strip(),
                        'license_no': row.get('license_no', '').strip(),
                        'new_license': row.get('new_license', '').strip(),
                        'date_of_renewal': date_of_renewal,
                        'valid_upto': valid_upto,
                        'doctor_name': row.get('doctor_name', '').strip(),
                        'proprietor_name': row.get('proprietor_name', '').strip(),
                        'address': row.get('address', '').strip(),
                        'phone': row.get('phone', '').strip(),
                        'national_id': row.get('national_id', '').strip(),
                        'reg_no': row.get('reg_no', '').strip(),
                        'pharmacy_type': row.get('pharmacy_type', 'ayurvedic').strip(),
                    }

                    # Skip if missing essential data
                    if not pharmacy_record['pharmacy_name'] or not pharmacy_record['district']:
                        continue

                    pharmacy_data.append(pharmacy_record)
                    type_counts[pharmacy_record['pharmacy_type']] += 1

                except Exception as e:
                    _logger.warning(f"Error processing row: {row}, Error: {str(e)}")
                    continue

        self.write({
            'total_records': len(pharmacy_data),
            'ayurvedic_count': type_counts['ayurvedic'],
            'herbal_count': type_counts['herbal'],
            'homeopathic_count': type_counts['homeopathic'],
            'unani_count': type_counts['unani'],
            'wholesale_count': type_counts['wholesale']
        })

        log_lines.append(f"Found {len(pharmacy_data)} pharmacy records")
        log_lines.append(f"Ayurvedic: {type_counts['ayurvedic']}")
        log_lines.append(f"Herbal: {type_counts['herbal']}")
        log_lines.append(f"Homeopathic: {type_counts['homeopathic']}")
        log_lines.append(f"Unani: {type_counts['unani']}")
        log_lines.append(f"Wholesale: {type_counts['wholesale']}")

        # Process data in batches
        batch_size = 1000
        created_count = 0
        skipped_count = 0
        error_count = 0
        error_lines = []

        for i in range(0, len(pharmacy_data), batch_size):
            batch = pharmacy_data[i:i + batch_size]

            try:
                batch_created, batch_skipped, batch_errors = self._process_batch(batch)
                created_count += batch_created
                skipped_count += batch_skipped
                error_count += len(batch_errors)
                error_lines.extend(batch_errors)

                # Update progress
                processed = min(i + batch_size, len(pharmacy_data))
                self.write({
                    'processed_records': processed,
                    'created_records': created_count,
                    'skipped_records': skipped_count,
                    'error_records': error_count
                })

                log_lines.append(f"Processed batch {i//batch_size + 1}: {batch_created} created, {batch_skipped} skipped")

                # Commit every batch to avoid timeout
                self.env.cr.commit()

            except Exception as e:
                error_msg = f"Error processing batch {i//batch_size + 1}: {str(e)}"
                error_lines.append(error_msg)
                log_lines.append(error_msg)
                error_count += len(batch)

        # Final update
        log_lines.append(f"\nInstallation completed!")
        log_lines.append(f"Total processed: {len(pharmacy_data)}")
        log_lines.append(f"Created: {created_count}")
        log_lines.append(f"Skipped: {skipped_count}")
        log_lines.append(f"Errors: {error_count}")

        self.write({
            'installation_log': '\n'.join(log_lines),
            'error_log': '\n'.join(error_lines) if error_lines else 'No errors'
        })

    def _process_batch(self, batch_data):
        """Process a batch of pharmacy records"""
        created_count = 0
        skipped_count = 0
        error_list = []

        for data in batch_data:
            try:
                # Check for existing record
                existing = None
                if self.skip_duplicates or self.update_existing:
                    existing = self.env['retail.pharmacy'].search([
                        ('pharmacy_name', '=', data['pharmacy_name']),
                        ('district', '=', data['district']),
                        ('pharmacy_type', '=', data['pharmacy_type'])
                    ], limit=1)

                if existing:
                    if self.update_existing:
                        existing.write(data)
                        created_count += 1
                    else:
                        skipped_count += 1
                else:
                    self.env['retail.pharmacy'].create(data)
                    created_count += 1

            except Exception as e:
                error_msg = f"Error creating pharmacy '{data.get('pharmacy_name', 'Unknown')}': {str(e)}"
                error_list.append(error_msg)

        return created_count, skipped_count, error_list

    def _parse_date(self, date_str):
        """Parse date string in various formats"""
        if not date_str or date_str.strip() == '':
            return None

        date_str = date_str.strip()

        # Try different date formats
        date_formats = [
            '%d-%m-%Y',   # 01-04-2025
            '%Y-%m-%d',   # 2025-04-01
            '%d/%m/%Y',   # 01/04/2025
            '%Y/%m/%d',   # 2025/04/01
            '%d.%m.%Y',   # 01.04.2025
            '%Y.%m.%d',   # 2025.04.01
        ]

        for fmt in date_formats:
            try:
                return datetime.strptime(date_str, fmt).date()
            except ValueError:
                continue

        return None

    def action_view_pharmacies(self):
        """View installed pharmacies"""
        return {
            'name': _('Retail Pharmacies'),
            'type': 'ir.actions.act_window',
            'res_model': 'retail.pharmacy',
            'view_mode': 'list,form',
            'domain': [],
            'context': {}
        }

    def action_restart(self):
        """Restart the installer"""
        self.write({
            'state': 'start',
            'processed_records': 0,
            'created_records': 0,
            'skipped_records': 0,
            'error_records': 0,
            'installation_log': '',
            'error_log': ''
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'retail.pharmacy.installer',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new'
        }