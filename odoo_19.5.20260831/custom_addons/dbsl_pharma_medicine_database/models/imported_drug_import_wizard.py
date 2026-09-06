# -*- coding: utf-8 -*-

import base64
import csv
import io
from datetime import datetime
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class ImportedDrugImportWizard(models.TransientModel):
    _name = 'imported.drug.import.wizard'
    _description = 'Imported Drug Import Wizard'

    file = fields.Binary(string='CSV File', required=True)
    filename = fields.Char(string='Filename')
    update_existing = fields.Boolean(string='Update Existing Records', default=False)
    create_missing_importers = fields.Boolean(string='Create Missing Importers', default=True)
    create_missing_manufacturers = fields.Boolean(string='Create Missing Manufacturers', default=True)

    # Progress tracking
    total_records = fields.Integer(string='Total Records', readonly=True)
    processed_records = fields.Integer(string='Processed Records', readonly=True)
    created_records = fields.Integer(string='Created Records', readonly=True)
    updated_records = fields.Integer(string='Updated Records', readonly=True)
    error_records = fields.Integer(string='Error Records', readonly=True)

    # Error log
    error_log = fields.Text(string='Error Log', readonly=True)

    @api.model
    def _parse_date(self, date_str):
        """Parse date string in DD-MM-YYYY format"""
        if not date_str or date_str.strip() == '':
            return False
        try:
            return datetime.strptime(date_str.strip(), '%d-%m-%Y').date()
        except ValueError:
            try:
                return datetime.strptime(date_str.strip(), '%Y-%m-%d').date()
            except ValueError:
                return False

    def action_import(self):
        if not self.file:
            raise UserError(_('Please select a CSV file to import.'))

        # Decode the file
        file_content = base64.b64decode(self.file)
        file_stream = io.StringIO(file_content.decode('utf-8-sig'))

        # Read CSV
        csv_reader = csv.DictReader(file_stream)

        # Initialize counters
        total_records = 0
        processed_records = 0
        created_records = 0
        updated_records = 0
        error_records = 0
        error_log = []

        # Count total records first
        file_stream.seek(0)
        total_records = sum(1 for line in csv_reader) - 1  # Subtract header
        file_stream.seek(0)
        csv_reader = csv.DictReader(file_stream)

        self.total_records = total_records

        for row in csv_reader:
            try:
                processed_records += 1

                # Clean and validate data
                sl_number = row.get('sl', '').strip()
                manufacturer_name = row.get('manufacturer', '').strip()
                importer_name = row.get('importer', '').strip()
                brand = row.get('brand', '').strip()
                generic = row.get('generic', '').strip()
                strength = row.get('strength', '').strip()
                dosage_form = row.get('dosage_form', '').strip()
                dar_number = row.get('dar_number', '').strip()
                use_for = row.get('use_for', '').strip().lower()
                inclusion_date_str = row.get('inclusion_date', '').strip()
                valid_up_to_date_str = row.get('valid_up_to_date', '').strip()

                # Skip empty rows
                if not all([sl_number, manufacturer_name, importer_name, brand, generic]):
                    continue

                # Parse dates
                inclusion_date = self._parse_date(inclusion_date_str)
                valid_up_to_date = self._parse_date(valid_up_to_date_str)

                # Normalize use_for
                if use_for in ['human', 'veterinary']:
                    use_for = use_for
                else:
                    use_for = 'human'

                # Find or create manufacturer
                manufacturer = self.env['imported.drug.manufacturer'].search([('name', '=', manufacturer_name)], limit=1)
                if not manufacturer and self.create_missing_manufacturers:
                    manufacturer = self.env['imported.drug.manufacturer'].create({
                        'name': manufacturer_name,
                        'country_name': self._extract_country_from_name(manufacturer_name)
                    })

                # Find or create importer
                importer = self.env['drug.importer'].search([('name', '=', importer_name)], limit=1)
                if not importer and self.create_missing_importers:
                    importer = self.env['drug.importer'].create({
                        'name': importer_name
                    })

                if not manufacturer:
                    error_log.append(f"Row {processed_records}: Manufacturer '{manufacturer_name}' not found")
                    error_records += 1
                    continue

                if not importer:
                    error_log.append(f"Row {processed_records}: Importer '{importer_name}' not found")
                    error_records += 1
                    continue

                # Check if record exists
                existing_record = self.env['imported.drug'].search([
                    ('dar_number', '=', dar_number)
                ], limit=1)

                drug_data = {
                    'sl_number': sl_number,
                    'brand': brand,
                    'generic': generic,
                    'strength': strength,
                    'dosage_form': dosage_form,
                    'manufacturer_id': manufacturer.id,
                    'importer_id': importer.id,
                    'dar_number': dar_number,
                    'use_for': use_for,
                    'inclusion_date': inclusion_date,
                    'valid_up_to_date': valid_up_to_date,
                }

                if existing_record:
                    if self.update_existing:
                        existing_record.write(drug_data)
                        updated_records += 1
                    else:
                        # Skip existing record
                        continue
                else:
                    self.env['imported.drug'].create(drug_data)
                    created_records += 1

                # Update progress every 50 records
                if processed_records % 50 == 0:
                    self.write({
                        'processed_records': processed_records,
                        'created_records': created_records,
                        'updated_records': updated_records,
                        'error_records': error_records,
                        'error_log': '\n'.join(error_log)
                    })
                    self.env.cr.commit()

            except Exception as e:
                error_log.append(f"Row {processed_records}: {str(e)}")
                error_records += 1

        # Final update
        self.write({
            'processed_records': processed_records,
            'created_records': created_records,
            'updated_records': updated_records,
            'error_records': error_records,
            'error_log': '\n'.join(error_log)
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'imported.drug.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': {'import_completed': True}
        }

    def _extract_country_from_name(self, manufacturer_name):
        """Extract country from manufacturer name"""
        common_countries = {
            'usa': 'United States',
            'uk': 'United Kingdom',
            'germany': 'Germany',
            'france': 'France',
            'italy': 'Italy',
            'spain': 'Spain',
            'netherlands': 'Netherlands',
            'belgium': 'Belgium',
            'switzerland': 'Switzerland',
            'india': 'India',
            'pakistan': 'Pakistan',
            'bangladesh': 'Bangladesh',
            'china': 'China',
            'japan': 'Japan',
            'korea': 'South Korea',
            'canada': 'Canada',
            'australia': 'Australia'
        }

        manufacturer_lower = manufacturer_name.lower()
        for key, country in common_countries.items():
            if key in manufacturer_lower:
                return country
        return ''

    def action_view_imported_drugs(self):
        return {
            'name': _('Imported Drugs'),
            'type': 'ir.actions.act_window',
            'res_model': 'imported.drug',
            'view_mode': 'list,form',
            'domain': [],
            'context': {}
        }