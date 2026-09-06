#!/usr/bin/env python3
"""
Enhanced Medical Test Reference Range Filler
Adds reference ranges found from web search to the missing tests
"""

import csv
import re

def load_enhanced_tests(file_path: str) -> list:
    """Load the enhanced medical tests CSV"""
    tests = []
    with open(file_path, 'r', encoding='utf-8') as file:
        reader = csv.DictReader(file)
        for row in reader:
            tests.append(row)
    return tests

def get_web_searched_references() -> dict:
    """Reference ranges found through web search"""
    return {
        '17- hydroxy progesterone': {
            'male_range': '<220 ng/dL',
            'female_range': '<100 ng/dL (prepubertal), <51 ng/dL (postmenopausal)',
            'unit': 'ng/dL',
            'clinical_significance': 'Diagnoses congenital adrenal hyperplasia (CAH)',
            'reference_source': 'Web search - Medical literature'
        },
        'acth': {
            'adult_range': '7.2-63.3 pg/mL (morning 7-10 AM)',
            'unit': 'pg/mL',
            'clinical_significance': 'Adrenal gland function, stress response',
            'reference_source': 'Web search - Laboratory guidelines'
        },
        'afp (alpha feto protein)': {
            'adult_range': '0-10 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Liver cancer and liver disease screening',
            'reference_source': 'Web search - Clinical guidelines'
        },
        'alcohol': {
            'adult_range': '0 mg/dL (legally sober)',
            'unit': 'mg/dL',
            'clinical_significance': 'Blood alcohol concentration, intoxication level',
            'reference_source': 'Web search - Toxicology guidelines'
        },
        'aldosterone': {
            'adult_range': '4-31 ng/dL',
            'unit': 'ng/dL',
            'clinical_significance': 'Blood pressure regulation, electrolyte balance',
            'reference_source': 'Web search - Endocrinology guidelines'
        },
        'beta hcg': {
            'male_range': '<2 mIU/mL',
            'female_range': '<5 mIU/mL (non-pregnant)',
            'unit': 'mIU/mL',
            'clinical_significance': 'Pregnancy test, tumor marker',
            'reference_source': 'Web search - Laboratory guidelines'
        },
        'bnp': {
            'adult_range': '<100 pg/mL',
            'unit': 'pg/mL',
            'clinical_significance': 'Heart failure marker',
            'reference_source': 'Web search - Cardiology guidelines'
        },
        'cortisol': {
            'adult_range': '6-23 μg/dL (morning)',
            'unit': 'μg/dL',
            'clinical_significance': 'Stress hormone, adrenal function',
            'reference_source': 'Web search - Endocrinology guidelines'
        },
        'ck mb': {
            'adult_range': '<6.3 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Heart attack marker',
            'reference_source': 'Web search - Cardiology guidelines'
        },
        'd dimer': {
            'adult_range': '<500 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Blood clot formation marker',
            'reference_source': 'Web search - Hematology guidelines'
        },
        'dhea s': {
            'male_range': '80-560 μg/dL',
            'female_range': '35-430 μg/dL',
            'unit': 'μg/dL',
            'clinical_significance': 'Adrenal gland function',
            'reference_source': 'Web search - Endocrinology guidelines'
        },
        'esr': {
            'male_range': '<15 mm/hr',
            'female_range': '<20 mm/hr',
            'unit': 'mm/hr',
            'clinical_significance': 'Inflammation marker',
            'reference_source': 'Web search - Laboratory guidelines'
        },
        'ferritin': {
            'male_range': '12-300 ng/mL',
            'female_range': '10-150 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Iron storage marker',
            'reference_source': 'Web search - Hematology guidelines'
        },
        'fibrinogen': {
            'adult_range': '200-400 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Blood clotting factor',
            'reference_source': 'Web search - Hematology guidelines'
        },
        'folate': {
            'adult_range': '2.7-17.0 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Vitamin B9 deficiency screening',
            'reference_source': 'Web search - Nutrition guidelines'
        },
        'g6pd': {
            'adult_range': '4.6-13.5 U/g Hb',
            'unit': 'U/g Hb',
            'clinical_significance': 'Enzyme deficiency screening',
            'reference_source': 'Web search - Genetic screening guidelines'
        },
        'haptoglobin': {
            'adult_range': '41-165 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Hemolysis marker',
            'reference_source': 'Web search - Hematology guidelines'
        },
        'insulin': {
            'adult_range': '2.6-24.9 μU/mL',
            'unit': 'μU/mL',
            'clinical_significance': 'Diabetes and insulin resistance',
            'reference_source': 'Web search - Endocrinology guidelines'
        },
        'iron': {
            'male_range': '80-180 μg/dL',
            'female_range': '60-160 μg/dL',
            'unit': 'μg/dL',
            'clinical_significance': 'Iron deficiency anemia screening',
            'reference_source': 'Web search - Hematology guidelines'
        },
        'ldh': {
            'adult_range': '122-222 U/L',
            'unit': 'U/L',
            'clinical_significance': 'Cell damage marker',
            'reference_source': 'Web search - Laboratory guidelines'
        },
        'lh': {
            'male_range': '1.7-8.6 mIU/mL',
            'female_range': '2.4-12.6 mIU/mL (follicular)',
            'unit': 'mIU/mL',
            'clinical_significance': 'Reproductive hormone',
            'reference_source': 'Web search - Endocrinology guidelines'
        },
        'osmolality': {
            'adult_range': '275-295 mOsm/kg',
            'unit': 'mOsm/kg',
            'clinical_significance': 'Electrolyte balance',
            'reference_source': 'Web search - Laboratory guidelines'
        },
        'parathormone': {
            'adult_range': '15-65 pg/mL',
            'unit': 'pg/mL',
            'clinical_significance': 'Calcium metabolism',
            'reference_source': 'Web search - Endocrinology guidelines'
        },
        'psa': {
            'male_range': '<4.0 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Prostate cancer screening',
            'reference_source': 'Web search - Urology guidelines'
        },
        'procalcitonin': {
            'adult_range': '<0.25 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Bacterial infection marker',
            'reference_source': 'Web search - Infectious disease guidelines'
        },
        'prolactin': {
            'male_range': '4.0-15.2 ng/mL',
            'female_range': '4.8-23.3 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Pituitary hormone',
            'reference_source': 'Web search - Endocrinology guidelines'
        },
        'pt': {
            'adult_range': '11-12.5 seconds',
            'unit': 'seconds',
            'clinical_significance': 'Blood clotting time',
            'reference_source': 'Web search - Hematology guidelines'
        },
        'aptt': {
            'adult_range': '30-40 seconds',
            'unit': 'seconds',
            'clinical_significance': 'Blood clotting time',
            'reference_source': 'Web search - Hematology guidelines'
        },
        'reticulocyte': {
            'adult_range': '0.5-2.5%',
            'unit': '%',
            'clinical_significance': 'Bone marrow function',
            'reference_source': 'Web search - Hematology guidelines'
        },
        'testosterone': {
            'male_range': '300-1080 ng/dL',
            'female_range': '15-70 ng/dL',
            'unit': 'ng/dL',
            'clinical_significance': 'Male hormone levels',
            'reference_source': 'Web search - Endocrinology guidelines'
        },
        'tibc': {
            'adult_range': '240-450 μg/dL',
            'unit': 'μg/dL',
            'clinical_significance': 'Iron binding capacity',
            'reference_source': 'Web search - Hematology guidelines'
        },
        'transferrin saturation': {
            'male_range': '20-50%',
            'female_range': '15-50%',
            'unit': '%',
            'clinical_significance': 'Iron status indicator',
            'reference_source': 'Web search - Hematology guidelines'
        },
        'uric acid': {
            'male_range': '3.4-7.0 mg/dL',
            'female_range': '2.4-6.0 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Gout and kidney disease marker',
            'reference_source': 'Web search - Laboratory guidelines'
        },
        'vitamin b12': {
            'adult_range': '200-900 pg/mL',
            'unit': 'pg/mL',
            'clinical_significance': 'Vitamin B12 deficiency screening',
            'reference_source': 'Web search - Nutrition guidelines'
        },
        'vitamin d': {
            'adult_range': '30-100 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Bone health, immune function',
            'reference_source': 'Web search - Endocrinology guidelines'
        },
        'zinc': {
            'adult_range': '66-110 μg/dL',
            'unit': 'μg/dL',
            'clinical_significance': 'Micronutrient status',
            'reference_source': 'Web search - Nutrition guidelines'
        }
    }

