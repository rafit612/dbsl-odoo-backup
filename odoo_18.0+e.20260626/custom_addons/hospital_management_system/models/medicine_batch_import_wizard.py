# -*- coding: utf-8 -*-

import base64
import io
import logging
from odoo import models, fields, api
from odoo.exceptions import UserError
import pandas as pd

_logger = logging.getLogger(__name__)

class MedicineBatchImportWizard(models.TransientModel):
    _name = 'medicine.batch.import.wizard'
    _description = 'Medicine Batch Import Wizard for Large Files'

    # File upload
    file_data = fields.Binary(string="Excel File", required=True, help="Upload your medicine database Excel file")
    file_name = fields.Char(string="File Name")
    
    # Import settings
    batch_size = fields.Integer(string="Batch Size", default=500, 
                               help="Number of records to process in each batch (recommended: 200-800 for large files)")
    skip_duplicates = fields.Boolean(string="Skip Duplicates", default=True,
                                   help="Skip duplicate medicines instead of causing errors")
    
    # File analysis (computed after file upload)
    total_rows = fields.Integer(string="Total Rows in File", readonly=True)
    estimated_batches = fields.Integer(string="Estimated Batches", readonly=True)
    file_analyzed = fields.Boolean(string="File Analyzed", default=False)
    
    # Import progress
    import_started = fields.Boolean(string="Import Started", default=False)
    current_batch = fields.Integer(string="Current Batch", default=0, readonly=True)
    total_batches = fields.Integer(string="Total Batches", default=0, readonly=True)
    
    # Import statistics
    total_processed = fields.Integer(string="Total Processed", default=0, readonly=True)
    total_imported = fields.Integer(string="Successfully Imported", default=0, readonly=True)
    total_skipped = fields.Integer(string="Skipped Duplicates", default=0, readonly=True)
    total_errors = fields.Integer(string="Errors", default=0, readonly=True)
    
    # Import status
    import_completed = fields.Boolean(string="Import Completed", default=False)
    import_log = fields.Text(string="Import Log", readonly=True)
    error_log = fields.Text(string="Error Details", readonly=True)
    
    # Progress percentage
    progress_percentage = fields.Float(string="Progress %", compute='_compute_progress', store=True)
    
    @api.depends('current_batch', 'total_batches')
    def _compute_progress(self):
        for record in self:
            if record.total_batches > 0:
                record.progress_percentage = (record.current_batch / record.total_batches) * 100
            else:
                record.progress_percentage = 0
    
    def action_analyze_file(self):
        """Analyze the uploaded file to get row count and prepare for batch import"""
        if not self.file_data:
            raise UserError("Please upload an Excel file first.")
        
        try:
            # Decode the file data
            file_content = base64.b64decode(self.file_data)
            
            # Read Excel file to get row count (without loading all data into memory)
            excel_file = pd.ExcelFile(io.BytesIO(file_content))
            
            # Get the first sheet
            sheet_name = excel_file.sheet_names[0]
            
            # Read only the first few rows to get column info
            sample_df = pd.read_excel(io.BytesIO(file_content), sheet_name=sheet_name, nrows=5)
            
            # Get total row count efficiently
            full_df = pd.read_excel(io.BytesIO(file_content), sheet_name=sheet_name)
            row_count = len(full_df)
            
            # Calculate estimated batches
            estimated_batches = (row_count + self.batch_size - 1) // self.batch_size
            
            # Update the record
            self.write({
                'total_rows': row_count,
                'estimated_batches': estimated_batches,
                'file_analyzed': True,
                'import_log': f"File analyzed successfully:\n- Total rows: {row_count:,}\n- Estimated batches: {estimated_batches}\n- Batch size: {self.batch_size}\n\nColumns found: {', '.join(sample_df.columns.tolist())}"
            })
            
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'medicine.batch.import.wizard',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }
            
        except Exception as e:
            raise UserError(f"Error analyzing file: {str(e)}")
    
    def action_start_batch_import(self):
        """Start the batch import process"""
        if not self.file_analyzed:
            raise UserError("Please analyze the file first.")
        
        try:
            # Start the import process
            self._process_batch_import()
            
        except Exception as e:
            self.write({
                'error_log': f"Import failed: {str(e)}",
                'import_log': self.import_log + f"\n\nERROR: {str(e)}"
            })
            raise UserError(f"Batch import failed: {str(e)}")
    
    def _process_batch_import(self):
        """Process the file in batches"""
        try:
            # Decode the file data
            file_content = base64.b64decode(self.file_data)
            
            # Read the full Excel file
            df = pd.read_excel(io.BytesIO(file_content))
            
            total_rows = len(df)
            batch_size = self.batch_size
            total_batches = (total_rows + batch_size - 1) // batch_size
            
            # Update initial status
            self.write({
                'import_started': True,
                'total_batches': total_batches,
                'current_batch': 0,
                'import_log': f"Starting batch import:\n- Total rows: {total_rows:,}\n- Batch size: {batch_size}\n- Total batches: {total_batches}\n\n"
            })
            
            # Process each batch
            imported_count = 0
            skipped_count = 0
            error_count = 0
            
            for batch_num in range(total_batches):
                start_idx = batch_num * batch_size
                end_idx = min((batch_num + 1) * batch_size, total_rows)
                
                batch_df = df.iloc[start_idx:end_idx]
                
                # Process this batch
                batch_result = self._process_single_batch(batch_df, batch_num + 1, start_idx)
                
                imported_count += batch_result['imported']
                skipped_count += batch_result['skipped']
                error_count += batch_result['errors']
                
                # Update progress
                self.write({
                    'current_batch': batch_num + 1,
                    'total_processed': end_idx,
                    'total_imported': imported_count,
                    'total_skipped': skipped_count,
                    'total_errors': error_count,
                })
                
                # Commit after each batch to avoid memory issues
                self.env.cr.commit()
                
                _logger.info(f"Completed batch {batch_num + 1}/{total_batches}, imported: {batch_result['imported']}, skipped: {batch_result['skipped']}")
            
            # Final update
            self.write({
                'import_completed': True,
                'import_log': self.import_log + f"\n\n✅ IMPORT COMPLETED!\n- Total processed: {total_rows:,}\n- Successfully imported: {imported_count:,}\n- Skipped duplicates: {skipped_count:,}\n- Errors: {error_count:,}"
            })
            
        except Exception as e:
            _logger.error(f"Batch import error: {str(e)}")
            raise
    
    def _process_single_batch(self, batch_df, batch_num, start_row):
        """Process a single batch of data"""
        imported = 0
        skipped = 0
        errors = 0
        batch_log = f"\nBatch {batch_num} (rows {start_row + 1}-{start_row + len(batch_df)}):\n"
        
        try:
            # Convert DataFrame to list of dictionaries
            records_to_create = []
            
            for index, row in batch_df.iterrows():
                try:
                    # Map Excel columns to model fields (adjust column names as needed)
                    medicine_data = {
                        'manufacturer_name': str(row.get('Name of the Manufacturer', '')).strip(),
                        'brand_name': str(row.get('Brand Name', '')).strip() if pd.notna(row.get('Brand Name')) else '',
                        'generic_name': str(row.get('Generic Name', '')).strip(),
                        'strength': str(row.get('Strength', '')).strip(),
                        'dosage_description': str(row.get('Dosage Description', '')).strip() if pd.notna(row.get('Dosage Description')) else '',
                        'price': self._parse_price(row.get('Price')),
                        'use_for': str(row.get('Use For', '')).strip() if pd.notna(row.get('Use For')) else '',
                        'dar': str(row.get('DAR', '')).strip() if pd.notna(row.get('DAR')) else '',
                    }
                    
                    # Validate required fields
                    if not medicine_data['manufacturer_name'] or not medicine_data['generic_name'] or not medicine_data['strength']:
                        errors += 1
                        continue
                    
                    # Check for duplicates if skip_duplicates is enabled
                    if self.skip_duplicates:
                        domain = [
                            ('generic_name', '=', medicine_data['generic_name']),
                            ('strength', '=', medicine_data['strength'])
                        ]
                        
                        if medicine_data['brand_name']:
                            domain.append(('brand_name', '=', medicine_data['brand_name']))
                        else:
                            domain.append(('brand_name', 'in', [False, '']))
                        
                        existing = self.env['doctor.medicine.database'].search(domain, limit=1)
                        if existing:
                            skipped += 1
                            continue
                    
                    records_to_create.append(medicine_data)
                    
                except Exception as e:
                    errors += 1
                    _logger.warning(f"Error processing row {index}: {str(e)}")
            
            # Bulk create records with skip_duplicates context
            if records_to_create:
                context = {'skip_duplicates': self.skip_duplicates}
                
                # Process in smaller sub-batches to avoid timeout (max 200 at a time)
                sub_batch_size = 200
                total_created = 0
                
                for i in range(0, len(records_to_create), sub_batch_size):
                    sub_batch = records_to_create[i:i + sub_batch_size]
                    try:
                        created_records = self.env['doctor.medicine.database'].with_context(context).create(sub_batch)
                        total_created += len(created_records)
                        
                        # Force commit after each sub-batch to prevent timeout
                        if i % (sub_batch_size * 2) == 0:  # Every 400 records
                            self.env.cr.commit()
                            
                    except Exception as e:
                        _logger.error(f"Sub-batch failed (records {i}-{i+len(sub_batch)}): {str(e)}")
                        errors += len(sub_batch)
                
                imported = total_created
            
            batch_log += f"  ✅ Imported: {imported}, Skipped: {skipped}, Errors: {errors}\n"
            
        except Exception as e:
            batch_log += f"  ❌ Batch failed: {str(e)}\n"
            errors = len(batch_df)
            _logger.error(f"Batch {batch_num} failed: {str(e)}")
        
        # Update log
        self.write({'import_log': self.import_log + batch_log})
        
        return {
            'imported': imported,
            'skipped': skipped,
            'errors': errors
        }
    
    def _parse_price(self, price_value):
        """Parse price from Excel, handling 'Tk' suffix and multiple prices"""
        if not price_value or pd.isna(price_value):
            return 0.0
        
        try:
            price_str = str(price_value).strip()
            
            # Handle empty or zero values
            if not price_str or price_str == '0':
                return 0.0
            
            # Remove 'Tk' suffix
            if 'Tk' in price_str:
                price_str = price_str.replace('Tk', '').strip()
            
            # Handle multiple prices separated by comma (take the first one)
            if ',' in price_str:
                price_str = price_str.split(',')[0].strip()
            
            # Convert to float
            return float(price_str) if price_str else 0.0
            
        except (ValueError, TypeError) as e:
            _logger.warning(f"Could not parse price '{price_value}': {str(e)}")
            return 0.0