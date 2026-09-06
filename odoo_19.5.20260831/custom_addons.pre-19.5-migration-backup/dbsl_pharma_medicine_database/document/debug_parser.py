#!/usr/bin/env python3
"""
Debug parser to understand the exact text structure
"""

import csv
import subprocess
import os

def convert_excel_to_csv(excel_file, output_dir="/tmp"):
    """Convert Excel file to CSV using LibreOffice"""
    try:
        cmd = [
            "libreoffice", "--headless", "--convert-to", "csv",
            "--outdir", output_dir, excel_file
        ]
        subprocess.run(cmd, capture_output=True, text=True, check=True)

        # Return path to converted CSV file
        from pathlib import Path
        excel_name = Path(excel_file).stem
        return os.path.join(output_dir, f"{excel_name}.csv")
    except Exception as e:
        print(f"Error converting {excel_file}: {e}")
        return None

def debug_first_few_records():
    """Debug the first few records to understand structure"""

    excel_dir = "allopathic_retail_pharmacy_list"
    excel_file = "Allopathic_Retail_Pharmacy_list_2025-09-16_090110.xlsx"
    excel_path = os.path.join(excel_dir, excel_file)

    # Convert to CSV
    csv_file = convert_excel_to_csv(excel_path)
    if not csv_file:
        return

    print("=== RAW CSV STRUCTURE DEBUG ===")

    with open(csv_file, 'r', encoding='utf-8') as f:
        csv_reader = csv.reader(f)
        rows = list(csv_reader)

    # Find header row
    header_idx = -1
    for i, row in enumerate(rows):
        if len(row) > 0 and 'SL' in str(row[0]) and 'District Name' in str(row):
            header_idx = i
            break

    print(f"Header found at row {header_idx}")

    # Debug first few pharmacy records
    current_district = ""
    pharmacy_count = 0
    i = header_idx + 1

    while i < len(rows) and pharmacy_count < 3:
        row = rows[i]

        # Skip empty rows
        if not any(cell.strip() for cell in row):
            i += 1
            continue

        # Check if this is a district row
        if len([cell for cell in row if cell.strip()]) == 1 and row[0].strip():
            current_district = row[0].strip()
            print(f"\n--- DISTRICT: {current_district} ---")
            i += 1
            continue

        # Check if this is a pharmacy row
        if len(row) >= 8 and row[0].strip() and row[0].strip().isdigit():
            pharmacy_count += 1
            print(f"\n=== PHARMACY RECORD {pharmacy_count} ===")
            print(f"Row {i}: {row}")

            # Check next few rows for pharmacist data
            j = i + 1
            print(f"\nFollowing rows:")
            for k in range(5):  # Check next 5 rows
                if j + k < len(rows):
                    next_row = rows[j + k]
                    print(f"Row {j + k}: {next_row}")

                    # Break if we find another pharmacy
                    if (len(next_row) > 0 and next_row[0].strip().isdigit() and
                        len([cell for cell in next_row if cell.strip()]) >= 4):
                        print(f"  -> Next pharmacy found at row {j + k}")
                        break

            # Collect pharmacist text
            pharmacist_text = ""
            j = i + 1
            while j < len(rows):
                next_row = rows[j]

                # Check if next row is start of another pharmacy
                if (len(next_row) > 0 and next_row[0].strip().isdigit() and
                    len([cell for cell in next_row if cell.strip()]) >= 4):
                    break

                # Check if it's district header
                if (len([cell for cell in next_row if cell.strip()]) == 1 and
                    next_row[0].strip() and not any('Name:' in cell for cell in next_row)):
                    break

                # Collect text from all cells
                for cell in next_row:
                    if cell.strip():
                        pharmacist_text += cell.strip() + " | "

                j += 1

            print(f"\nCombined pharmacist text:")
            print(f"'{pharmacist_text}'")
            print("-" * 80)

            i = j
        else:
            i += 1

    # Clean up
    try:
        os.remove(csv_file)
    except:
        pass

if __name__ == "__main__":
    debug_first_few_records()