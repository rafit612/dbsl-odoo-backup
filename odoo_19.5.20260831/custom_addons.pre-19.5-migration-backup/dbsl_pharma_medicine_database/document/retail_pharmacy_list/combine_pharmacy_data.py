#!/usr/bin/env python3
"""
Script to clean and combine all pharmacy CSV files
"""
import csv
import os
import re

def clean_csv_file(filename, pharmacy_type):
    """Clean and extract data from a pharmacy CSV file"""
    data = []

    with open(filename, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # Find the header line (contains "SL,District Name" etc)
    header_line_idx = None
    for i, line in enumerate(lines):
        if 'SL,District Name' in line or 'District Name' in line:
            header_line_idx = i
            break

    if header_line_idx is None:
        print(f"Warning: Could not find header in {filename}")
        return data

    # Extract header
    header = lines[header_line_idx].strip().split(',')
    print(f"Header for {pharmacy_type}: {header}")

    # Process data lines after header
    for i in range(header_line_idx + 1, len(lines)):
        line = lines[i].strip()
        if not line or line.count(',') < 3:  # Skip empty or invalid lines
            continue

        # Skip district header lines (usually just district name with no other data)
        parts = line.split(',')
        if len(parts) >= 2 and parts[1] == '' and parts[2] == '':
            continue

        # Skip lines that don't have proper data structure
        if not any(part.strip() for part in parts[3:]):  # No data after district/upazila
            continue

        # Parse the CSV line properly
        row = []
        reader = csv.reader([line])
        for csv_row in reader:
            row = csv_row
            break

        if len(row) >= 5:  # Minimum required columns
            # Clean and standardize the row
            sl = row[0].strip() if len(row) > 0 else ''
            district = row[1].strip() if len(row) > 1 else ''
            upazila = row[2].strip() if len(row) > 2 else ''
            pharmacy_name = row[3].strip() if len(row) > 3 else ''
            license_no = row[4].strip() if len(row) > 4 else ''
            new_license = row[5].strip() if len(row) > 5 else ''
            date_of_renewal = row[6].strip() if len(row) > 6 else ''
            valid_upto = row[7].strip() if len(row) > 7 else ''

            # Skip if essential fields are empty
            if not pharmacy_name or not district:
                continue

            # Extract additional info from multi-line entries
            additional_info = ''
            if len(row) > 8:
                additional_info = ' '.join(row[8:]).strip()

            data.append({
                'sl': sl,
                'district': district,
                'upazila': upazila,
                'pharmacy_name': pharmacy_name,
                'license_no': license_no,
                'new_license': new_license,
                'date_of_renewal': date_of_renewal,
                'valid_upto': valid_upto,
                'additional_info': additional_info,
                'pharmacy_type': pharmacy_type
            })

    return data

def main():
    # Define pharmacy files and types
    pharmacy_files = [
        ('Ayurvedic_Retail_Pharmacy_list_2025-09-16_094647.csv', 'ayurvedic'),
        ('Herbal_Retail_Pharmacy_list_2025-09-16_094720.csv', 'herbal'),
        ('Homeopathic_Retail_Pharmacy_list_2025-09-16_094752.csv', 'homeopathic'),
        ('Unani_Retail_Pharmacy_list_2025-09-16_094618.csv', 'unani'),
        ('Wholesalers_Retail_Pharmacy_list_2025-09-16_094827.csv', 'wholesale')
    ]

    all_data = []

    for filename, pharmacy_type in pharmacy_files:
        if os.path.exists(filename):
            print(f"Processing {filename} ({pharmacy_type})...")
            data = clean_csv_file(filename, pharmacy_type)
            all_data.extend(data)
            print(f"Found {len(data)} records for {pharmacy_type}")
        else:
            print(f"File not found: {filename}")

    # Write combined data
    if all_data:
        fieldnames = ['sl', 'district', 'upazila', 'pharmacy_name', 'license_no',
                     'new_license', 'date_of_renewal', 'valid_upto', 'additional_info', 'pharmacy_type']

        with open('combined_retail_pharmacy_list.csv', 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_data)

        print(f"\nCombined CSV created with {len(all_data)} total records")

        # Show statistics
        from collections import Counter
        type_counts = Counter(item['pharmacy_type'] for item in all_data)
        print("\nPharmacy type distribution:")
        for ptype, count in type_counts.items():
            print(f"  {ptype}: {count}")
    else:
        print("No data found to combine")

if __name__ == "__main__":
    main()