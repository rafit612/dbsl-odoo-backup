# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
import base64
import io
import csv
import logging
import re

_logger = logging.getLogger(__name__)


class PharmaMedicineCSVImportWizard(models.TransientModel):
    _name = 'pharma.medicine.csv.import.wizard'
    _description = 'Pharma Medicine CSV Import Wizard with Column Mapping'

    # File Upload
    csv_file = fields.Binary(string="CSV File", required=True,
                            help="Upload CSV file containing medicine data")
    file_name = fields.Char(string="File Name")

    # CSV Configuration
    csv_delimiter = fields.Selection([
        (',', 'Comma (,)'),
        (';', 'Semicolon (;)'),
        ('\t', 'Tab'),
        ('|', 'Pipe (|)')
    ], string="CSV Delimiter", default=',', required=True)

    csv_encoding = fields.Selection([
        ('utf-8', 'UTF-8'),
        ('utf-8-sig', 'UTF-8 with BOM'),
        ('latin-1', 'Latin-1'),
        ('cp1252', 'Windows-1252')
    ], string="File Encoding", default='utf-8', required=True)

    has_header = fields.Boolean(string="File has Header Row", default=True)
    header_row = fields.Integer(string="Header Row Number", default=1,
                               help="Row number containing column headers (1-based)")

    # Column Mapping Configuration
    manufacturer_column = fields.Integer(string="Manufacturer Name Column", default=1,
                                       help="Column number for manufacturer name (1-based)")
    brand_column = fields.Integer(string="Brand Name Column", default=2,
                                 help="Column number for brand name (1-based, 0 to skip)")
    generic_column = fields.Integer(string="Generic Name Column", default=3,
                                  help="Column number for generic name (1-based)")
    strength_column = fields.Integer(string="Strength Column", default=4,
                                   help="Column number for strength (1-based)")
    type_column = fields.Integer(string="Medicine Type Column", default=5,
                               help="Column number for medicine type (1-based, 0 to skip)")
    category_column = fields.Integer(string="Category Column", default=6,
                                   help="Column number for category (1-based, 0 to skip)")
    price_column = fields.Integer(string="Price Column", default=7,
                                help="Column number for price (1-based, 0 to skip)")
    dosage_column = fields.Integer(string="Dosage Description Column", default=8,
                                 help="Column number for dosage description (1-based, 0 to skip)")
    use_for_column = fields.Integer(string="Use For Column", default=9,
                                  help="Column number for medical use (1-based, 0 to skip)")
    dar_column = fields.Integer(string="DAR Column", default=10,
                              help="Column number for DAR/notes (1-based, 0 to skip)")

    # Import Options
    skip_duplicates = fields.Boolean(string="Skip Duplicates", default=True)
    update_existing = fields.Boolean(string="Update Existing Records", default=False)
    validate_phone = fields.Boolean(string="Validate Phone Numbers", default=False,
                                  help="Enable phone number validation and cleaning (for contact info)")

    # Preview and Validation
    state = fields.Selection([
        ('configure', 'Configure Import'),
        ('preview', 'Preview Data'),
        ('importing', 'Importing'),
        ('completed', 'Import Complete'),
        ('error', 'Import Error')
    ], string="State", default='configure')

    preview_data = fields.Text(string="Data Preview", readonly=True)
    column_headers = fields.Text(string="Available Columns", readonly=True)

    # Statistics
    total_records = fields.Integer(string="Total Records", readonly=True)
    valid_records = fields.Integer(string="Valid Records", readonly=True)
    invalid_records = fields.Integer(string="Invalid Records", readonly=True)
    imported_count = fields.Integer(string="Successfully Imported", readonly=True)
    skipped_count = fields.Integer(string="Skipped (Duplicates)", readonly=True)
    updated_count = fields.Integer(string="Updated Records", readonly=True)
    error_count = fields.Integer(string="Errors", readonly=True)

    # Logs
    import_log = fields.Text(string="Import Log", readonly=True)
    error_log = fields.Text(string="Error Details", readonly=True)

    @api.model
    def default_get(self, fields_list):
        result = super().default_get(fields_list)
        result['import_log'] = self._get_csv_import_instructions()
        return result

    def _get_csv_import_instructions(self):
        return """📄 CSV IMPORT WITH COLUMN MAPPING

🔧 FLEXIBLE COLUMN CONFIGURATION:
   • Map any CSV column to medicine fields
   • Support for various CSV formats and delimiters
   • Automatic data validation and cleaning
   • Preview functionality before import

📋 COLUMN MAPPING (1-based indexing):
   • Manufacturer Name: Required column
   • Generic Name: Required column
   • Strength: Required column
   • Brand Name: Optional (set to 0 to skip)
   • Medicine Type: Optional (tablet, capsule, syrup, etc.)
   • Category: Optional (antibiotic, analgesic, etc.)
   • Price: Optional (supports currency symbols)
   • Dosage Description: Optional
   • Use For: Optional
   • DAR/Notes: Optional

🔍 CSV FORMAT OPTIONS:
   • Delimiter: Comma, Semicolon, Tab, or Pipe
   • Encoding: UTF-8, UTF-8 BOM, Latin-1, Windows-1252
   • Header Support: Specify header row or manual mapping

📊 PREVIEW & VALIDATION:
   • Preview first 10 rows before import
   • Validate data quality and completeness
   • Column header detection and mapping suggestions
   • Error detection and reporting

💡 TIPS FOR CSV IMPORT:
   ✅ Ensure consistent data format in each column
   ✅ Use standard medicine types and categories
   ✅ Clean data before import for best results
   ✅ Test with small files first

📤 Ready to configure? Upload your CSV and set column mappings!"""

    def action_preview_data(self):
        """Preview CSV data with current column mapping"""
        if not self.csv_file:
            raise UserError("Please upload a CSV file first.")

        try:
            # Parse CSV file
            file_data = base64.b64decode(self.csv_file)
            csv_data = self._parse_csv_file(file_data)

            # Generate preview
            preview_result = self._generate_preview(csv_data)

            # Update wizard state
            self.write({
                'state': 'preview',
                'preview_data': preview_result['preview_text'],
                'column_headers': preview_result['headers_text'],
                'total_records': preview_result['total_records'],
                'valid_records': preview_result['valid_records'],
                'invalid_records': preview_result['invalid_records']
            })

            return {
                'type': 'ir.actions.act_window',
                'name': 'CSV Data Preview',
                'res_model': 'pharma.medicine.csv.import.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }

        except Exception as e:
            _logger.error(f"CSV preview error: {str(e)}")
            self.write({
                'state': 'error',
                'error_log': f"CSV preview failed: {str(e)}"
            })
            raise UserError(f"CSV preview failed: {str(e)}")

    def _parse_csv_file(self, file_data):
        """Parse CSV file with specified configuration"""
        try:
            # Decode file with specified encoding
            content = file_data.decode(self.csv_encoding)

            # Handle BOM if present
            if content.startswith('\ufeff'):
                content = content[1:]

            # Parse CSV with specified delimiter
            csv_reader = csv.reader(io.StringIO(content), delimiter=self.csv_delimiter)
            rows = list(csv_reader)

            return rows

        except UnicodeDecodeError:
            raise UserError(f"Unable to decode file with {self.csv_encoding} encoding. Please try a different encoding.")
        except Exception as e:
            raise UserError(f"Error parsing CSV file: {str(e)}")

    def _generate_preview(self, csv_data):
        """Generate preview of CSV data with column mapping"""
        if not csv_data:
            raise UserError("No data found in CSV file.")

        # Get headers if available
        headers = []
        data_start_row = 0

        if self.has_header and len(csv_data) > self.header_row - 1:
            headers = csv_data[self.header_row - 1]
            data_start_row = self.header_row
        else:
            # Generate generic headers
            max_cols = max(len(row) for row in csv_data) if csv_data else 0
            headers = [f"Column {i+1}" for i in range(max_cols)]

        # Generate headers text
        headers_text = "📋 AVAILABLE COLUMNS:\n"
        for i, header in enumerate(headers):
            headers_text += f"   {i+1}: {header}\n"

        # Column mapping info
        mapping_info = f"""
🗺️ CURRENT COLUMN MAPPING:
   • Manufacturer: Column {self.manufacturer_column} ({headers[self.manufacturer_column-1] if self.manufacturer_column <= len(headers) else 'Invalid'})
   • Generic Name: Column {self.generic_column} ({headers[self.generic_column-1] if self.generic_column <= len(headers) else 'Invalid'})
   • Strength: Column {self.strength_column} ({headers[self.strength_column-1] if self.strength_column <= len(headers) else 'Invalid'})
   • Brand Name: {'Column ' + str(self.brand_column) + f' ({headers[self.brand_column-1]})' if self.brand_column > 0 and self.brand_column <= len(headers) else 'Skipped'}
   • Medicine Type: {'Column ' + str(self.type_column) + f' ({headers[self.type_column-1]})' if self.type_column > 0 and self.type_column <= len(headers) else 'Skipped'}
   • Category: {'Column ' + str(self.category_column) + f' ({headers[self.category_column-1]})' if self.category_column > 0 and self.category_column <= len(headers) else 'Skipped'}
   • Price: {'Column ' + str(self.price_column) + f' ({headers[self.price_column-1]})' if self.price_column > 0 and self.price_column <= len(headers) else 'Skipped'}
"""

        # Preview first 10 data rows
        preview_text = headers_text + mapping_info + "\n📊 DATA PREVIEW (First 10 rows):\n"

        valid_count = 0
        invalid_count = 0
        preview_rows = 0

        for i, row in enumerate(csv_data[data_start_row:data_start_row + 10]):
            if not any(row):  # Skip empty rows
                continue

            preview_rows += 1

            # Extract mapped data
            mapped_data = self._extract_mapped_data(row, headers)

            # Validate row
            is_valid = self._validate_csv_row(mapped_data)
            if is_valid:
                valid_count += 1
                status = "✅"
            else:
                invalid_count += 1
                status = "❌"

            # Add to preview
            preview_text += f"\n{status} Row {i+1}:\n"
            for field, value in mapped_data.items():
                if value:
                    preview_text += f"   • {field}: {value}\n"

        # Count total valid/invalid records in entire file
        total_count = 0
        total_valid = 0
        total_invalid = 0

        for row in csv_data[data_start_row:]:
            if not any(row):
                continue
            total_count += 1
            mapped_data = self._extract_mapped_data(row, headers)
            if self._validate_csv_row(mapped_data):
                total_valid += 1
            else:
                total_invalid += 1

        preview_text += f"""

📈 VALIDATION SUMMARY:
   • Total Records: {total_count}
   • Valid Records: {total_valid}
   • Invalid Records: {total_invalid}
   • Validation Rate: {(total_valid/total_count*100) if total_count > 0 else 0:.1f}%

{'✅ Data looks good! Ready to import.' if total_invalid == 0 else '⚠️ Some records have validation issues. Check column mapping.'}"""

        return {
            'preview_text': preview_text,
            'headers_text': headers_text,
            'total_records': total_count,
            'valid_records': total_valid,
            'invalid_records': total_invalid
        }

    def _extract_mapped_data(self, row, headers):
        """Extract data from row using column mapping"""
        def get_column_value(column_num):
            if column_num <= 0 or column_num > len(row):
                return ''
            return str(row[column_num - 1]).strip() if row[column_num - 1] else ''

        return {
            'manufacturer_name': get_column_value(self.manufacturer_column),
            'brand_name': get_column_value(self.brand_column),
            'generic_name': get_column_value(self.generic_column),
            'strength': get_column_value(self.strength_column),
            'medicine_type': get_column_value(self.type_column),
            'category': get_column_value(self.category_column),
            'price': get_column_value(self.price_column),
            'dosage_description': get_column_value(self.dosage_column),
            'use_for': get_column_value(self.use_for_column),
            'dar': get_column_value(self.dar_column)
        }

    def _validate_csv_row(self, mapped_data):
        """Validate a single CSV row"""
        # Check required fields
        required_fields = ['manufacturer_name', 'generic_name', 'strength']
        for field in required_fields:
            if not mapped_data.get(field):
                return False
        return True

    def action_import_csv_data(self):
        """Import CSV data using current configuration"""
        if self.state != 'preview':
            raise UserError("Please preview the data first before importing.")

        try:
            self.write({'state': 'importing'})

            # Parse CSV file
            file_data = base64.b64decode(self.csv_file)
            csv_data = self._parse_csv_file(file_data)

            # Process import
            result = self._import_csv_data(csv_data)

            # Update wizard with results
            self.write({
                'state': 'completed',
                'imported_count': result['imported'],
                'skipped_count': result['skipped'],
                'updated_count': result['updated'],
                'error_count': result['errors'],
                'import_log': result['log'],
                'error_log': result['error_details']
            })

            return {
                'type': 'ir.actions.act_window',
                'name': 'CSV Import Complete',
                'res_model': 'pharma.medicine.csv.import.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }

        except Exception as e:
            _logger.error(f"CSV import error: {str(e)}")
            self.write({
                'state': 'error',
                'error_log': f"CSV import failed: {str(e)}"
            })
            raise UserError(f"CSV import failed: {str(e)}")

    def _import_csv_data(self, csv_data):
        """Import CSV data with column mapping"""
        # Get headers
        headers = []
        data_start_row = 0

        if self.has_header and len(csv_data) > self.header_row - 1:
            headers = csv_data[self.header_row - 1]
            data_start_row = self.header_row
        else:
            max_cols = max(len(row) for row in csv_data) if csv_data else 0
            headers = [f"Column {i+1}" for i in range(max_cols)]

        # Initialize counters
        imported = 0
        skipped = 0
        updated = 0
        errors = 0
        error_details = []

        log_lines = [f"🚀 Starting CSV import with column mapping...\n"]

        # Prepare context
        context = dict(self.env.context)
        if self.skip_duplicates:
            context['skip_duplicates'] = True

        # Process records
        records_to_create = []

        for i, row in enumerate(csv_data[data_start_row:]):
            try:
                if not any(row):  # Skip empty rows
                    continue

                # Extract mapped data
                mapped_data = self._extract_mapped_data(row, headers)

                # Validate row
                if not self._validate_csv_row(mapped_data):
                    error_details.append(f"Row {i + data_start_row + 1}: Missing required fields")
                    errors += 1
                    continue

                # Clean and normalize data
                medicine_data = self._prepare_medicine_data(mapped_data)

                # Check for existing record
                existing_record = self._find_existing_medicine(medicine_data)

                if existing_record:
                    if self.update_existing:
                        existing_record.write(medicine_data)
                        updated += 1
                        log_lines.append(f"✅ Row {i + data_start_row + 1}: Updated existing medicine")
                    elif self.skip_duplicates:
                        skipped += 1
                        log_lines.append(f"⏭️ Row {i + data_start_row + 1}: Skipped duplicate")
                    else:
                        error_details.append(f"Row {i + data_start_row + 1}: Duplicate medicine found")
                        errors += 1
                else:
                    records_to_create.append(medicine_data)

            except Exception as e:
                error_details.append(f"Row {i + data_start_row + 1}: {str(e)}")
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
        total_processed = imported + skipped + updated + errors
        log_lines.extend([
            f"\n📊 CSV IMPORT SUMMARY:",
            f"Total Processed: {total_processed}",
            f"Successfully Imported: {imported}",
            f"Updated: {updated}",
            f"Skipped (Duplicates): {skipped}",
            f"Errors: {errors}",
            f"\n{'✅ CSV import completed successfully!' if errors == 0 else '⚠️ CSV import completed with errors.'}"
        ])

        return {
            'imported': imported,
            'skipped': skipped,
            'updated': updated,
            'errors': errors,
            'log': '\n'.join(log_lines),
            'error_details': '\n'.join(error_details) if error_details else 'No errors'
        }

    def _prepare_medicine_data(self, mapped_data):
        """Prepare and clean medicine data for import"""
        medicine_data = {}

        # Basic fields
        for field in ['manufacturer_name', 'brand_name', 'generic_name', 'strength',
                     'dosage_description', 'use_for', 'dar']:
            if mapped_data.get(field):
                medicine_data[field] = mapped_data[field]

        # Price parsing
        if mapped_data.get('price'):
            medicine_data['price'] = self._parse_price(mapped_data['price'])

        # Medicine type normalization
        if mapped_data.get('medicine_type'):
            medicine_data['medicine_type'] = self._normalize_medicine_type(mapped_data['medicine_type'])
        else:
            medicine_data['medicine_type'] = 'tablet'  # Default

        # Category normalization
        if mapped_data.get('category'):
            medicine_data['category'] = self._normalize_category(mapped_data['category'])

        return medicine_data

    def _parse_price(self, price_value):
        """Parse price from string"""
        if not price_value:
            return 0.0
        try:
            # Remove currency symbols and clean
            price_str = str(price_value).strip()
            price_str = re.sub(r'[^\d.,]', '', price_str)
            if ',' in price_str and '.' in price_str:
                # Handle both comma and dot
                if price_str.rindex(',') > price_str.rindex('.'):
                    price_str = price_str.replace('.', '').replace(',', '.')
                else:
                    price_str = price_str.replace(',', '')
            elif ',' in price_str:
                price_str = price_str.replace(',', '.')
            return float(price_str) if price_str else 0.0
        except:
            return 0.0

    def _normalize_medicine_type(self, type_value):
        """Normalize medicine type"""
        type_mapping = {
            'tablet': 'tablet', 'tab': 'tablet', 'pills': 'tablet',
            'capsule': 'capsule', 'cap': 'capsule', 'caps': 'capsule',
            'syrup': 'syrup', 'liquid': 'syrup', 'suspension': 'syrup',
            'injection': 'injection', 'inj': 'injection', 'vial': 'injection',
            'ointment': 'ointment', 'cream': 'ointment', 'gel': 'ointment',
            'drops': 'drops', 'drop': 'drops',
            'inhaler': 'inhaler', 'spray': 'inhaler',
            'suppository': 'suppository',
            'patch': 'patch'
        }
        normalized = str(type_value).lower().strip()
        return type_mapping.get(normalized, 'other')

    def _normalize_category(self, category_value):
        """Normalize medicine category"""
        category_mapping = {
            'antibiotic': 'antibiotic', 'antibiotics': 'antibiotic',
            'analgesic': 'analgesic', 'painkiller': 'analgesic', 'pain': 'analgesic',
            'antacid': 'antacid', 'antacids': 'antacid',
            'vitamin': 'vitamin', 'vitamins': 'vitamin', 'supplement': 'vitamin',
            'cardiac': 'cardiac', 'heart': 'cardiac', 'cardio': 'cardiac',
            'diabetic': 'diabetic', 'diabetes': 'diabetic', 'antidiabetic': 'diabetic',
            'respiratory': 'respiratory', 'breathing': 'respiratory', 'lung': 'respiratory',
            'neurological': 'neurological', 'neuro': 'neurological', 'brain': 'neurological',
            'gastrointestinal': 'gastrointestinal', 'gastro': 'gastrointestinal', 'stomach': 'gastrointestinal',
            'dermatological': 'dermatological', 'skin': 'dermatological', 'derma': 'dermatological',
            'ophthalmological': 'ophthalmological', 'eye': 'ophthalmological', 'eyes': 'ophthalmological',
            'gynecological': 'gynecological', 'gyneco': 'gynecological', 'women': 'gynecological',
            'pediatric': 'pediatric', 'children': 'pediatric', 'kids': 'pediatric'
        }
        normalized = str(category_value).lower().strip()
        return category_mapping.get(normalized, 'other')

    def _find_existing_medicine(self, medicine_data):
        """Find existing medicine record"""
        domain = [
            ('generic_name', '=', medicine_data.get('generic_name')),
            ('strength', '=', medicine_data.get('strength'))
        ]
        if medicine_data.get('brand_name'):
            domain.append(('brand_name', '=', medicine_data['brand_name']))
        else:
            domain.append(('brand_name', 'in', [False, '']))
        return self.env['pharma.medicine.database'].search(domain, limit=1)

    def action_reset(self):
        """Reset wizard to initial state"""
        self.write({
            'state': 'configure',
            'csv_file': False,
            'file_name': False,
            'preview_data': False,
            'column_headers': False,
            'total_records': 0,
            'valid_records': 0,
            'invalid_records': 0,
            'imported_count': 0,
            'skipped_count': 0,
            'updated_count': 0,
            'error_count': 0,
            'import_log': self._get_csv_import_instructions(),
            'error_log': False
        })

        return {
            'type': 'ir.actions.act_window',
            'name': 'CSV Import Medicine Data',
            'res_model': 'pharma.medicine.csv.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new'
        }

    @api.constrains('manufacturer_column', 'generic_column', 'strength_column')
    def _check_required_columns(self):
        for record in self:
            if record.manufacturer_column <= 0:
                raise ValidationError("Manufacturer column is required and must be greater than 0.")
            if record.generic_column <= 0:
                raise ValidationError("Generic name column is required and must be greater than 0.")
            if record.strength_column <= 0:
                raise ValidationError("Strength column is required and must be greater than 0.")