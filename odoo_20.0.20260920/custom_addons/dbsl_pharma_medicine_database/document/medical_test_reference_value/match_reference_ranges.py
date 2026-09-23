#!/usr/bin/env python3
"""
Intelligent Medical Test Reference Range Matcher
Matches reference ranges with medical test list using multiple strategies:
1. Exact name matching
2. Fuzzy string matching
3. Keyword-based matching
4. Medical abbreviation matching
5. Knowledge-based filling for missing ranges
"""

import csv
import re
import difflib
from typing import Dict, List, Tuple, Optional

def load_medical_tests(file_path: str) -> List[Dict]:
    """Load medical test list from CSV"""
    tests = []
    with open(file_path, 'r', encoding='utf-8') as file:
        reader = csv.DictReader(file)
        for row in reader:
            tests.append(row)
    return tests

def load_reference_values(file_path: str) -> List[Dict]:
    """Load reference values from CSV"""
    references = []
    with open(file_path, 'r', encoding='utf-8') as file:
        reader = csv.DictReader(file)
        for row in reader:
            references.append(row)
    return references

def normalize_test_name(name: str) -> str:
    """Normalize test name for better matching"""
    # Convert to lowercase
    name = name.lower()

    # Remove common prefixes and suffixes
    prefixes_to_remove = ['total ', 'serum ', 'plasma ', 'blood ', 'urine ', 'urinary ']
    suffixes_to_remove = [' test', ' level', ' levels', ' measurement', ' analysis']

    for prefix in prefixes_to_remove:
        if name.startswith(prefix):
            name = name[len(prefix):]

    for suffix in suffixes_to_remove:
        if name.endswith(suffix):
            name = name[:-len(suffix)]

    # Remove parentheses and their contents
    name = re.sub(r'\([^)]*\)', '', name)

    # Remove special characters and normalize spaces
    name = re.sub(r'[^\w\s]', ' ', name)
    name = ' '.join(name.split())

    return name.strip()

def create_medical_abbreviations_map() -> Dict[str, List[str]]:
    """Create mapping of medical abbreviations to full names"""
    return {
        'alt': ['alanine aminotransferase', 'alanine transaminase', 'sgpt'],
        'ast': ['aspartate aminotransferase', 'aspartate transaminase', 'sgot'],
        'alp': ['alkaline phosphatase'],
        'ldh': ['lactate dehydrogenase'],
        'ck': ['creatine kinase'],
        'tsh': ['thyroid stimulating hormone'],
        't3': ['triiodothyronine'],
        't4': ['thyroxine'],
        'hba1c': ['glycated hemoglobin', 'hemoglobin a1c'],
        'bun': ['blood urea nitrogen'],
        'hdl': ['high density lipoprotein'],
        'ldl': ['low density lipoprotein'],
        'tg': ['triglycerides'],
        'tc': ['total cholesterol'],
        'hb': ['hemoglobin'],
        'hct': ['hematocrit'],
        'wbc': ['white blood cell', 'white blood cells'],
        'rbc': ['red blood cell', 'red blood cells'],
        'esr': ['erythrocyte sedimentation rate'],
        'afp': ['alpha fetoprotein', 'alpha feto protein'],
        'psa': ['prostate specific antigen'],
        'cea': ['carcinoembryonic antigen'],
        'ca': ['cancer antigen'],
        'acth': ['adrenocorticotropic hormone'],
        'fsh': ['follicle stimulating hormone'],
        'lh': ['luteinizing hormone'],
        'prolactin': ['prl'],
        'testosterone': ['total testosterone'],
        'estradiol': ['e2'],
        'cortisol': ['hydrocortisone'],
        'insulin': ['ins'],
        'glucose': ['blood sugar', 'blood glucose'],
        'uric acid': ['urate'],
        'creatinine': ['cr'],
        'albumin': ['alb'],
        'bilirubin': ['bili'],
        'protein': ['total protein'],
        'sodium': ['na'],
        'potassium': ['k'],
        'chloride': ['cl'],
        'calcium': ['ca'],
        'phosphorus': ['po4', 'phosphate'],
        'magnesium': ['mg'],
        'iron': ['fe'],
        'ferritin': ['fer'],
        'b12': ['vitamin b12', 'cobalamin'],
        'folate': ['folic acid'],
        'vitamin d': ['25 oh vitamin d', '25-oh vitamin d', 'vit d'],
        'troponin': ['trop'],
        'bnp': ['brain natriuretic peptide'],
        'nt-probnp': ['n terminal pro brain natriuretic peptide']
    }

