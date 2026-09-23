# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import UserError
import os
import pandas as pd
import logging

_logger = logging.getLogger(__name__)


class PharmaMedicineDemoInstaller(models.TransientModel):
    _name = 'pharma.medicine.demo.installer'
    _description = 'Pharma Medicine Demo Data Installer'

    # Installation State
    state = fields.Selection([
        ('ready', 'Ready to Install'),
        ('installing', 'Installing Data'),
        ('completed', 'Installation Complete'),
        ('error', 'Installation Error')
    ], string="State", default='ready')

    # Statistics
    total_records = fields.Integer(string="Total Records in File", readonly=True)
    installed_count = fields.Integer(string="Successfully Installed", readonly=True)
    skipped_count = fields.Integer(string="Skipped (Duplicates/Errors)", readonly=True)
    error_count = fields.Integer(string="Errors", readonly=True)

    # Logs
    installation_log = fields.Text(string="Installation Log", readonly=True)
    error_log = fields.Text(string="Error Details", readonly=True)

    # Options
    skip_duplicates = fields.Boolean(string="Skip Duplicate Records", default=True,
                                   help="Skip records that already exist in the database")
    batch_size = fields.Integer(string="Batch Size", default=200,
                               help="Number of records to process in each batch (reduced for stability)")

    @api.model
    def default_get(self, fields_list):
        result = super().default_get(fields_list)
        result['installation_log'] = self._get_installation_instructions()
        return result

    def _get_installation_instructions(self):
        return """📦 COMPLETE MEDICINE DATABASE INSTALLER

🎯 ABOUT THIS INSTALLATION:
   • Total Records: 35,511+ medicine entries
   • Source: Bangladesh Pharmaceutical Database
   • File: allopathic_database.xlsx
   • Size: ~2MB Excel file

💊 INCLUDED MANUFACTURERS:
   • Incepta Pharmaceuticals Ltd. (1,335 products)
   • Opsonin Pharma Limited (1,243 products)
   • Square Pharmaceuticals PLC (1,231 products)
   • The ACME Laboratories Ltd. (1,038 products)
   • Advanced Chemical Industries Limited (1,027 products)
   • And 100+ other pharmaceutical companies

📋 MEDICINE TYPES COVERED:
   • Tablets: 16,419 products (46%)
   • Capsules: 3,875 products (11%)
   • Injections: 2,945 products (8%)
   • Syrups & Suspensions: 2,873 products
   • And many other dosage forms

⚙️ INSTALLATION OPTIONS:
   • Skip Duplicates: Recommended (prevents errors)
   • Batch Size: 200 records per batch (optimized for stability)
   • Processing Time: ~10-15 minutes depending on system

⚠️ IMPORTANT NOTES:
   • This will install a large amount of data
   • Existing duplicate records will be skipped
   • Installation can be stopped and resumed
   • Demo data includes sample records

✅ Ready to install? Click 'Install Complete Database' to begin!"""

    def action_install_complete_database(self):
        """Install the complete medicine database from Excel file"""
        if self.state != 'ready':
            raise UserError("Installation already in progress or completed.")

        try:
            self.write({
                'state': 'installing',
                'installation_log': 'Starting complete medicine database installation...\n'
            })

            # Get the module path
            module_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            excel_file = os.path.join(module_path, 'document', 'allopathic_database.xlsx')

            if not os.path.exists(excel_file):
                raise UserError(f"Medicine database file not found at: {excel_file}\nPlease ensure the Excel file is in the document folder.")

            _logger.info("Installing complete medicine database from Excel file...")

            # Read and analyze Excel file
            df = pd.read_excel(excel_file)
            total_records = len(df)

            # Clean column names
            df.columns = [col.strip() for col in df.columns]

            self.write({
                'total_records': total_records,
                'installation_log': f"📊 File loaded successfully!\n• Total records found: {total_records:,}\n• Starting batch processing...\n\n"
            })

            # Medicine type mapping
            type_mapping = {
                'tablet': 'tablet',
                'capsule': 'capsule',
                'injection': 'injection',
                'syrup': 'syrup',
                'suspension': 'syrup',
                'liquid': 'syrup',
                'cream': 'ointment',
                'ointment': 'ointment',
                'gel': 'ointment',
                'drops': 'drops',
                'eye drops': 'drops',
                'nasal drops': 'drops',
                'inhaler': 'inhaler',
                'suppository': 'suppository',
                'patch': 'patch',
                'powder': 'other'
            }

            # Process records in batches
            installed_count = 0
            skipped_count = 0
            error_count = 0
            log_lines = []

            # Get starting SL number for bulk import optimization
            self.env.cr.execute("SELECT COALESCE(MAX(sl), 0) FROM dbsl_pharma_medicine_database")
            max_sl_result = self.env.cr.fetchone()
            current_sl_counter = max_sl_result[0] if max_sl_result else 0

            for i in range(0, len(df), self.batch_size):
                batch_df = df[i:i + self.batch_size]
                batch_records = []

                for idx, row in batch_df.iterrows():
                    try:
                        # Extract and clean data
                        manufacturer = str(row.get('Name of the Manufacturer', '')).strip()
                        brand_name = str(row.get('Brand Name', '')).strip()
                        generic_name = str(row.get('Generic Name', '')).strip()
                        strength = str(row.get('Strength', '')).strip()
                        dosage_desc = str(row.get('Dosage Description', '')).strip()
                        price = row.get('Price', 0)
                        use_for = str(row.get('Use For', '')).strip()
                        dar = str(row.get('DAR', '')).strip()

                        # Skip if missing required fields
                        if not manufacturer or not generic_name or not strength:
                            skipped_count += 1
                            continue

                        # Clean brand name
                        if brand_name in ['', 'nan', 'None', 'NaN']:
                            brand_name = False

                        # Determine medicine type from dosage description
                        medicine_type = 'tablet'  # default
                        dosage_lower = dosage_desc.lower()
                        for key, value in type_mapping.items():
                            if key in dosage_lower:
                                medicine_type = value
                                break

                        # Parse price
                        try:
                            if isinstance(price, str):
                                price = price.replace('Tk', '').replace(',', '').strip()
                                price = float(price) if price and price not in ['0', ''] else 0.0
                            else:
                                price = float(price) if price else 0.0
                        except:
                            price = 0.0

                        # Prepare record data with pre-assigned SL number
                        current_sl_counter += 1
                        record_data = {
                            'sl': current_sl_counter,
                            'manufacturer_name': manufacturer,
                            'brand_name': brand_name,
                            'generic_name': generic_name,
                            'strength': strength,
                            'medicine_type': medicine_type,
                            'database_type': 'allopathic',  # Demo installer is for allopathic only
                            'dosage_description': dosage_desc,
                            'price': price,
                            'use_for': use_for if use_for not in ['nan', 'NaN', ''] else False,
                            'dar': dar if dar not in ['nan', 'NaN', ''] else False,
                            'is_active': True,
                        }

                        batch_records.append(record_data)

                    except Exception as e:
                        _logger.warning(f"Error processing row {idx}: {str(e)}")
                        error_count += 1
                        continue

                # Bulk create batch with duplicate skip and optimized context
                if batch_records:
                    try:
                        # Use optimized context for bulk import
                        context = {
                            'skip_duplicates': self.skip_duplicates,
                            'bulk_import_mode': True,
                            'current_sl_counter': current_sl_counter
                        }
                        created_records = self.env['pharma.medicine.database'].with_context(**context).create(batch_records)
                        installed_count += len(created_records)

                        batch_num = (i // self.batch_size) + 1
                        total_batches = (total_records + self.batch_size - 1) // self.batch_size
                        log_lines.append(f"✅ Batch {batch_num}/{total_batches}: Installed {len(created_records)} medicines")

                        _logger.info(f"Installed batch {batch_num}: {len(created_records)} medicines")

                        # Update progress every 10 batches to reduce database load
                        if batch_num % 10 == 0 or batch_num == total_batches:
                            progress_log = '\n'.join(log_lines)
                            try:
                                self.write({
                                    'installed_count': installed_count,
                                    'skipped_count': skipped_count,
                                    'error_count': error_count,
                                    'installation_log': f"📊 File loaded successfully!\n• Total records found: {total_records:,}\n• Starting batch processing...\n\n{progress_log}\n"
                                })
                                # Commit to prevent timeout and cursor issues
                                self.env.cr.commit()
                            except Exception as update_error:
                                _logger.warning(f"Progress update error (batch {batch_num}): {str(update_error)}")
                                # Continue processing even if progress update fails

                    except Exception as e:
                        batch_num = (i // self.batch_size) + 1
                        error_msg = str(e)
                        _logger.error(f"Error creating batch {batch_num}: {error_msg}")

                        # Check if it's a cursor error - try to recover
                        if "cursor already closed" in error_msg:
                            _logger.warning(f"Cursor closed error in batch {batch_num} - installation may have timed out")
                            log_lines.append(f"⚠️ Batch {batch_num}: Timeout detected - installation incomplete")
                            # Break out of the loop as the connection is broken
                            break
                        else:
                            error_count += len(batch_records)
                            log_lines.append(f"❌ Batch {batch_num}: Error - {error_msg}")

            # Final update
            final_log = f"""📦 INSTALLATION COMPLETED!

📊 FINAL STATISTICS:
   • Total Records Processed: {total_records:,}
   • Successfully Installed: {installed_count:,}
   • Skipped (Duplicates/Invalid): {skipped_count:,}
   • Errors: {error_count:,}

{chr(10).join(log_lines)}

{'✅ Installation completed successfully!' if error_count == 0 else '⚠️ Installation completed with some errors.'}

🎉 Your pharmacy now has access to a comprehensive medicine database with {installed_count:,} pharmaceutical products!"""

            self.write({
                'state': 'completed',
                'total_records': total_records,
                'installed_count': installed_count,
                'skipped_count': skipped_count,
                'error_count': error_count,
                'installation_log': final_log
            })

            _logger.info(f"Medicine database installation complete! Installed: {installed_count}, Skipped: {skipped_count}, Errors: {error_count}")

            return {
                'type': 'ir.actions.act_window',
                'name': 'Installation Complete',
                'res_model': 'pharma.medicine.demo.installer',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'new',
            }

        except Exception as e:
            _logger.error(f"Medicine database installation failed: {str(e)}")
            self.write({
                'state': 'error',
                'error_log': f"Installation failed: {str(e)}"
            })
            raise UserError(f"Installation failed: {str(e)}")

    def action_reset(self):
        """Reset installer to initial state"""
        self.write({
            'state': 'ready',
            'total_records': 0,
            'installed_count': 0,
            'skipped_count': 0,
            'error_count': 0,
            'installation_log': self._get_installation_instructions(),
            'error_log': False
        })

        return {
            'type': 'ir.actions.act_window',
            'name': 'Install Complete Medicine Database',
            'res_model': 'pharma.medicine.demo.installer',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new'
        }