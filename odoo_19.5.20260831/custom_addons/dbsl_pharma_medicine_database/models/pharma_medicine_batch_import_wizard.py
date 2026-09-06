# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
import base64
import io
import csv
import logging
import pandas as pd
import xlrd
import openpyxl
from openpyxl import load_workbook
import time
from datetime import datetime

_logger = logging.getLogger(__name__)


class PharmaMedicineBatchImportWizard(models.TransientModel):
    _name = 'pharma.medicine.batch.import.wizard'
    _description = 'Pharma Medicine Batch Import Wizard for Large Files'

    # File Upload
    import_file = fields.Binary(string="Import File", required=True,
                               help="Upload Excel (.xlsx/.xls) or CSV file containing medicine data (supports large files 36K+ records)")
    file_name = fields.Char(string="File Name")

    # Batch Configuration
    batch_size = fields.Integer(string="Batch Size", default=500,
                               help="Number of records to process in each batch (200-800 recommended)")
    sub_batch_size = fields.Integer(string="Sub-batch Size", default=200,
                                   help="Sub-batch size for memory optimization")

    # Import Options
    skip_duplicates = fields.Boolean(string="Skip Duplicates", default=True,
                                   help="Skip records that already exist instead of showing error")
    update_existing = fields.Boolean(string="Update Existing Records", default=False,
                                   help="Update existing records with new data")
    header_row = fields.Integer(string="Header Row", default=1,
                              help="Row number containing column headers (1-based)")

    # Import State
    state = fields.Selection([
        ('draft', 'Upload File'),
        ('analyzing', 'Analyzing File'),
        ('ready', 'Ready to Import'),
        ('importing', 'Importing Data'),
        ('completed', 'Import Complete'),
        ('error', 'Import Error')
    ], string="State", default='draft')

    # File Analysis Results
    total_rows = fields.Integer(string="Total Rows Found", readonly=True)
    estimated_batches = fields.Integer(string="Estimated Batches", readonly=True)
    file_size_mb = fields.Float(string="File Size (MB)", readonly=True)

    # Progress Tracking
    current_batch = fields.Integer(string="Current Batch", default=0, readonly=True)
    progress_percentage = fields.Float(string="Progress (%)", default=0.0, readonly=True)

    # Import Statistics
    total_processed = fields.Integer(string="Total Processed", readonly=True)
    imported_count = fields.Integer(string="Successfully Imported", readonly=True)
    skipped_count = fields.Integer(string="Skipped (Duplicates)", readonly=True)
    updated_count = fields.Integer(string="Updated Records", readonly=True)
    error_count = fields.Integer(string="Errors", readonly=True)

    # Logs and Results
    import_log = fields.Text(string="Import Progress Log", readonly=True)
    error_log = fields.Text(string="Error Details", readonly=True)
    analysis_result = fields.Text(string="File Analysis", readonly=True)

    # Timing
    start_time = fields.Datetime(string="Start Time", readonly=True)
    end_time = fields.Datetime(string="End Time", readonly=True)
    duration_minutes = fields.Float(string="Duration (minutes)", readonly=True)

    @api.model
    def default_get(self, fields_list):
        result = super().default_get(fields_list)
        result['import_log'] = self._get_batch_import_instructions()
        return result

    def _get_batch_import_instructions(self):
        return """🚀 BATCH IMPORT FOR LARGE FILES (36K+ RECORDS)

⚡ OPTIMIZED FOR PERFORMANCE:
   • Memory-efficient batch processing
   • Progress tracking with real-time updates
   • Automatic timeout prevention
   • Sub-batch optimization for very large files

🔧 CONFIGURATION OPTIONS:
   • Batch Size: 200-800 records per batch (default: 500)
   • Sub-batch Size: Memory optimization (default: 200)
   • Skip Duplicates: Ignore existing records
   • Update Existing: Modify existing records

📋 SUPPORTED FILE FORMATS:
   • Excel files (.xlsx, .xls) - Uses pandas for optimal performance
   • CSV files (.csv) - Memory-efficient streaming

🎯 RECOMMENDED SETTINGS:
   • For files < 10K records: Batch Size 500
   • For files 10K-30K records: Batch Size 400
   • For files 30K+ records: Batch Size 300
   • Very large files (50K+): Batch Size 200

⏱️ PROCESSING PHASES:
   1. File Upload & Analysis
   2. Batch Processing with Progress Tracking
   3. Results Summary & Error Reporting

📊 REAL-TIME MONITORING:
   • Progress percentage tracking
   • Batch-by-batch status updates
   • Memory usage optimization
   • Error logging and recovery

📤 Ready for batch import? Upload your large file and click 'Analyze File'!"""

    def action_analyze_file(self):
        """Analyze uploaded file and prepare for batch import"""
        if not self.import_file:
            raise UserError("Please upload a file to analyze.")

        try:
            # Decode file data
            file_data = base64.b64decode(self.import_file)
            file_size_mb = len(file_data) / (1024 * 1024)

            # Analyze file based on type
            if self.file_name.lower().endswith('.csv'):
                analysis = self._analyze_csv_file(file_data)
            elif self.file_name.lower().endswith(('.xlsx', '.xls')):
                analysis = self._analyze_excel_file(file_data)
            else:
                raise UserError("Unsupported file format. Please upload CSV or Excel files only.")

            # Calculate batch estimates
            total_rows = analysis['total_rows']
            estimated_batches = (total_rows + self.batch_size - 1) // self.batch_size

            # Prepare analysis results
            analysis_text = f"""📊 FILE ANALYSIS RESULTS:

📁 File Information:
   • File Name: {self.file_name}
   • File Size: {file_size_mb:.2f} MB
   • File Type: {analysis['file_type']}

📋 Data Structure:
   • Total Data Rows: {total_rows:,}
   • Header Row: {self.header_row}
   • Columns Found: {len(analysis['columns'])}

🔧 Batch Configuration:
   • Batch Size: {self.batch_size}
   • Sub-batch Size: {self.sub_batch_size}
   • Estimated Batches: {estimated_batches}
   • Est. Processing Time: {self._estimate_processing_time(total_rows)}

📝 Detected Columns:
{analysis['column_preview']}

⚠️ RECOMMENDATIONS:
{analysis['recommendations']}

✅ File analysis complete! Click 'Start Batch Import' to begin processing."""

            # Update wizard with analysis results
            self.write({
                'state': 'ready',
                'total_rows': total_rows,
                'estimated_batches': estimated_batches,
                'file_size_mb': file_size_mb,
                'analysis_result': analysis_text,
                'import_log': analysis_text
            })

            return {
                'type': 'ir.actions.act_window',
                'name': 'File Analysis Complete',
                'res_model': 'pharma.medicine.batch.import.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }

        except Exception as e:
            _logger.error(f"File analysis error: {str(e)}")
            self.write({
                'state': 'error',
                'error_log': f"File analysis failed: {str(e)}"
            })
            raise UserError(f"File analysis failed: {str(e)}")

    def _analyze_csv_file(self, file_data):
        """Analyze CSV file structure and content"""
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

            # Count rows efficiently
            lines = content.split('\n')
            total_rows = len([line for line in lines if line.strip()]) - self.header_row

            # Get column headers
            csv_reader = csv.reader(io.StringIO(content))
            for i, row in enumerate(csv_reader):
                if i == self.header_row - 1:
                    columns = [col.strip() for col in row if col.strip()]
                    break

            return {
                'file_type': 'CSV',
                'total_rows': max(0, total_rows),
                'columns': columns,
                'column_preview': '\n'.join([f"   • {col}" for col in columns[:10]]) +
                                ('\n   • ... and more' if len(columns) > 10 else ''),
                'recommendations': self._get_file_recommendations(total_rows, 'csv')
            }

        except Exception as e:
            raise UserError(f"Error analyzing CSV file: {str(e)}")

    def _analyze_excel_file(self, file_data):
        """Analyze Excel file using pandas for efficiency"""
        try:
            # Use pandas for efficient analysis
            try:
                df = pd.read_excel(io.BytesIO(file_data), header=self.header_row-1, nrows=0)
            except Exception as pd_error:
                # Fallback to openpyxl only if pandas fails
                wb = openpyxl.load_workbook(io.BytesIO(file_data), read_only=True)
                sheet = wb.active
                if sheet.max_row and sheet.max_row >= self.header_row:
                    header_row = list(sheet.iter_rows(min_row=self.header_row, max_row=self.header_row, values_only=True))[0]
                    columns = [str(col) for col in header_row if col is not None]
                else:
                    columns = []
                wb.close()
                max_row = sheet.max_row or 0
                total_rows = max_row - self.header_row if max_row >= self.header_row else 0

                return {
                    'file_type': 'Excel',
                    'total_rows': max(0, total_rows),
                    'columns': columns,
                    'column_preview': '\n'.join([f"   • {col}" for col in columns[:10]]) +
                                    ('\n   • ... and more' if len(columns) > 10 else ''),
                    'recommendations': self._get_file_recommendations(total_rows, 'excel')
                }

            # Get full row count more efficiently
            wb = openpyxl.load_workbook(io.BytesIO(file_data), read_only=True)
            sheet = wb.active
            max_row = sheet.max_row or 0  # Handle None case
            total_rows = max_row - self.header_row if max_row >= self.header_row else 0

            columns = df.columns.tolist()

            wb.close()

            return {
                'file_type': 'Excel',
                'total_rows': max(0, total_rows),
                'columns': columns,
                'column_preview': '\n'.join([f"   • {col}" for col in columns[:10]]) +
                                ('\n   • ... and more' if len(columns) > 10 else ''),
                'recommendations': self._get_file_recommendations(total_rows, 'excel')
            }

        except Exception as e:
            raise UserError(f"Error analyzing Excel file: {str(e)}")

    def _get_file_recommendations(self, total_rows, file_type):
        """Generate recommendations based on file analysis"""
        recommendations = []

        if total_rows > 50000:
            recommendations.append("• Very large file detected - Consider batch size of 200-300")
            recommendations.append("• Enable 'Skip Duplicates' for faster processing")
        elif total_rows > 30000:
            recommendations.append("• Large file detected - Batch size of 300-400 recommended")
        elif total_rows > 10000:
            recommendations.append("• Medium file - Default batch size (500) is optimal")
        else:
            recommendations.append("• Small file - Consider using regular import wizard")

        if file_type == 'csv':
            recommendations.append("• CSV format - Faster processing expected")
        else:
            recommendations.append("• Excel format - Pandas optimization enabled")

        return '\n'.join(recommendations) if recommendations else "• File size is optimal for batch processing"

    def _estimate_processing_time(self, total_rows):
        """Estimate processing time based on row count"""
        # Rough estimation: 1000 records per minute with validation
        estimated_minutes = (total_rows / 1000) + 1

        if estimated_minutes < 1:
            return "< 1 minute"
        elif estimated_minutes < 60:
            return f"~{int(estimated_minutes)} minutes"
        else:
            hours = int(estimated_minutes / 60)
            minutes = int(estimated_minutes % 60)
            return f"~{hours}h {minutes}m"

    def action_start_batch_import(self):
        """Start the batch import process"""
        if self.state != 'ready':
            raise UserError("Please analyze the file first before starting import.")

        try:
            self.write({
                'state': 'importing',
                'start_time': fields.Datetime.now(),
                'current_batch': 0,
                'progress_percentage': 0.0,
                'import_log': f"🚀 Starting batch import at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            })

            # Process the file in batches
            file_data = base64.b64decode(self.import_file)

            if self.file_name.lower().endswith('.csv'):
                result = self._process_csv_in_batches(file_data)
            else:
                result = self._process_excel_in_batches(file_data)

            # Update final results
            end_time = fields.Datetime.now()
            duration = (end_time - self.start_time).total_seconds() / 60

            self.write({
                'state': 'completed',
                'end_time': end_time,
                'duration_minutes': duration,
                'progress_percentage': 100.0,
                'total_processed': result['total_processed'],
                'imported_count': result['imported'],
                'skipped_count': result['skipped'],
                'updated_count': result['updated'],
                'error_count': result['errors'],
                'error_log': result['error_details']
            })

            # Update final log
            final_log = self.import_log + f"""

🎉 BATCH IMPORT COMPLETED!

📊 FINAL STATISTICS:
   • Total Processed: {result['total_processed']:,}
   • Successfully Imported: {result['imported']:,}
   • Updated: {result['updated']:,}
   • Skipped (Duplicates): {result['skipped']:,}
   • Errors: {result['errors']:,}
   • Processing Time: {duration:.1f} minutes
   • Average Speed: {result['total_processed']/duration:.0f} records/minute

{'✅ Import completed successfully!' if result['errors'] == 0 else '⚠️ Import completed with some errors.'}"""

            self.write({'import_log': final_log})

            return {
                'type': 'ir.actions.act_window',
                'name': 'Batch Import Complete',
                'res_model': 'pharma.medicine.batch.import.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }

        except Exception as e:
            _logger.error(f"Batch import error: {str(e)}")
            self.write({
                'state': 'error',
                'error_log': f"Batch import failed: {str(e)}"
            })
            raise UserError(f"Batch import failed: {str(e)}")

    def _process_excel_in_batches(self, file_data):
        """Process Excel file in batches using pandas"""
        total_processed = 0
        imported = 0
        skipped = 0
        updated = 0
        errors = 0
        error_details = []

        try:
            # Use pandas for efficient Excel processing
            chunk_iter = pd.read_excel(
                io.BytesIO(file_data),
                header=self.header_row-1,
                chunksize=self.batch_size
            )

            batch_num = 0
            for chunk in chunk_iter:
                batch_num += 1

                # Update progress
                progress = (batch_num / self.estimated_batches) * 100
                self.write({
                    'current_batch': batch_num,
                    'progress_percentage': min(progress, 99.9)
                })

                # Convert pandas DataFrame to list of dicts
                batch_data = []
                for idx, row in chunk.iterrows():
                    row_dict = row.to_dict()
                    # Clean column names
                    clean_row = {str(k).strip().lower().replace(' ', '_'): v
                               for k, v in row_dict.items() if pd.notna(k)}
                    clean_row['row_number'] = self.header_row + idx + 1
                    batch_data.append(clean_row)

                # Process this batch
                batch_result = self._process_batch_data(batch_data, batch_num)

                # Update counters
                total_processed += batch_result['processed']
                imported += batch_result['imported']
                skipped += batch_result['skipped']
                updated += batch_result['updated']
                errors += batch_result['errors']
                error_details.extend(batch_result['error_details'])

                # Update progress log
                current_log = self.import_log + f"\n📦 Batch {batch_num}/{self.estimated_batches}: {batch_result['processed']} processed, {batch_result['imported']} imported, {batch_result['skipped']} skipped, {batch_result['errors']} errors"
                self.write({'import_log': current_log})

                # Commit to prevent timeout
                self.env.cr.commit()

        except Exception as e:
            error_details.append(f"Batch processing error: {str(e)}")
            errors += 1

        return {
            'total_processed': total_processed,
            'imported': imported,
            'skipped': skipped,
            'updated': updated,
            'errors': errors,
            'error_details': '\n'.join(error_details) if error_details else 'No errors'
        }

    def _process_csv_in_batches(self, file_data):
        """Process CSV file in batches"""
        total_processed = 0
        imported = 0
        skipped = 0
        updated = 0
        errors = 0
        error_details = []

        try:
            # Decode CSV content
            for encoding in ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252']:
                try:
                    content = file_data.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue

            # Process in chunks
            csv_reader = csv.DictReader(io.StringIO(content))

            batch_data = []
            batch_num = 0
            row_count = 0

            for row in csv_reader:
                row_count += 1

                # Skip empty rows
                if not any(row.values()):
                    continue

                # Clean row data
                clean_row = {k.strip().lower().replace(' ', '_'): v.strip() if isinstance(v, str) else v
                           for k, v in row.items() if k}
                clean_row['row_number'] = row_count + self.header_row

                batch_data.append(clean_row)

                # Process batch when full
                if len(batch_data) >= self.batch_size:
                    batch_num += 1
                    batch_result = self._process_batch_data(batch_data, batch_num)

                    # Update counters
                    total_processed += batch_result['processed']
                    imported += batch_result['imported']
                    skipped += batch_result['skipped']
                    updated += batch_result['updated']
                    errors += batch_result['errors']
                    error_details.extend(batch_result['error_details'])

                    # Update progress
                    progress = (batch_num / self.estimated_batches) * 100
                    self.write({
                        'current_batch': batch_num,
                        'progress_percentage': min(progress, 99.9)
                    })

                    # Clear batch data for next batch
                    batch_data = []

                    # Commit to prevent timeout
                    self.env.cr.commit()

            # Process remaining data
            if batch_data:
                batch_num += 1
                batch_result = self._process_batch_data(batch_data, batch_num)

                total_processed += batch_result['processed']
                imported += batch_result['imported']
                skipped += batch_result['skipped']
                updated += batch_result['updated']
                errors += batch_result['errors']
                error_details.extend(batch_result['error_details'])

        except Exception as e:
            error_details.append(f"CSV batch processing error: {str(e)}")
            errors += 1

        return {
            'total_processed': total_processed,
            'imported': imported,
            'skipped': skipped,
            'updated': updated,
            'errors': errors,
            'error_details': '\n'.join(error_details) if error_details else 'No errors'
        }

    def _process_batch_data(self, batch_data, batch_num):
        """Process a single batch of medicine data"""
        processed = 0
        imported = 0
        skipped = 0
        updated = 0
        errors = 0
        error_details = []

        # Import wizard instance for data processing
        import_wizard = self.env['pharma.medicine.import.wizard']

        # Field mapping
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

        # Prepare context
        context = dict(self.env.context)
        if self.skip_duplicates:
            context['skip_duplicates'] = True

        # Process each record in the batch
        records_to_create = []
        records_to_update = []

        for row_data in batch_data:
            try:
                processed += 1

                # Map fields
                medicine_data = import_wizard._map_row_to_medicine_data(row_data, field_mapping)

                # Validate data
                validation_result = import_wizard._validate_medicine_data(
                    medicine_data, row_data.get('row_number', ''))

                if not validation_result['valid']:
                    error_details.append(f"Batch {batch_num}: {validation_result['error']}")
                    errors += 1
                    continue

                # Check for existing record
                existing_record = import_wizard._find_existing_medicine(medicine_data)

                if existing_record:
                    if self.update_existing:
                        existing_record.write(medicine_data)
                        updated += 1
                    elif self.skip_duplicates:
                        skipped += 1
                    else:
                        error_details.append(f"Batch {batch_num}, Row {row_data.get('row_number', '')}: Duplicate medicine found")
                        errors += 1
                else:
                    records_to_create.append(medicine_data)

            except Exception as e:
                error_details.append(f"Batch {batch_num}, Row {row_data.get('row_number', '')}: {str(e)}")
                errors += 1

        # Create new records in sub-batches for memory optimization
        if records_to_create:
            try:
                # Process in sub-batches to prevent memory issues
                for i in range(0, len(records_to_create), self.sub_batch_size):
                    sub_batch = records_to_create[i:i + self.sub_batch_size]
                    created_records = self.env['pharma.medicine.database'].with_context(context).create(sub_batch)
                    imported += len(created_records)

                    # Periodic commit for very large batches
                    if i % (self.sub_batch_size * 2) == 0:
                        self.env.cr.commit()

            except Exception as e:
                error_details.append(f"Batch {batch_num} creation error: {str(e)}")
                errors += len(records_to_create)

        return {
            'processed': processed,
            'imported': imported,
            'skipped': skipped,
            'updated': updated,
            'errors': errors,
            'error_details': error_details
        }

    def action_reset(self):
        """Reset wizard to initial state"""
        self.write({
            'state': 'draft',
            'import_file': False,
            'file_name': False,
            'current_batch': 0,
            'progress_percentage': 0.0,
            'total_rows': 0,
            'estimated_batches': 0,
            'file_size_mb': 0.0,
            'total_processed': 0,
            'imported_count': 0,
            'skipped_count': 0,
            'updated_count': 0,
            'error_count': 0,
            'import_log': self._get_batch_import_instructions(),
            'error_log': False,
            'analysis_result': False,
            'start_time': False,
            'end_time': False,
            'duration_minutes': 0.0
        })

        return {
            'type': 'ir.actions.act_window',
            'name': 'Batch Import Medicine Data',
            'res_model': 'pharma.medicine.batch.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new'
        }

    @api.constrains('batch_size')
    def _check_batch_size(self):
        for record in self:
            if record.batch_size < 50 or record.batch_size > 1000:
                raise ValidationError("Batch size must be between 50 and 1000 records.")

    @api.constrains('sub_batch_size')
    def _check_sub_batch_size(self):
        for record in self:
            if record.sub_batch_size < 50 or record.sub_batch_size > 500:
                raise ValidationError("Sub-batch size must be between 50 and 500 records.")
            if record.sub_batch_size > record.batch_size:
                raise ValidationError("Sub-batch size cannot be larger than batch size.")