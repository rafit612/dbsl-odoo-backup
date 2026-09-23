# -*- coding: utf-8 -*-

import os
import csv
import logging
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """
    Post-installation hook to load all pharma database CSV files
    This runs automatically after module installation
    """
    _logger.info("=" * 80)
    _logger.info("Starting Bangladesh Health & Pharma Database (BHPD) Installation")
    _logger.info("=" * 80)

    # You can control which datasets to auto-install here
    # Set to True to auto-install on module installation
    #
    # ⚠️ IMPORTANT: All auto-installation is DISABLED by default.
    # Users should manually install datasets via UI wizards at:
    # Pharma Database > Import Medicine Data
    AUTO_INSTALL_CONFIG = {
        'demo_data': False,             # Demo dataset (10 records in XML) - disabled
        'medicines_small': False,       # Install 100 sample medicines

        # Medicine Databases - All disabled (use UI wizards)
        'medicines_allopathic': False,   # 35K+ - Use UI wizard
        'medicines_ayurvedic': False,    # 5K+ - Use UI wizard
        'medicines_herbal': False,       # 931+ - Use UI wizard
        'medicines_homeopathic': False,  # 2.5K+ - Use UI wizard
        'medicines_all_types': False,    # 44K+ - Use UI wizard

        # Manufacturer & Importer Databases - All disabled (use UI wizards)
        'manufacturers': False,          # 636+ - Use UI wizard
        'imported_drugs': False,         # 1.1K+ - Use UI wizard
        'registered_imported_drugs': False,  # Use UI wizard

        # Pharmacy Databases - All disabled (use UI wizards)
        'allopathic_pharmacies': False,  # 168K+ - Use UI wizard
        'retail_pharmacies': False,      # 9.1K+ - Use UI wizard

        # Healthcare Provider Databases - All disabled (use UI wizards)
        'medical_facilities': False,     # 38.8K+ - Use UI wizard
        'doctors': False,                # 673+ - Use UI wizard
        'medical_tests': False,          # 738+ - Use UI wizard
    }

    try:
        # Install demo data if enabled
        if AUTO_INSTALL_CONFIG.get('demo_data', True):
            _logger.info("Installing demo data (already in XML)...")
            _logger.info("Demo data installed successfully")

        # Install medicine databases
        if AUTO_INSTALL_CONFIG.get('medicines_small'):
            _install_sample_medicines(env, limit=100)

        # Install individual medicine types
        if AUTO_INSTALL_CONFIG.get('medicines_allopathic'):
            _install_allopathic_medicines(env)

        if AUTO_INSTALL_CONFIG.get('medicines_ayurvedic'):
            _install_ayurvedic_medicines(env)

        if AUTO_INSTALL_CONFIG.get('medicines_herbal'):
            _install_herbal_medicines(env)

        if AUTO_INSTALL_CONFIG.get('medicines_homeopathic'):
            _install_homeopathic_medicines(env)

        # Install combined medicine database (if selected)
        if AUTO_INSTALL_CONFIG.get('medicines_all_types'):
            _install_all_medicines_combined(env)

        # Install manufacturers
        if AUTO_INSTALL_CONFIG.get('manufacturers'):
            _install_manufacturers(env)

        # Install imported drugs
        if AUTO_INSTALL_CONFIG.get('imported_drugs'):
            _install_imported_drugs(env)

        if AUTO_INSTALL_CONFIG.get('registered_imported_drugs'):
            _install_registered_imported_drugs(env)

        # Install pharmacy databases
        if AUTO_INSTALL_CONFIG.get('allopathic_pharmacies'):
            _install_allopathic_pharmacies(env)

        if AUTO_INSTALL_CONFIG.get('retail_pharmacies'):
            _install_retail_pharmacies(env)

        # Install healthcare provider databases
        if AUTO_INSTALL_CONFIG.get('medical_facilities'):
            _install_medical_facilities(env)

        if AUTO_INSTALL_CONFIG.get('doctors'):
            _install_doctors(env)

        if AUTO_INSTALL_CONFIG.get('medical_tests'):
            _install_medical_tests(env)

        _logger.info("=" * 80)
        _logger.info("BHPD Module Installed Successfully!")
        _logger.info("")
        _logger.info("📋 To install databases, please use UI wizards:")
        _logger.info("   Go to: Pharma Database > Import Medicine Data")
        _logger.info("")
        _logger.info("Available datasets:")
        _logger.info("  🌟 Complete Medicine Database (44K+ records)")
        _logger.info("  📦 Allopathic Database Only (35K+ records)")
        _logger.info("  🏥 Allopathic Pharmacies (168K+ records)")
        _logger.info("  🏥 Retail Pharmacies (9.1K+ records)")
        _logger.info("  🏥 Medical Facilities (38.8K+ records)")
        _logger.info("  🏭 Drug Manufacturers (636+ records)")
        _logger.info("  🚢 Imported Drugs (1.1K+ records)")
        _logger.info("  👨‍⚕️ Doctors (673+ records)")
        _logger.info("  🧪 Medical Tests (738+ records)")
        _logger.info("")
        _logger.info("All wizards support background installation (no timeout)!")
        _logger.info("=" * 80)

    except Exception as e:
        _logger.error(f"Error during BHPD installation: {str(e)}", exc_info=True)
        # Don't raise - let module install succeed even if data import fails


