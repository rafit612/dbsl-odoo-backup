#!/usr/bin/env python3
"""
Pharmacy Data Processing Script
Combines multiple Excel pharmacy files and extracts pharmacy + pharmacist data
"""

import os
import re
import csv
import subprocess
from pathlib import Path


def convert_excel_to_csv(excel_file, output_dir="/tmp"):
    """Convert Excel file to CSV using LibreOffice"""
    try:
        cmd = [
            "libreoffice", "--headless", "--convert-to", "csv",
            "--outdir", output_dir, excel_file
        ]
        subprocess.run(cmd, capture_output=True, text=True, check=True)

        # Return path to converted CSV file
        excel_name = Path(excel_file).stem
        return os.path.join(output_dir, f"{excel_name}.csv")
    except Exception as e:
        print(f"Error converting {excel_file}: {e}")
        return None


def parse_pharmacist_data(pharmacist_text):
    """Extract pharmacist information from text block"""
    if not pharmacist_text or pharmacist_text.strip() == "":
        return {
            'pharmacist_name': '',
            'proprietor_name': '',
            'address': '',
            'national_id': '',
            'phone': '',
            'reg_no': ''
        }

    # Initialize data dict
    data = {
        'pharmacist_name': '',
        'proprietor_name': '',
        'address': '',
        'national_id': '',
        'phone': '',
        'reg_no': ''
    }

    # The text is structured as: "cell1_content | cell2_content |"
    # Split by | and process each part
    parts = pharmacist_text.split('|')

    # Combine all parts for comprehensive parsing
    full_text = ' '.join(parts).strip()

    # Extract Pharmacist Name
    pharmacist_match = re.search(r'Pharmacist Name:\s*([^\n]+?)(?=\s*Proprietor Name|$)', full_text, re.IGNORECASE)
    if pharmacist_match:
        data['pharmacist_name'] = pharmacist_match.group(1).strip()

    # Extract Proprietor Name
    proprietor_match = re.search(r'Proprietor Name:\s*([^\n]+?)(?=\s*Address|$)', full_text, re.IGNORECASE)
    if proprietor_match:
        data['proprietor_name'] = proprietor_match.group(1).strip()

    # Extract Address
    address_match = re.search(r'Address:\s*([^\n]+?)(?=\s*Reg No|$)', full_text, re.IGNORECASE)
    if address_match:
        address = address_match.group(1).strip().rstrip('.')
        data['address'] = address

    # Extract Registration Number
    reg_match = re.search(r'Reg No\.?:\s*([^\n\s]+)', full_text, re.IGNORECASE)
    if reg_match:
        data['reg_no'] = reg_match.group(1).strip()

    # Extract Phone Number - be very specific to avoid NID contamination
    phone_match = re.search(r'Phone:\s*([^\n]+?)(?=\s*National ID|$)', full_text, re.IGNORECASE)
    if phone_match:
        phone_raw = phone_match.group(1).strip()

        # Clean up phone - remove any "National ID:" contamination
        phone = re.sub(r'National ID:.*$', '', phone_raw, flags=re.IGNORECASE).strip()

        if phone and phone.lower() not in ['n/a', 'na', 'national', 'national id:', '']:
            # Check if it looks like a valid phone (not NID)
            if re.match(r'^\d{10,11}$', phone):
                if phone.startswith('1') and len(phone) == 11:
                    data['phone'] = f'+88{phone}'
                else:
                    data['phone'] = phone

    # Extract National ID - extract only the number
    nid_match = re.search(r'National ID:\s*(\d+)', full_text, re.IGNORECASE)
    if nid_match:
        nid = nid_match.group(1).strip()
        if len(nid) >= 10:
            data['national_id'] = nid

    return data


