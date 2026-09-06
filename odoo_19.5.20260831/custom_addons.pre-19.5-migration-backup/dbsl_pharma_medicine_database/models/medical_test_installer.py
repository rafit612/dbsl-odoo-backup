# -*- coding: utf-8 -*-

import csv
import os
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class MedicalTestInstaller(models.TransientModel):
    _name = 'medical.test.installer'
    _description = 'Medical Test Database Installer'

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

    # Statistics by category
    hematology_count = fields.Integer(string='Hematology Tests', readonly=True)
    diabetes_count = fields.Integer(string='Diabetes Tests', readonly=True)
    liver_count = fields.Integer(string='Liver Function Tests', readonly=True)
    kidney_count = fields.Integer(string='Kidney Function Tests', readonly=True)
    thyroid_count = fields.Integer(string='Thyroid Tests', readonly=True)
    cardiac_count = fields.Integer(string='Cardiac Tests', readonly=True)
    other_count = fields.Integer(string='Other Tests', readonly=True)

    # Reference range statistics
    tests_with_references = fields.Integer(string='Tests with Reference Ranges', readonly=True)
    reference_coverage = fields.Float(string='Reference Coverage %', readonly=True)

    # Log
    installation_log = fields.Text(string='Installation Log', readonly=True)
    error_log = fields.Text(string='Error Log', readonly=True)

    # Options
    update_existing = fields.Boolean(string='Update Existing Records', default=False,
                                   help="Update existing records if they match by name")
    skip_duplicates = fields.Boolean(string='Skip Duplicates', default=True,
                                   help="Skip records that already exist")

    def action_install_database(self):
        """Install the medical test database"""
        self.write({
            'state': 'installing',
            'processed_records': 0,
            'created_records': 0,
            'skipped_records': 0,
            'error_records': 0,
            'installation_log': 'Starting medical test database installation...\n',
            'error_log': ''
        })

        try:
            self._install_test_data()
            self.write({'state': 'done'})

            return {
                'type': 'ir.actions.act_window',
                'res_model': 'medical.test.installer',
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

    def _install_test_data(self):
        """Install test data from CSV file"""
        # Path to the enhanced CSV file with reference ranges
        csv_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'document', 'medical_test',
            'final_enhanced_medical_tests_with_references.enhanced.csv'
        )

        if not os.path.exists(csv_path):
            raise UserError("""🚫 ENHANCED MEDICAL TEST DATABASE NOT AVAILABLE

❌ The comprehensive enhanced medical test database (897+ records with reference ranges) is not available in this installation.

💰 This is a LICENSED DATASET available for purchase from:
   📧 Email: info@dotbdsolutions.com
   🌐 Website: https://www.dotbdsolutions.com
   📞 Contact: Dot BD Solutions Limited

🧪 What you get with enhanced medical test license:
   • Complete medical test database (897+ records)
   • 13 test categories (Hematology, Diabetes, Liver, etc.)
   • Pricing information with currency support
   • Sample requirements & reporting times
   • ✨ REFERENCE RANGES (Male, Female, Child, Adult)
   • Clinical significance & measurement units
   • Reference sources & confidence scores
   • 75.7% coverage of tests with reference ranges
   • Integration with doctor & facility databases

📋 Alternative: You can still use the FREE import wizards to add your own test data.

Purchase your license today to unlock the complete BHPD enhanced medical test catalog!""")

        log_lines = [f"Loading data from: {csv_path}"]

        # Category mapping from CSV to model
        category_mapping = {
            'Hematology': 'hematology',
            'Diabetes/Endocrinology': 'diabetes',
            'Lipid Profile': 'lipid',
            'Liver Function': 'liver',
            'Kidney Function': 'kidney',
            'Thyroid Function': 'thyroid',
            'Cardiac Markers': 'cardiac',
            'Vitamins': 'vitamins',
            'Hormones': 'hormones',
            'Urine Analysis': 'urine',
            'Microbiology': 'microbiology',
            'Tumor Markers': 'tumor',
            'General Laboratory': 'general'
        }

        # Test type mapping
        test_type_mapping = {
            'Profile Test': 'profile',
            'Culture Test': 'culture',
            '24-Hour Test': '24hour',
            'Single Test': 'single'
        }

        # Sample type mapping
        sample_type_mapping = {
            'Blood': 'blood',
            'Urine': 'urine',
            'Stool': 'stool',
            'Sputum': 'sputum',
            'Saliva': 'saliva'
        }

        # Read and process CSV data
        test_data = []
        category_counts = {
            'hematology': 0,
            'diabetes': 0,
            'liver': 0,
            'kidney': 0,
            'thyroid': 0,
            'cardiac': 0,
            'other': 0
        }

        with open(csv_path, 'r', encoding='utf-8') as file:
            csv_reader = csv.DictReader(file)

            for row in csv_reader:
                try:
                    # Map category
                    category_csv = row.get('category', 'General Laboratory').strip()
                    category = category_mapping.get(category_csv, 'general')

                    # Count by category
                    if category in category_counts:
                        category_counts[category] += 1
                    else:
                        category_counts['other'] += 1

                    # Map test type
                    test_type_csv = row.get('test_type', 'Single Test').strip()
                    test_type = test_type_mapping.get(test_type_csv, 'single')

                    # Map sample type
                    sample_type_csv = row.get('sample_type', 'Blood').strip()
                    sample_type = sample_type_mapping.get(sample_type_csv, 'blood')

                    test_record = {
                        'name': row.get('name', '').strip(),
                        'category': category,
                        'test_type': test_type,
                        'price': float(row.get('price', 0) or 0),
                        'currency': row.get('currency', 'BDT').strip(),
                        'description': row.get('description', '').strip(),
                        'sample_type': sample_type,
                        'reporting_time': row.get('reporting_time', '').strip(),
                        'is_active': row.get('is_active', 'True').strip().lower() == 'true',
                        'active': True,

                        # Reference ranges from enhanced CSV
                        'reference_range_male': row.get('male_range', '').strip(),
                        'reference_range_female': row.get('female_range', '').strip(),
                        'reference_range_child': row.get('child_range', '').strip(),
                        'reference_range_adult': row.get('adult_range', '').strip(),
                        'unit': row.get('unit', '').strip(),
                        'clinical_significance': row.get('clinical_significance', '').strip(),
                        'reference_source': row.get('reference_source', '').strip(),

                        # Enhanced CSV fields
                        'match_confidence': float(row.get('match_confidence', 0) or 0),
                        'extraction_method': row.get('extraction_method', '').strip(),
                        'range_validation_score': float(row.get('range_validation_score', 0) or 0),
                        'total_quality_score': float(row.get('total_quality_score', 0) or 0),
                        'quality_score': float(row.get('quality_score', 0) or 0),
                        'test_indication': row.get('test_indication', '').strip(),
                        'sample_requirements': row.get('sample_requirements', '').strip(),
                        'reference_validity': row.get('reference_validity', '').strip(),
                        'subcategory': row.get('subcategory', '').strip(),
                        'demographics_info': row.get('demographics_info', '').strip(),
                        'additional_range_info': row.get('additional_range_info', '').strip()
                    }

                    # Skip if missing essential data
                    if not test_record['name']:
                        continue

                    test_data.append(test_record)

                except Exception as e:
                    _logger.warning(f"Error processing row: {row}, Error: {str(e)}")
                    continue

        # Count tests with reference ranges
        tests_with_references = sum(1 for data in test_data
                                  if data.get('reference_range_male') or
                                     data.get('reference_range_female') or
                                     data.get('reference_range_adult'))

        coverage_percentage = (tests_with_references / len(test_data) * 100) if test_data else 0

        self.write({
            'total_records': len(test_data),
            'hematology_count': category_counts['hematology'],
            'diabetes_count': category_counts['diabetes'],
            'liver_count': category_counts['liver'],
            'kidney_count': category_counts['kidney'],
            'thyroid_count': category_counts['thyroid'],
            'cardiac_count': category_counts['cardiac'],
            'other_count': category_counts['other'],
            'tests_with_references': tests_with_references,
            'reference_coverage': coverage_percentage
        })

        log_lines.append(f"Found {len(test_data)} enhanced test records")
        log_lines.append(f"Tests with reference ranges: {tests_with_references} ({coverage_percentage:.1f}%)")
        log_lines.append(f"Hematology: {category_counts['hematology']}")
        log_lines.append(f"Diabetes: {category_counts['diabetes']}")
        log_lines.append(f"Liver Function: {category_counts['liver']}")
        log_lines.append(f"Kidney Function: {category_counts['kidney']}")
        log_lines.append(f"Thyroid: {category_counts['thyroid']}")
        log_lines.append(f"Cardiac: {category_counts['cardiac']}")
        log_lines.append(f"Other: {category_counts['other']}")

        # Process data in batches
        batch_size = 100
        created_count = 0
        skipped_count = 0
        error_count = 0
        error_lines = []

        for i in range(0, len(test_data), batch_size):
            batch = test_data[i:i + batch_size]

            try:
                batch_created, batch_skipped, batch_errors = self._process_batch(batch)
                created_count += batch_created
                skipped_count += batch_skipped
                error_count += len(batch_errors)
                error_lines.extend(batch_errors)

                # Update progress
                processed = min(i + batch_size, len(test_data))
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
        log_lines.append(f"Total processed: {len(test_data)}")
        log_lines.append(f"Created: {created_count}")
        log_lines.append(f"Skipped: {skipped_count}")
        log_lines.append(f"Errors: {error_count}")

        self.write({
            'installation_log': '\n'.join(log_lines),
            'error_log': '\n'.join(error_lines) if error_lines else 'No errors'
        })

    def _process_batch(self, batch_data):
        """Process a batch of test records"""
        created_count = 0
        skipped_count = 0
        error_list = []

        for data in batch_data:
            try:
                # Check for existing record
                existing = None
                if self.skip_duplicates or self.update_existing:
                    existing = self.env['medical.test'].search([
                        ('name', '=', data['name'])
                    ], limit=1)

                if existing:
                    if self.update_existing:
                        existing.write(data)
                        created_count += 1
                    else:
                        skipped_count += 1
                else:
                    self.env['medical.test'].create(data)
                    created_count += 1

            except Exception as e:
                error_msg = f"Error creating test '{data.get('name', 'Unknown')}': {str(e)}"
                error_list.append(error_msg)

        return created_count, skipped_count, error_list

    def action_view_tests(self):
        """View installed tests"""
        return {
            'name': _('Medical Tests'),
            'type': 'ir.actions.act_window',
            'res_model': 'medical.test',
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
            'res_model': 'medical.test.installer',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new'
        }