def _get_csv_path(env, relative_path):
    """Get absolute path to CSV file in module"""
    module_path = os.path.dirname(os.path.abspath(__file__))
    csv_path = os.path.join(module_path, 'document', relative_path)

    if not os.path.exists(csv_path):
        _logger.warning(f"CSV file not found: {csv_path}")
        return None

    return csv_path


def _install_sample_medicines(env, limit=100):
    """Install a sample of medicines for quick setup"""
    _logger.info(f"Installing {limit} sample medicines...")

    csv_path = _get_csv_path(env, 'combined_medicine_database.csv')
    if not csv_path:
        return

    try:
        Medicine = env['pharma.medicine.database']
        installed_count = 0

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for i, row in enumerate(reader):
                if i >= limit:
                    break

                vals = _prepare_medicine_vals(row)
                if vals:
                    batch.append(vals)

                # Create in batches of 50
                if len(batch) >= 50:
                    Medicine.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    batch = []

            # Create remaining records
            if batch:
                Medicine.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)

        _logger.info(f"Installed {installed_count} sample medicines successfully")

    except Exception as e:
        _logger.error(f"Error installing sample medicines: {str(e)}", exc_info=True)


def _install_allopathic_medicines(env):
    """Install allopathic medicine database only"""
    _logger.info("Installing allopathic medicine database (35K+ records)...")
    _logger.warning("This may take 1-2 minutes...")

    csv_path = _get_csv_path(env, 'medecine_database/allopathic_medicine_database.csv')
    if not csv_path:
        return

    try:
        Medicine = env['pharma.medicine.database']
        installed_count = 0
        batch_size = 500

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_medicine_vals(row)
                if vals:
                    vals['database_type'] = 'allopathic'  # Set database type
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Medicine.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    _logger.info(f"Installed {installed_count} allopathic medicines...")
                    batch = []
                    env.cr.commit()

            if batch:
                Medicine.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)
                env.cr.commit()

        _logger.info(f"Installed {installed_count} allopathic medicines successfully")

    except Exception as e:
        _logger.error(f"Error installing allopathic medicines: {str(e)}", exc_info=True)


def _install_ayurvedic_medicines(env):
    """Install ayurvedic medicine database"""
    _logger.info("Installing ayurvedic medicine database (5K+ records)...")

    csv_path = _get_csv_path(env, 'medecine_database/Ayurvedic_Drug_Database_2025-09-16_083651(Worksheet).csv')
    if not csv_path:
        return

    try:
        Medicine = env['pharma.medicine.database']
        installed_count = 0
        batch_size = 500

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_medicine_vals(row)
                if vals:
                    vals['database_type'] = 'ayurvedic'
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Medicine.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    batch = []

            if batch:
                Medicine.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)

        env.cr.commit()
        _logger.info(f"Installed {installed_count} ayurvedic medicines successfully")

    except Exception as e:
        _logger.error(f"Error installing ayurvedic medicines: {str(e)}", exc_info=True)


