#!/usr/bin/env python3
"""
Script to extract and combine medical test reference values from multiple sources
into a standardized CSV format for integration with BHPD medical test database
"""
import csv
import re

def extract_from_csv():
    """Extract reference values from the converted CSV file"""
    reference_data = []

    # Read the existing CSV file
    csv_file = '/media/white-devil/Extended/dbsl_pharma_medicine_database/document/medical_test_reference_value/medical_test_reference_value.csv'

    with open(csv_file, 'r', encoding='utf-8') as file:
        content = file.read()

    # Split content into lines
    lines = content.strip().split('\n')

    current_category = ""

    for line in lines:
        line = line.strip().replace('"', '')

        # Skip empty lines and headers
        if not line or line.startswith('Laboratory Reference') or line.startswith('The values listed'):
            continue

        # Identify categories
        if line in ['Electrolytes', 'Hematology', 'Lipids', 'Acid base', 'Gastrointestinal function',
                   'Cardiac enzymes', 'Hormones', 'Vitamins', 'Tumor markers', 'Miscellaneous']:
            current_category = line.lower().replace(' ', '_')
            continue

        # Skip sub-headers
        if line.startswith('Normal ranges for') or ':' not in line:
            continue

        # Extract test name and values
        if ':' in line:
            parts = line.split(':', 1)
            test_name = parts[0].strip()
            values_part = parts[1].strip()

            # Parse different formats of reference ranges
            reference_data.append(parse_reference_values(test_name, values_part, current_category))

    return reference_data

def parse_reference_values(test_name, values_text, category):
    """Parse reference values from text and extract different ranges"""

    # Remove common prefixes and clean up test name
    test_name = test_name.replace('Total ', '').replace('Serum ', '').replace('Plasma ', '')

    # Initialize the record
    record = {
        'test_name': test_name,
        'category': category,
        'male_range': '',
        'female_range': '',
        'child_range': '',
        'adult_range': '',
        'unit': '',
        'methodology': '',
        'clinical_significance': '',
        'notes': values_text
    }

    # Extract units (common patterns)
    unit_patterns = [
        r'(mg/dL|μg/dL|ng/mL|pg/mL|mEq/L|mmol/L|μmol/L|units/L|U/L|g/dL|%|/mm3|×\s*10[0-9]/L)',
        r'(mcg/L|IU/L|international units/L|Somogyi units/dL)'
    ]

    unit = ''
    for pattern in unit_patterns:
        match = re.search(pattern, values_text)
        if match:
            unit = match.group(1)
            break

    record['unit'] = unit

    # Extract gender-specific ranges
    male_match = re.search(r'[Mm]ales?[:\s]+([\d\.-]+(?:\s*-\s*[\d\.]+)?(?:\s*' + re.escape(unit) + r')?)', values_text)
    female_match = re.search(r'[Ff]emales?[:\s]+([\d\.-]+(?:\s*-\s*[\d\.]+)?(?:\s*' + re.escape(unit) + r')?)', values_text)

    if male_match:
        record['male_range'] = male_match.group(1).strip()
    if female_match:
        record['female_range'] = female_match.group(1).strip()

    # If no gender-specific ranges, extract general range
    if not record['male_range'] and not record['female_range']:
        general_match = re.search(r'(\d+(?:\.\d+)?(?:\s*-\s*\d+(?:\.\d+)?)?(?:\s*' + re.escape(unit) + r')?)', values_text)
        if general_match:
            record['adult_range'] = general_match.group(1).strip()

    return record

