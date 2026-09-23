# -*- coding: utf-8 -*-

import csv
import os
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class MedicalFacilityInstaller(models.TransientModel):
    _name = 'medical.facility.installer'
    _description = 'Medical Facility Database Installer'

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
    hospital_count = fields.Integer(string='Hospitals', readonly=True)
    clinic_count = fields.Integer(string='Clinics', readonly=True)
    health_center_count = fields.Integer(string='Health Centers', readonly=True)
    medical_college_count = fields.Integer(string='Medical Colleges', readonly=True)
    other_facilities_count = fields.Integer(string='Other Facilities', readonly=True)

    # Statistics by division
    dhaka_count = fields.Integer(string='Dhaka Division', readonly=True)
    chittagong_count = fields.Integer(string='Chittagong Division', readonly=True)
    rajshahi_count = fields.Integer(string='Rajshahi Division', readonly=True)
    khulna_count = fields.Integer(string='Khulna Division', readonly=True)
    barisal_count = fields.Integer(string='Barisal Division', readonly=True)
    sylhet_count = fields.Integer(string='Sylhet Division', readonly=True)
    rangpur_count = fields.Integer(string='Rangpur Division', readonly=True)
    mymensingh_count = fields.Integer(string='Mymensingh Division', readonly=True)

    # Private vs Government
    private_count = fields.Integer(string='Private Facilities', readonly=True)
    government_count = fields.Integer(string='Government Facilities', readonly=True)

    # Log
    installation_log = fields.Text(string='Installation Log', readonly=True)
    error_log = fields.Text(string='Error Log', readonly=True)

    # Options
    update_existing = fields.Boolean(string='Update Existing Records', default=False,
                                   help="Update existing records if they match by name and district")
    skip_duplicates = fields.Boolean(string='Skip Duplicates', default=True,
                                   help="Skip records that already exist")

    def action_install_database(self):
        """Install the medical facility database"""
        self.write({
            'state': 'installing',
            'processed_records': 0,
            'created_records': 0,
            'skipped_records': 0,
            'error_records': 0,
            'installation_log': 'Starting medical facility installation...\n',
            'error_log': ''
        })

        try:
            self._install_facility_data()
            self.write({'state': 'done'})

            return {
                'type': 'ir.actions.act_window',
                'res_model': 'medical.facility.installer',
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

    def _install_facility_data(self):
        """Install facility data from CSV file"""
        # Path to the CSV file
        csv_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'document',
            'medical_facilities.csv'
        )

        if not os.path.exists(csv_path):
            raise UserError("""🚫 PREMIUM MEDICAL FACILITY DATABASE NOT AVAILABLE

❌ The comprehensive medical facility database (38.8K+ records) is not available in this installation.

💰 This is a LICENSED DATASET available for purchase from:
   📧 Email: info@dotbdsolutions.com
   🌐 Website: https://www.dotbdsolutions.com
   📞 Contact: Dot BD Solutions Limited

🏥 What you get with facility license:
   • Complete medical facility database (38.8K+ records)
   • Hospital, clinic & health center registry
   • Government & private facility categorization
   • Division-wise facility distribution
   • Contact information & operational status
   • Integration with doctor & medicine databases

📋 Alternative: You can still use the FREE import wizards to add your own facility data.

Purchase your license today to unlock the complete BHPD healthcare network!""")

        log_lines = [f"Loading data from: {csv_path}"]

        # Read and process CSV data
        facility_data = []
        type_counts = {
            'hospital': 0,
            'clinic': 0,
            'health_center': 0,
            'medical_college': 0,
            'other': 0
        }

        division_counts = {
            'Dhaka': 0,
            'Chittagong': 0,
            'Rajshahi': 0,
            'Khulna': 0,
            'Barisal': 0,
            'Sylhet': 0,
            'Rangpur': 0,
            'Mymensingh': 0
        }

        private_count = 0
        government_count = 0

        with open(csv_path, 'r', encoding='utf-8') as file:
            csv_reader = csv.DictReader(file)

            for row in csv_reader:
                try:
                    # Determine if facility is private
                    is_private = row.get('Private', '0').strip() == '1'
                    if is_private:
                        private_count += 1
                    else:
                        government_count += 1

                    # Count by division
                    division = row.get('Division', '').strip()
                    if division in division_counts:
                        division_counts[division] += 1

                    # Count by facility type
                    facility_type = row.get('Type', '').strip().lower()
                    if 'hospital' in facility_type:
                        type_counts['hospital'] += 1
                    elif 'clinic' in facility_type:
                        type_counts['clinic'] += 1
                    elif 'health center' in facility_type or 'community' in facility_type:
                        type_counts['health_center'] += 1
                    elif 'medical college' in facility_type or 'college' in facility_type:
                        type_counts['medical_college'] += 1
                    else:
                        type_counts['other'] += 1

                    facility_record = {
                        'facility_id': row.get('Id', '').strip(),
                        'name': row.get('Name', '').strip(),
                        'name_bangla': row.get('Name (Bangla)', '').strip(),
                        'code': row.get('Code', '').strip(),
                        'email': row.get('Email', '').strip(),
                        'agency': row.get('Agency', '').strip(),
                        'facility_type': row.get('Type', '').strip(),
                        'division': division,
                        'district': row.get('District', '').strip(),
                        'city_corporation': row.get('City Corporation', '').strip(),
                        'upazila': row.get('Upazila', '').strip(),
                        'paurasava': row.get('Paurasava', '').strip(),
                        'union': row.get('Union', '').strip(),
                        'is_private': is_private,
                        'operational_status': 'active',  # Default to active
                        'is_active': True,
                        'active': True
                    }

                    # Skip if missing essential data
                    if not facility_record['name'] or not facility_record['district']:
                        continue

                    facility_data.append(facility_record)

                except Exception as e:
                    _logger.warning(f"Error processing row: {row}, Error: {str(e)}")
                    continue

        self.write({
            'total_records': len(facility_data),
            'hospital_count': type_counts['hospital'],
            'clinic_count': type_counts['clinic'],
            'health_center_count': type_counts['health_center'],
            'medical_college_count': type_counts['medical_college'],
            'other_facilities_count': type_counts['other'],
            'dhaka_count': division_counts['Dhaka'],
            'chittagong_count': division_counts['Chittagong'],
            'rajshahi_count': division_counts['Rajshahi'],
            'khulna_count': division_counts['Khulna'],
            'barisal_count': division_counts['Barisal'],
            'sylhet_count': division_counts['Sylhet'],
            'rangpur_count': division_counts['Rangpur'],
            'mymensingh_count': division_counts['Mymensingh'],
            'private_count': private_count,
            'government_count': government_count
        })

        log_lines.append(f"Found {len(facility_data)} facility records")
        log_lines.append(f"Hospitals: {type_counts['hospital']}")
        log_lines.append(f"Clinics: {type_counts['clinic']}")
        log_lines.append(f"Health Centers: {type_counts['health_center']}")
        log_lines.append(f"Medical Colleges: {type_counts['medical_college']}")
        log_lines.append(f"Other Facilities: {type_counts['other']}")
        log_lines.append(f"Private: {private_count}, Government: {government_count}")

        # Process data in batches
        batch_size = 1000
        created_count = 0
        skipped_count = 0
        error_count = 0
        error_lines = []

        for i in range(0, len(facility_data), batch_size):
            batch = facility_data[i:i + batch_size]

            try:
                batch_created, batch_skipped, batch_errors = self._process_batch(batch)
                created_count += batch_created
                skipped_count += batch_skipped
                error_count += len(batch_errors)
                error_lines.extend(batch_errors)

                # Update progress
                processed = min(i + batch_size, len(facility_data))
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
        log_lines.append(f"Total processed: {len(facility_data)}")
        log_lines.append(f"Created: {created_count}")
        log_lines.append(f"Skipped: {skipped_count}")
        log_lines.append(f"Errors: {error_count}")

        self.write({
            'installation_log': '\n'.join(log_lines),
            'error_log': '\n'.join(error_lines) if error_lines else 'No errors'
        })

    def _process_batch(self, batch_data):
        """Process a batch of facility records"""
        created_count = 0
        skipped_count = 0
        error_list = []

        for data in batch_data:
            try:
                # Check for existing record
                existing = None
                if self.skip_duplicates or self.update_existing:
                    existing = self.env['medical.facility'].search([
                        ('name', '=', data['name']),
                        ('district', '=', data['district'])
                    ], limit=1)

                if existing:
                    if self.update_existing:
                        existing.write(data)
                        created_count += 1
                    else:
                        skipped_count += 1
                else:
                    self.env['medical.facility'].create(data)
                    created_count += 1

            except Exception as e:
                error_msg = f"Error creating facility '{data.get('name', 'Unknown')}': {str(e)}"
                error_list.append(error_msg)

        return created_count, skipped_count, error_list

    def action_view_facilities(self):
        """View installed facilities"""
        return {
            'name': _('Medical Facilities'),
            'type': 'ir.actions.act_window',
            'res_model': 'medical.facility',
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
            'res_model': 'medical.facility.installer',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new'
        }