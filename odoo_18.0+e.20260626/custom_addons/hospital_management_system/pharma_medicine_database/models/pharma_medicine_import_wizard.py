# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
import base64
import io
import csv
import logging
import xlrd
import openpyxl
from openpyxl import load_workbook

_logger = logging.getLogger(__name__)


class PharmaMedicineImportWizard(models.TransientModel):
    _name = 'pharma.medicine.import.wizard'
    _description = 'Pharma Medicine Import Wizard'

    # Basic Configuration
    import_file = fields.Binary(string="Import File", required=True,
                               help="Upload Excel (.xlsx/.xls) or CSV file containing medicine data")
    file_name = fields.Char(string="File Name")

    # Import Options
    skip_duplicates = fields.Boolean(string="Skip Duplicates", default=True,
                                   help="Skip records that already exist instead of showing error")
    update_existing = fields.Boolean(string="Update Existing Records", default=False,
                                   help="Update existing records with new data")
    header_row = fields.Integer(string="Header Row", default=1,
                              help="Row number containing column headers (1-based)")

    # Import State and Results
    state = fields.Selection([
        ('draft', 'Upload File'),
        ('imported', 'Import Complete'),
        ('error', 'Import Error')
    ], string="State", default='draft')

    # Statistics
    total_records = fields.Integer(string="Total Records", readonly=True)
    imported_count = fields.Integer(string="Successfully Imported", readonly=True)
    skipped_count = fields.Integer(string="Skipped (Duplicates)", readonly=True)
    updated_count = fields.Integer(string="Updated Records", readonly=True)
    error_count = fields.Integer(string="Errors", readonly=True)

    # Results and Logs
    import_log = fields.Text(string="Import Log", readonly=True)
    error_log = fields.Text(string="Error Details", readonly=True)

    @api.model
    def default_get(self, fields_list):
        result = super().default_get(fields_list)
        # Set default instructions
        result['import_log'] = self._get_import_instructions()
        return result

    def _get_import_instructions(self):
        return """📋 IMPORT INSTRUCTIONS:

🔹 SUPPORTED FILE FORMATS:
   • Excel files (.xlsx, .xls)
   • CSV files (.csv)

🔹 REQUIRED COLUMNS:
   • Manufacturer Name (required)
   • Generic Name (required)
   • Strength (required)
   • Medicine Type (required): tablet, capsule, syrup, injection, etc.

🔹 OPTIONAL COLUMNS:
   • Brand Name
   • Dosage Description
   • Price
   • Use For
   • DAR (Drug Administration Record)
   • Category
   • Side Effects
   • Contraindications
   • Warnings

🔹 IMPORT OPTIONS:
   • Skip Duplicates: Ignore records that already exist
   • Update Existing: Modify existing records with new data
   • Header Row: Specify which row contains column names

🔹 TIPS FOR SUCCESSFUL IMPORT:
   ✅ Ensure column headers match field names exactly
   ✅ Use proper medicine types: tablet, capsule, syrup, injection, ointment, drops, inhaler, suppository, patch, other
   ✅ Use valid categories: antibiotic, analgesic, antacid, vitamin, cardiac, diabetic, respiratory, neurological, gastrointestinal, dermatological, ophthalmological, gynecological, pediatric, other
   ✅ Verify data quality before import
   ✅ Test with small files first

📤 Ready to import? Upload your file and click 'Import Data'!"""

    def action_import_data(self):
        """Main import action"""
        if not self.import_file:
            raise UserError("Please upload a file to import.")

        try:
            # Decode file
            file_data = base64.b64decode(self.import_file)

            # Determine file type and process
            if self.file_name.lower().endswith('.csv'):
                data = self._process_csv_file(file_data)
            elif self.file_name.lower().endswith(('.xlsx', '.xls')):
                data = self._process_excel_file(file_data)
            else:
                raise UserError("Unsupported file format. Please upload CSV or Excel files only.")

            # Import the data
            result = self._import_medicine_data(data)

            # Update wizard state
            self.write({
                'state': 'imported',
                'total_records': result['total'],
                'imported_count': result['imported'],
                'skipped_count': result['skipped'],
                'updated_count': result['updated'],
                'error_count': result['errors'],
                'import_log': result['log'],
                'error_log': result['error_details']
            })

            # Return action to show results
            return {
                'type': 'ir.actions.act_window',
                'name': 'Import Results',
                'res_model': 'pharma.medicine.import.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
                'context': {'default_state': 'imported'}
            }

        except Exception as e:
            _logger.error(f"Import error: {str(e)}")
            self.write({
                'state': 'error',
                'error_log': f"Import failed: {str(e)}"
            })
            raise UserError(f"Import failed: {str(e)}")

    def _process_csv_file(self, file_data):
        """Process CSV file and return structured data"""
        try:
            # Try different encodings
            for encoding in ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252']:
                try:
                    content = file_data.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                raise UserError("Unable to decode CSV file. Please ensure it's in UTF-8 format.")

            # Parse CSV
            csv_reader = csv.DictReader(io.StringIO(content))
            data = []

            for row_num, row in enumerate(csv_reader, start=2):  # Start from 2 (after header)
                if any(row.values()):  # Skip empty rows
                    # Clean and prepare row data
                    clean_row = {k.strip().lower().replace(' ', '_'): v.strip() if isinstance(v, str) else v
                               for k, v in row.items() if k}
                    clean_row['row_number'] = row_num
                    data.append(clean_row)

            return data

        except Exception as e:
            raise UserError(f"Error processing CSV file: {str(e)}")

    def _process_excel_file(self, file_data):
        """Process Excel file and return structured data"""
        try:
            # Load workbook
            workbook = load_workbook(io.BytesIO(file_data), read_only=True)
            sheet = workbook.active

            # Get headers from specified row
            headers = []
            header_row = sheet[self.header_row]
            for cell in header_row:
                if cell.value:
                    headers.append(str(cell.value).strip().lower().replace(' ', '_'))
                else:
                    headers.append('')

            # Process data rows
            data = []
            for row_num, row in enumerate(sheet.iter_rows(min_row=self.header_row + 1, values_only=True),
                                        start=self.header_row + 1):
                if any(row):  # Skip empty rows
                    row_data = {}
                    for col_idx, value in enumerate(row):
                        if col_idx < len(headers) and headers[col_idx]:
                            row_data[headers[col_idx]] = str(value).strip() if value is not None else ''

                    if row_data:  # Only add non-empty rows
                        row_data['row_number'] = row_num
                        data.append(row_data)

            workbook.close()
            return data

        except Exception as e:
            raise UserError(f"Error processing Excel file: {str(e)}")

    def _import_medicine_data(self, data):
        """Import medicine data with proper validation and error handling"""
        if not data:
            raise UserError("No data found in the file.")

        # Initialize counters
        total = len(data)
        imported = 0
        skipped = 0
        updated = 0
        errors = 0

        log_lines = [f"🚀 Starting import of {total} records...\n"]
        error_details = []

        # Field mapping dictionary
        field_mapping = {
            'manufacturer_name': ['manufacturer_name', 'manufacturer', 'company_name', 'company'],
            'brand_name': ['brand_name', 'brand', 'trade_name'],
            'generic_name': ['generic_name', 'generic', 'drug_name', 'medicine_name'],
            'strength': ['strength', 'dose', 'dosage_strength'],
            'medicine_type': ['medicine_type', 'type', 'form', 'dosage_form'],
            'category': ['category', 'medicine_category', 'drug_category'],
            'dosage_description': ['dosage_description', 'dosage', 'description'],
            'price': ['price', 'cost', 'amount'],
            'use_for': ['use_for', 'indication', 'uses', 'medical_use'],
            'dar': ['dar', 'notes', 'remarks'],
            'side_effects': ['side_effects', 'adverse_effects'],
            'contraindications': ['contraindications', 'contraindication'],
            'warnings': ['warnings', 'warning', 'precautions']
        }

        # Prepare context for import
        context = dict(self.env.context)
        if self.skip_duplicates:
            context['skip_duplicates'] = True

        # Process each record
        records_to_create = []
        records_to_update = []

        for row_data in data:
            try:
                # Map fields from file to model fields
                medicine_data = self._map_row_to_medicine_data(row_data, field_mapping)

                # Validate required fields
                validation_result = self._validate_medicine_data(medicine_data, row_data.get('row_number', ''))
                if not validation_result['valid']:
                    error_details.append(validation_result['error'])
                    errors += 1
                    continue

                # Check for existing record
                existing_record = self._find_existing_medicine(medicine_data)

                if existing_record:
                    if self.update_existing:
                        # Update existing record
                        existing_record.write(medicine_data)
                        updated += 1
                        log_lines.append(f"✅ Row {row_data.get('row_number', '')}: Updated existing medicine")
                    elif self.skip_duplicates:
                        # Skip duplicate
                        skipped += 1
                        log_lines.append(f"⏭️ Row {row_data.get('row_number', '')}: Skipped duplicate")
                    else:
                        # Report as error
                        error_details.append(f"Row {row_data.get('row_number', '')}: Duplicate medicine found")
                        errors += 1
                else:
                    # Prepare for creation
                    records_to_create.append(medicine_data)

            except Exception as e:
                error_details.append(f"Row {row_data.get('row_number', '')}: {str(e)}")
                errors += 1

        # Bulk create new records
        if records_to_create:
            try:
                created_records = self.env['pharma.medicine.database'].with_context(context).create(records_to_create)
                imported = len(created_records)
                log_lines.append(f"✅ Successfully created {imported} new medicine records")
            except Exception as e:
                error_details.append(f"Bulk creation error: {str(e)}")
                errors += len(records_to_create)

        # Prepare final log
        log_lines.extend([
            f"\n📊 IMPORT SUMMARY:",
            f"Total Records: {total}",
            f"Successfully Imported: {imported}",
            f"Updated: {updated}",
            f"Skipped (Duplicates): {skipped}",
            f"Errors: {errors}",
            f"\n{'✅ Import completed successfully!' if errors == 0 else '⚠️ Import completed with errors.'}"
        ])

        return {
            'total': total,
            'imported': imported,
            'skipped': skipped,
            'updated': updated,
            'errors': errors,
            'log': '\n'.join(log_lines),
            'error_details': '\n'.join(error_details) if error_details else 'No errors'
        }

    def _map_row_to_medicine_data(self, row_data, field_mapping):
        """Map row data to medicine model fields"""
        medicine_data = {}

        for model_field, possible_names in field_mapping.items():
            value = None
            for name in possible_names:
                if name in row_data and row_data[name]:
                    value = row_data[name]
                    break

            if value:
                # Special handling for specific fields
                if model_field == 'price':
                    medicine_data[model_field] = self._parse_price(value)
                elif model_field == 'medicine_type':
                    medicine_data[model_field] = self._normalize_medicine_type(value)
                elif model_field == 'category':
                    medicine_data[model_field] = self._normalize_category(value)
                elif model_field in ['is_prescription_required', 'is_controlled_substance', 'is_active']:
                    medicine_data[model_field] = self._parse_boolean(value)
                else:
                    medicine_data[model_field] = str(value).strip()

        return medicine_data

    def _parse_price(self, price_value):
        """Parse price from various formats"""
        if not price_value:
            return 0.0

        try:
            price_str = str(price_value).strip()
            # Remove currency symbols and clean up
            price_str = price_str.replace('Tk', '').replace('$', '').replace('₹', '').strip()

            # Handle comma-separated values (take first)
            if ',' in price_str:
                price_str = price_str.split(',')[0].strip()

            return float(price_str) if price_str else 0.0
        except:
            return 0.0

    def _normalize_medicine_type(self, type_value):
        """Normalize medicine type to valid selection values"""
        if not type_value:
            return 'tablet'

        type_mapping = {
            'tablet': 'tablet',
            'capsule': 'capsule',
            'syrup': 'syrup',
            'liquid': 'syrup',
            'injection': 'injection',
            'ointment': 'ointment',
            'cream': 'ointment',
            'drops': 'drops',
            'inhaler': 'inhaler',
            'suppository': 'suppository',
            'patch': 'patch'
        }

        normalized = str(type_value).lower().strip()
        return type_mapping.get(normalized, 'other')

    def _normalize_category(self, category_value):
        """Normalize category to valid selection values"""
        if not category_value:
            return False

        category_mapping = {
            'antibiotic': 'antibiotic',
            'analgesic': 'analgesic',
            'pain relief': 'analgesic',
            'antacid': 'antacid',
            'vitamin': 'vitamin',
            'supplement': 'vitamin',
            'cardiac': 'cardiac',
            'heart': 'cardiac',
            'diabetic': 'diabetic',
            'diabetes': 'diabetic',
            'respiratory': 'respiratory',
            'neurological': 'neurological',
            'neuro': 'neurological',
            'gastrointestinal': 'gastrointestinal',
            'gastro': 'gastrointestinal',
            'dermatological': 'dermatological',
            'skin': 'dermatological',
            'ophthalmological': 'ophthalmological',
            'eye': 'ophthalmological',
            'gynecological': 'gynecological',
            'pediatric': 'pediatric',
            'children': 'pediatric'
        }

        normalized = str(category_value).lower().strip()
        return category_mapping.get(normalized, 'other')

    def _parse_boolean(self, value):
        """Parse boolean values from various formats"""
        if not value:
            return False

        true_values = ['true', 'yes', '1', 'y', 'on', 'required']
        return str(value).lower().strip() in true_values

    def _validate_medicine_data(self, medicine_data, row_number):
        """Validate medicine data before import"""
        errors = []

        # Check required fields
        required_fields = ['manufacturer_name', 'generic_name', 'strength', 'medicine_type']
        for field in required_fields:
            if not medicine_data.get(field):
                errors.append(f"Missing required field: {field}")

        # Validate medicine type
        valid_types = ['tablet', 'capsule', 'syrup', 'injection', 'ointment', 'drops', 'inhaler', 'suppository', 'patch', 'other']
        if medicine_data.get('medicine_type') and medicine_data['medicine_type'] not in valid_types:
            errors.append(f"Invalid medicine type: {medicine_data['medicine_type']}")

        if errors:
            return {
                'valid': False,
                'error': f"Row {row_number}: {', '.join(errors)}"
            }

        return {'valid': True, 'error': None}

    def _find_existing_medicine(self, medicine_data):
        """Find existing medicine record based on key fields"""
        domain = [
            ('generic_name', '=', medicine_data.get('generic_name')),
            ('strength', '=', medicine_data.get('strength'))
        ]

        # Add brand name condition
        if medicine_data.get('brand_name'):
            domain.append(('brand_name', '=', medicine_data['brand_name']))
        else:
            domain.append(('brand_name', 'in', [False, '']))

        return self.env['pharma.medicine.database'].search(domain, limit=1)

    def action_reset(self):
        """Reset wizard to initial state"""
        self.write({
            'state': 'draft',
            'import_file': False,
            'file_name': False,
            'total_records': 0,
            'imported_count': 0,
            'skipped_count': 0,
            'updated_count': 0,
            'error_count': 0,
            'import_log': self._get_import_instructions(),
            'error_log': False
        })

        return {
            'type': 'ir.actions.act_window',
            'name': 'Import Medicine Data',
            'res_model': 'pharma.medicine.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new'
        }