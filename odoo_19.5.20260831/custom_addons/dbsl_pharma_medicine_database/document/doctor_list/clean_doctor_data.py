#!/usr/bin/env python3
"""
Script to clean and properly structure doctor data
"""
import csv
import re

def clean_doctor_data():
    """Clean and restructure the doctor data"""
    doctors = []

    with open('combined_doctors_list.csv', 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)

        for row in reader:
            name = row['name'].strip()
            qualification = row['qualification'].strip()

            # Extract clean doctor name
            clean_name = extract_clean_name(name)

            # Extract clean qualification
            clean_qualification = extract_clean_qualification(qualification)

            # Extract specialization
            specialization = extract_specialization_from_text(qualification + " " + name)

            # Extract chamber/workplace
            chamber = extract_chamber_info(name + " " + qualification)

            # Extract phone numbers
            phone_numbers = extract_phone_numbers(name + " " + qualification)

            # Only add if we have a proper name
            if clean_name and clean_name.startswith('Dr.') and len(clean_name) > 5:
                doctor = {
                    'name': clean_name,
                    'qualification': clean_qualification,
                    'specialization': specialization,
                    'designation': get_designation_from_qualification(clean_qualification),
                    'chamber_address': chamber,
                    'phone': phone_numbers,
                    'bmdc_reg_no': '',  # Not available in source data
                    'experience_years': 0,  # Not available in source data
                    'practice_status': 'active'
                }
                doctors.append(doctor)

    return doctors

def extract_clean_name(text):
    """Extract clean doctor name from text"""
    # Look for "Dr. Name" pattern
    match = re.search(r'Dr\.\s*([A-Za-z\s\.]+?)(?:\s+MBBS|\s+Prof\.|\s+[A-Z]{2,}|\s*$)', text)
    if match:
        name = "Dr. " + match.group(1).strip()
        # Clean up extra spaces and dots
        name = re.sub(r'\s+', ' ', name)
        name = re.sub(r'\.+', '.', name)
        return name

    # Fallback: look for any name with Dr.
    if 'Dr.' in text:
        parts = text.split('Dr.')
        if len(parts) > 1:
            name_part = parts[1].split()[0:3]  # Take first few words
            if name_part:
                return "Dr. " + " ".join(name_part)

    return ""

def extract_clean_qualification(text):
    """Extract clean qualification string"""
    # Common qualifications
    quals = []

    if 'MBBS' in text:
        quals.append('MBBS')
    if 'FCPS' in text:
        quals.append('FCPS')
    if 'MD' in text:
        quals.append('MD')
    if 'MS' in text:
        quals.append('MS')
    if 'FRCP' in text:
        quals.append('FRCP')
    if 'MRCP' in text:
        quals.append('MRCP')
    if 'FRCS' in text:
        quals.append('FRCS')
    if 'DTM&H' in text:
        quals.append('DTM&H')
    if 'FACP' in text:
        quals.append('FACP')

    return ', '.join(quals) if quals else 'MBBS'

def extract_specialization_from_text(text):
    """Extract specialization from text"""
    text_lower = text.lower()

    if any(word in text_lower for word in ['cardio', 'heart']):
        return 'Cardiology'
    elif any(word in text_lower for word in ['neuro', 'brain']):
        return 'Neurology'
    elif any(word in text_lower for word in ['pediatric', 'child']):
        return 'Pediatrics'
    elif any(word in text_lower for word in ['gynec', 'obstet']):
        return 'Gynecology & Obstetrics'
    elif any(word in text_lower for word in ['orthopedic', 'bone']):
        return 'Orthopedics'
    elif any(word in text_lower for word in ['surgery', 'surgeon']):
        return 'Surgery'
    elif any(word in text_lower for word in ['medicine', 'physician']):
        return 'Internal Medicine'
    elif any(word in text_lower for word in ['eye', 'ophthal']):
        return 'Ophthalmology'
    elif any(word in text_lower for word in ['ent', 'ear', 'nose', 'throat']):
        return 'ENT'
    elif any(word in text_lower for word in ['skin', 'dermat']):
        return 'Dermatology'
    else:
        return 'General Medicine'

def extract_chamber_info(text):
    """Extract chamber/clinic information"""
    # Look for chamber information
    chamber_match = re.search(r'(?:Cham:|Chamber:)\s*([^,\n]+)', text)
    if chamber_match:
        return chamber_match.group(1).strip()

    # Look for clinic/hospital names
    clinic_match = re.search(r'(Hospital|Clinic|Medical Center|Centre)[^,\n]*', text)
    if clinic_match:
        return clinic_match.group(0).strip()

    return ""

def extract_phone_numbers(text):
    """Extract phone numbers from text"""
    # Find all phone numbers (7+ digits)
    phones = re.findall(r'\b\d{7,}\b', text)

    # Clean and format phone numbers
    clean_phones = []
    for phone in phones:
        if len(phone) >= 7:
            clean_phones.append(phone)

    return ', '.join(clean_phones[:3])  # Limit to 3 phone numbers

def get_designation_from_qualification(qualification):
    """Get designation based on qualification"""
    if 'FCPS' in qualification:
        return 'Specialist'
    elif 'MD' in qualification:
        return 'Doctor of Medicine'
    elif 'MS' in qualification:
        return 'Surgeon'
    elif 'FRCP' in qualification or 'MRCP' in qualification:
        return 'Physician'
    else:
        return 'Medical Officer'

def main():
    print("Cleaning doctor data...")
    doctors = clean_doctor_data()

    # Remove duplicates based on name
    unique_doctors = []
    seen_names = set()

    for doctor in doctors:
        name_key = doctor['name'].lower().strip()
        if name_key not in seen_names and len(name_key) > 5:
            unique_doctors.append(doctor)
            seen_names.add(name_key)

    print(f"Found {len(unique_doctors)} unique doctors")

    # Write cleaned data to CSV
    if unique_doctors:
        fieldnames = ['name', 'qualification', 'specialization', 'designation',
                     'chamber_address', 'phone', 'bmdc_reg_no', 'experience_years', 'practice_status']

        with open('cleaned_doctors_list.csv', 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(unique_doctors)

        print("Cleaned doctor data saved to cleaned_doctors_list.csv")

        # Show sample records
        print("\nSample cleaned records:")
        for i, doctor in enumerate(unique_doctors[:5]):
            print(f"{i+1}. {doctor['name']} - {doctor['qualification']} - {doctor['specialization']}")

    else:
        print("No valid doctor records found")

if __name__ == "__main__":
    main()