def process_pharmacy_csv(csv_file, starting_sl=1):
    """Process a single CSV file and extract pharmacy data"""
    pharmacies = []
    current_sl = starting_sl

    try:
        import csv
        with open(csv_file, 'r', encoding='utf-8') as f:
            csv_reader = csv.reader(f)
            rows = list(csv_reader)

        # Find header row (contains "SL,District Name,Upazila Name...")
        header_idx = -1
        for i, row in enumerate(rows):
            if len(row) > 0 and 'SL' in str(row[0]) and 'District Name' in str(row):
                header_idx = i
                break

        if header_idx == -1:
            print(f"No header found in {csv_file}")
            return pharmacies

        # Process rows after header
        current_district = ""
        i = header_idx + 1

        while i < len(rows):
            row = rows[i]

            # Skip empty rows
            if not any(cell.strip() for cell in row):
                i += 1
                continue

            # Check if this is a district row (single non-empty cell)
            if len([cell for cell in row if cell.strip()]) == 1 and row[0].strip():
                current_district = row[0].strip()
                i += 1
                continue

            # Check if this is a pharmacy row (has SL number and pharmacy name)
            if len(row) >= 8 and row[0].strip() and row[0].strip().isdigit():
                try:
                    sl = row[0].strip()
                    district = row[1].strip() if row[1].strip() else current_district
                    upazila = row[2].strip()
                    pharmacy_name = row[3].strip()
                    license_no = row[4].strip()
                    new_license = row[5].strip()
                    date_renewal = row[6].strip()
                    valid_upto = row[7].strip()

                    # Skip if no pharmacy name
                    if not pharmacy_name:
                        i += 1
                        continue

                    # Look for pharmacist data in next rows
                    pharmacist_text = ""
                    j = i + 1

                    # Collect pharmacist data from following rows
                    while j < len(rows):
                        next_row = rows[j]

                        # Check if next row is start of another pharmacy (has SL number)
                        if (len(next_row) > 0 and next_row[0].strip().isdigit() and
                            len([cell for cell in next_row if cell.strip()]) >= 4):
                            break

                        # Check if it's district header
                        if (len([cell for cell in next_row if cell.strip()]) == 1 and
                            next_row[0].strip() and not any('Name:' in cell for cell in next_row)):
                            break

                        # Collect pharmacist text from all cells
                        for cell in next_row:
                            if cell.strip():
                                pharmacist_text += cell.strip() + " | "

                        j += 1

                    # Parse pharmacist data
                    pharmacist_data = parse_pharmacist_data(pharmacist_text)

                    # Create pharmacy record with auto-incremental SL
                    pharmacy_record = {
                        'sl': current_sl,  # Auto-incremental unique SL
                        'district': district,
                        'upazila_thana': upazila,
                        'pharmacy_name': pharmacy_name,
                        'license_no': license_no,
                        'new_license_no': new_license,
                        'date_of_renewal': date_renewal,
                        'valid_upto': valid_upto,
                        'pharmacist_name': pharmacist_data['pharmacist_name'],
                        'proprietor_name': pharmacist_data['proprietor_name'],
                        'address': pharmacist_data['address'],
                        'national_id': pharmacist_data['national_id'],
                        'phone': pharmacist_data['phone'],
                        'reg_no': pharmacist_data['reg_no']
                    }

                    pharmacies.append(pharmacy_record)
                    current_sl += 1  # Increment SL for next record
                    i = j

                except Exception as e:
                    print(f"Error processing pharmacy row in {csv_file}: {row[:3]} - {e}")
                    i += 1
            else:
                i += 1

    except Exception as e:
        print(f"Error reading {csv_file}: {e}")

    return pharmacies


def main():
    """Main function to process all pharmacy Excel files"""

    # Directory containing Excel files
    excel_dir = "allopathic_retail_pharmacy_list"

    if not os.path.exists(excel_dir):
        print(f"Directory not found: {excel_dir}")
        return

    # Get all Excel files
    excel_files = [f for f in os.listdir(excel_dir) if f.endswith('.xlsx')]
    excel_files.sort()

    print(f"Found {len(excel_files)} Excel files")

    # Test mode - process only first file for testing
    test_mode = False  # Disable test mode to process all files
    if test_mode:
        print("Testing with first file only...")
        excel_files = excel_files[:1]

    print("Processing files...")

    all_pharmacies = []
    global_sl_counter = 1  # Global auto-incremental SL counter

    for i, excel_file in enumerate(excel_files, 1):
        excel_path = os.path.join(excel_dir, excel_file)
        print(f"Processing {i}/{len(excel_files)}: {excel_file}")

        # Convert to CSV
        csv_file = convert_excel_to_csv(excel_path)
        if not csv_file:
            continue

        # Process CSV and extract data with continuing SL numbers
        pharmacies = process_pharmacy_csv(csv_file, starting_sl=global_sl_counter)
        all_pharmacies.extend(pharmacies)
        global_sl_counter += len(pharmacies)  # Update counter for next file

        # Clean up temporary CSV
        try:
            os.remove(csv_file)
        except:
            pass

        print(f"  -> Extracted {len(pharmacies)} pharmacy records")

    print(f"\nTotal pharmacy records extracted: {len(all_pharmacies)}")

    # Export to CSV
    output_file = "combined_pharmacy_data_fixed.csv" if test_mode else "allopathic_retail_pharmacy_list_data.csv"

    if all_pharmacies:
        fieldnames = [
            'sl', 'district', 'upazila_thana', 'pharmacy_name', 'license_no',
            'new_license_no', 'date_of_renewal', 'valid_upto', 'pharmacist_name',
            'proprietor_name', 'address', 'national_id', 'phone', 'reg_no'
        ]

        with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_pharmacies)

        print(f"Data exported to: {output_file}")

        # Show sample data
        print(f"\nSample records (first 5):")
        for i, pharmacy in enumerate(all_pharmacies[:5], 1):
            print(f"\n{i}. {pharmacy['pharmacy_name']} - {pharmacy['district']}")
            print(f"   License: {pharmacy['license_no']} -> {pharmacy['new_license_no']}")
            print(f"   Pharmacist: {pharmacy['pharmacist_name']}")
            print(f"   Proprietor: {pharmacy['proprietor_name']}")
            print(f"   Address: {pharmacy['address']}")
            print(f"   Phone: {pharmacy['phone']}")
            print(f"   National ID: {pharmacy['national_id']}")
            print(f"   Reg No: {pharmacy['reg_no']}")
    else:
        print("No pharmacy data extracted!")


if __name__ == "__main__":
    main()