def normalize_test_name_for_search(name: str) -> str:
    """Normalize test name for matching with web search results"""
    name = name.lower()

    # Remove common prefixes and suffixes
    name = re.sub(r'^(serum |plasma |blood |urine |total |free )', '', name)
    name = re.sub(r'( test| level| levels| measurement| analysis)$', '', name)

    # Remove parentheses and their contents
    name = re.sub(r'\([^)]*\)', '', name)

    # Remove special characters and normalize spaces
    name = re.sub(r'[^\w\s]', ' ', name)
    name = ' '.join(name.split())

    return name.strip()

def enhance_with_web_search():
    """Fill missing reference ranges using web search results"""

    print("Loading enhanced medical tests...")
    tests = load_enhanced_tests('/media/white-devil/Extended/dbsl_pharma_medicine_database/document/medical_test/enhanced_medical_tests_with_references.csv')

    web_references = get_web_searched_references()
    additional_matches = 0

    print("Filling missing reference ranges with web search results...")

    for test in tests:
        # Skip if already has reference ranges
        if test['male_range'] or test['female_range'] or test['adult_range']:
            continue

        normalized_name = normalize_test_name_for_search(test['name'])

        # Try to find match in web search results
        for search_key, ref_data in web_references.items():
            if search_key in normalized_name or normalized_name in search_key:
                # Fill the reference data
                test['male_range'] = ref_data.get('male_range', '')
                test['female_range'] = ref_data.get('female_range', '')
                test['child_range'] = ref_data.get('child_range', '')
                test['adult_range'] = ref_data.get('adult_range', '')
                test['unit'] = ref_data.get('unit', '')
                test['clinical_significance'] = ref_data.get('clinical_significance', '')
                test['reference_source'] = ref_data.get('reference_source', '')
                test['match_confidence'] = '0.90'
                additional_matches += 1
                print(f"✓ Added reference for: {test['name']}")
                break

    print(f"\nAdditional matches from web search: {additional_matches}")

    # Count total coverage
    total_with_references = 0
    for test in tests:
        if test['male_range'] or test['female_range'] or test['adult_range']:
            total_with_references += 1

    print(f"Total tests: {len(tests)}")
    print(f"Total with references: {total_with_references}")
    print(f"Final coverage: {(total_with_references / len(tests) * 100):.1f}%")

    # Save final enhanced version
    output_file = '/media/white-devil/Extended/dbsl_pharma_medicine_database/document/medical_test/final_enhanced_medical_tests_with_references.csv'

    fieldnames = [
        'name', 'category', 'test_type', 'price', 'currency', 'description',
        'sample_type', 'reporting_time', 'is_active',
        'male_range', 'female_range', 'child_range', 'adult_range', 'unit',
        'clinical_significance', 'reference_source', 'match_confidence'
    ]

    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(tests)

    print(f"\nFinal enhanced medical test list saved to: {output_file}")

    # Show some sample new matches
    print("\nSample web search matches:")
    sample_count = 0
    for test in tests:
        if test['reference_source'] == 'Web search - Laboratory guidelines' or 'Web search' in test.get('reference_source', ''):
            print(f"✓ {test['name']}")
            if test['male_range']:
                print(f"  Male: {test['male_range']}")
            if test['female_range']:
                print(f"  Female: {test['female_range']}")
            if test['adult_range']:
                print(f"  Adult: {test['adult_range']}")
            if test['unit']:
                print(f"  Unit: {test['unit']}")
            print(f"  Source: {test['reference_source']}")
            print()
            sample_count += 1
            if sample_count >= 5:
                break

    return output_file

if __name__ == "__main__":
    enhance_with_web_search()