def _install_herbal_medicines(env):
    """Install herbal medicine database"""
    _logger.info("Installing herbal medicine database (931+ records)...")

    csv_path = _get_csv_path(env, 'medecine_database/Herbal_Drug_Database_2025-09-16_083531(Worksheet).csv')
    if not csv_path:
        return

    try:
        Medicine = env['pharma.medicine.database']
        installed_count = 0
        batch_size = 100

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_medicine_vals(row)
                if vals:
                    vals['database_type'] = 'herbal'
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Medicine.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    batch = []

            if batch:
                Medicine.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)

        env.cr.commit()
        _logger.info(f"Installed {installed_count} herbal medicines successfully")

    except Exception as e:
        _logger.error(f"Error installing herbal medicines: {str(e)}", exc_info=True)


def _install_homeopathic_medicines(env):
    """Install homeopathic medicine database"""
    _logger.info("Installing homeopathic medicine database (2.5K+ records)...")

    csv_path = _get_csv_path(env, 'medecine_database/Homeopathic_Drug_Database_2025-09-16_083435(Worksheet).csv')
    if not csv_path:
        return

    try:
        Medicine = env['pharma.medicine.database']
        installed_count = 0
        batch_size = 500

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_medicine_vals(row)
                if vals:
                    vals['database_type'] = 'homeopathic'
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Medicine.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    batch = []

            if batch:
                Medicine.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)

        env.cr.commit()
        _logger.info(f"Installed {installed_count} homeopathic medicines successfully")

    except Exception as e:
        _logger.error(f"Error installing homeopathic medicines: {str(e)}", exc_info=True)


def _install_all_medicines_combined(env):
    """Install complete combined medicine database (all types)"""
    _logger.info("Installing complete medicine database - ALL TYPES (44K+ records)...")
    _logger.warning("This may take several minutes...")

    csv_path = _get_csv_path(env, 'combined_medicine_database.csv')
    if not csv_path:
        return

    try:
        Medicine = env['pharma.medicine.database']
        installed_count = 0
        batch_size = 500

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_medicine_vals(row)
                if vals:
                    batch.append(vals)

                # Create in batches
                if len(batch) >= batch_size:
                    Medicine.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    _logger.info(f"Installed {installed_count} medicines...")
                    batch = []
                    env.cr.commit()  # Commit periodically

            # Create remaining records
            if batch:
                Medicine.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)
                env.cr.commit()

        _logger.info(f"Installed {installed_count} medicines successfully")

    except Exception as e:
        _logger.error(f"Error installing all medicines: {str(e)}", exc_info=True)


def _prepare_medicine_vals(row):
    """Prepare medicine values from CSV row"""
    try:
        # Map CSV columns to model fields
        # Adjust these field names based on your CSV structure
        vals = {
            'manufacturer_name': row.get('manufacturer_name') or row.get('Manufacturer') or 'Unknown',
            'brand_name': row.get('brand_name') or row.get('Brand Name') or '',
            'generic_name': row.get('generic_name') or row.get('Generic Name') or row.get('generic') or '',
            'strength': row.get('strength') or row.get('Strength') or '',
        }

        # Optional fields
        if row.get('medicine_type') or row.get('Type'):
            vals['medicine_type'] = (row.get('medicine_type') or row.get('Type') or 'tablet').lower()

        if row.get('database_type') or row.get('Database Type'):
            vals['database_type'] = (row.get('database_type') or row.get('Database Type') or 'allopathic').lower()

        if row.get('category'):
            vals['category'] = row.get('category').lower()

        if row.get('price'):
            try:
                vals['price'] = float(row.get('price'))
            except (ValueError, TypeError):
                vals['price'] = 0.0

        if row.get('dosage_description'):
            vals['dosage_description'] = row.get('dosage_description')

        if row.get('use_for'):
            vals['use_for'] = row.get('use_for')

        if row.get('dar'):
            vals['dar'] = row.get('dar')

        if row.get('is_prescription_required'):
            vals['is_prescription_required'] = row.get('is_prescription_required').lower() in ['true', '1', 'yes']

        # Only return if we have minimum required fields
        if vals.get('generic_name') and vals.get('strength'):
            return vals

        return None

    except Exception as e:
        _logger.warning(f"Error preparing medicine vals: {str(e)}")
        return None


