# -*- coding: utf-8 -*-

from odoo import models, api
from odoo.exceptions import UserError
import os
import pandas as pd
import logging

_logger = logging.getLogger(__name__)


class PharmaMedicineQuickInstaller(models.TransientModel):
    _name = 'pharma.medicine.quick.installer'
    _description = 'Quick Medicine Database Installer (Background Process)'

    @api.model
    def install_medicine_database(self):
        """Install medicine database in background without wizard UI"""
        try:
            # Get the module path
            module_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            excel_file = os.path.join(module_path, 'document', 'allopathic_database.xlsx')

            if not os.path.exists(excel_file):
                raise UserError("Medicine database file not found.")

            _logger.info("Starting background installation of medicine database...")

            # Read Excel file with pandas (small chunks to prevent memory issues)
            chunk_size = 1000
            total_installed = 0
            total_skipped = 0

            # Get starting SL number
            self.env.cr.execute("SELECT COALESCE(MAX(sl), 0) FROM dbsl_pharma_medicine_database")
            max_sl_result = self.env.cr.fetchone()
            current_sl = max_sl_result[0] if max_sl_result else 0

            # Medicine type mapping
            type_mapping = {
                'tablet': 'tablet', 'capsule': 'capsule', 'injection': 'injection',
                'syrup': 'syrup', 'suspension': 'syrup', 'liquid': 'syrup',
                'cream': 'ointment', 'ointment': 'ointment', 'gel': 'ointment',
                'drops': 'drops', 'eye drops': 'drops', 'inhaler': 'inhaler',
                'suppository': 'suppository', 'patch': 'patch', 'powder': 'other'
            }

            # Read and process in chunks
            for chunk_df in pd.read_excel(excel_file, chunksize=chunk_size):
                chunk_df.columns = [col.strip() for col in chunk_df.columns]
                records_to_create = []

                for _, row in chunk_df.iterrows():
                    try:
                        # Extract basic data
                        manufacturer = str(row.get('Name of the Manufacturer', '')).strip()
                        generic_name = str(row.get('Generic Name', '')).strip()
                        strength = str(row.get('Strength', '')).strip()

                        # Skip if missing required fields
                        if not manufacturer or not generic_name or not strength:
                            total_skipped += 1
                            continue

                        # Process optional fields
                        brand_name = str(row.get('Brand Name', '')).strip()
                        if brand_name in ['', 'nan', 'None', 'NaN']:
                            brand_name = False

                        dosage_desc = str(row.get('Dosage Description', '')).strip()

                        # Determine medicine type
                        medicine_type = 'tablet'
                        dosage_lower = dosage_desc.lower()
                        for key, value in type_mapping.items():
                            if key in dosage_lower:
                                medicine_type = value
                                break

                        # Parse price
                        price = 0.0
                        try:
                            price_val = row.get('Price', 0)
                            if isinstance(price_val, str):
                                price_val = price_val.replace('Tk', '').replace(',', '').strip()
                                price = float(price_val) if price_val and price_val != '0' else 0.0
                            else:
                                price = float(price_val) if price_val else 0.0
                        except:
                            price = 0.0

                        # Prepare record
                        current_sl += 1
                        record_data = {
                            'sl': current_sl,
                            'manufacturer_name': manufacturer,
                            'brand_name': brand_name,
                            'generic_name': generic_name,
                            'strength': strength,
                            'medicine_type': medicine_type,
                            'dosage_description': dosage_desc,
                            'price': price,
                            'use_for': str(row.get('Use For', '')).strip() or False,
                            'dar': str(row.get('DAR', '')).strip() or False,
                            'is_active': True,
                        }
                        records_to_create.append(record_data)

                    except Exception as e:
                        _logger.warning(f"Error processing row: {str(e)}")
                        total_skipped += 1

                # Bulk create chunk
                if records_to_create:
                    try:
                        context = {'skip_duplicates': True, 'bulk_import_mode': True}
                        created_records = self.env['pharma.medicine.database'].with_context(**context).create(records_to_create)
                        total_installed += len(created_records)

                        # Log progress every 1000 records
                        if total_installed % 1000 == 0:
                            _logger.info(f"Quick installer: {total_installed:,} medicines installed so far...")

                        # Commit every chunk to prevent timeout
                        self.env.cr.commit()

                    except Exception as e:
                        _logger.error(f"Error in chunk creation: {str(e)}")
                        total_skipped += len(records_to_create)

            _logger.info(f"Quick installation complete! Installed: {total_installed:,}, Skipped: {total_skipped:,}")

            return {
                'installed': total_installed,
                'skipped': total_skipped,
                'message': f"Quick installation complete! Installed {total_installed:,} medicines."
            }

        except Exception as e:
            _logger.error(f"Quick installation failed: {str(e)}")
            return {
                'installed': 0,
                'skipped': 0,
                'error': str(e)
            }

    @api.model
    def install_via_cron(self):
        """Install medicine database via cron job (no timeout issues)"""
        result = self.install_medicine_database()
        if 'error' not in result:
            _logger.info(f"Cron installation successful: {result['message']}")
        else:
            _logger.error(f"Cron installation failed: {result['error']}")
        return result