#!/usr/bin/env python3
"""
Script to clean and structure medical test data
"""
import csv
import re

def clean_medical_test_data():
    """Clean and structure medical test data"""
    tests = []

    with open('medical test list.csv', 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)

        for row in reader:
            test_name = row.get('Test Name', '').strip()
            price_str = row.get('Price', '').strip()

            if not test_name:
                continue

            # Clean test name
            test_name = test_name.replace('"', '').strip()

            # Extract price
            price = extract_price(price_str)

            # Determine test category
            category = categorize_test(test_name)

            # Determine test type
            test_type = determine_test_type(test_name)

            # Create test record
            test = {
                'name': test_name,
                'category': category,
                'test_type': test_type,
                'price': price,
                'currency': 'BDT',
                'description': generate_description(test_name),
                'sample_type': determine_sample_type(test_name),
                'reporting_time': estimate_reporting_time(category),
                'is_active': True
            }

            tests.append(test)

    return tests

def extract_price(price_str):
    """Extract numeric price from price string"""
    if not price_str:
        return 0.0

    # Remove currency and extract number
    price_match = re.search(r'(\d+(?:\.\d+)?)', price_str.replace(',', ''))
    if price_match:
        return float(price_match.group(1))

    return 0.0

def categorize_test(test_name):
    """Categorize test based on name"""
    name_lower = test_name.lower()

    if any(word in name_lower for word in ['glucose', 'sugar', 'hba1c', 'diabetes', 'insulin']):
        return 'Diabetes/Endocrinology'
    elif any(word in name_lower for word in ['cholesterol', 'hdl', 'ldl', 'triglyceride', 'lipid']):
        return 'Lipid Profile'
    elif any(word in name_lower for word in ['liver', 'alt', 'ast', 'bilirubin', 'sgpt', 'sgot']):
        return 'Liver Function'
    elif any(word in name_lower for word in ['kidney', 'creatinine', 'urea', 'uric acid', 'renal']):
        return 'Kidney Function'
    elif any(word in name_lower for word in ['thyroid', 'tsh', 't3', 't4', 'ft3', 'ft4']):
        return 'Thyroid Function'
    elif any(word in name_lower for word in ['cardiac', 'heart', 'troponin', 'ck-mb', 'bnp']):
        return 'Cardiac Markers'
    elif any(word in name_lower for word in ['vitamin', 'b12', 'd3', 'd2', 'folate']):
        return 'Vitamins'
    elif any(word in name_lower for word in ['hormone', 'progesterone', 'testosterone', 'estrogen']):
        return 'Hormones'
    elif any(word in name_lower for word in ['blood', 'hb', 'hemoglobin', 'hematocrit', 'cbc']):
        return 'Hematology'
    elif any(word in name_lower for word in ['urine', 'urinary']):
        return 'Urine Analysis'
    elif any(word in name_lower for word in ['culture', 'bacteria', 'sensitivity']):
        return 'Microbiology'
    elif any(word in name_lower for word in ['cancer', 'tumor', 'marker', 'psa', 'cea']):
        return 'Tumor Markers'
    else:
        return 'General Laboratory'

def determine_test_type(test_name):
    """Determine test type"""
    name_lower = test_name.lower()

    if any(word in name_lower for word in ['profile', 'panel']):
        return 'Profile Test'
    elif any(word in name_lower for word in ['culture']):
        return 'Culture Test'
    elif any(word in name_lower for word in ['24 hrs', '24hrs', '24-hour']):
        return '24-Hour Test'
    else:
        return 'Single Test'

def generate_description(test_name):
    """Generate description for test"""
    name_lower = test_name.lower()

    descriptions = {
        'glucose': 'Blood glucose level measurement',
        'cholesterol': 'Cholesterol level in blood',
        'hemoglobin': 'Hemoglobin concentration in blood',
        'creatinine': 'Kidney function marker',
        'tsh': 'Thyroid stimulating hormone level',
        'vitamin': 'Vitamin level measurement',
        'urine': 'Urine analysis and examination'
    }

    for key, desc in descriptions.items():
        if key in name_lower:
            return desc

    return f"Laboratory test for {test_name.lower()}"

def determine_sample_type(test_name):
    """Determine sample type required"""
    name_lower = test_name.lower()

    if any(word in name_lower for word in ['urine', 'urinary']):
        return 'Urine'
    elif any(word in name_lower for word in ['stool', 'feces']):
        return 'Stool'
    elif any(word in name_lower for word in ['sputum']):
        return 'Sputum'
    elif any(word in name_lower for word in ['saliva']):
        return 'Saliva'
    else:
        return 'Blood'

def estimate_reporting_time(category):
    """Estimate reporting time based on category"""
    timing = {
        'Hematology': '2-4 hours',
        'General Laboratory': '4-6 hours',
        'Diabetes/Endocrinology': '4-6 hours',
        'Lipid Profile': '6-8 hours',
        'Liver Function': '6-8 hours',
        'Kidney Function': '6-8 hours',
        'Thyroid Function': '1-2 days',
        'Hormones': '1-2 days',
        'Vitamins': '2-3 days',
        'Microbiology': '2-5 days',
        'Tumor Markers': '1-2 days',
        'Cardiac Markers': '2-4 hours'
    }

    return timing.get(category, '1 day')

def main():
    print("Cleaning medical test data...")
    tests = clean_medical_test_data()

    print(f"Found {len(tests)} medical tests")

    # Write cleaned data to CSV
    if tests:
        fieldnames = ['name', 'category', 'test_type', 'price', 'currency',
                     'description', 'sample_type', 'reporting_time', 'is_active']

        with open('cleaned_medical_tests.csv', 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(tests)

        print("Cleaned medical test data saved to cleaned_medical_tests.csv")

        # Show statistics
        print("\nTest categories:")
        categories = {}
        for test in tests:
            cat = test['category']
            categories[cat] = categories.get(cat, 0) + 1

        for category, count in sorted(categories.items()):
            print(f"  {category}: {count}")

        # Show sample records
        print("\nSample test records:")
        for i, test in enumerate(tests[:5]):
            print(f"{i+1}. {test['name']} - {test['category']} - {test['price']} {test['currency']}")

    else:
        print("No test records found")

if __name__ == "__main__":
    main()