def _install_manufacturers(env):
    """Install drug manufacturers database"""
    _logger.info("Installing drug manufacturers (636+ records)...")

    csv_path = _get_csv_path(env, 'combined_drug_manufacturers.csv')
    if not csv_path:
        return

    try:
        Manufacturer = env['drug.manufacturer']
        installed_count = 0
        batch_size = 100

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_manufacturer_vals(row)
                if vals:
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Manufacturer.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    batch = []

            if batch:
                Manufacturer.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)

        env.cr.commit()
        _logger.info(f"Installed {installed_count} manufacturers successfully")

    except Exception as e:
        _logger.error(f"Error installing manufacturers: {str(e)}", exc_info=True)


def _prepare_manufacturer_vals(row):
    """Prepare manufacturer values from CSV row"""
    try:
        vals = {
            'name': row.get('name') or row.get('Company Name') or row.get('manufacturer_name') or '',
            'company_status': row.get('company_status') or row.get('Status') or 'functional',
        }

        # Optional fields
        if row.get('address'):
            vals['address'] = row.get('address')

        if row.get('phone'):
            vals['phone'] = row.get('phone')

        if row.get('email'):
            vals['email'] = row.get('email')

        if row.get('license_number'):
            vals['license_number'] = row.get('license_number')

        if row.get('manufacturer_type'):
            vals['manufacturer_type'] = row.get('manufacturer_type').lower()

        if vals.get('name'):
            return vals

        return None

    except Exception as e:
        _logger.warning(f"Error preparing manufacturer vals: {str(e)}")
        return None


def _install_imported_drugs(env):
    """Install imported drugs database"""
    _logger.info("Installing imported drugs (1.1K+ records)...")

    csv_path = _get_csv_path(env, 'imported_drugs_cleaned.csv')
    if not csv_path:
        return

    try:
        ImportedDrug = env['imported.drug']
        installed_count = 0
        batch_size = 100

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_imported_drug_vals(row)
                if vals:
                    batch.append(vals)

                if len(batch) >= batch_size:
                    ImportedDrug.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    batch = []

            if batch:
                ImportedDrug.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)

        env.cr.commit()
        _logger.info(f"Installed {installed_count} imported drugs successfully")

    except Exception as e:
        _logger.error(f"Error installing imported drugs: {str(e)}", exc_info=True)


def _prepare_imported_drug_vals(row):
    """Prepare imported drug values from CSV row"""
    try:
        vals = {
            'brand_name': row.get('brand_name') or row.get('Brand Name') or '',
            'generic_name': row.get('generic_name') or row.get('Generic Name') or '',
            'strength': row.get('strength') or row.get('Strength') or '',
        }

        # Optional fields
        if row.get('importer_name'):
            vals['importer_name'] = row.get('importer_name')

        if row.get('country_of_origin'):
            vals['country_of_origin'] = row.get('country_of_origin')

        if row.get('dar_number'):
            vals['dar_number'] = row.get('dar_number')

        if vals.get('brand_name') and vals.get('generic_name'):
            return vals

        return None

    except Exception as e:
        _logger.warning(f"Error preparing imported drug vals: {str(e)}")
        return None


def _install_registered_imported_drugs(env):
    """Install registered imported drugs (CSV)"""
    _logger.info("Installing registered imported drugs...")

    csv_path = _get_csv_path(env, 'List_of_Registered_Imported_Drugs_in_Bangladesh_2025-09-16_082619(Worksheet).csv')
    if not csv_path:
        return

    try:
        ImportedDrug = env['imported.drug']
        installed_count = 0
        batch_size = 100

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_imported_drug_vals(row)
                if vals:
                    batch.append(vals)

                if len(batch) >= batch_size:
                    ImportedDrug.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    batch = []

            if batch:
                ImportedDrug.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)

        env.cr.commit()
        _logger.info(f"Installed {installed_count} registered imported drugs successfully")

    except Exception as e:
        _logger.error(f"Error installing registered imported drugs: {str(e)}", exc_info=True)


