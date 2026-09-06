#!/usr/bin/env python3
"""
Efficient ML Enhanced Medical Reference Value Extractor
Processes PDF reference books in chunks with progress saving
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
warnings.filterwarnings('ignore')

try:
    import fitz  # PyMuPDF
    import spacy
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.cluster import KMeans
except ImportError as e:
    print(f"Required libraries not found: {e}")
    exit(1)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class EfficientReferenceExtractor:
    def __init__(self, base_dir: str):
        self.base_dir = Path(base_dir)
        self.reference_books_dir = self.base_dir / "document" / "reference_value_book"
        self.output_dir = self.base_dir / "document" / "medical_test_reference_value"
        self.final_csv_path = self.base_dir / "document" / "medical_test" / "final_enhanced_medical_tests_with_references.csv"
        self.progress_file = self.output_dir / "extraction_progress.json"

        # Load spaCy model efficiently
        try:
            self.nlp = spacy.load("en_core_web_sm", disable=["parser", "ner"])  # Only keep tokenizer
        except OSError:
            logger.warning("Using basic tokenizer")
            self.nlp = None

        # Enhanced regex patterns for medical data
        self.patterns = {
            'reference_range': [
                r'(\d+(?:\.\d+)?)\s*[-–—to]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/]+)',
                r'<\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/]+)',
                r'>\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/]+)',
                r'(\d+(?:\.\d+)?)\s*±\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/]+)',
                r'Normal:\s*(\d+(?:\.\d+)?)\s*[-–—to]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/]+)',
                r'Reference:\s*(\d+(?:\.\d+)?)\s*[-–—to]\s*(\d+(?:\.\d+)?)\s*([a-zA-Z/%µμ\/]+)'
            ],
            'test_names': [
                r'^([A-Z][a-zA-Z\s\-\(\),\.]{4,50}?)(?:\s{2,}|\t)',
                r'([A-Z][a-zA-Z\s\-\(\),\.]{4,50}?)\s*(?:Reference|Normal|Range)',
                r'([A-Z][a-zA-Z\s\-\(\),\.]{4,50}?)\s*\d+(?:\.\d+)?[\s\-]*\d+(?:\.\d+)?'
            ],
            'demographics': [
                r'(Adult|Child|Infant|Newborn|Male|Female|Men|Women)',
                r'(\d+)\s*[-–—to]\s*(\d+)\s*(years?|yr|months?|mo|days?|d)',
                r'(Pregnancy|Pregnant|Pediatric|Geriatric)'
            ]
        }

        # Medical categories
        self.categories = {
            'hematology': ['hemoglobin', 'hematocrit', 'wbc', 'rbc', 'platelet', 'blood count'],
            'chemistry': ['glucose', 'sodium', 'potassium', 'chloride', 'co2', 'bun'],
            'liver': ['alt', 'ast', 'bilirubin', 'alkaline phosphatase', 'albumin'],
            'cardiac': ['troponin', 'ck-mb', 'ldh', 'myoglobin', 'bnp'],
            'hormones': ['thyroid', 'tsh', 'insulin', 'cortisol', 'testosterone'],
            'vitamins': ['vitamin', 'b12', 'folate', 'd3', 'ascorbic'],
            'kidney': ['creatinine', 'urea', 'protein', 'albumin']
        }

    def load_progress(self) -> Dict:
        """Load processing progress"""
        if self.progress_file.exists():
            with open(self.progress_file, 'r') as f:
                return json.load(f)
        return {'processed_files': [], 'extracted_data': []}

    def save_progress(self, progress: Dict):
        """Save processing progress"""
        with open(self.progress_file, 'w') as f:
            json.dump(progress, f, indent=2)

    def extract_from_pdf_efficiently(self, pdf_path: Path, max_pages: int = 20) -> List[Dict]:
        """Extract data from PDF with page limits"""
        logger.info(f"Processing {pdf_path.name} (max {max_pages} pages)")

        try:
            doc = fitz.open(str(pdf_path))
            total_pages = min(len(doc), max_pages)
            extracted_tests = []

            for page_num in range(total_pages):
                page = doc[page_num]
                text = page.get_text()

                # Quick filtering for medical content
                if not any(keyword in text.lower() for keyword in
                          ['reference', 'normal', 'range', 'value', 'test', 'lab']):
                    continue

                page_tests = self.extract_from_text(text, pdf_path.name, page_num + 1)
                extracted_tests.extend(page_tests)

                if page_num % 5 == 0:
                    logger.info(f"Processed {page_num + 1}/{total_pages} pages from {pdf_path.name}")

            doc.close()
            logger.info(f"Extracted {len(extracted_tests)} tests from {pdf_path.name}")
            return extracted_tests

        except Exception as e:
            logger.error(f"Error processing {pdf_path}: {e}")
            return []

    def extract_from_text(self, text: str, source_file: str, page_num: int) -> List[Dict]:
        """Extract medical tests from text"""
        tests = []
        lines = text.split('\n')

        for i, line in enumerate(lines):
            line = line.strip()
            if len(line) < 5:
                continue

            # Look for test names
            test_name = self.extract_test_name(line)
            if not test_name:
                continue

            # Look for ranges in current and next few lines
            context_lines = lines[i:i+3]
            ranges = self.extract_ranges_from_context(context_lines)

            if ranges:
                tests.append({
                    'name': test_name,
                    'category': self.classify_test(test_name),
                    'ranges': ranges,
                    'source_file': source_file,
                    'page_num': page_num,
                    'confidence': self.calculate_confidence(test_name, ranges)
                })

        return tests

    def extract_test_name(self, text: str) -> Optional[str]:
        """Extract test name from text line"""
        for pattern in self.patterns['test_names']:
            match = re.search(pattern, text)
            if match:
                name = match.group(1).strip()
                if 3 < len(name) < 60:  # Reasonable length
                    return name
        return None

    def extract_ranges_from_context(self, lines: List[str]) -> List[Dict]:
        """Extract reference ranges from context lines"""
        ranges = []
        context = ' '.join(lines)

        for pattern in self.patterns['reference_range']:
            matches = re.finditer(pattern, context, re.IGNORECASE)
            for match in matches:
                groups = match.groups()
                if len(groups) >= 3:
                    ranges.append({
                        'min_value': groups[0],
                        'max_value': groups[1],
                        'unit': groups[2],
                        'type': 'range'
                    })
                elif len(groups) >= 2:
                    ranges.append({
                        'value': groups[0],
                        'unit': groups[1],
                        'type': 'threshold'
                    })

        return ranges

    def classify_test(self, test_name: str) -> str:
        """Classify test by category"""
        name_lower = test_name.lower()
        for category, keywords in self.categories.items():
            if any(keyword in name_lower for keyword in keywords):
                return category
        return 'other'

    def calculate_confidence(self, test_name: str, ranges: List[Dict]) -> float:
        """Calculate confidence score"""
        score = 0.5  # Base score

        # Test name quality
        if len(test_name.split()) > 1:
            score += 0.1
        if any(char.isdigit() for char in test_name):
            score += 0.1

        # Range quality
        for range_data in ranges:
            if 'min_value' in range_data and 'max_value' in range_data:
                score += 0.2
            if 'unit' in range_data:
                score += 0.1

        return min(score, 1.0)

    def process_incrementally(self) -> List[Dict]:
        """Process PDFs incrementally with progress saving"""
        progress = self.load_progress()
        all_extracted = progress.get('extracted_data', [])

        pdf_files = list(self.reference_books_dir.glob("*.pdf"))
        processed_files = set(progress.get('processed_files', []))

        for pdf_path in pdf_files:
            if pdf_path.name in processed_files:
                logger.info(f"Skipping already processed {pdf_path.name}")
                continue

            # Process PDF with page limit to avoid timeout
            extracted = self.extract_from_pdf_efficiently(pdf_path, max_pages=30)
            all_extracted.extend(extracted)

            # Save progress
            processed_files.add(pdf_path.name)
            progress['processed_files'] = list(processed_files)
            progress['extracted_data'] = all_extracted
            self.save_progress(progress)

            logger.info(f"Completed {pdf_path.name}. Total extracted: {len(all_extracted)}")

        return all_extracted

    def enhance_with_existing_data(self, extracted_data: List[Dict]) -> pd.DataFrame:
        """Merge with existing CSV data"""
        # Load existing data
        try:
            existing_df = pd.read_csv(self.final_csv_path)
            logger.info(f"Loaded {len(existing_df)} existing records")
        except Exception as e:
            logger.warning(f"Could not load existing CSV: {e}")
            existing_df = pd.DataFrame()

        # Convert extracted data to DataFrame
        new_records = []
        for test in extracted_data:
            if not test.get('ranges'):
                continue

            for range_data in test['ranges']:
                record = {
                    'name': test['name'],
                    'category': test.get('category', 'other'),
                    'test_type': 'Single Test',
                    'sample_type': 'Blood',
                    'is_active': True,
                    'reference_source': f"Book: {test['source_file']}",
                    'match_confidence': test.get('confidence', 0.7),
                    'extraction_method': 'ML_Enhanced_v2'
                }

                # Format ranges
                if range_data.get('type') == 'range':
                    range_str = f"{range_data['min_value']}-{range_data['max_value']} {range_data['unit']}"
                else:
                    range_str = f"{range_data.get('value', '')} {range_data.get('unit', '')}"

                record['adult_range'] = range_str
                record['unit'] = range_data.get('unit', '')

                new_records.append(record)

        if not new_records:
            logger.warning("No valid records extracted")
            return existing_df

        new_df = pd.DataFrame(new_records)

        # Combine with existing data
        if not existing_df.empty:
            # Simple deduplication by name
            existing_names = set(existing_df['name'].str.lower())
            new_df = new_df[~new_df['name'].str.lower().isin(existing_names)]
            combined_df = pd.concat([existing_df, new_df], ignore_index=True)
        else:
            combined_df = new_df

        logger.info(f"Final dataset: {len(combined_df)} records ({len(new_df)} new)")
        return combined_df

    def run_extraction(self):
        """Main extraction workflow"""
        logger.info("Starting efficient ML reference extraction")

        # Process PDFs incrementally
        extracted_data = self.process_incrementally()

        if not extracted_data:
            logger.warning("No data extracted")
            return None

        # Enhance with existing data
        final_df = self.enhance_with_existing_data(extracted_data)

        # Save results
        backup_path = self.final_csv_path.with_suffix('.backup.csv')
        if self.final_csv_path.exists():
            final_df_existing = pd.read_csv(self.final_csv_path)
            final_df_existing.to_csv(backup_path, index=False)
            logger.info(f"Backed up existing data to {backup_path}")

        final_df.to_csv(self.final_csv_path, index=False)
        logger.info(f"Saved enhanced data to {self.final_csv_path}")

        # Save summary
        summary = {
            'extraction_date': pd.Timestamp.now().isoformat(),
            'total_extracted': len(extracted_data),
            'total_final_records': len(final_df),
            'new_records': len(final_df) - (len(pd.read_csv(backup_path)) if backup_path.exists() else 0),
            'sources_processed': list(set(t['source_file'] for t in extracted_data))
        }

        summary_path = self.output_dir / "extraction_summary.json"
        with open(summary_path, 'w') as f:
            json.dump(summary, f, indent=2)

        return final_df

def main():
    extractor = EfficientReferenceExtractor("/media/white-devil/Extended/dbsl_pharma_medicine_database")
    result = extractor.run_extraction()

    if result is not None:
        print(f"\n✅ Successfully enhanced medical test database")
        print(f"📊 Total records: {len(result)}")
        print(f"📁 Enhanced CSV: {extractor.final_csv_path}")

        # Show statistics
        new_tests = result[result.get('extraction_method', '') == 'ML_Enhanced_v2']
        print(f"🆕 New tests from reference books: {len(new_tests)}")

        # Show sample
        print(f"\n🔬 Sample enhanced records:")
        sample = result.tail(10)[['name', 'category', 'adult_range', 'unit', 'reference_source']]
        print(sample.to_string(index=False))

if __name__ == "__main__":
    main()