def get_keyword_matches(test_name: str, reference_name: str) -> float:
    """Calculate keyword-based similarity score"""
    test_words = set(normalize_test_name(test_name).split())
    ref_words = set(normalize_test_name(reference_name).split())

    if not test_words or not ref_words:
        return 0.0

    intersection = test_words.intersection(ref_words)
    union = test_words.union(ref_words)

    return len(intersection) / len(union) if union else 0.0

def find_best_match(test_name: str, reference_values: List[Dict],
                   abbreviations: Dict[str, List[str]]) -> Tuple[Optional[Dict], float]:
    """Find best matching reference value for a test"""

    best_match = None
    best_score = 0.0

    normalized_test = normalize_test_name(test_name)

    for ref in reference_values:
        ref_name = ref['test_name']
        normalized_ref = normalize_test_name(ref_name)

        # 1. Exact match (highest priority)
        if normalized_test == normalized_ref:
            return ref, 1.0

        # 2. Fuzzy string matching
        fuzzy_score = difflib.SequenceMatcher(None, normalized_test, normalized_ref).ratio()

        # 3. Keyword-based matching
        keyword_score = get_keyword_matches(test_name, ref_name)

        # 4. Abbreviation matching
        abbrev_score = 0.0
        for abbrev, full_names in abbreviations.items():
            if abbrev in normalized_test:
                for full_name in full_names:
                    if full_name in normalized_ref or any(word in normalized_ref for word in full_name.split()):
                        abbrev_score = max(abbrev_score, 0.9)

        # Combined score with weights
        combined_score = (fuzzy_score * 0.4) + (keyword_score * 0.4) + (abbrev_score * 0.2)

        if combined_score > best_score:
            best_score = combined_score
            best_match = ref

    # Only return matches above threshold
    return (best_match, best_score) if best_score >= 0.6 else (None, 0.0)

