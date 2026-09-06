#!/usr/bin/env python3
"""
Comprehensive ML Medical Test Extractor with Enhanced Data Fields
Advanced extraction with reference validity, methodology, indications, and clinical context
"""

import pandas as pd
import numpy as np
import re
import logging
from pathlib import Path
import json
from typing import Dict, List, Tuple, Optional
import warnings
import time
from datetime import datetime
warnings.filterwarnings('ignore')

try:
    import fitz  # PyMuPDF
    import spacy
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.cluster import KMeans
    from sklearn.metrics.pairwise import cosine_similarity
except ImportError as e:
    print(f"Required libraries not found: {e}")
    exit(1)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class ComprehensiveMedicalExtractor:
    def __init__(self, base_dir: str):
        self.base_dir = Path(base_dir)
        self.reference_books_dir = self.base_dir / "document" / "reference_value_book"
        self.output_dir = self.base_dir / "document" / "medical_test_reference_value"
        self.enhanced_csv_path = self.base_dir / "document" / "medical_test" / "final_enhanced_medical_tests_with_references.enhanced.csv"
        self.progress_file = self.output_dir / "comprehensive_extraction_progress.json"

        # Load spaCy with additional components
        try:
            self.nlp = spacy.load("en_core_web_sm")
        except OSError:
            logger.warning("Using basic tokenizer")
            self.nlp = None

        # Enhanced regex patterns for comprehensive extraction
        self.patterns = {
            'test_names': [
                r'^([A-Z][a-zA-Z\s\-\(\),\.]{4,80}?)(?:\s{2,}|\t|:)',
                r'([A-Z][a-zA-Z\s\-\(\),\.]{4,80}?)\s*(?:Reference|Normal|Range|Test)',
                r'([A-Z][a-zA-Z\s\-\(\),\.]{4,80}?)\s*\d+(?:\.\d+)?[\s\-]*\d+(?:\.\d+)?',
                r'Test:\s*([A-Z][a-zA-Z\s\-\(\),\.]{4,80})',
                r'Analyte:\s*([A-Z][a-zA-Z\s\-\(\),\.]{4,80})',
                r'Parameter:\s*([A-Z][a-zA-Z\s\-\(\),\.]{4,80})'
            ],
            'reference_ranges': [
                r'(\d+(?:\.\d+)?)\s*[-–—to]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/\*\^\d]+)',
                r'Reference:\s*(\d+(?:\.\d+)?)\s*[-–—to]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/\*\^\d]+)',
                r'Normal:\s*(\d+(?:\.\d+)?)\s*[-–—to]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/\*\^\d]+)',
                r'Adult:\s*(\d+(?:\.\d+)?)\s*[-–—to]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/\*\^\d]+)',
                r'Male:\s*(\d+(?:\.\d+)?)\s*[-–—to]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/\*\^\d]+)',
                r'Female:\s*(\d+(?:\.\d+)?)\s*[-–—to]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/\*\^\d]+)',
                r'Child:\s*(\d+(?:\.\d+)?)\s*[-–—to]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/\*\^\d]+)',
                r'<\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/\*\^\d]+)',
                r'>\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/\*\^\d]+)',
                r'(\d+(?:\.\d+)?)\s*±\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/\*\^\d]+)'
            ],
            'methodology': [
                r'Method:\s*([A-Za-z\s\-\(\),\.]{5,60})',
                r'Methodology:\s*([A-Za-z\s\-\(\),\.]{5,60})',
                r'Technique:\s*([A-Za-z\s\-\(\),\.]{5,60})',
                r'Assay:\s*([A-Za-z\s\-\(\),\.]{5,60})',
                r'Platform:\s*([A-Za-z\s\-\(\),\.]{5,60})',
                r'(ELISA|RIA|CLIA|ECLIA|PCR|HPLC|LC-MS|MS|Spectrophotometry|Fluorimetry|Immunoassay)',
                r'(Enzymatic|Colorimetric|Turbidimetric|Nephelometric|Electrochemical)',
                r'(Automated|Manual|Semi-automated)\s+(analyzer|method|assay)'
            ],
            'clinical_significance': [
                r'Clinical significance:\s*([A-Za-z\s\-\(\),\.]{10,200})',
                r'Clinical use:\s*([A-Za-z\s\-\(\),\.]{10,200})',
                r'Interpretation:\s*([A-Za-z\s\-\(\),\.]{10,200})',
                r'Clinical application:\s*([A-Za-z\s\-\(\),\.]{10,200})',
                r'Used for:\s*([A-Za-z\s\-\(\),\.]{10,200})',
                r'Indicates:\s*([A-Za-z\s\-\(\),\.]{10,200})'
            ],
            'indications': [
                r'Indication:\s*([A-Za-z\s\-\(\),\.]{10,200})',
                r'Used to:\s*([A-Za-z\s\-\(\),\.]{10,200})',
                r'Screening for:\s*([A-Za-z\s\-\(\),\.]{10,200})',
                r'Diagnosis of:\s*([A-Za-z\s\-\(\),\.]{10,200})',
                r'Monitor:\s*([A-Za-z\s\-\(\),\.]{10,200})',
                r'Assess:\s*([A-Za-z\s\-\(\),\.]{10,200})'
            ],
            'sample_requirements': [
                r'Sample:\s*([A-Za-z\s\-\(\),\.]{3,50})',
                r'Specimen:\s*([A-Za-z\s\-\(\),\.]{3,50})',
                r'Collection:\s*([A-Za-z\s\-\(\),\.]{5,100})',
                r'Volume:\s*(\d+(?:\.\d+)?)\s*(mL|μL|L)',
                r'Fasting:\s*(required|recommended|not required)',
                r'Storage:\s*([A-Za-z\s\-\(\),\.°C]{5,100})'
            ],
            'reference_validity': [
                r'Established:\s*(\d{4})',
                r'Updated:\s*(\d{4})',
                r'Validated:\s*(\d{4})',
                r'Study:\s*([A-Za-z\s\-\(\),\.]{10,100})',
                r'Population:\s*([A-Za-z\s\-\(\),\.]{5,100})',
                r'n\s*=\s*(\d+)',
                r'Sample size:\s*(\d+)'
            ],
            'demographics': [
                r'Age:\s*(\d+)\s*[-–—to]\s*(\d+)\s*(years?|yr|months?|mo)',
                r'(Adult|Child|Infant|Newborn|Elderly|Pediatric)',
                r'(Male|Female|Men|Women|Boys|Girls)',
                r'(Pregnancy|Pregnant|Non-pregnant|Postmenopausal)',
                r'Ethnicity:\s*([A-Za-z\s\-\(\),\.]{5,50})'
            ]
        }

        # Enhanced medical categories with subcategories
        self.medical_categories = {
            'hematology': {
                'keywords': ['hemoglobin', 'hematocrit', 'wbc', 'rbc', 'platelet', 'blood count', 'mcv', 'mch', 'mchc'],
                'subcategories': ['Complete Blood Count', 'Red Blood Cell Indices', 'White Blood Cell Differential']
            },
            'chemistry': {
                'keywords': ['glucose', 'sodium', 'potassium', 'chloride', 'co2', 'bun', 'electrolyte'],
                'subcategories': ['Basic Metabolic Panel', 'Comprehensive Metabolic Panel', 'Electrolytes']
            },
            'liver_function': {
                'keywords': ['alt', 'ast', 'bilirubin', 'alkaline phosphatase', 'albumin', 'alp', 'sgot', 'sgpt'],
                'subcategories': ['Hepatic Panel', 'Liver Enzymes', 'Protein Synthesis']
            },
            'kidney_function': {
                'keywords': ['creatinine', 'urea', 'bun', 'egfr', 'cystatin', 'microalbumin'],
                'subcategories': ['Renal Panel', 'Glomerular Function', 'Tubular Function']
            },
            'cardiac_markers': {
                'keywords': ['troponin', 'ck-mb', 'ldh', 'myoglobin', 'bnp', 'nt-probnp'],
                'subcategories': ['Acute Coronary Syndrome', 'Heart Failure', 'Myocardial Damage']
            },
            'lipid_profile': {
                'keywords': ['cholesterol', 'triglyceride', 'hdl', 'ldl', 'lipid', 'apolipoprotein'],
                'subcategories': ['Standard Lipid Panel', 'Advanced Lipid Testing', 'Apolipoproteins']
            },
            'thyroid_function': {
                'keywords': ['tsh', 't3', 't4', 'thyroid', 'free t4', 'free t3', 'thyroglobulin'],
                'subcategories': ['Thyroid Screening', 'Thyroid Antibodies', 'Thyroid Hormones']
            },
            'diabetes_endocrinology': {
                'keywords': ['hba1c', 'insulin', 'c-peptide', 'cortisol', 'growth hormone'],
                'subcategories': ['Diabetes Monitoring', 'Adrenal Function', 'Growth Disorders']
            },
            'vitamins_nutrients': {
                'keywords': ['vitamin', 'b12', 'folate', 'd3', 'iron', 'ferritin', 'transferrin'],
                'subcategories': ['Fat-Soluble Vitamins', 'Water-Soluble Vitamins', 'Iron Studies']
            },
            'immunology': {
                'keywords': ['immunoglobulin', 'antibody', 'complement', 'c3', 'c4', 'iga', 'igg', 'igm'],
                'subcategories': ['Complement System', 'Immunoglobulins', 'Autoantibodies']
            },
            'tumor_markers': {
                'keywords': ['psa', 'cea', 'ca-125', 'ca 19-9', 'afp', 'beta-hcg'],
                'subcategories': ['Prostate Markers', 'GI Markers', 'Gynecologic Markers']
            },
            'coagulation': {
                'keywords': ['pt', 'ptt', 'inr', 'fibrinogen', 'd-dimer', 'bleeding time'],
                'subcategories': ['Coagulation Screening', 'Anticoagulation Monitoring', 'Fibrinolysis']
            }
        }

        # Clinical significance database
        self.clinical_significance_db = {
            'Glucose': 'Diabetes screening, monitoring glycemic control, hypoglycemia evaluation',
            'HbA1c': 'Long-term glycemic control assessment, diabetes diagnosis and monitoring',
            'Hemoglobin': 'Anemia detection, oxygen carrying capacity assessment, blood loss evaluation',
            'Hematocrit': 'Blood volume assessment, anemia evaluation, polycythemia detection',
            'WBC': 'Infection screening, immune system evaluation, leukemia detection',
            'Platelet': 'Bleeding disorder assessment, thrombocytopenia evaluation, clotting function',
            'Creatinine': 'Kidney function assessment, drug dosing adjustment, chronic kidney disease monitoring',
            'ALT': 'Liver function assessment, hepatotoxicity monitoring, liver disease diagnosis',
            'AST': 'Liver and cardiac muscle damage assessment, hepatitis evaluation',
            'Total Cholesterol': 'Cardiovascular risk assessment, lipid disorder screening',
            'HDL': 'Cardiovascular protection assessment, metabolic syndrome evaluation',
            'LDL': 'Cardiovascular risk factor assessment, atherosclerosis monitoring',
            'TSH': 'Thyroid function screening, hyperthyroidism and hypothyroidism diagnosis',
            'Troponin': 'Myocardial infarction diagnosis, cardiac damage assessment',
            'BUN': 'Kidney function assessment, dehydration evaluation, protein metabolism',
            'Sodium': 'Electrolyte balance assessment, fluid status evaluation, hyponatremia diagnosis',
            'Potassium': 'Cardiac rhythm assessment, muscle function evaluation, hyperkalemia monitoring'
        }

    def load_progress(self) -> Dict:
        """Load comprehensive extraction progress"""
        if self.progress_file.exists():
            with open(self.progress_file, 'r') as f:
                return json.load(f)
        return {
            'processed_files': [],
            'extracted_tests': [],
            'last_run': None,
            'total_pages_processed': 0
        }

    def save_progress(self, progress: Dict):
        """Save comprehensive extraction progress"""
        progress['last_run'] = datetime.now().isoformat()
        with open(self.progress_file, 'w') as f:
            json.dump(progress, f, indent=2)

    def extract_comprehensive_data_from_pdf(self, pdf_path: Path, start_page: int = 0, max_pages: int = 100) -> List[Dict]:
        """Extract comprehensive medical data from PDF"""
        logger.info(f"Comprehensive extraction from {pdf_path.name} (pages {start_page}-{start_page + max_pages})")

        try:
            doc = fitz.open(str(pdf_path))
            total_pages = min(len(doc), start_page + max_pages)
            extracted_tests = []

            for page_num in range(start_page, total_pages):
                page = doc[page_num]
                text = page.get_text()

                # Extract tables for structured data
                tables = page.find_tables()
                table_data = []
                for table in tables:
                    try:
                        table_content = table.extract()
                        table_data.append(table_content)
                    except:
                        continue

                # Process text and tables
                page_tests = self.extract_comprehensive_medical_data(
                    text, table_data, pdf_path.name, page_num + 1
                )
                extracted_tests.extend(page_tests)

                if page_num % 10 == 0:
                    logger.info(f"Processed {page_num + 1}/{total_pages} pages from {pdf_path.name}")

            doc.close()
            logger.info(f"Extracted {len(extracted_tests)} comprehensive tests from {pdf_path.name}")
            return extracted_tests

        except Exception as e:
            logger.error(f"Error processing {pdf_path}: {e}")
            return []

    def extract_comprehensive_medical_data(self, text: str, tables: List, source_file: str, page_num: int) -> List[Dict]:
        """Extract comprehensive medical data from text and tables"""
        tests = []

        # Process tables first (more structured data)
        if tables:
            table_tests = self.extract_from_tables(tables, source_file, page_num)
            tests.extend(table_tests)

        # Process text
        text_tests = self.extract_from_text_comprehensive(text, source_file, page_num)
        tests.extend(text_tests)

        return tests

    def extract_from_tables(self, tables: List, source_file: str, page_num: int) -> List[Dict]:
        """Extract medical data from table structures"""
        tests = []

        for table_idx, table in enumerate(tables):
            if not table or len(table) < 2:
                continue

            # Try to identify table structure
            headers = table[0] if table else []

            # Look for common medical table patterns
            test_col, range_col, unit_col, method_col = None, None, None, None

            for i, header in enumerate(headers):
                header_lower = str(header).lower()
                if any(word in header_lower for word in ['test', 'analyte', 'parameter', 'name']):
                    test_col = i
                elif any(word in header_lower for word in ['reference', 'normal', 'range', 'value']):
                    range_col = i
                elif any(word in header_lower for word in ['unit', 'units']):
                    unit_col = i
                elif any(word in header_lower for word in ['method', 'methodology', 'technique']):
                    method_col = i

            # Extract data rows
            for row_idx, row in enumerate(table[1:], 1):
                # Fix the max() error by ensuring we have valid column indices
                valid_cols = [col for col in [test_col, range_col, unit_col, method_col] if col is not None]
                if not valid_cols or len(row) <= max(valid_cols):
                    continue

                test_data = {
                    'name': str(row[test_col]).strip() if test_col is not None and test_col < len(row) else '',
                    'source_file': source_file,
                    'page_num': page_num,
                    'extraction_method': 'Table_ML_Enhanced',
                    'table_index': table_idx,
                    'row_index': row_idx
                }

                if range_col is not None and range_col < len(row):
                    test_data['reference_range'] = str(row[range_col]).strip()

                if unit_col is not None and unit_col < len(row):
                    test_data['unit'] = str(row[unit_col]).strip()

                if method_col is not None and method_col < len(row):
                    test_data['methodology'] = str(row[method_col]).strip()

                # Only add if we have a meaningful test name
                if test_data['name'] and len(test_data['name']) > 3:
                    test_data = self.enhance_test_data(test_data, ' '.join(str(cell) for cell in row))
                    tests.append(test_data)

        return tests

    def extract_from_text_comprehensive(self, text: str, source_file: str, page_num: int) -> List[Dict]:
        """Extract comprehensive medical data from text"""
        tests = []
        lines = text.split('\n')

        for i, line in enumerate(lines):
            line = line.strip()
            if len(line) < 5:
                continue

            # Extract test name
            test_name = self.extract_test_name_advanced(line)
            if not test_name:
                continue

            # Get context (current line + next few lines)
            context_lines = lines[i:i+5]
            context_text = ' '.join(context_lines)

            # Create comprehensive test data
            test_data = {
                'name': test_name,
                'source_file': source_file,
                'page_num': page_num,
                'extraction_method': 'Text_ML_Enhanced',
                'context_line': line
            }

            # Enhance with comprehensive data
            test_data = self.enhance_test_data(test_data, context_text)

            # Only add if we have meaningful data
            if self.validate_test_data(test_data):
                tests.append(test_data)

        return tests

    def extract_test_name_advanced(self, text: str) -> Optional[str]:
        """Advanced test name extraction"""
        for pattern in self.patterns['test_names']:
            match = re.search(pattern, text)
            if match:
                name = match.group(1).strip()
                # Additional validation
                if (3 < len(name) < 100 and
                    not name.isdigit() and
                    any(c.isalpha() for c in name) and
                    not any(invalid in name.lower() for invalid in ['current as of', 'contact', 'call', 'page'])):
                    return name
        return None

    def enhance_test_data(self, test_data: Dict, context: str) -> Dict:
        """Enhance test data with comprehensive information"""

        # Extract reference ranges
        ranges = self.extract_reference_ranges_advanced(context)
        if ranges:
            test_data['reference_ranges'] = ranges
            # Set primary range
            if ranges:
                primary_range = ranges[0]
                test_data['adult_range'] = primary_range.get('formatted_range', '')
                test_data['unit'] = primary_range.get('unit', '')

        # Extract methodology
        methodology = self.extract_methodology(context)
        if methodology:
            test_data['methodology'] = methodology

        # Extract clinical significance
        clinical_sig = self.extract_clinical_significance(context, test_data['name'])
        if clinical_sig:
            test_data['clinical_significance'] = clinical_sig

        # Extract indications
        indications = self.extract_indications(context)
        if indications:
            test_data['test_indication'] = indications

        # Extract sample requirements
        sample_req = self.extract_sample_requirements(context)
        if sample_req:
            test_data.update(sample_req)

        # Extract reference validity information
        ref_validity = self.extract_reference_validity(context)
        if ref_validity:
            test_data['reference_validity'] = ref_validity

        # Classify and enhance category
        test_data['category'] = self.classify_test_advanced(test_data['name'])
        test_data['subcategory'] = self.get_subcategory(test_data['name'], test_data['category'])

        # Calculate comprehensive confidence score
        test_data['confidence_score'] = self.calculate_comprehensive_confidence(test_data, context)

        return test_data

    def extract_reference_ranges_advanced(self, text: str) -> List[Dict]:
        """Extract comprehensive reference range information"""
        ranges = []

        for pattern in self.patterns['reference_ranges']:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                groups = match.groups()

                range_data = {
                    'full_match': match.group(0),
                    'pattern_used': pattern
                }

                if len(groups) >= 3:
                    range_data.update({
                        'min_value': float(groups[0]),
                        'max_value': float(groups[1]),
                        'unit': groups[2].strip(),
                        'type': 'range',
                        'formatted_range': f"{groups[0]}-{groups[1]} {groups[2].strip()}"
                    })
                elif len(groups) >= 2:
                    range_data.update({
                        'value': float(groups[0]),
                        'unit': groups[1].strip(),
                        'type': 'threshold',
                        'formatted_range': f"{groups[0]} {groups[1].strip()}"
                    })

                # Extract demographic specificity
                demo_context = text[max(0, match.start()-100):match.end()+100]
                range_data['demographics'] = self.extract_demographics(demo_context)

                ranges.append(range_data)

        return ranges

    def extract_methodology(self, text: str) -> Optional[str]:
        """Extract test methodology information"""
        for pattern in self.patterns['methodology']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if len(match.groups()) > 0:
                    return match.group(1).strip()
                else:
                    return match.group(0).strip()
        return None

    def extract_clinical_significance(self, text: str, test_name: str) -> Optional[str]:
        """Extract clinical significance information"""
        # First try pattern matching
        for pattern in self.patterns['clinical_significance']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()

        # Fallback to database lookup
        for known_test, significance in self.clinical_significance_db.items():
            if known_test.lower() in test_name.lower():
                return significance

        return None

    def extract_indications(self, text: str) -> Optional[str]:
        """Extract test indications"""
        for pattern in self.patterns['indications']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return None

    def extract_sample_requirements(self, text: str) -> Dict:
        """Extract sample requirements and collection information"""
        sample_data = {}

        for pattern in self.patterns['sample_requirements']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if 'sample' in pattern.lower() or 'specimen' in pattern.lower():
                    sample_data['sample_type'] = match.group(1).strip()
                elif 'volume' in pattern.lower():
                    sample_data['sample_volume'] = f"{match.group(1)} {match.group(2)}"
                elif 'fasting' in pattern.lower():
                    sample_data['fasting_required'] = match.group(1).strip()
                elif 'storage' in pattern.lower():
                    sample_data['storage_requirements'] = match.group(1).strip()
                elif 'collection' in pattern.lower():
                    sample_data['collection_instructions'] = match.group(1).strip()

        return sample_data

    def extract_reference_validity(self, text: str) -> Dict:
        """Extract reference validity and validation information"""
        validity_data = {}

        for pattern in self.patterns['reference_validity']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if 'established' in pattern.lower() or 'updated' in pattern.lower() or 'validated' in pattern.lower():
                    validity_data['validation_year'] = match.group(1)
                elif 'study' in pattern.lower():
                    validity_data['validation_study'] = match.group(1).strip()
                elif 'population' in pattern.lower():
                    validity_data['reference_population'] = match.group(1).strip()
                elif 'n=' in pattern.lower() or 'sample size' in pattern.lower():
                    validity_data['sample_size'] = int(match.group(1))

        return validity_data

    def extract_demographics(self, text: str) -> Dict:
        """Extract demographic information"""
        demo_data = {}

        for pattern in self.patterns['demographics']:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                groups = match.groups()
                match_text = match.group(0).lower()

                if 'age' in match_text and len(groups) >= 3:
                    demo_data['age_range'] = f"{groups[0]}-{groups[1]} {groups[2]}"
                elif any(word in match_text for word in ['male', 'female', 'men', 'women']):
                    demo_data['gender'] = match.group(0)
                elif any(word in match_text for word in ['adult', 'child', 'infant', 'pediatric']):
                    demo_data['age_group'] = match.group(0)
                elif 'pregnancy' in match_text or 'pregnant' in match_text:
                    demo_data['pregnancy_status'] = match.group(0)

        return demo_data

    def classify_test_advanced(self, test_name: str) -> str:
        """Advanced test classification"""
        name_lower = test_name.lower()

        for category, data in self.medical_categories.items():
            if any(keyword in name_lower for keyword in data['keywords']):
                return category.replace('_', ' ').title()

        return 'Other'

    def get_subcategory(self, test_name: str, category: str) -> str:
        """Get test subcategory"""
        name_lower = test_name.lower()
        category_key = category.lower().replace(' ', '_')

        if category_key in self.medical_categories:
            subcategories = self.medical_categories[category_key].get('subcategories', [])
            for subcat in subcategories:
                if any(word in name_lower for word in subcat.lower().split()):
                    return subcat

        return ''

    def calculate_comprehensive_confidence(self, test_data: Dict, context: str) -> float:
        """Calculate comprehensive confidence score"""
        score = 0.3  # Base score

        # Test name quality
        name = test_data.get('name', '')
        if len(name.split()) > 1:
            score += 0.1
        if any(word in name.lower() for word in ['test', 'assay', 'level', 'concentration']):
            score += 0.1

        # Reference range quality
        if test_data.get('reference_ranges'):
            score += 0.2
            if any(r.get('type') == 'range' for r in test_data['reference_ranges']):
                score += 0.1

        # Additional data quality
        if test_data.get('methodology'):
            score += 0.15
        if test_data.get('clinical_significance'):
            score += 0.1
        if test_data.get('unit'):
            score += 0.1
        if test_data.get('test_indication'):
            score += 0.05

        # Context quality
        if len(context) > 100:
            score += 0.05
        if 'reference' in context.lower() or 'normal' in context.lower():
            score += 0.05

        return min(score, 1.0)

    def validate_test_data(self, test_data: Dict) -> bool:
        """Validate comprehensive test data"""
        name = test_data.get('name', '')

        # Basic validation
        if len(name) < 4 or len(name) > 100:
            return False

        # Must have at least one significant piece of data
        has_significant_data = any([
            test_data.get('reference_ranges'),
            test_data.get('methodology'),
            test_data.get('clinical_significance'),
            test_data.get('unit')
        ])

        if not has_significant_data:
            return False

        # Confidence threshold
        if test_data.get('confidence_score', 0) < 0.4:
            return False

        return True

    def process_all_pdfs_comprehensive(self) -> List[Dict]:
        """Process all PDFs with comprehensive extraction"""
        progress = self.load_progress()
        all_extracted = progress.get('extracted_tests', [])

        pdf_files = list(self.reference_books_dir.glob("*.pdf"))
        logger.info(f"Starting comprehensive processing of {len(pdf_files)} PDF files")

        for pdf_path in pdf_files:
            logger.info(f"Comprehensive processing: {pdf_path.name}")

            # Process with larger page limit for comprehensive extraction
            extracted = self.extract_comprehensive_data_from_pdf(pdf_path, max_pages=150)

            # Filter and enhance
            valid_extracted = [test for test in extracted if self.validate_test_data(test)]

            logger.info(f"Extracted {len(valid_extracted)} valid comprehensive tests from {pdf_path.name}")
            all_extracted.extend(valid_extracted)

            # Save progress
            progress['extracted_tests'] = all_extracted
            progress['processed_files'].append(pdf_path.name)
            self.save_progress(progress)

        logger.info(f"Total comprehensive tests extracted: {len(all_extracted)}")
        return all_extracted

    def enhance_existing_data(self, extracted_data: List[Dict]) -> pd.DataFrame:
        """Enhance existing CSV with comprehensive data"""

        # Load existing enhanced CSV
        try:
            existing_df = pd.read_csv(self.enhanced_csv_path)
            logger.info(f"Loaded {len(existing_df)} existing records")
        except Exception as e:
            logger.warning(f"Could not load existing enhanced CSV: {e}")
            # Try main CSV instead
            try:
                main_csv = self.base_dir / "document" / "medical_test" / "final_enhanced_medical_tests_with_references.csv"
                existing_df = pd.read_csv(main_csv)
                logger.info(f"Loaded {len(existing_df)} records from main CSV")
            except:
                existing_df = pd.DataFrame()

        # Convert extracted data to enhanced DataFrame
        new_records = []

        for test in extracted_data:
            if not test.get('name'):
                continue

            # Create base record
            record = {
                'name': test['name'],
                'category': test.get('category', 'Other'),
                'subcategory': test.get('subcategory', ''),
                'test_type': 'Single Test',
                'sample_type': test.get('sample_type', 'Blood'),
                'is_active': True,
                'reference_source': f"Book: {test['source_file']}",
                'match_confidence': test.get('confidence_score', 0.7),
                'extraction_method': test.get('extraction_method', 'Comprehensive_ML'),

                # New enhanced columns
                'methodology': test.get('methodology', ''),
                'test_indication': test.get('test_indication', ''),
                'clinical_significance': test.get('clinical_significance', ''),
                'reference_validity': json.dumps(test.get('reference_validity', {})),
                'sample_volume': test.get('sample_volume', ''),
                'fasting_required': test.get('fasting_required', ''),
                'storage_requirements': test.get('storage_requirements', ''),
                'collection_instructions': test.get('collection_instructions', ''),
                'additional_range_info': json.dumps(test.get('reference_ranges', [])),
                'demographics_info': json.dumps(test.get('demographics', {})),
                'page_source': test.get('page_num', ''),
                'extraction_context': test.get('context_line', '')[:200]  # Limit length
            }

            # Handle reference ranges
            if test.get('reference_ranges'):
                primary_range = test['reference_ranges'][0]
                record['adult_range'] = primary_range.get('formatted_range', '')
                record['unit'] = primary_range.get('unit', '')

                # Extract gender-specific ranges if available
                for range_data in test['reference_ranges']:
                    demographics = range_data.get('demographics', {})
                    if 'male' in str(demographics).lower():
                        record['male_range'] = range_data.get('formatted_range', '')
                    elif 'female' in str(demographics).lower():
                        record['female_range'] = range_data.get('formatted_range', '')
                    elif 'child' in str(demographics).lower() or 'pediatric' in str(demographics).lower():
                        record['child_range'] = range_data.get('formatted_range', '')

            new_records.append(record)

        if not new_records:
            logger.warning("No valid comprehensive records extracted")
            return existing_df

        new_df = pd.DataFrame(new_records)
        logger.info(f"Created {len(new_df)} new comprehensive records")

        # Combine with existing data
        if not existing_df.empty:
            # Add new columns to existing data if they don't exist
            new_columns = ['methodology', 'test_indication', 'reference_validity',
                          'sample_volume', 'fasting_required', 'storage_requirements',
                          'collection_instructions', 'additional_range_info',
                          'demographics_info', 'subcategory', 'page_source', 'extraction_context']

            for col in new_columns:
                if col not in existing_df.columns:
                    existing_df[col] = ''

            # Remove duplicates based on name similarity
            existing_names = set(existing_df['name'].str.lower())
            new_df = new_df[~new_df['name'].str.lower().isin(existing_names)]

            combined_df = pd.concat([existing_df, new_df], ignore_index=True)
        else:
            combined_df = new_df

        logger.info(f"Final enhanced dataset: {len(combined_df)} records ({len(new_df)} new)")
        return combined_df

    def run_comprehensive_extraction(self):
        """Main comprehensive extraction workflow"""
        logger.info("Starting comprehensive ML medical test extraction")

        # Extract comprehensive data
        extracted_data = self.process_all_pdfs_comprehensive()

        if not extracted_data:
            logger.warning("No comprehensive data extracted")
            return None

        # Enhance existing data
        enhanced_df = self.enhance_existing_data(extracted_data)

        # Save enhanced data
        enhanced_df.to_csv(self.enhanced_csv_path, index=False)
        logger.info(f"Saved comprehensive enhanced data to {self.enhanced_csv_path}")

        # Generate comprehensive summary
        summary = {
            'extraction_date': datetime.now().isoformat(),
            'total_extracted_tests': len(extracted_data),
            'total_enhanced_records': len(enhanced_df),
            'new_comprehensive_records': len([t for t in extracted_data if self.validate_test_data(t)]),
            'enhanced_columns_added': [
                'methodology', 'test_indication', 'reference_validity',
                'sample_volume', 'fasting_required', 'storage_requirements',
                'collection_instructions', 'additional_range_info',
                'demographics_info', 'subcategory', 'page_source'
            ],
            'sources_processed': list(set(t['source_file'] for t in extracted_data)),
            'categories_enhanced': list(enhanced_df['category'].value_counts().to_dict().keys()),
            'methodology_coverage': len(enhanced_df[enhanced_df['methodology'] != '']),
            'clinical_significance_coverage': len(enhanced_df[enhanced_df['clinical_significance'] != '']),
            'indication_coverage': len(enhanced_df[enhanced_df['test_indication'] != ''])
        }

        summary_path = self.output_dir / "comprehensive_extraction_summary.json"
        with open(summary_path, 'w') as f:
            json.dump(summary, f, indent=2)

        logger.info("Comprehensive extraction completed successfully!")
        return enhanced_df, summary

def main():
    extractor = ComprehensiveMedicalExtractor("/media/white-devil/Extended/dbsl_pharma_medicine_database")
    result = extractor.run_comprehensive_extraction()

    if result:
        df, summary = result
        print(f"\n✅ Comprehensive medical test extraction completed!")
        print(f"📊 Total enhanced records: {len(df)}")
        print(f"🆕 New comprehensive tests: {summary['new_comprehensive_records']}")
        print(f"📚 Enhanced columns added: {len(summary['enhanced_columns_added'])}")
        print(f"🔬 Methodology coverage: {summary['methodology_coverage']} tests")
        print(f"🏥 Clinical significance coverage: {summary['clinical_significance_coverage']} tests")
        print(f"🎯 Test indication coverage: {summary['indication_coverage']} tests")

        print(f"\n📋 New enhanced columns:")
        for col in summary['enhanced_columns_added']:
            print(f"   • {col}")

        print(f"\n🔬 Sample enhanced records:")
        sample = df.head(5)[['name', 'category', 'methodology', 'test_indication', 'adult_range']]
        print(sample.to_string(index=False, max_colwidth=30))

if __name__ == "__main__":
    main()