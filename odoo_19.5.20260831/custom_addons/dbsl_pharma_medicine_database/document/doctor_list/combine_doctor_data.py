#!/usr/bin/env python3
"""
Script to combine doctor list files into a unified CSV format
"""
import csv
import re
import os

def extract_doctors_from_txt(txt_file):
    """Extract doctor information from the text file"""
    doctors = []

    with open(txt_file, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()

    # Split content into lines and clean up
    lines = content.split('\n')

    current_doctor = {}
    collecting_doctor = False

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Look for doctor names (usually start with "Dr." and contain MBBS)
        if 'Dr.' in line and ('MBBS' in line or 'Prof.' in line):
            # Save previous doctor if exists
            if current_doctor and current_doctor.get('name'):
                doctors.append(current_doctor.copy())

            # Start new doctor record
            current_doctor = {}

            # Extract name and qualifications
            parts = line.split('MBBS')
            if len(parts) > 0:
                name_part = parts[0].strip()
                # Clean up the name
                name_part = re.sub(r'^Dr\.\s*', '', name_part)
                name_part = re.sub(r'\s+', ' ', name_part).strip()
                current_doctor['name'] = name_part

                # Extract qualifications
                if len(parts) > 1:
                    quals = 'MBBS' + parts[1]
                    # Clean up qualifications
                    quals = re.sub(r'[,\.\s]+$', '', quals)
                    current_doctor['qualification'] = quals
                else:
                    current_doctor['qualification'] = 'MBBS'

            collecting_doctor = True

        elif collecting_doctor and ('Cham:' in line or 'Chamber:' in line):
            # Extract chamber information
            chamber_info = line.replace('Cham:', '').replace('Chamber:', '').strip()
            current_doctor['chamber'] = chamber_info

        elif collecting_doctor and (re.search(r'\d{7,}', line) or '(C)' in line or '(R)' in line):
            # Extract phone numbers
            phones = re.findall(r'\d{7,}', line)
            if phones:
                current_doctor['phone'] = ', '.join(phones)

    # Add the last doctor
    if current_doctor and current_doctor.get('name'):
        doctors.append(current_doctor)

    return doctors

def extract_doctors_from_docx(docx_file):
    """Extract doctor information from DOCX file - placeholder for now"""
    # Will be implemented when python-docx is available
    return []

def combine_and_clean_doctors(txt_doctors, docx_doctors):
    """Combine doctors from both sources and remove duplicates"""
    all_doctors = []
    seen_names = set()

    # Add doctors from both sources
    for doctor_list in [txt_doctors, docx_doctors]:
        for doctor in doctor_list:
            name = doctor.get('name', '').strip()
            if name and name not in seen_names:
                # Clean and standardize the doctor record
                clean_doctor = {
                    'name': name,
                    'qualification': doctor.get('qualification', '').strip(),
                    'specialization': extract_specialization(doctor.get('qualification', '')),
                    'chamber': doctor.get('chamber', '').strip(),
                    'phone': doctor.get('phone', '').strip(),
                    'designation': extract_designation(doctor.get('qualification', '')),
                    'source': 'combined'
                }

                all_doctors.append(clean_doctor)
                seen_names.add(name)

    return all_doctors

def extract_specialization(qualification):
    """Extract specialization from qualification string"""
    if not qualification:
        return ''

    # Common specializations
    specializations = {
        'FCPS': 'Fellow of College of Physicians and Surgeons',
        'MD': 'Doctor of Medicine',
        'MS': 'Master of Surgery',
        'FRCS': 'Fellow of Royal College of Surgeons',
        'MRCP': 'Member of Royal College of Physicians',
        'FRCP': 'Fellow of Royal College of Physicians',
        'DTM&H': 'Diploma in Tropical Medicine and Hygiene',
        'FACP': 'Fellow of American College of Physicians',
        'Cardiology': 'Cardiology',
        'Neurology': 'Neurology',
        'Pediatric': 'Pediatrics',
        'Gynec': 'Gynecology',
        'Orthopedic': 'Orthopedics',
        'Medicine': 'Internal Medicine',
        'Surgery': 'Surgery'
    }

    for key, value in specializations.items():
        if key in qualification:
            return value

    return 'General Medicine'

def extract_designation(qualification):
    """Extract designation from qualification"""
    if 'Prof.' in qualification:
        return 'Professor'
    elif 'FCPS' in qualification:
        return 'Specialist'
    elif 'MD' in qualification:
        return 'Doctor of Medicine'
    elif 'MS' in qualification:
        return 'Surgeon'
    else:
        return 'Medical Officer'

def main():
    # File paths
    txt_file = "425047603-100525498-QIMP14-Doctors-Directory-pdf.txt"
    docx_file = "297349496-Bangladesh-Doctors-List.docx"
    output_file = "combined_doctors_list.csv"

    print("Extracting doctors from text file...")
    txt_doctors = extract_doctors_from_txt(txt_file)
    print(f"Found {len(txt_doctors)} doctors from text file")

    print("Extracting doctors from DOCX file...")
    # For now, skip DOCX processing due to missing library
    docx_doctors = []
    print(f"Found {len(docx_doctors)} doctors from DOCX file")

    print("Combining and cleaning doctor data...")
    all_doctors = combine_and_clean_doctors(txt_doctors, docx_doctors)
    print(f"Total unique doctors: {len(all_doctors)}")

    # Write to CSV
    if all_doctors:
        fieldnames = ['name', 'qualification', 'specialization', 'designation', 'chamber', 'phone', 'source']

        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_doctors)

        print(f"Combined doctor list saved to {output_file}")

        # Show sample records
        print("\nSample records:")
        for i, doctor in enumerate(all_doctors[:5]):
            print(f"{i+1}. {doctor['name']} - {doctor['qualification']}")
    else:
        print("No doctor records found")

if __name__ == "__main__":
    main()