def _install_allopathic_pharmacies(env):
    """Install allopathic pharmacy database - WARNING: Very large dataset (168K+)"""
    _logger.info("Installing allopathic pharmacies (168K+ records)...")
    _logger.warning("This will take considerable time and resources!")

    csv_path = _get_csv_path(env, 'allopathic_retail_pharmacy_list_data.csv')
    if not csv_path:
        return

    try:
        Pharmacy = env['allopathic.retail.pharmacy']
        installed_count = 0
        batch_size = 1000  # Larger batches for performance

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_pharmacy_vals(row)
                if vals:
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Pharmacy.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    _logger.info(f"Installed {installed_count} allopathic pharmacies...")
                    batch = []
                    env.cr.commit()

            if batch:
                Pharmacy.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)
                env.cr.commit()

        _logger.info(f"Installed {installed_count} allopathic pharmacies successfully")

    except Exception as e:
        _logger.error(f"Error installing allopathic pharmacies: {str(e)}", exc_info=True)


def _install_retail_pharmacies(env):
    """Install retail pharmacy database (all types - 9.1K+)"""
    _logger.info("Installing retail pharmacies (9.1K+ records)...")

    csv_path = _get_csv_path(env, 'retail_pharmacy_list/improved_combined_retail_pharmacy_list.csv')
    if not csv_path:
        return

    try:
        Pharmacy = env['retail.pharmacy']
        installed_count = 0
        batch_size = 500

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_retail_pharmacy_vals(row)
                if vals:
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Pharmacy.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    _logger.info(f"Installed {installed_count} retail pharmacies...")
                    batch = []
                    env.cr.commit()

            if batch:
                Pharmacy.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)
                env.cr.commit()

        _logger.info(f"Installed {installed_count} retail pharmacies successfully")

    except Exception as e:
        _logger.error(f"Error installing retail pharmacies: {str(e)}", exc_info=True)


def _prepare_pharmacy_vals(row):
    """Prepare allopathic pharmacy values from CSV row"""
    try:
        vals = {
            'name': row.get('name') or row.get('Pharmacy Name') or 'Unknown Pharmacy',
        }

        # Optional fields
        if row.get('license_number'):
            vals['license_number'] = row.get('license_number')

        if row.get('address'):
            vals['address'] = row.get('address')

        if row.get('phone'):
            vals['phone'] = row.get('phone')

        if row.get('division'):
            vals['division'] = row.get('division')

        if row.get('district'):
            vals['district'] = row.get('district')

        if vals.get('name'):
            return vals

        return None

    except Exception as e:
        _logger.warning(f"Error preparing pharmacy vals: {str(e)}")
        return None


def _prepare_retail_pharmacy_vals(row):
    """Prepare retail pharmacy values from CSV row"""
    try:
        vals = {
            'name': row.get('name') or row.get('Pharmacy Name') or row.get('pharmacy_name') or 'Unknown Pharmacy',
        }

        # Optional fields
        if row.get('license_number') or row.get('License Number'):
            vals['license_number'] = row.get('license_number') or row.get('License Number')

        if row.get('pharmacy_type') or row.get('Type'):
            vals['pharmacy_type'] = row.get('pharmacy_type') or row.get('Type')

        if row.get('address'):
            vals['address'] = row.get('address')

        if row.get('phone'):
            vals['phone'] = row.get('phone')

        if row.get('division'):
            vals['division'] = row.get('division')

        if row.get('district'):
            vals['district'] = row.get('district')

        if vals.get('name'):
            return vals

        return None

    except Exception as e:
        _logger.warning(f"Error preparing retail pharmacy vals: {str(e)}")
        return None


def _install_medical_facilities(env):
    """Install medical facilities database"""
    _logger.info("Installing medical facilities (38.8K+ records)...")
    _logger.warning("This may take several minutes...")

    csv_path = _get_csv_path(env, 'medical_facilities.csv')
    if not csv_path:
        return

    try:
        Facility = env['medical.facility']
        installed_count = 0
        batch_size = 500

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_facility_vals(row)
                if vals:
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Facility.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    _logger.info(f"Installed {installed_count} facilities...")
                    batch = []
                    env.cr.commit()

            if batch:
                Facility.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)
                env.cr.commit()

        _logger.info(f"Installed {installed_count} medical facilities successfully")

    except Exception as e:
        _logger.error(f"Error installing medical facilities: {str(e)}", exc_info=True)


