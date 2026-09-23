#!/usr/bin/env python3
"""
Improved script to clean and combine all pharmacy CSV files with proper field extraction
"""
import csv
import os
import re

def extract_doctor_info(text, pharmacy_type):
    """Extract doctor/proprietor information based on pharmacy type"""
    info = {
        'doctor_name': '',
        'proprietor_name': '',
        'address': '',
        'phone': '',
        'national_id': '',
        'reg_no': ''
    }

    if not text:
        return info

    text = text.strip()
    lines = text.split('\n')

    for line in lines:
        line = line.strip()

        # Extract doctor/kabiraj/homeo doctor name
        if pharmacy_type in ['ayurvedic', 'herbal', 'unani']:
            if 'Hakim/Kabiraj Name:' in line:
                info['doctor_name'] = line.split('Hakim/Kabiraj Name:')[1].strip()
        elif pharmacy_type == 'homeopathic':
            if 'Homeo Doctor Name:' in line:
                info['doctor_name'] = line.split('Homeo Doctor Name:')[1].strip()

        # Extract proprietor name
        if 'Proprietor Name:' in line:
            info['proprietor_name'] = line.split('Proprietor Name:')[1].strip()

        # Extract address
        if 'Address:' in line:
            address = line.split('Address:')[1].strip()
            # Remove registration number from address if it exists
            if 'Reg No.:' in address:
                address = address.split('Reg No.:')[0].strip()
            # Clean up address (remove trailing commas and dots)
            address = re.sub(r'[,\.]+$', '', address)
            info['address'] = address

        # Extract phone
        if 'Phone:' in line:
            phone = line.split('Phone:')[1].strip()
            info['phone'] = phone

        # Extract National ID
        if 'National ID:' in line:
            national_id = line.split('National ID:')[1].strip()
            info['national_id'] = national_id

        # Extract registration number
        if 'Reg No.:' in line:
            reg_no = line.split('Reg No.:')[1].strip()
            info['reg_no'] = reg_no

    return info

def clean_csv_file(filename, pharmacy_type):
    """Clean and extract data from a pharmacy CSV file with proper field extraction"""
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

    print(f"Processing {pharmacy_type} pharmacies from {filename}")

    # Process data lines after header
    i = header_line_idx + 1
    while i < len(lines):
        line = lines[i].strip()

        # Skip empty lines
        if not line:
            i += 1
            continue

        # Skip district header lines (usually just district name with no other data)
        parts = line.split(',')
        if len(parts) >= 3 and parts[1] == '' and parts[2] == '':
            i += 1
            continue

        # Skip lines that don't start with a number (SL)
        if not parts[0].strip().isdigit():
            i += 1
            continue

        # Parse the main pharmacy record
        try:
            # Parse main row using CSV reader for proper handling
            main_row = []
            reader = csv.reader([line])
            for csv_row in reader:
                main_row = csv_row
                break

            if len(main_row) < 5:  # Not enough data
                i += 1
                continue

            # Extract basic information
            sl = main_row[0].strip()
            district = main_row[1].strip()
            upazila = main_row[2].strip()
            pharmacy_name = main_row[3].strip()
            license_no = main_row[4].strip()
            new_license = main_row[5].strip() if len(main_row) > 5 else ''
            date_of_renewal = main_row[6].strip() if len(main_row) > 6 else ''
            valid_upto = main_row[7].strip() if len(main_row) > 7 else ''

            # Skip if essential fields are empty
            if not pharmacy_name or not district:
                i += 1
                continue

            # Look for the next line with additional details
            doctor_info = {
                'doctor_name': '',
                'proprietor_name': '',
                'address': '',
                'phone': '',
                'national_id': '',
                'reg_no': ''
            }

            # Check if next lines contain additional info (multiline CSV record)
            if i + 1 < len(lines):
                # Collect the complete multiline CSV record
                multiline_record = ""
                j = i + 1
                in_quoted_field = False
                quote_count = 0

                while j < len(lines):
                    line = lines[j]
                    # Count quotes to determine if we're inside a quoted field
                    quote_count += line.count('"')

                    multiline_record += line

                    # If we have an even number of quotes, the quoted field is complete
                    if quote_count % 2 == 0 and line.strip():
                        break
                    j += 1

                if multiline_record and not multiline_record.split(',')[0].strip().isdigit():
                    # Parse the complete multiline CSV record
                    details_row = []
                    reader = csv.reader([multiline_record])
                    for csv_row in reader:
                        details_row = csv_row
                        break

                    # Combine relevant columns that contain details
                    details_parts = []
                    if len(details_row) > 0 and details_row[0].strip():
                        details_parts.append(details_row[0].strip())
                    if len(details_row) > 4 and details_row[4].strip():
                        details_parts.append(details_row[4].strip())

                    full_details = ' '.join(details_parts)

                    doctor_info = extract_doctor_info(full_details, pharmacy_type)
                    i = j  # Skip to after the multiline record

            # Create the pharmacy record
            pharmacy_record = {
                'sl': sl,
                'district': district,
                'upazila': upazila,
                'pharmacy_name': pharmacy_name,
                'license_no': license_no,
                'new_license': new_license,
                'date_of_renewal': date_of_renewal,
                'valid_upto': valid_upto,
                'doctor_name': doctor_info['doctor_name'],
                'proprietor_name': doctor_info['proprietor_name'],
                'address': doctor_info['address'],
                'phone': doctor_info['phone'],
                'national_id': doctor_info['national_id'],
                'reg_no': doctor_info['reg_no'],
                'pharmacy_type': pharmacy_type
            }

            data.append(pharmacy_record)

        except Exception as e:
            print(f"Error processing line {i+1}: {line[:100]}... Error: {str(e)}")

        i += 1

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
            print(f"\n=== Processing {filename} ({pharmacy_type}) ===")
            data = clean_csv_file(filename, pharmacy_type)
            all_data.extend(data)
            print(f"Found {len(data)} records for {pharmacy_type}")

            # Show a sample record
            if data:
                sample = data[0]
                print(f"Sample record:")
                for key, value in sample.items():
                    if value:
                        print(f"  {key}: {value}")
        else:
            print(f"File not found: {filename}")

    # Write combined data with improved structure
    if all_data:
        fieldnames = [
            'sl', 'district', 'upazila', 'pharmacy_name', 'license_no', 'new_license',
            'date_of_renewal', 'valid_upto', 'doctor_name', 'proprietor_name', 'address',
            'phone', 'national_id', 'reg_no', 'pharmacy_type'
        ]

        with open('improved_combined_retail_pharmacy_list.csv', 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_data)

        print(f"\n=== FINAL RESULTS ===")
        print(f"Combined CSV created with {len(all_data)} total records")

        # Show statistics
        from collections import Counter
        type_counts = Counter(item['pharmacy_type'] for item in all_data)
        print("\nPharmacy type distribution:")
        for ptype, count in type_counts.items():
            print(f"  {ptype}: {count}")

        # Show field completion statistics
        print("\nField completion statistics:")
        for field in ['doctor_name', 'proprietor_name', 'address', 'phone', 'national_id', 'reg_no']:
            count = sum(1 for item in all_data if item.get(field, '').strip())
            percentage = (count / len(all_data)) * 100
            print(f"  {field}: {count}/{len(all_data)} ({percentage:.1f}%)")
    else:
        print("No data found to combine")

if __name__ == "__main__":
    main()