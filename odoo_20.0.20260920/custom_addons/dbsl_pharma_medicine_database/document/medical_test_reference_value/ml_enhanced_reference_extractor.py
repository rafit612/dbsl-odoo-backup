#!/usr/bin/env python3
"""
Machine Learning Enhanced Medical Reference Value Extractor
Analyzes PDF reference books to extract and enhance medical test data
"""

import pandas as pd
import numpy as np
import re
import logging
from pathlib import Path
import json
from typing import Dict, List, Tuple, Optional
import warnings
warnings.filterwarnings('ignore')

# PDF processing
try:
    import fitz  # PyMuPDF
except ImportError:
    print("Installing PyMuPDF...")
    import subprocess
    subprocess.check_call(["pip", "install", "PyMuPDF"])
    import fitz

# NLP and ML libraries
try:
    import spacy
    from spacy.lang.en import English
except ImportError:
    print("Installing spaCy...")
    import subprocess
    subprocess.check_call(["pip", "install", "spacy"])
    subprocess.check_call(["python", "-m", "spacy", "download", "en_core_web_sm"])
    import spacy
    from spacy.lang.en import English

# Advanced text processing
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.cluster import KMeans
    from sklearn.metrics.pairwise import cosine_similarity
except ImportError:
    print("Installing scikit-learn...")
    import subprocess
    subprocess.check_call(["pip", "install", "scikit-learn"])
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.cluster import KMeans
    from sklearn.metrics.pairwise import cosine_similarity

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MLReferenceExtractor:
    def __init__(self, base_dir: str):
        self.base_dir = Path(base_dir)
        self.reference_books_dir = self.base_dir / "document" / "reference_value_book"
        self.output_dir = self.base_dir / "document" / "medical_test_reference_value"
        self.final_csv_path = self.base_dir / "document" / "medical_test" / "final_enhanced_medical_tests_with_references.csv"

        # Initialize NLP model
        try:
            self.nlp = spacy.load("en_core_web_sm")
        except OSError:
            logger.warning("spaCy model not found, using basic tokenizer")
            self.nlp = English()

        # Regex patterns for medical reference extraction
        self.patterns = {
            'reference_range': [
                r'(\d+(?:\.\d+)?)\s*[-–—]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ]+)',
                r'(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ]+)',
                r'<\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ]+)',
                r'>\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ]+)',
                r'(\d+(?:\.\d+)?)\s*±\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ]+)'
            ],
            'test_name': [
                r'^([A-Z][a-zA-Z\s\-\(\)]+?)\s*(?:\d|Reference|Normal|Range)',
                r'([A-Z][a-zA-Z\s\-\(\)]{3,30}?)\s*(?:[\.\:]|\s{2,})',
                r'^\s*([A-Z][a-zA-Z\s\-\(\)\,]{5,50})\s*$'
            ],
            'units': [
                r'(mg/dL|g/dL|mEq/L|mmol/L|µg/dL|ng/mL|pg/mL|IU/L|U/L|%|/µL|cells/µL)',
                r'(mg/L|g/L|µmol/L|nmol/L|pmol/L|mU/L|µU/mL)',
                r'(seconds|minutes|hours|days|weeks|months|years)'
            ],
            'demographics': [
                r'(male|female|men|women|adult|child|pediatric|infant|newborn)',
                r'(\d+)\s*[-–—]\s*(\d+)\s*(years?|months?|days?)',
                r'(pregnancy|pregnant|lactating|menopause)'
            ]
        }

        # Medical test categories for classification
        self.test_categories = {
            'blood_chemistry': ['glucose', 'cholesterol', 'triglyceride', 'sodium', 'potassium', 'chloride'],
            'liver_function': ['alt', 'ast', 'bilirubin', 'alkaline phosphatase', 'albumin'],
            'kidney_function': ['creatinine', 'urea', 'bun', 'protein'],
            'cardiac_markers': ['troponin', 'ck-mb', 'ldh', 'myoglobin'],
            'hormones': ['thyroid', 'insulin', 'cortisol', 'testosterone', 'estrogen'],
            'hematology': ['hemoglobin', 'hematocrit', 'wbc', 'rbc', 'platelet'],
            'immunology': ['immunoglobulin', 'antibody', 'antigen', 'complement'],
            'vitamins': ['vitamin', 'b12', 'folate', 'd3', 'ascorbic'],
            'enzymes': ['amylase', 'lipase', 'pepsinogen', 'trypsin']
        }

    def extract_text_from_pdf(self, pdf_path: Path) -> List[Dict]:
        """Extract text from PDF with page-level metadata"""
        logger.info(f"Extracting text from {pdf_path.name}")

        try:
            doc = fitz.open(str(pdf_path))
            pages_data = []

            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text()

                # Extract tables if present
                tables = page.find_tables()
                table_data = []
                for table in tables:
                    try:
                        table_content = table.extract()
                        table_data.append(table_content)
                    except:
                        continue

                pages_data.append({
                    'page_num': page_num + 1,
                    'text': text,
                    'tables': table_data,
                    'word_count': len(text.split()),
                    'source_file': pdf_path.name
                })

            doc.close()
            logger.info(f"Extracted {len(pages_data)} pages from {pdf_path.name}")
            return pages_data

        except Exception as e:
            logger.error(f"Error extracting from {pdf_path}: {e}")
            return []

    def process_text_with_nlp(self, text: str) -> Dict:
        """Process text using NLP to extract entities and structure"""
        doc = self.nlp(text)

        entities = []
        for ent in doc.ents:
            entities.append({
                'text': ent.text,
                'label': ent.label_,
                'start': ent.start_char,
                'end': ent.end_char
            })

        # Extract sentences that likely contain reference ranges
        reference_sentences = []
        for sent in doc.sents:
            sent_text = sent.text.strip()
            if any(pattern for pattern in ['reference', 'normal', 'range', 'value']
                   if pattern in sent_text.lower()):
                reference_sentences.append(sent_text)

        return {
            'entities': entities,
            'reference_sentences': reference_sentences,
            'token_count': len(doc),
            'processed_text': text
        }

    def extract_reference_ranges(self, text: str) -> List[Dict]:
        """Extract reference ranges using regex patterns and ML"""
        ranges = []

        for pattern in self.patterns['reference_range']:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                groups = match.groups()
                if len(groups) >= 3:
                    ranges.append({
                        'min_value': groups[0],
                        'max_value': groups[1] if len(groups) > 1 else None,
                        'unit': groups[-1],
                        'full_match': match.group(0),
                        'position': match.span()
                    })
                elif len(groups) >= 2:
                    ranges.append({
                        'value': groups[0],
                        'unit': groups[1],
                        'full_match': match.group(0),
                        'position': match.span(),
                        'type': 'threshold'
                    })

        return ranges

    def classify_test_category(self, test_name: str) -> str:
        """Classify test into category using keyword matching"""
        test_lower = test_name.lower()

        for category, keywords in self.test_categories.items():
            if any(keyword in test_lower for keyword in keywords):
                return category

        return 'other'

    def extract_structured_data(self, pages_data: List[Dict]) -> List[Dict]:
        """Extract structured medical test data from pages"""
        extracted_tests = []

        for page_data in pages_data:
            text = page_data['text']

            # Process with NLP
            nlp_data = self.process_text_with_nlp(text)

            # Extract reference ranges
            ranges = self.extract_reference_ranges(text)

            # Split text into potential test entries
            lines = text.split('\n')
            current_test = None

            for i, line in enumerate(lines):
                line = line.strip()
                if not line:
                    continue

                # Check if line contains test name
                for pattern in self.patterns['test_name']:
                    match = re.search(pattern, line)
                    if match:
                        # Save previous test if exists
                        if current_test and current_test.get('ranges'):
                            extracted_tests.append(current_test)

                        # Start new test
                        test_name = match.group(1).strip()
                        current_test = {
                            'name': test_name,
                            'category': self.classify_test_category(test_name),
                            'source_file': page_data['source_file'],
                            'page_num': page_data['page_num'],
                            'ranges': [],
                            'raw_text': line,
                            'confidence': 0.7
                        }
                        break

                # Extract ranges from current line and next few lines
                if current_test:
                    context_lines = lines[i:i+3]  # Current + next 2 lines
                    context_text = ' '.join(context_lines)
                    line_ranges = self.extract_reference_ranges(context_text)

                    for range_data in line_ranges:
                        range_data['source_line'] = line
                        current_test['ranges'].append(range_data)

            # Don't forget the last test
            if current_test and current_test.get('ranges'):
                extracted_tests.append(current_test)

        return extracted_tests

    def enhance_with_ml_clustering(self, extracted_tests: List[Dict]) -> List[Dict]:
        """Use ML clustering to group similar tests and improve data quality"""
        if not extracted_tests:
            return []

        # Prepare text data for clustering
        test_texts = []
        for test in extracted_tests:
            text = f"{test['name']} {test.get('raw_text', '')}"
            test_texts.append(text)

        # TF-IDF vectorization
        vectorizer = TfidfVectorizer(max_features=1000, stop_words='english')
        try:
            tfidf_matrix = vectorizer.fit_transform(test_texts)

            # K-means clustering
            n_clusters = min(20, len(extracted_tests) // 5 + 1)
            kmeans = KMeans(n_clusters=n_clusters, random_state=42)
            clusters = kmeans.fit_predict(tfidf_matrix)

            # Add cluster information to tests
            for i, test in enumerate(extracted_tests):
                test['cluster'] = int(clusters[i])

                # Calculate confidence based on cluster similarity
                cluster_center = kmeans.cluster_centers_[clusters[i]]
                test_vector = tfidf_matrix[i]
                similarity = cosine_similarity(test_vector, cluster_center.reshape(1, -1))[0][0]
                test['ml_confidence'] = float(similarity)

        except Exception as e:
            logger.warning(f"ML clustering failed: {e}")
            for test in extracted_tests:
                test['cluster'] = 0
                test['ml_confidence'] = 0.5

        return extracted_tests

    def normalize_units(self, unit: str) -> str:
        """Normalize unit variations"""
        unit_mappings = {
            'mg/dl': 'mg/dL',
            'g/dl': 'g/dL',
            'ug/dl': 'µg/dL',
            'mcg/dl': 'µg/dL',
            'ng/ml': 'ng/mL',
            'pg/ml': 'pg/mL',
            'meq/l': 'mEq/L',
            'mmol/l': 'mmol/L',
            'umol/l': 'µmol/L',
            'nmol/l': 'nmol/L',
            'pmol/l': 'pmol/L',
            'iu/l': 'IU/L',
            'u/l': 'U/L',
            'mu/l': 'mU/L',
            'cells/ul': 'cells/µL',
            '/ul': '/µL'
        }

        unit_lower = unit.lower().replace(' ', '')
        return unit_mappings.get(unit_lower, unit)

    def process_all_pdfs(self) -> List[Dict]:
        """Process all PDF files in the reference books directory"""
        all_extracted_data = []

        pdf_files = list(self.reference_books_dir.glob("*.pdf"))
        logger.info(f"Found {len(pdf_files)} PDF files to process")

        for pdf_path in pdf_files:
            logger.info(f"Processing {pdf_path.name}")

            # Extract text from PDF
            pages_data = self.extract_text_from_pdf(pdf_path)

            if not pages_data:
                continue

            # Extract structured data
            extracted_tests = self.extract_structured_data(pages_data)

            logger.info(f"Extracted {len(extracted_tests)} potential tests from {pdf_path.name}")
            all_extracted_data.extend(extracted_tests)

        # Apply ML enhancement
        logger.info("Applying ML clustering and enhancement...")
        enhanced_data = self.enhance_with_ml_clustering(all_extracted_data)

        return enhanced_data

    def load_existing_csv(self) -> pd.DataFrame:
        """Load existing CSV data"""
        try:
            df = pd.read_csv(self.final_csv_path)
            logger.info(f"Loaded existing CSV with {len(df)} records")
            return df
        except Exception as e:
            logger.error(f"Error loading CSV: {e}")
            return pd.DataFrame()

    def merge_and_enhance_data(self, extracted_data: List[Dict], existing_df: pd.DataFrame) -> pd.DataFrame:
        """Merge extracted data with existing CSV and enhance"""

        # Convert extracted data to DataFrame
        new_records = []

        for test_data in extracted_data:
            if not test_data.get('ranges'):
                continue

            for range_data in test_data['ranges']:
                record = {
                    'name': test_data['name'],
                    'category': test_data['category'],
                    'test_type': 'Single Test',
                    'sample_type': 'Blood',  # Default
                    'is_active': True,
                    'reference_source': f"Reference Book: {test_data['source_file']}",
                    'match_confidence': test_data.get('ml_confidence', 0.7),
                    'extraction_method': 'ML_Enhanced',
                    'source_page': test_data['page_num']
                }

                # Handle different range types
                if 'min_value' in range_data and 'max_value' in range_data:
                    range_str = f"{range_data['min_value']}-{range_data['max_value']} {range_data['unit']}"
                    record['adult_range'] = range_str
                elif 'value' in range_data:
                    threshold_type = '<' if 'threshold' in range_data.get('type', '') else ''
                    range_str = f"{threshold_type}{range_data['value']} {range_data['unit']}"
                    record['adult_range'] = range_str

                if 'unit' in range_data:
                    record['unit'] = self.normalize_units(range_data['unit'])

                new_records.append(record)

        if not new_records:
            logger.warning("No new records extracted")
            return existing_df

        new_df = pd.DataFrame(new_records)

        # Remove duplicates and merge with existing data
        if not existing_df.empty:
            # Match by test name similarity
            combined_df = pd.concat([existing_df, new_df], ignore_index=True)
        else:
            combined_df = new_df

        # Remove exact duplicates
        combined_df = combined_df.drop_duplicates(subset=['name'], keep='first')

        logger.info(f"Created enhanced dataset with {len(combined_df)} total records")
        return combined_df

    def run_extraction(self):
        """Main extraction workflow"""
        logger.info("Starting ML-enhanced reference value extraction")

        # Process all PDFs
        extracted_data = self.process_all_pdfs()

        if not extracted_data:
            logger.warning("No data extracted from PDFs")
            return

        # Load existing CSV
        existing_df = self.load_existing_csv()

        # Merge and enhance
        enhanced_df = self.merge_and_enhance_data(extracted_data, existing_df)

        # Save enhanced data
        output_path = self.final_csv_path
        enhanced_df.to_csv(output_path, index=False)
        logger.info(f"Saved enhanced data to {output_path}")

        # Save extraction summary
        summary = {
            'total_extracted_tests': len(extracted_data),
            'total_final_records': len(enhanced_df),
            'processing_date': pd.Timestamp.now().isoformat(),
            'source_files': list(set(test['source_file'] for test in extracted_data)),
            'categories_found': list(set(test['category'] for test in extracted_data))
        }

        summary_path = self.output_dir / "ml_extraction_summary.json"
        with open(summary_path, 'w') as f:
            json.dump(summary, f, indent=2)

        logger.info("Extraction completed successfully!")
        return enhanced_df

def main():
    """Main function"""
    extractor = MLReferenceExtractor("/media/white-devil/Extended/dbsl_pharma_medicine_database")
    result_df = extractor.run_extraction()

    if result_df is not None:
        print(f"\n✅ Successfully processed and enhanced medical test database")
        print(f"📊 Total records: {len(result_df)}")
        print(f"📁 Output saved to: {extractor.final_csv_path}")

        # Show sample of new/enhanced records
        print("\n🔬 Sample of enhanced records:")
        print(result_df.head(10).to_string())

if __name__ == "__main__":
    main()