def extract_from_pdf_data():
    """Extract additional reference values from PDF data"""

    # This data is extracted from the Normal Laboratory Values PDF
    pdf_data = [
        # Liver Function Tests
        {
            'test_name': 'ALT (Alanine aminotransferase)',
            'category': 'liver_function',
            'female_range': '7-30 units/L',
            'male_range': '10-55 units/L',
            'unit': 'units/L',
            'clinical_significance': 'Liver function marker, elevated in hepatitis and liver damage'
        },
        {
            'test_name': 'AST (Aspartate aminotransferase)',
            'category': 'liver_function',
            'female_range': '9-25 units/L',
            'male_range': '10-40 units/L',
            'unit': 'units/L',
            'clinical_significance': 'Liver and muscle damage marker'
        },
        {
            'test_name': 'Alkaline Phosphatase',
            'category': 'liver_function',
            'female_range': '30-100 units/L',
            'male_range': '45-115 units/L',
            'unit': 'units/L',
            'clinical_significance': 'Bone and liver disease marker'
        },
        {
            'test_name': 'Albumin',
            'category': 'protein',
            'adult_range': '3.1-4.3 g/dL',
            'unit': 'g/dL',
            'clinical_significance': 'Liver function and nutritional status'
        },
        {
            'test_name': 'Bilirubin Total',
            'category': 'liver_function',
            'adult_range': '0.0-1.0 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Liver function and hemolysis marker'
        },
        {
            'test_name': 'Bilirubin Direct',
            'category': 'liver_function',
            'adult_range': '0.0-0.4 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Conjugated bilirubin, liver obstruction marker'
        },

        # Hematology
        {
            'test_name': 'Hemoglobin',
            'category': 'hematology',
            'female_range': '12.0-16.0 g/dL',
            'male_range': '13.0-18.0 g/dL',
            'unit': 'g/dL',
            'clinical_significance': 'Oxygen carrying capacity, anemia diagnosis'
        },
        {
            'test_name': 'Hematocrit',
            'category': 'hematology',
            'female_range': '36.0-46.0%',
            'male_range': '37.0-49.0%',
            'unit': '%',
            'clinical_significance': 'Percentage of blood volume occupied by RBCs'
        },
        {
            'test_name': 'White Blood Cell Count (WBC)',
            'category': 'hematology',
            'adult_range': '4.5-11.0 x 10³/mm³',
            'unit': '10³/mm³',
            'clinical_significance': 'Infection and immune system marker'
        },
        {
            'test_name': 'Platelet Count',
            'category': 'hematology',
            'adult_range': '130-400 x 10³/μL',
            'unit': '10³/μL',
            'clinical_significance': 'Blood clotting function'
        },

        # Kidney Function
        {
            'test_name': 'Creatinine',
            'category': 'kidney_function',
            'female_range': '0.6-1.1 mg/dL',
            'male_range': '0.7-1.3 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Kidney function marker'
        },
        {
            'test_name': 'Blood Urea Nitrogen (BUN)',
            'category': 'kidney_function',
            'adult_range': '8-25 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Kidney function and protein metabolism'
        },

        # Lipid Profile
        {
            'test_name': 'Total Cholesterol',
            'category': 'lipid_profile',
            'adult_range': '<200 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Cardiovascular risk marker',
            'notes': 'Marginal: 200-239 mg/dL, High: >239 mg/dL'
        },
        {
            'test_name': 'LDL Cholesterol',
            'category': 'lipid_profile',
            'adult_range': '<100 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Bad cholesterol, cardiovascular risk',
            'notes': 'Marginal: 100-159, High: 160-189, Very High: >190'
        },
        {
            'test_name': 'HDL Cholesterol',
            'category': 'lipid_profile',
            'adult_range': '>60 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Good cholesterol, protective factor',
            'notes': 'Moderate: 40-60, Low risk: <40'
        },
        {
            'test_name': 'Triglycerides',
            'category': 'lipid_profile',
            'adult_range': '40-150 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Cardiovascular and metabolic risk',
            'notes': 'Borderline: 150-200, High: 200-500, Very High: >500'
        },

        # Thyroid Function
        {
            'test_name': 'TSH (Thyroid Stimulating Hormone)',
            'category': 'thyroid_function',
            'adult_range': '0.5-4.0 μU/mL',
            'unit': 'μU/mL',
            'clinical_significance': 'Thyroid function regulation marker'
        },
        {
            'test_name': 'Free T4',
            'category': 'thyroid_function',
            'adult_range': '0.8-1.8 ng/dL',
            'unit': 'ng/dL',
            'clinical_significance': 'Active thyroid hormone'
        },
        {
            'test_name': 'Free T3',
            'category': 'thyroid_function',
            'adult_range': '2.3-4.2 pg/mL',
            'unit': 'pg/mL',
            'clinical_significance': 'Active thyroid hormone'
        },

        # Diabetes/Glucose
        {
            'test_name': 'Glucose (Fasting)',
            'category': 'diabetes',
            'adult_range': '70-110 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Diabetes screening and monitoring',
            'notes': 'Prediabetes: 100-125, Diabetes: ≥126'
        },
        {
            'test_name': 'HbA1c (Glycated Hemoglobin)',
            'category': 'diabetes',
            'adult_range': '4.0-5.9%',
            'unit': '%',
            'clinical_significance': '3-month average blood glucose',
            'notes': 'Prediabetes: 5.7-6.4%, Diabetes: ≥6.5%'
        },

        # Cardiac Markers
        {
            'test_name': 'Troponin I',
            'category': 'cardiac_markers',
            'adult_range': '<0.03 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Heart attack marker'
        },
        {
            'test_name': 'Troponin T',
            'category': 'cardiac_markers',
            'adult_range': '<0.1 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Heart attack marker'
        },
        {
            'test_name': 'Creatine Kinase (CK)',
            'category': 'cardiac_markers',
            'female_range': '40-150 units/L',
            'male_range': '60-400 units/L',
            'unit': 'units/L',
            'clinical_significance': 'Heart and muscle damage marker'
        }
    ]

    return pdf_data

