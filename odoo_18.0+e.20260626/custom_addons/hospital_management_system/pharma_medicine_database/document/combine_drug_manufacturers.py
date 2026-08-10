#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Drug Manufacturer Database Combiner Script
Combines all drug manufacturer database types into a single unified CSV file
"""

import csv
import os
import io
from datetime import datetime

def clean_text(text):
    """Clean and normalize text data"""
    if text is None or text == '' or str(text).lower() in ['nan', 'none', 'null', '--']:
        return ''
    return str(text).strip()

def determine_status(status_text):
    """Normalize status field"""
    if not status_text:
        return 'unknown'

    status_lower = str(status_text).lower().strip()

    if 'functional' in status_lower:
        return 'functional'
    elif 'non-functional' in status_lower or 'nonfunctional' in status_lower:
        return 'non_functional'
    elif 'suspended' in status_lower:
        return 'suspended'
    elif 'cancelled' in status_lower or 'canceled' in status_lower:
        return 'cancelled'
    else:
        return 'unknown'

def process_allopathic_manufacturers(file_path):
    """Process allopathic drug manufacturers"""
    print(f"Processing Allopathic manufacturers: {file_path}")

    manufacturers = []

    try:
        with open(file_path, 'r', encoding='utf-8-sig') as file:
            content = file.read()

        # Split into lines and find the header row
        lines = content.split('\n')
        header_found = False
        data_start_idx = 0

        for i, line in enumerate(lines):
            if 'SL,Name of the Pharmaceutical' in line:
                header_found = True
                data_start_idx = i
                break

        if not header_found:
            print(f"❌ Could not find header in allopathic manufacturers")
            return manufacturers

        # Get header and data lines
        header_line = lines[data_start_idx]
        data_lines = lines[data_start_idx + 1:]

        # Create CSV reader from string data
        csv_content = header_line + '\n' + '\n'.join([line for line in data_lines if line.strip()])
        csv_reader = csv.DictReader(io.StringIO(csv_content))

        for row in csv_reader:
            # Skip empty rows
            if not any(row.values()):
                continue

            manufacturer = {
                'database_type': 'allopathic',
                'name': clean_text(row.get('Name of the Pharmaceutical', '')),
                'address': clean_text(row.get('Address Location', '')),
                'license_biological': clean_text(row.get('MFG. Licence No. Biological', '')),
                'license_non_biological': clean_text(row.get('MFG. Licence No. Non-Biological', '')),
                'license_valid_upto': clean_text(row.get('Licese Valid Upto', '')),
                'status': determine_status(row.get('Present Status', '')),
                'district': '',  # Not available in allopathic file
                'license_general': ''  # Not available in allopathic file
            }

            # Skip if missing required fields
            if manufacturer['name']:
                manufacturers.append(manufacturer)

    except Exception as e:
        print(f"❌ Error processing allopathic manufacturers: {str(e)}")

    print(f"✅ Processed {len(manufacturers)} allopathic manufacturers")
    return manufacturers

def process_alternative_manufacturers(file_path, db_type, db_name):
    """Process ayurvedic, herbal, or homeopathic manufacturers"""
    print(f"Processing {db_name} manufacturers: {file_path}")

    manufacturers = []

    try:
        with open(file_path, 'r', encoding='utf-8-sig') as file:
            content = file.read()

        # Split into lines and find the header row
        lines = content.split('\n')
        header_found = False
        data_start_idx = 0

        for i, line in enumerate(lines):
            if 'SL,Name of the Pharmaceutical' in line:
                header_found = True
                data_start_idx = i
                break

        if not header_found:
            print(f"❌ Could not find header in {db_name} manufacturers")
            return manufacturers

        # Get header and data lines
        header_line = lines[data_start_idx]
        data_lines = lines[data_start_idx + 1:]

        # Create CSV reader from string data
        csv_content = header_line + '\n' + '\n'.join([line for line in data_lines if line.strip()])
        csv_reader = csv.DictReader(io.StringIO(csv_content))

        for row in csv_reader:
            # Skip empty rows
            if not any(row.values()):
                continue

            manufacturer = {
                'database_type': db_type,
                'name': clean_text(row.get('Name of the Pharmaceutical', '')),
                'address': clean_text(row.get('Address Location', '')),
                'license_biological': '',  # Not available in alternative files
                'license_non_biological': '',  # Not available in alternative files
                'license_valid_upto': '',  # Not available in alternative files
                'status': determine_status(row.get('Present Status', '')),
                'district': clean_text(row.get('District', '')),
                'license_general': clean_text(row.get('Licence No.', ''))
            }

            # Skip if missing required fields
            if manufacturer['name']:
                manufacturers.append(manufacturer)

    except Exception as e:
        print(f"❌ Error processing {db_name} manufacturers: {str(e)}")

    print(f"✅ Processed {len(manufacturers)} {db_name.lower()} manufacturers")
    return manufacturers

def main():
    """Main function to combine all drug manufacturer databases"""

    print("🏭 DRUG MANUFACTURER DATABASE COMBINER")
    print("=" * 50)

    # Define paths
    base_path = os.path.dirname(os.path.abspath(__file__))
    drug_manufacture_path = os.path.join(base_path, 'drug_manufacture')

    # Define database files
    database_files = [
        {
            'file': 'Allopathic Drug Manufacturers.csv',
            'type': 'allopathic',
            'name': 'Allopathic',
            'processor': process_allopathic_manufacturers
        },
        {
            'file': 'Ayurvedic_Drug_Manufacturers_2025-09-16_083121(Worksheet).csv',
            'type': 'ayurvedic',
            'name': 'Ayurvedic',
            'processor': lambda path: process_alternative_manufacturers(path, 'ayurvedic', 'Ayurvedic')
        },
        {
            'file': 'Herbal_Drug_Manufacturers_2025-09-16_083224(Worksheet).csv',
            'type': 'herbal',
            'name': 'Herbal',
            'processor': lambda path: process_alternative_manufacturers(path, 'herbal', 'Herbal')
        },
        {
            'file': 'Homoeopathic_Drug_Manufacturers_2025-09-16_083253(Worksheet).csv',
            'type': 'homeopathic',
            'name': 'Homeopathic',
            'processor': lambda path: process_alternative_manufacturers(path, 'homeopathic', 'Homeopathic')
        }
    ]

    # Check all files exist
    missing_files = []
    for db_config in database_files:
        file_path = os.path.join(drug_manufacture_path, db_config['file'])
        if not os.path.exists(file_path):
            missing_files.append(db_config['file'])

    if missing_files:
        print(f"❌ Missing files: {', '.join(missing_files)}")
        return

    # Process all databases
    all_manufacturers = []
    type_counts = {}

    for db_config in database_files:
        file_path = os.path.join(drug_manufacture_path, db_config['file'])
        manufacturers = db_config['processor'](file_path)
        all_manufacturers.extend(manufacturers)
        type_counts[db_config['type']] = len(manufacturers)

    print("\n📊 PROCESSING SUMMARY:")
    print("-" * 30)
    for db_type, count in type_counts.items():
        print(f"  {db_type.capitalize()}: {count:,} manufacturers")
    print(f"  Total: {len(all_manufacturers):,} manufacturers")

    # Add auto-incremental SL numbers
    print("\n🔢 Adding SL numbers...")
    for i, manufacturer in enumerate(all_manufacturers, 1):
        manufacturer['sl'] = i

    # Define CSV columns in proper order
    columns = [
        'sl',
        'database_type',
        'name',
        'address',
        'status',
        'license_biological',
        'license_non_biological',
        'license_general',
        'license_valid_upto',
        'district'
    ]

    # Write combined CSV
    output_file = os.path.join(base_path, 'combined_drug_manufacturers.csv')
    print(f"\n💾 Writing combined database to: {output_file}")

    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=columns)
        writer.writeheader()

        for manufacturer in all_manufacturers:
            writer.writerow(manufacturer)

    print(f"✅ Successfully created combined drug manufacturer database!")
    print(f"📁 File: {output_file}")
    print(f"📊 Total records: {len(all_manufacturers):,}")

    # Generate statistics
    print(f"\n📈 DETAILED STATISTICS:")
    print("-" * 40)

    # Count by database type
    for db_type, count in type_counts.items():
        percentage = (count / len(all_manufacturers)) * 100
        print(f"  🏭 {db_type.capitalize()}: {count:,} ({percentage:.1f}%)")

    # Count by status
    status_counts = {}
    for manufacturer in all_manufacturers:
        status = manufacturer['status']
        status_counts[status] = status_counts.get(status, 0) + 1

    print(f"\n  📋 By Status:")
    for status, count in sorted(status_counts.items(), key=lambda x: x[1], reverse=True):
        percentage = (count / len(all_manufacturers)) * 100
        print(f"    - {status.replace('_', ' ').title()}: {count:,} ({percentage:.1f}%)")

    # File size info
    file_size = os.path.getsize(output_file)
    file_size_kb = file_size / 1024
    print(f"\n📦 File size: {file_size_kb:.2f} KB")

    print(f"\n🎉 Drug manufacturer database combination completed successfully!")
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

if __name__ == "__main__":
    main()