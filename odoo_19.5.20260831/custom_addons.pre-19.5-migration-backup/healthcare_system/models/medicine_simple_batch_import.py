# -*- coding: utf-8 -*-

import base64
import io
import csv
import logging
from odoo import models, fields, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

class MedicineSimpleBatchImport(models.TransientModel):
    _name = 'medicine.simple.batch.import'
    _description = 'Simple Medicine Batch Import (CSV only)'

    # File upload
    csv_data = fields.Binary(string="CSV File", required=True, help="Upload your medicine database CSV file")
    csv_name = fields.Char(string="File Name")
    
    # Import settings
    batch_size = fields.Integer(string="Batch Size", default=1000, 
                               help="Number of records to process in each batch")
    skip_duplicates = fields.Boolean(string="Skip Duplicates", default=True)
    has_header = fields.Boolean(string="File has header row", default=True)
    
    # Column mapping
    manufacturer_col = fields.Integer(string="Manufacturer Column", default=1, help="Column number for manufacturer (1-based)")
    brand_col = fields.Integer(string="Brand Name Column", default=2, help="Column number for brand name (1-based)")
    generic_col = fields.Integer(string="Generic Name Column", default=3, help="Column number for generic name (1-based)")
    strength_col = fields.Integer(string="Strength Column", default=4, help="Column number for strength (1-based)")
    price_col = fields.Integer(string="Price Column", default=5, help="Column number for price (1-based, 0 to skip)")
    use_for_col = fields.Integer(string="Use For Column", default=6, help="Column number for use for (1-based, 0 to skip)")
    dar_col = fields.Integer(string="DAR Column", default=7, help="Column number for DAR (1-based, 0 to skip)")
    
    # Import statistics
    total_rows = fields.Integer(string="Total Rows", readonly=True)
    processed_rows = fields.Integer(string="Processed", readonly=True)
    imported_count = fields.Integer(string="Imported", readonly=True)
    skipped_count = fields.Integer(string="Skipped", readonly=True)
    error_count = fields.Integer(string="Errors", readonly=True)
    
    import_log = fields.Text(string="Import Log", readonly=True)
    import_completed = fields.Boolean(string="Import Completed", default=False)

    def action_start_simple_import(self):
        """Start the simple CSV import process"""
        if not self.csv_data:
            raise UserError("Please upload a CSV file.")
        
        try:
            self._process_csv_import()
        except Exception as e:
            raise UserError(f"Import failed: {str(e)}")

    def _process_csv_import(self):
        """Process CSV file in batches"""
        try:
            # Decode CSV data
            csv_content = base64.b64decode(self.csv_data).decode('utf-8')
            csv_reader = csv.reader(io.StringIO(csv_content))
            
            # Skip header if present
            all_rows = list(csv_reader)
            if self.has_header and all_rows:
                all_rows = all_rows[1:]  # Skip header row
            
            total_rows = len(all_rows)
            self.write({
                'total_rows': total_rows,
                'import_log': f"Starting CSV import:\n- Total rows: {total_rows:,}\n- Batch size: {self.batch_size}\n- Skip duplicates: {self.skip_duplicates}\n\n"
            })
            
            # Process in batches
            imported_count = 0
            skipped_count = 0
            error_count = 0
            
            for i in range(0, total_rows, self.batch_size):
                batch_rows = all_rows[i:i + self.batch_size]
                batch_result = self._process_csv_batch(batch_rows, i + 1)
                
                imported_count += batch_result['imported']
                skipped_count += batch_result['skipped']
                error_count += batch_result['errors']
                
                # Update progress
                self.write({
                    'processed_rows': min(i + self.batch_size, total_rows),
                    'imported_count': imported_count,
                    'skipped_count': skipped_count,
                    'error_count': error_count,
                })
                
                # Commit after each batch
                self.env.cr.commit()
            
            # Final status
            self.write({
                'import_completed': True,
                'import_log': self.import_log + f"\n\n✅ CSV IMPORT COMPLETED!\n- Total processed: {total_rows:,}\n- Successfully imported: {imported_count:,}\n- Skipped duplicates: {skipped_count:,}\n- Errors: {error_count:,}"
            })
            
        except Exception as e:
            _logger.error(f"CSV import error: {str(e)}")
            raise

    def _process_csv_batch(self, batch_rows, start_row):
        """Process a single batch of CSV rows"""
        imported = 0
        skipped = 0
        errors = 0
        
        records_to_create = []
        
        for i, row in enumerate(batch_rows):
            try:
                # Extract data based on column configuration
                manufacturer = self._get_column_value(row, self.manufacturer_col)
                brand_name = self._get_column_value(row, self.brand_col)
                generic_name = self._get_column_value(row, self.generic_col)
                strength = self._get_column_value(row, self.strength_col)
                
                # Validate required fields
                if not manufacturer or not generic_name or not strength:
                    errors += 1
                    continue
                
                medicine_data = {
                    'manufacturer_name': manufacturer,
                    'brand_name': brand_name if brand_name else '',
                    'generic_name': generic_name,
                    'strength': strength,
                }
                
                # Optional fields
                if self.price_col > 0:
                    price_val = self._get_column_value(row, self.price_col)
                    medicine_data['price'] = self._parse_price(price_val)
                
                if self.use_for_col > 0:
                    medicine_data['use_for'] = self._get_column_value(row, self.use_for_col) or ''
                
                if self.dar_col > 0:
                    medicine_data['dar'] = self._get_column_value(row, self.dar_col) or ''
                
                # Check for duplicates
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
                _logger.warning(f"Error processing CSV row {start_row + i}: {str(e)}")
        
        # Bulk create
        if records_to_create:
            try:
                context = {'skip_duplicates': self.skip_duplicates}
                created_records = self.env['doctor.medicine.database'].with_context(context).create(records_to_create)
                imported = len(created_records)
            except Exception as e:
                errors += len(records_to_create)
                _logger.error(f"Bulk create failed: {str(e)}")
        
        # Update log
        batch_log = f"Batch {start_row}-{start_row + len(batch_rows) - 1}: Imported {imported}, Skipped {skipped}, Errors {errors}\n"
        self.write({'import_log': self.import_log + batch_log})
        
        return {
            'imported': imported,
            'skipped': skipped,
            'errors': errors
        }
    
    def _get_column_value(self, row, col_num):
        """Get value from CSV row by column number (1-based)"""
        if col_num <= 0 or col_num > len(row):
            return ''
        return str(row[col_num - 1]).strip() if row[col_num - 1] else ''
    
    def _parse_price(self, price_value):
        """Parse price from CSV, handling 'Tk' suffix and multiple prices"""
        if not price_value:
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