def get_knowledge_based_reference(test_name: str, category: str) -> Optional[Dict]:
    """Fill missing reference ranges using medical knowledge"""

    knowledge_base = {
        # Hematology
        'hemoglobin': {
            'male_range': '13.0-18.0 g/dL',
            'female_range': '12.0-16.0 g/dL',
            'unit': 'g/dL',
            'clinical_significance': 'Oxygen carrying capacity, anemia diagnosis'
        },
        'hematocrit': {
            'male_range': '37.0-49.0%',
            'female_range': '36.0-46.0%',
            'unit': '%',
            'clinical_significance': 'Percentage of blood volume occupied by RBCs'
        },
        'white blood cell': {
            'adult_range': '4.5-11.0 × 10³/μL',
            'unit': '10³/μL',
            'clinical_significance': 'Infection and immune system marker'
        },
        'platelet': {
            'adult_range': '130-400 × 10³/μL',
            'unit': '10³/μL',
            'clinical_significance': 'Blood clotting function'
        },

        # Liver Function
        'alt': {
            'male_range': '10-55 U/L',
            'female_range': '7-30 U/L',
            'unit': 'U/L',
            'clinical_significance': 'Liver function marker'
        },
        'ast': {
            'male_range': '10-40 U/L',
            'female_range': '9-25 U/L',
            'unit': 'U/L',
            'clinical_significance': 'Liver and muscle damage marker'
        },
        'alkaline phosphatase': {
            'male_range': '45-115 U/L',
            'female_range': '30-100 U/L',
            'unit': 'U/L',
            'clinical_significance': 'Bone and liver disease marker'
        },
        'albumin': {
            'adult_range': '3.1-4.3 g/dL',
            'unit': 'g/dL',
            'clinical_significance': 'Liver function and nutritional status'
        },
        'bilirubin total': {
            'adult_range': '0.0-1.0 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Liver function marker'
        },

        # Kidney Function
        'creatinine': {
            'male_range': '0.7-1.3 mg/dL',
            'female_range': '0.6-1.1 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Kidney function marker'
        },
        'blood urea nitrogen': {
            'adult_range': '8-25 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Kidney function marker'
        },

        # Lipid Profile
        'total cholesterol': {
            'adult_range': '<200 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Cardiovascular risk marker'
        },
        'ldl cholesterol': {
            'adult_range': '<100 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Bad cholesterol'
        },
        'hdl cholesterol': {
            'adult_range': '>60 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Good cholesterol'
        },
        'triglycerides': {
            'adult_range': '40-150 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Cardiovascular risk marker'
        },

        # Thyroid
        'tsh': {
            'adult_range': '0.5-4.0 μU/mL',
            'unit': 'μU/mL',
            'clinical_significance': 'Thyroid function regulation'
        },
        'free t4': {
            'adult_range': '0.8-1.8 ng/dL',
            'unit': 'ng/dL',
            'clinical_significance': 'Active thyroid hormone'
        },
        'free t3': {
            'adult_range': '2.3-4.2 pg/mL',
            'unit': 'pg/mL',
            'clinical_significance': 'Active thyroid hormone'
        },

        # Diabetes
        'glucose': {
            'adult_range': '70-110 mg/dL',
            'unit': 'mg/dL',
            'clinical_significance': 'Diabetes screening'
        },
        'hba1c': {
            'adult_range': '4.0-5.9%',
            'unit': '%',
            'clinical_significance': '3-month average blood glucose'
        },

        # Cardiac Markers
        'troponin i': {
            'adult_range': '<0.03 ng/mL',
            'unit': 'ng/mL',
            'clinical_significance': 'Heart attack marker'
        },
        'ck': {
            'male_range': '60-400 U/L',
            'female_range': '40-150 U/L',
            'unit': 'U/L',
            'clinical_significance': 'Heart and muscle damage'
        }
    }

    normalized_name = normalize_test_name(test_name)

    # Try exact match first
    if normalized_name in knowledge_base:
        ref = knowledge_base[normalized_name].copy()
        ref['test_name'] = test_name
        ref['category'] = category
        ref['notes'] = 'Added from medical knowledge base'
        return ref

    # Try partial matches
    for key, values in knowledge_base.items():
        if key in normalized_name or any(word in normalized_name for word in key.split()):
            ref = values.copy()
            ref['test_name'] = test_name
            ref['category'] = category
            ref['notes'] = f'Added from medical knowledge base (matched: {key})'
            return ref

    return None

