#!/usr/bin/env python3
"""
Test the parsing issue with a specific problematic record
"""

# Sample problematic text from debug
sample_text = """Pharmacist Name: Dil Afroja Akter
Proprietor Name: Ab Aziz Haolader
Address: Railroad,Bagerhat. | Reg No.: C-46931
Phone: N/A
National ID: 0120809140546 | """

sample_text2 = """Pharmacist Name: Shukdab Biswas
Proprietor Name: Sheikh Mi Rajul Islam
Address: Chualkhati Bazar, Chualkhati , Sadar, Bagerhat. | Reg No.: C-62569
Phone: National ID: |"""

sample_text3 = """Pharmacist Name: Abue Talha
Proprietor Name: Abue Talha
Address: Rahater Mor,Bagerhat. | Reg No.: C-112395
Phone: 2822562886
National ID: 2822562886 |"""

import re

def parse_pharmacist_data_new(pharmacist_text):
    """Improved parsing function"""
    if not pharmacist_text or pharmacist_text.strip() == "":
        return {
            'pharmacist_name': '',
            'proprietor_name': '',
            'address': '',
            'national_id': '',
            'phone': '',
            'reg_no': ''
        }

    data = {
        'pharmacist_name': '',
        'proprietor_name': '',
        'address': '',
        'national_id': '',
        'phone': '',
        'reg_no': ''
    }

    # Split by | and process each part
    parts = pharmacist_text.split('|')
    full_text = ' '.join(parts).strip()

    print(f"Full text: {full_text}")

    # Extract each field more carefully

    # Pharmacist Name
    pharmacist_match = re.search(r'Pharmacist Name:\s*([^\n]+?)(?=\s*Proprietor Name|$)', full_text, re.IGNORECASE)
    if pharmacist_match:
        data['pharmacist_name'] = pharmacist_match.group(1).strip()

    # Proprietor Name
    proprietor_match = re.search(r'Proprietor Name:\s*([^\n]+?)(?=\s*Address|$)', full_text, re.IGNORECASE)
    if proprietor_match:
        data['proprietor_name'] = proprietor_match.group(1).strip()

    # Address
    address_match = re.search(r'Address:\s*([^\n]+?)(?=\s*Reg No|$)', full_text, re.IGNORECASE)
    if address_match:
        address = address_match.group(1).strip().rstrip('.')
        data['address'] = address

    # Registration Number
    reg_match = re.search(r'Reg No\.?:\s*([^\n\s]+)', full_text, re.IGNORECASE)
    if reg_match:
        data['reg_no'] = reg_match.group(1).strip()

    # Phone Number - be very specific about what constitutes a phone
    phone_match = re.search(r'Phone:\s*([^\n]+?)(?=\s*National ID|$)', full_text, re.IGNORECASE)
    if phone_match:
        phone_raw = phone_match.group(1).strip()
        print(f"  Raw phone match: '{phone_raw}'")

        # Clean up phone
        phone = re.sub(r'National ID:.*$', '', phone_raw, flags=re.IGNORECASE).strip()
        print(f"  Cleaned phone: '{phone}'")

        if phone and phone.lower() not in ['n/a', 'na', 'national', 'national id:', '']:
            # Check if it looks like a valid phone (not NID)
            if re.match(r'^\d{10,11}$', phone):
                if phone.startswith('1') and len(phone) == 11:
                    data['phone'] = f'+88{phone}'
                else:
                    data['phone'] = phone

    # National ID - extract the number only
    nid_match = re.search(r'National ID:\s*(\d+)', full_text, re.IGNORECASE)
    if nid_match:
        nid = nid_match.group(1).strip()
        if len(nid) >= 10:
            data['national_id'] = nid

    return data

# Test the parsing
print("=== TEST 1 ===")
result1 = parse_pharmacist_data_new(sample_text)
for key, value in result1.items():
    print(f"{key}: '{value}'")

print("\n=== TEST 2 ===")
result2 = parse_pharmacist_data_new(sample_text2)
for key, value in result2.items():
    print(f"{key}: '{value}'")

print("\n=== TEST 3 ===")
result3 = parse_pharmacist_data_new(sample_text3)
for key, value in result3.items():
    print(f"{key}: '{value}'")