def _prepare_facility_vals(row):
    """Prepare medical facility values from CSV row"""
    try:
        vals = {
            'name': row.get('name') or row.get('Facility Name') or 'Unknown Facility',
        }

        # Optional fields
        if row.get('facility_type'):
            vals['facility_type'] = row.get('facility_type')

        if row.get('address'):
            vals['address'] = row.get('address')

        if row.get('phone'):
            vals['phone'] = row.get('phone')

        if row.get('division'):
            vals['division'] = row.get('division')

        if row.get('district'):
            vals['district'] = row.get('district')

        if vals.get('name'):
            return vals

        return None

    except Exception as e:
        _logger.warning(f"Error preparing facility vals: {str(e)}")
        return None


def _install_doctors(env):
    """Install doctors database"""
    _logger.info("Installing doctors (673+ records)...")

    csv_path = _get_csv_path(env, 'doctor_list/cleaned_doctors_list.csv')
    if not csv_path:
        return

    try:
        Doctor = env['medical.doctor']
        installed_count = 0
        batch_size = 100

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_doctor_vals(row)
                if vals:
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Doctor.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    batch = []

            if batch:
                Doctor.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)

        env.cr.commit()
        _logger.info(f"Installed {installed_count} doctors successfully")

    except Exception as e:
        _logger.error(f"Error installing doctors: {str(e)}", exc_info=True)


def _prepare_doctor_vals(row):
    """Prepare doctor values from CSV row"""
    try:
        vals = {
            'name': row.get('name') or row.get('Doctor Name') or 'Unknown Doctor',
        }

        # Optional fields
        if row.get('specialization'):
            vals['specialization'] = row.get('specialization')

        if row.get('bmdc_registration'):
            vals['bmdc_registration'] = row.get('bmdc_registration')

        if row.get('qualifications'):
            vals['qualifications'] = row.get('qualifications')

        if row.get('phone'):
            vals['phone'] = row.get('phone')

        if row.get('email'):
            vals['email'] = row.get('email')

        if vals.get('name'):
            return vals

        return None

    except Exception as e:
        _logger.warning(f"Error preparing doctor vals: {str(e)}")
        return None


def _install_medical_tests(env):
    """Install medical tests database"""
    _logger.info("Installing medical tests (738+ records)...")

    csv_path = _get_csv_path(env, 'medical_test/final_enhanced_medical_tests_with_references.csv')
    if not csv_path:
        return

    try:
        Test = env['medical.test']
        installed_count = 0
        batch_size = 100

        with open(csv_path, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            batch = []
            for row in reader:
                vals = _prepare_test_vals(row)
                if vals:
                    batch.append(vals)

                if len(batch) >= batch_size:
                    Test.with_context(skip_duplicates=True).create(batch)
                    installed_count += len(batch)
                    batch = []

            if batch:
                Test.with_context(skip_duplicates=True).create(batch)
                installed_count += len(batch)

        env.cr.commit()
        _logger.info(f"Installed {installed_count} medical tests successfully")

    except Exception as e:
        _logger.error(f"Error installing medical tests: {str(e)}", exc_info=True)


def _prepare_test_vals(row):
    """Prepare medical test values from CSV row"""
    try:
        vals = {
            'name': row.get('name') or row.get('Test Name') or 'Unknown Test',
        }

        # Optional fields
        if row.get('category'):
            vals['category'] = row.get('category')

        if row.get('price'):
            try:
                vals['price'] = float(row.get('price'))
            except (ValueError, TypeError):
                vals['price'] = 0.0

        if row.get('description'):
            vals['description'] = row.get('description')

        if row.get('sample_type'):
            vals['sample_type'] = row.get('sample_type')

        if vals.get('name'):
            return vals

        return None

    except Exception as e:
        _logger.warning(f"Error preparing test vals: {str(e)}")
        return None
