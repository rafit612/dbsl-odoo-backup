# -*- coding: utf-8 -*-

import csv
import os
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class DoctorInstaller(models.TransientModel):
    _name = 'doctor.installer'
    _description = 'Doctor Database Installer'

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

    # Statistics by specialization
    general_count = fields.Integer(string='General Medicine', readonly=True)
    cardiology_count = fields.Integer(string='Cardiology', readonly=True)
    neurology_count = fields.Integer(string='Neurology', readonly=True)
    pediatrics_count = fields.Integer(string='Pediatrics', readonly=True)
    surgery_count = fields.Integer(string='Surgery', readonly=True)
    other_count = fields.Integer(string='Other Specializations', readonly=True)

    # Log
    installation_log = fields.Text(string='Installation Log', readonly=True)
    error_log = fields.Text(string='Error Log', readonly=True)

    # Options
    update_existing = fields.Boolean(string='Update Existing Records', default=False,
                                   help="Update existing records if they match by name")
    skip_duplicates = fields.Boolean(string='Skip Duplicates', default=True,
                                   help="Skip records that already exist")

    def action_install_database(self):
        """Install the doctor database"""
        self.write({
            'state': 'installing',
            'processed_records': 0,
            'created_records': 0,
            'skipped_records': 0,
            'error_records': 0,
            'installation_log': 'Starting doctor database installation...\n',
            'error_log': ''
        })

        try:
            self._install_doctor_data()
            self.write({'state': 'done'})

            return {
                'type': 'ir.actions.act_window',
                'res_model': 'doctor.installer',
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

    def _install_doctor_data(self):
        """Install doctor data from CSV file"""
        # Path to the CSV file
        csv_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'document', 'doctor_list',
            'cleaned_doctors_list.csv'
        )

        if not os.path.exists(csv_path):
            raise UserError("""🚫 PREMIUM DOCTOR DATABASE NOT AVAILABLE

❌ The comprehensive doctor database (673+ records) is not available in this installation.

💰 This is a LICENSED DATASET available for purchase from:
   📧 Email: info@dotbdsolutions.com
   🌐 Website: https://www.dotbdsolutions.com
   📞 Contact: Dot BD Solutions Limited

👨‍⚕️ What you get with doctor license:
   • Complete doctor database (673+ records)
   • BMDC registration tracking & practice status
   • Specialization & qualification details
   • Chamber locations & appointment fees
   • Professional experience tracking
   • Integration with facility & medicine databases

📋 Alternative: You can still use the FREE import wizards to add your own doctor data.

Purchase your license today to unlock the complete BHPD medical professional network!""")

        log_lines = [f"Loading data from: {csv_path}"]

        # Read and process CSV data
        doctor_data = []
        specialization_counts = {
            'general': 0,
            'cardiology': 0,
            'neurology': 0,
            'pediatrics': 0,
            'surgery': 0,
            'other': 0
        }

        with open(csv_path, 'r', encoding='utf-8') as file:
            csv_reader = csv.DictReader(file)

            for row in csv_reader:
                try:
                    # Map CSV data to model fields
                    specialization = row.get('specialization', 'General Medicine').strip()

                    # Count by specialization
                    if 'General' in specialization or 'Medicine' in specialization:
                        specialization_counts['general'] += 1
                    elif 'Cardio' in specialization:
                        specialization_counts['cardiology'] += 1
                    elif 'Neuro' in specialization:
                        specialization_counts['neurology'] += 1
                    elif 'Pediatric' in specialization:
                        specialization_counts['pediatrics'] += 1
                    elif 'Surgery' in specialization:
                        specialization_counts['surgery'] += 1
                    else:
                        specialization_counts['other'] += 1

                    doctor_record = {
                        'name': row.get('name', '').strip(),
                        'qualification': row.get('qualification', '').strip(),
                        'specialization': specialization,
                        'designation': row.get('designation', 'Medical Officer').strip(),
                        'chamber_address': row.get('chamber_address', '').strip(),
                        'phone': row.get('phone', '').strip(),
                        'bmdc_reg_no': row.get('bmdc_reg_no', '').strip(),
                        'experience_years': int(row.get('experience_years', 0) or 0),
                        'practice_status': row.get('practice_status', 'active').strip(),
                        'has_chamber': bool(row.get('chamber_address', '').strip()),
                        'is_active': True,
                        'active': True
                    }

                    # Skip if missing essential data
                    if not doctor_record['name']:
                        continue

                    doctor_data.append(doctor_record)

                except Exception as e:
                    _logger.warning(f"Error processing row: {row}, Error: {str(e)}")
                    continue

        self.write({
            'total_records': len(doctor_data),
            'general_count': specialization_counts['general'],
            'cardiology_count': specialization_counts['cardiology'],
            'neurology_count': specialization_counts['neurology'],
            'pediatrics_count': specialization_counts['pediatrics'],
            'surgery_count': specialization_counts['surgery'],
            'other_count': specialization_counts['other']
        })

        log_lines.append(f"Found {len(doctor_data)} doctor records")
        log_lines.append(f"General Medicine: {specialization_counts['general']}")
        log_lines.append(f"Cardiology: {specialization_counts['cardiology']}")
        log_lines.append(f"Neurology: {specialization_counts['neurology']}")
        log_lines.append(f"Pediatrics: {specialization_counts['pediatrics']}")
        log_lines.append(f"Surgery: {specialization_counts['surgery']}")
        log_lines.append(f"Other: {specialization_counts['other']}")

        # Process data in batches
        batch_size = 100
        created_count = 0
        skipped_count = 0
        error_count = 0
        error_lines = []

        for i in range(0, len(doctor_data), batch_size):
            batch = doctor_data[i:i + batch_size]

            try:
                batch_created, batch_skipped, batch_errors = self._process_batch(batch)
                created_count += batch_created
                skipped_count += batch_skipped
                error_count += len(batch_errors)
                error_lines.extend(batch_errors)

                # Update progress
                processed = min(i + batch_size, len(doctor_data))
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
        log_lines.append(f"Total processed: {len(doctor_data)}")
        log_lines.append(f"Created: {created_count}")
        log_lines.append(f"Skipped: {skipped_count}")
        log_lines.append(f"Errors: {error_count}")

        self.write({
            'installation_log': '\n'.join(log_lines),
            'error_log': '\n'.join(error_lines) if error_lines else 'No errors'
        })

    def _process_batch(self, batch_data):
        """Process a batch of doctor records"""
        created_count = 0
        skipped_count = 0
        error_list = []

        for data in batch_data:
            try:
                # Check for existing record
                existing = None
                if self.skip_duplicates or self.update_existing:
                    existing = self.env['medical.doctor'].search([
                        ('name', '=', data['name'])
                    ], limit=1)

                if existing:
                    if self.update_existing:
                        existing.write(data)
                        created_count += 1
                    else:
                        skipped_count += 1
                else:
                    self.env['medical.doctor'].create(data)
                    created_count += 1

            except Exception as e:
                error_msg = f"Error creating doctor '{data.get('name', 'Unknown')}': {str(e)}"
                error_list.append(error_msg)

        return created_count, skipped_count, error_list

    def action_view_doctors(self):
        """View installed doctors"""
        return {
            'name': _('Medical Doctors'),
            'type': 'ir.actions.act_window',
            'res_model': 'medical.doctor',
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
            'res_model': 'doctor.installer',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new'
        }