def create_comprehensive_reference_csv():
    """Create comprehensive reference values CSV"""

    print("Extracting reference values from CSV...")
    csv_data = extract_from_csv()

    print("Adding reference values from PDF analysis...")
    pdf_data = extract_from_pdf_data()

    # Combine all data
    all_data = csv_data + pdf_data

    # Remove duplicates and clean data
    cleaned_data = []
    seen_tests = set()

    for record in all_data:
        test_key = record['test_name'].lower().replace(' ', '_')
        if test_key not in seen_tests:
            seen_tests.add(test_key)

            # Clean up empty fields
            for key, value in record.items():
                if not value:
                    record[key] = ''

            cleaned_data.append(record)

    return cleaned_data

def main():
    print("Creating comprehensive medical test reference values database...")

    # Extract and combine reference values
    reference_data = create_comprehensive_reference_csv()

    print(f"Found {len(reference_data)} unique medical tests with reference values")

    # Define CSV columns
    fieldnames = [
        'test_name',
        'category',
        'male_range',
        'female_range',
        'child_range',
        'adult_range',
        'unit',
        'methodology',
        'clinical_significance',
        'notes'
    ]

    # Write to CSV file
    output_file = '/media/white-devil/Extended/dbsl_pharma_medicine_database/document/medical_test_reference_value/medical_test_reference_values_combined.csv'

    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()

        for record in reference_data:
            writer.writerow(record)

    print(f"Reference values saved to: {output_file}")

    # Display statistics
    print("\nReference Value Statistics:")
    categories = {}
    for record in reference_data:
        cat = record['category'] or 'uncategorized'
        categories[cat] = categories.get(cat, 0) + 1

    for category, count in sorted(categories.items()):
        print(f"  {category}: {count} tests")

    # Show sample records
    print("\nSample reference value records:")
    for i, record in enumerate(reference_data[:5]):
        print(f"{i+1}. {record['test_name']} ({record['category']})")
        if record['male_range'] or record['female_range']:
            if record['male_range']:
                print(f"   Male: {record['male_range']}")
            if record['female_range']:
                print(f"   Female: {record['female_range']}")
        else:
            print(f"   Range: {record['adult_range']}")
        if record['unit']:
            print(f"   Unit: {record['unit']}")
        if record['clinical_significance']:
            print(f"   Significance: {record['clinical_significance']}")
        print()

if __name__ == "__main__":
    main()