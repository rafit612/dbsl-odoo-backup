# models/marketing_csv_import.py - CSV Import for Marketing Campaigns
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
import logging
import base64
import io
import csv
import re

_logger = logging.getLogger(__name__)


class MarketingCSVImport(models.TransientModel):
    _name = 'hospital.marketing.csv.import'
    _description = 'CSV Import Wizard for Marketing Campaigns'
    
    campaign_id = fields.Many2one('hospital.marketing.campaign', string="Campaign", required=True)
    csv_file = fields.Binary(string="CSV File", required=True, help="Upload CSV file (.csv)")
    filename = fields.Char(string="File Name")
    
    # Import Configuration
    name_column = fields.Selection([
        ('0', 'Column 1'), ('1', 'Column 2'), ('2', 'Column 3'), ('3', 'Column 4'), 
        ('4', 'Column 5'), ('5', 'Column 6'), ('6', 'Column 7'), ('7', 'Column 8')
    ], string="Name Column", default='0', required=True, help="Which column contains contact names")
    
    phone_column = fields.Selection([
        ('0', 'Column 1'), ('1', 'Column 2'), ('2', 'Column 3'), ('3', 'Column 4'), 
        ('4', 'Column 5'), ('5', 'Column 6'), ('6', 'Column 7'), ('7', 'Column 8')
    ], string="Phone Column", default='1', required=True, help="Which column contains phone numbers")
    
    service_column = fields.Selection([
        ('', 'No Service Column'),
        ('0', 'Column 1'), ('1', 'Column 2'), ('2', 'Column 3'), ('3', 'Column 4'), 
        ('4', 'Column 5'), ('5', 'Column 6'), ('6', 'Column 7'), ('7', 'Column 8')
    ], string="Service Type Column (Optional)", help="Which column contains service types (optional)")
    
    has_header = fields.Boolean(string="Has Header Row", default=True, help="First row contains column headers")
    start_row = fields.Integer(string="Start from Row", default=2, help="Row number to start importing from")
    
    # Preview and Statistics
    preview_data = fields.Text(string="Preview", readonly=True)
    total_rows = fields.Integer(string="Total Rows", readonly=True)
    valid_contacts = fields.Integer(string="Valid Contacts", readonly=True)
    invalid_contacts = fields.Integer(string="Invalid Contacts", readonly=True)
    
    def _get_column_index(self, column_number):
        """Convert column number string to index (0, 1, 2, etc.)"""
        return int(column_number) if column_number else 0
    
    def _clean_phone_number(self, phone):
        """Clean and validate phone number"""
        if not phone:
            return None
        
        # Convert to string and remove all non-digit characters
        phone_str = str(phone).strip()
        clean_phone = re.sub(r'\D', '', phone_str)
        
        # Validate phone number length (should be 11 digits for Bangladesh)
        if len(clean_phone) == 11 and clean_phone.startswith('01'):
            return clean_phone
        elif len(clean_phone) == 13 and clean_phone.startswith('880'):
            return clean_phone[2:]  # Remove 880 prefix
        elif len(clean_phone) == 14 and clean_phone.startswith('8801'):
            return clean_phone[3:]  # Remove 8801 prefix
        
        return None
    
    @api.onchange('csv_file')
    def _onchange_csv_file(self):
        """Preview CSV file contents"""
        if not self.csv_file:
            self.preview_data = False
            self.total_rows = 0
            self.valid_contacts = 0
            self.invalid_contacts = 0
            return
        
        try:
            # Decode the file
            file_data = base64.b64decode(self.csv_file)
            file_content = file_data.decode('utf-8-sig')  # Handle BOM
            
            # Read CSV file
            csv_reader = csv.reader(io.StringIO(file_content))
            rows = list(csv_reader)
            
            self.total_rows = len(rows)
            
            # Generate preview (first 10 rows)
            preview_lines = []
            valid_count = 0
            invalid_count = 0
            
            start_row = self.start_row - 1 if self.start_row > 0 else 0
            
            for row_idx, row in enumerate(rows):
                if row_idx < start_row or row_idx >= start_row + 10:
                    if row_idx < start_row:
                        continue
                    elif row_idx >= start_row + 10:
                        break
                    
                try:
                    # Get name and phone based on selected columns
                    name_idx = self._get_column_index(self.name_column)
                    phone_idx = self._get_column_index(self.phone_column)
                    
                    name = row[name_idx] if name_idx < len(row) else ''
                    phone = row[phone_idx] if phone_idx < len(row) else ''
                    
                    clean_phone = self._clean_phone_number(phone)
                    
                    if name and clean_phone:
                        valid_count += 1
                        status = "✅ Valid"
                    else:
                        invalid_count += 1
                        status = "❌ Invalid"
                    
                    # Show first few columns for preview
                    row_preview = ' | '.join(row[:3]) if len(row) >= 3 else ' | '.join(row)
                    preview_lines.append(f"Row {row_idx + 1}: {row_preview} | {status}")
                    
                except Exception as e:
                    invalid_count += 1
                    preview_lines.append(f"Row {row_idx + 1}: Error reading row - {str(e)}")
            
            self.preview_data = '\n'.join(preview_lines)
            self.valid_contacts = valid_count
            self.invalid_contacts = invalid_count
            
        except Exception as e:
            self.preview_data = f"Error reading CSV file: {str(e)}"
            self.total_rows = 0
            self.valid_contacts = 0
            self.invalid_contacts = 0
    
    def action_import_contacts(self):
        """Import contacts from CSV file"""
        if not self.csv_file:
            raise UserError("Please upload a CSV file first!")
        
        if self.campaign_id.state != 'draft':
            raise UserError("Can only import contacts to draft campaigns!")
        
        try:
            # Set campaign type to custom for CSV imports
            self.campaign_id.write({'campaign_type': 'custom'})
            
            # Decode the file
            file_data = base64.b64decode(self.csv_file)
            file_content = file_data.decode('utf-8-sig')  # Handle BOM
            
            # Read CSV file
            csv_reader = csv.reader(io.StringIO(file_content))
            rows = list(csv_reader)
            
            # Clear existing recipients if any
            self.campaign_id.campaign_recipient_ids.unlink()
            
            # Process rows
            recipient_vals = []
            valid_count = 0
            invalid_count = 0
            start_row = self.start_row - 1 if self.start_row > 0 else 0
            
            name_idx = self._get_column_index(self.name_column)
            phone_idx = self._get_column_index(self.phone_column)
            service_idx = self._get_column_index(self.service_column) if self.service_column else None
            
            for row_idx, row in enumerate(rows):
                if row_idx < start_row:
                    continue
                    
                try:
                    # Get cell values
                    name = row[name_idx].strip() if name_idx < len(row) else ''
                    phone = row[phone_idx].strip() if phone_idx < len(row) else ''
                    service_type = row[service_idx].strip() if service_idx is not None and service_idx < len(row) else ''
                    
                    _logger.info(f"Processing row {row_idx + 1}: Name='{name}', Phone='{phone}', Service='{service_type}'")
                    
                    # Clean phone number
                    clean_phone = self._clean_phone_number(phone)
                    _logger.info(f"Cleaned phone: '{clean_phone}'")
                    
                    # Validate required fields
                    if not name or not clean_phone:
                        invalid_count += 1
                        _logger.warning(f"Skipping row {row_idx + 1}: Missing name or invalid phone - Name: '{name}', Phone: '{phone}', Clean Phone: '{clean_phone}'")
                        continue
                    
                    # Create recipient record
                    recipient_vals.append({
                        'campaign_id': self.campaign_id.id,
                        'target_type': 'imported',
                        'target_record_id': 0,  # No linked record for imported contacts
                        'recipient_name': name,
                        'phone_number': clean_phone,
                        'service_type': service_type or 'imported',
                        'gender': '',
                        'status': 'pending'
                    })
                    
                    valid_count += 1
                    
                except Exception as e:
                    invalid_count += 1
                    _logger.error(f"Error processing row {row_idx + 1}: {str(e)}")
                    continue
            
            # Create recipient records
            if recipient_vals:
                _logger.info(f"Creating {len(recipient_vals)} recipient records for campaign {self.campaign_id.campaign_name}")
                try:
                    recipients = self.env['hospital.marketing.recipient'].create(recipient_vals)
                    _logger.info(f"Successfully created {len(recipients)} recipients")
                except Exception as create_error:
                    _logger.error(f"Error creating recipients: {str(create_error)}")
                    raise UserError(f"Failed to create recipients: {str(create_error)}")
            else:
                _logger.warning("No valid recipient data to create")
                raise UserError("No valid contacts found to import!")
            
            # Update campaign statistics
            self.campaign_id._compute_campaign_stats()
            
            # Show result
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '📊 CSV Import Completed!',
                    'message': f'Successfully imported {valid_count} contacts. {invalid_count} rows were skipped due to invalid data.',
                    'type': 'success',
                    'sticky': False
                }
            }
            
        except Exception as e:
            _logger.error(f"CSV import error: {str(e)}")
            raise UserError(f"Error importing CSV file: {str(e)}")


