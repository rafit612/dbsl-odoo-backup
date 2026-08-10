#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Medicine Database Combiner Script
Combines all medicine database types into a single unified CSV file
"""

import csv
import os
from datetime import datetime

def clean_text(text):
    """Clean and normalize text data"""
    if text is None or text == '' or str(text).lower() in ['nan', 'none', 'null']:
        return ''
    return str(text).strip()

def parse_price(price_str):
    """Parse price from string"""
    try:
        if isinstance(price_str, str):
            price_str = price_str.replace('Tk', '').replace(',', '').strip()
            return float(price_str) if price_str and price_str != '0' else 0.0
        return float(price_str) if price_str else 0.0
    except:
        return 0.0

def determine_medicine_type(dosage_desc):
    """Determine medicine type from dosage description"""
    if not dosage_desc:
        return 'tablet'

    dosage_lower = str(dosage_desc).lower()

    type_mapping = {
        'capsule': 'capsule',
        'tablet': 'tablet',
        'syrup': 'syrup',
        'liquid': 'syrup',
        'injection': 'injection',
        'cream': 'ointment',
        'ointment': 'ointment',
        'drops': 'drops',
        'inhaler': 'inhaler',
        'suppository': 'suppository',
        'patch': 'patch'
    }

    for key, value in type_mapping.items():
        if key in dosage_lower:
            return value

    return 'other'

def process_allopathic_database(file_path):
    """Process allopathic medicine database"""
    print(f"Processing Allopathic database: {file_path}")

    medicines = []

    with open(file_path, 'r', encoding='utf-8') as file:
        csv_reader = csv.DictReader(file)

        for row in csv_reader:
            medicine = {
                'database_type': 'allopathic',
                'manufacturer_name': clean_text(row.get('Name of the Manufacturer', '')),
                'brand_name': clean_text(row.get('Brand Name', '')),
                'generic_name': clean_text(row.get('Generic Name', '')),
                'strength': clean_text(row.get('Strength', '')),
                'dosage_description': clean_text(row.get('Dosage Description', '')),
                'price': parse_price(row.get('Price', 0)),
                'use_for': clean_text(row.get('Use For', '')),
                'dar': clean_text(row.get('DAR', '')),
                'medicine_type': determine_medicine_type(row.get('Dosage Description', ''))
            }

            # Skip if missing required fields
            if medicine['manufacturer_name'] and medicine['generic_name'] and medicine['strength']:
                medicines.append(medicine)

    print(f"✅ Processed {len(medicines)} allopathic medicines")
    return medicines

def process_alternative_database(file_path, db_type, db_name):
    """Process ayurvedic, herbal, or homeopathic database"""
    print(f"Processing {db_name} database: {file_path}")

    medicines = []

    try:
        with open(file_path, 'r', encoding='utf-8-sig') as file:  # Handle BOM
            content = file.read()

        # Split into lines and find the header row
        lines = content.split('\n')
        header_found = False
        data_start_idx = 0

        for i, line in enumerate(lines):
            if 'SL,Name of the Manufacturer' in line:
                header_found = True
                data_start_idx = i
                break

        if not header_found:
            print(f"❌ Could not find header in {db_name} database")
            return medicines

        # Get header and data lines
        header_line = lines[data_start_idx]
        data_lines = lines[data_start_idx + 1:]

        # Create CSV reader from string data
        import io
        csv_content = header_line + '\n' + '\n'.join([line for line in data_lines if line.strip()])
        csv_reader = csv.DictReader(io.StringIO(csv_content))

        for row in csv_reader:
            # Skip empty rows
            if not any(row.values()):
                continue

            medicine = {
                'database_type': db_type,
                'manufacturer_name': clean_text(row.get('Name of the Manufacturer', '')),
                'brand_name': clean_text(row.get('Brand Name', '')),
                'generic_name': clean_text(row.get('Generic Name and Strength', '')),
                'strength': '',  # Included in generic name for these types
                'dosage_description': clean_text(row.get('Dosages Description', '')),
                'price': 0.0,  # Not available in these databases
                'use_for': '',
                'dar': clean_text(row.get('DAR', '')),
                'medicine_type': determine_medicine_type(row.get('Dosages Description', ''))
            }

            # Skip if missing required fields
            if medicine['manufacturer_name'] and medicine['generic_name']:
                medicines.append(medicine)

    except Exception as e:
        print(f"❌ Error processing {db_name} database: {str(e)}")

    print(f"✅ Processed {len(medicines)} {db_name.lower()} medicines")
    return medicines

def main():
    """Main function to combine all medicine databases"""

    print("🌟 MEDICINE DATABASE COMBINER")
    print("=" * 50)

    # Define paths
    base_path = os.path.dirname(os.path.abspath(__file__))
    medicine_db_path = os.path.join(base_path, 'medecine_database')

    # Define database files
    database_files = [
        {
            'file': 'allopathic_medicine_database.csv',
            'type': 'allopathic',
            'name': 'Allopathic',
            'processor': process_allopathic_database
        },
        {
            'file': 'Ayurvedic_Drug_Database_2025-09-16_083651(Worksheet).csv',
            'type': 'ayurvedic',
            'name': 'Ayurvedic',
            'processor': lambda path: process_alternative_database(path, 'ayurvedic', 'Ayurvedic')
        },
        {
            'file': 'Herbal_Drug_Database_2025-09-16_083531(Worksheet).csv',
            'type': 'herbal',
            'name': 'Herbal',
            'processor': lambda path: process_alternative_database(path, 'herbal', 'Herbal')
        },
        {
            'file': 'Homeopathic_Drug_Database_2025-09-16_083435(Worksheet).csv',
            'type': 'homeopathic',
            'name': 'Homeopathic',
            'processor': lambda path: process_alternative_database(path, 'homeopathic', 'Homeopathic')
        }
    ]

    # Check all files exist
    missing_files = []
    for db_config in database_files:
        file_path = os.path.join(medicine_db_path, db_config['file'])
        if not os.path.exists(file_path):
            missing_files.append(db_config['file'])

    if missing_files:
        print(f"❌ Missing files: {', '.join(missing_files)}")
        return

    # Process all databases
    all_medicines = []
    type_counts = {}

    for db_config in database_files:
        file_path = os.path.join(medicine_db_path, db_config['file'])
        medicines = db_config['processor'](file_path)
        all_medicines.extend(medicines)
        type_counts[db_config['type']] = len(medicines)

    print("\n📊 PROCESSING SUMMARY:")
    print("-" * 30)
    for db_type, count in type_counts.items():
        print(f"  {db_type.capitalize()}: {count:,} medicines")
    print(f"  Total: {len(all_medicines):,} medicines")

    # Add auto-incremental SL numbers
    print("\n🔢 Adding SL numbers...")
    for i, medicine in enumerate(all_medicines, 1):
        medicine['sl'] = i

    # Define CSV columns in proper order
    columns = [
        'sl',
        'database_type',
        'manufacturer_name',
        'brand_name',
        'generic_name',
        'strength',
        'dosage_description',
        'medicine_type',
        'price',
        'use_for',
        'dar'
    ]

    # Write combined CSV
    output_file = os.path.join(base_path, 'combined_medicine_database.csv')
    print(f"\n💾 Writing combined database to: {output_file}")

    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=columns)
        writer.writeheader()

        for medicine in all_medicines:
            writer.writerow(medicine)

    print(f"✅ Successfully created combined medicine database!")
    print(f"📁 File: {output_file}")
    print(f"📊 Total records: {len(all_medicines):,}")

    # Generate statistics
    print(f"\n📈 DETAILED STATISTICS:")
    print("-" * 40)

    # Count by database type
    for db_type, count in type_counts.items():
        percentage = (count / len(all_medicines)) * 100
        print(f"  💊 {db_type.capitalize()}: {count:,} ({percentage:.1f}%)")

    # Count by medicine type
    medicine_type_counts = {}
    for medicine in all_medicines:
        med_type = medicine['medicine_type']
        medicine_type_counts[med_type] = medicine_type_counts.get(med_type, 0) + 1

    print(f"\n  📋 By Medicine Type:")
    for med_type, count in sorted(medicine_type_counts.items(), key=lambda x: x[1], reverse=True):
        percentage = (count / len(all_medicines)) * 100
        print(f"    - {med_type.capitalize()}: {count:,} ({percentage:.1f}%)")

    # File size info
    file_size = os.path.getsize(output_file)
    file_size_mb = file_size / (1024 * 1024)
    print(f"\n📦 File size: {file_size_mb:.2f} MB")

    print(f"\n🎉 Database combination completed successfully!")
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

if __name__ == "__main__":
    main()