def enhance_medical_test_list():
    """Main function to enhance medical test list with reference ranges"""

    print("Loading medical test list...")
    medical_tests = load_medical_tests('/media/white-devil/Extended/dbsl_pharma_medicine_database/document/medical_test/cleaned_medical_tests.csv')
    print(f"Loaded {len(medical_tests)} medical tests")

    print("Loading reference values...")
    reference_values = load_reference_values('/media/white-devil/Extended/dbsl_pharma_medicine_database/document/medical_test_reference_value/medical_test_reference_values_combined.csv')
    print(f"Loaded {len(reference_values)} reference values")

    abbreviations = create_medical_abbreviations_map()

    # Enhanced medical tests with reference ranges
    enhanced_tests = []
    matched_count = 0
    knowledge_filled_count = 0

    print("\nMatching reference ranges...")

    for i, test in enumerate(medical_tests):
        if i % 50 == 0:
            print(f"Processing test {i+1}/{len(medical_tests)}")

        enhanced_test = test.copy()

        # Add new columns with default values
        enhanced_test['male_range'] = ''
        enhanced_test['female_range'] = ''
        enhanced_test['child_range'] = ''
        enhanced_test['adult_range'] = ''
        enhanced_test['unit'] = ''
        enhanced_test['clinical_significance'] = ''
        enhanced_test['reference_source'] = ''
        enhanced_test['match_confidence'] = ''

        # Try to find matching reference
        best_match, confidence = find_best_match(test['name'], reference_values, abbreviations)

        if best_match:
            enhanced_test['male_range'] = best_match.get('male_range', '')
            enhanced_test['female_range'] = best_match.get('female_range', '')
            enhanced_test['child_range'] = best_match.get('child_range', '')
            enhanced_test['adult_range'] = best_match.get('adult_range', '')
            enhanced_test['unit'] = best_match.get('unit', '')
            enhanced_test['clinical_significance'] = best_match.get('clinical_significance', '')
            enhanced_test['reference_source'] = 'Laboratory reference database'
            enhanced_test['match_confidence'] = f'{confidence:.2f}'
            matched_count += 1
        else:
            # Try knowledge-based filling
            knowledge_ref = get_knowledge_based_reference(test['name'], test['category'])
            if knowledge_ref:
                enhanced_test['male_range'] = knowledge_ref.get('male_range', '')
                enhanced_test['female_range'] = knowledge_ref.get('female_range', '')
                enhanced_test['child_range'] = knowledge_ref.get('child_range', '')
                enhanced_test['adult_range'] = knowledge_ref.get('adult_range', '')
                enhanced_test['unit'] = knowledge_ref.get('unit', '')
                enhanced_test['clinical_significance'] = knowledge_ref.get('clinical_significance', '')
                enhanced_test['reference_source'] = 'Medical knowledge base'
                enhanced_test['match_confidence'] = '0.95'
                knowledge_filled_count += 1

        enhanced_tests.append(enhanced_test)

    print(f"\nMatching Results:")
    print(f"Total tests: {len(medical_tests)}")
    print(f"Direct matches: {matched_count}")
    print(f"Knowledge-based fills: {knowledge_filled_count}")
    print(f"Total with references: {matched_count + knowledge_filled_count}")
    print(f"Coverage: {((matched_count + knowledge_filled_count) / len(medical_tests) * 100):.1f}%")

    # Save enhanced medical test list
    output_file = '/media/white-devil/Extended/dbsl_pharma_medicine_database/document/medical_test/enhanced_medical_tests_with_references.csv'

    fieldnames = [
        'name', 'category', 'test_type', 'price', 'currency', 'description',
        'sample_type', 'reporting_time', 'is_active',
        'male_range', 'female_range', 'child_range', 'adult_range', 'unit',
        'clinical_significance', 'reference_source', 'match_confidence'
    ]

    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(enhanced_tests)

    print(f"\nEnhanced medical test list saved to: {output_file}")

    # Show some sample matches
    print("\nSample matched tests:")
    sample_count = 0
    for test in enhanced_tests[:20]:
        if test['male_range'] or test['female_range'] or test['adult_range']:
            print(f"✓ {test['name']}")
            if test['male_range']:
                print(f"  Male: {test['male_range']}")
            if test['female_range']:
                print(f"  Female: {test['female_range']}")
            if test['adult_range']:
                print(f"  Adult: {test['adult_range']}")
            if test['unit']:
                print(f"  Unit: {test['unit']}")
            print(f"  Source: {test['reference_source']} (confidence: {test['match_confidence']})")
            print()
            sample_count += 1
            if sample_count >= 5:
                break

    return output_file

if __name__ == "__main__":
    enhance_medical_test_list()