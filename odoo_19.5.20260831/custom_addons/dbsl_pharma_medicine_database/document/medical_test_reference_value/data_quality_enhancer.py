#!/usr/bin/env python3
"""
Advanced Data Quality Enhancer for Medical Test Database
Cleans, validates, and enhances the extracted medical test data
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

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MedicalDataQualityEnhancer:
    def __init__(self, base_dir: str):
        self.base_dir = Path(base_dir)
        self.csv_path = self.base_dir / "document" / "medical_test" / "final_enhanced_medical_tests_with_references.csv"
        self.output_dir = self.base_dir / "document" / "medical_test_reference_value"

        # Medical test name cleaning patterns
        self.cleaning_patterns = {
            'invalid_names': [
                r'^Current as of.*',
                r'^MAM\) will convert.*',
                r'^\d+$',
                r'^[^A-Za-z]*$',
                r'^.{1,3}$',  # Too short
                r'^.{100,}$'  # Too long
            ],
            'name_corrections': {
                'Hemoglobin A1c': 'HbA1c',
                'Total Cholesterol': 'Cholesterol, Total',
                'Low Density Lipoprotein': 'LDL Cholesterol',
                'High Density Lipoprotein': 'HDL Cholesterol',
                'Thyroid Stimulating Hormone': 'TSH',
                'Alanine Aminotransferase': 'ALT',
                'Aspartate Aminotransferase': 'AST'
            }
        }

        # Unit standardization
        self.unit_standards = {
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
            '/ul': '/µL',
            'per ul': '/µL',
            'cells/mm3': 'cells/µL',
            'x10^3/ul': '×10³/µL',
            'x10^6/ul': '×10⁶/µL',
            '%': '%',
            'percent': '%'
        }

        # Category improvements
        self.category_mapping = {
            'Hemoglobin': 'Hematology',
            'Hematocrit': 'Hematology',
            'WBC': 'Hematology',
            'RBC': 'Hematology',
            'Platelet': 'Hematology',
            'Complete Blood Count': 'Hematology',
            'Blood Count': 'Hematology',

            'Glucose': 'Chemistry',
            'Sodium': 'Chemistry',
            'Potassium': 'Chemistry',
            'Chloride': 'Chemistry',
            'CO2': 'Chemistry',
            'BUN': 'Chemistry',
            'Creatinine': 'Kidney Function',
            'Albumin': 'Protein',
            'Total Protein': 'Protein',

            'ALT': 'Liver Function',
            'AST': 'Liver Function',
            'Bilirubin': 'Liver Function',
            'Alkaline Phosphatase': 'Liver Function',

            'Cholesterol': 'Lipids',
            'Triglyceride': 'Lipids',
            'HDL': 'Lipids',
            'LDL': 'Lipids',

            'TSH': 'Thyroid',
            'T3': 'Thyroid',
            'T4': 'Thyroid',
            'Free T4': 'Thyroid',
            'Free T3': 'Thyroid',

            'Troponin': 'Cardiac Markers',
            'CK-MB': 'Cardiac Markers',
            'LDH': 'Enzymes',
            'Myoglobin': 'Cardiac Markers',

            'Vitamin': 'Vitamins',
            'B12': 'Vitamins',
            'Folate': 'Vitamins',
            'Vitamin D': 'Vitamins'
        }

        # Common reference ranges for validation
        self.reference_standards = {
            'Glucose': {'range': '70-110', 'unit': 'mg/dL'},
            'Hemoglobin': {'male': '13.8-17.2', 'female': '12.1-15.1', 'unit': 'g/dL'},
            'Hematocrit': {'male': '40.7-50.3', 'female': '36.1-44.3', 'unit': '%'},
            'WBC': {'range': '4.5-11.0', 'unit': '×10³/µL'},
            'Platelet': {'range': '150-450', 'unit': '×10³/µL'},
            'Sodium': {'range': '136-145', 'unit': 'mEq/L'},
            'Potassium': {'range': '3.5-5.1', 'unit': 'mEq/L'},
            'Creatinine': {'male': '0.7-1.3', 'female': '0.6-1.1', 'unit': 'mg/dL'},
            'ALT': {'range': '7-56', 'unit': 'U/L'},
            'AST': {'range': '10-40', 'unit': 'U/L'},
            'Total Cholesterol': {'range': '<200', 'unit': 'mg/dL'},
            'HDL': {'male': '>40', 'female': '>50', 'unit': 'mg/dL'},
            'LDL': {'range': '<100', 'unit': 'mg/dL'},
            'TSH': {'range': '0.27-4.2', 'unit': 'µIU/mL'}
        }

    def load_data(self) -> pd.DataFrame:
        """Load the medical test CSV data"""
        try:
            df = pd.read_csv(self.csv_path)
            logger.info(f"Loaded {len(df)} records from CSV")
            return df
        except Exception as e:
            logger.error(f"Error loading CSV: {e}")
            return pd.DataFrame()

    def clean_test_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and standardize test names"""
        logger.info("Cleaning test names...")

        # Remove invalid names
        for pattern in self.cleaning_patterns['invalid_names']:
            mask = df['name'].str.match(pattern, na=False)
            removed_count = mask.sum()
            if removed_count > 0:
                logger.info(f"Removing {removed_count} records with invalid pattern: {pattern}")
                df = df[~mask]

        # Standardize names
        for old_name, new_name in self.cleaning_patterns['name_corrections'].items():
            mask = df['name'].str.contains(old_name, case=False, na=False)
            if mask.any():
                logger.info(f"Standardizing '{old_name}' to '{new_name}': {mask.sum()} records")
                df.loc[mask, 'name'] = new_name

        # Clean whitespace and formatting
        df['name'] = df['name'].str.strip()
        df['name'] = df['name'].str.replace(r'\s+', ' ', regex=True)

        return df

    def standardize_units(self, df: pd.DataFrame) -> pd.DataFrame:
        """Standardize measurement units"""
        logger.info("Standardizing units...")

        # Fill missing units
        df['unit'] = df['unit'].fillna('')

        # Standardize unit names
        for old_unit, new_unit in self.unit_standards.items():
            mask = df['unit'].str.lower().str.replace(' ', '') == old_unit.lower().replace(' ', '')
            if mask.any():
                logger.info(f"Standardizing unit '{old_unit}' to '{new_unit}': {mask.sum()} records")
                df.loc[mask, 'unit'] = new_unit

        return df

    def improve_categories(self, df: pd.DataFrame) -> pd.DataFrame:
        """Improve test categories using intelligent mapping"""
        logger.info("Improving categories...")

        # Fill missing categories
        df['category'] = df['category'].fillna('Other')

        # Apply category mapping based on test names
        for test_keyword, category in self.category_mapping.items():
            mask = df['name'].str.contains(test_keyword, case=False, na=False)
            if mask.any():
                current_other = df.loc[mask, 'category'] == 'other'
                update_mask = mask & current_other
                if update_mask.any():
                    logger.info(f"Updating category for {test_keyword}: {update_mask.sum()} records -> {category}")
                    df.loc[update_mask, 'category'] = category

        return df

    def validate_reference_ranges(self, df: pd.DataFrame) -> pd.DataFrame:
        """Validate and improve reference ranges"""
        logger.info("Validating reference ranges...")

        # Add validation scores
        df['range_validation_score'] = 0.0

        for _, row in df.iterrows():
            test_name = row['name']
            adult_range = str(row.get('adult_range', ''))
            unit = str(row.get('unit', ''))

            score = self.calculate_range_score(test_name, adult_range, unit)
            df.loc[_, 'range_validation_score'] = score

        # Flag suspicious ranges
        suspicious_mask = df['range_validation_score'] < 0.3
        if suspicious_mask.any():
            logger.warning(f"Found {suspicious_mask.sum()} records with suspicious reference ranges")

        return df

    def calculate_range_score(self, test_name: str, range_str: str, unit: str) -> float:
        """Calculate quality score for reference range"""
        score = 0.5  # Base score

        # Check if range has proper format
        if re.search(r'\d+\.?\d*\s*[-–—to]\s*\d+\.?\d*', range_str):
            score += 0.2
        elif re.search(r'[<>]\s*\d+\.?\d*', range_str):
            score += 0.1

        # Check if unit is present and reasonable
        if unit and len(unit) > 0:
            score += 0.2

        # Check against known standards
        for standard_name, standard_data in self.reference_standards.items():
            if standard_name.lower() in test_name.lower():
                if unit == standard_data.get('unit', ''):
                    score += 0.1
                # Could add more specific range validation here
                break

        return min(score, 1.0)

    def add_clinical_context(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add clinical significance and context"""
        logger.info("Adding clinical context...")

        # Clinical significance mapping
        clinical_significance = {
            'Glucose': 'Diabetes screening and monitoring',
            'HbA1c': 'Long-term diabetes control',
            'Hemoglobin': 'Anemia detection and monitoring',
            'Creatinine': 'Kidney function assessment',
            'ALT': 'Liver function and damage assessment',
            'AST': 'Liver and muscle damage assessment',
            'Total Cholesterol': 'Cardiovascular risk assessment',
            'HDL': 'Cardiovascular protective factor',
            'LDL': 'Cardiovascular risk factor',
            'TSH': 'Thyroid function screening',
            'WBC': 'Infection and immune system status',
            'Platelet': 'Bleeding risk assessment'
        }

        # Add clinical significance where missing
        df['clinical_significance'] = df['clinical_significance'].fillna('')

        for test_name, significance in clinical_significance.items():
            mask = (df['name'].str.contains(test_name, case=False, na=False) &
                   (df['clinical_significance'] == ''))
            if mask.any():
                df.loc[mask, 'clinical_significance'] = significance

        return df

    def remove_duplicates_intelligently(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicates using intelligent criteria"""
        logger.info("Removing duplicates intelligently...")

        original_count = len(df)

        # Sort by quality indicators (confidence, validation score, etc.)
        df['total_quality_score'] = (
            df.get('match_confidence', 0.5) * 0.4 +
            df.get('range_validation_score', 0.5) * 0.3 +
            (df['reference_source'].str.len() > 10).astype(float) * 0.2 +
            (df['clinical_significance'].str.len() > 10).astype(float) * 0.1
        )

        # Remove duplicates keeping highest quality
        df = df.sort_values('total_quality_score', ascending=False)
        df = df.drop_duplicates(subset=['name'], keep='first')

        removed_count = original_count - len(df)
        logger.info(f"Removed {removed_count} duplicate records, kept highest quality versions")

        return df

    def generate_quality_report(self, df: pd.DataFrame) -> Dict:
        """Generate data quality assessment report"""
        report = {
            'total_records': len(df),
            'categories': df['category'].value_counts().to_dict(),
            'quality_scores': {
                'high_confidence': len(df[df.get('match_confidence', 0) > 0.8]),
                'medium_confidence': len(df[(df.get('match_confidence', 0) > 0.5) & (df.get('match_confidence', 0) <= 0.8)]),
                'low_confidence': len(df[df.get('match_confidence', 0) <= 0.5])
            },
            'data_completeness': {
                'with_reference_ranges': len(df[df['adult_range'].notna() & (df['adult_range'] != '')]),
                'with_units': len(df[df['unit'].notna() & (df['unit'] != '')]),
                'with_clinical_significance': len(df[df['clinical_significance'].notna() & (df['clinical_significance'] != '')]),
                'with_categories': len(df[df['category'].notna() & (df['category'] != 'Other')])
            },
            'source_distribution': df.get('reference_source', pd.Series()).value_counts().to_dict()
        }

        return report

    def enhance_database(self):
        """Main enhancement workflow"""
        logger.info("Starting medical database quality enhancement")

        # Load data
        df = self.load_data()
        if df.empty:
            logger.error("No data to process")
            return None

        original_count = len(df)
        logger.info(f"Starting with {original_count} records")

        # Apply enhancements
        df = self.clean_test_names(df)
        df = self.standardize_units(df)
        df = self.improve_categories(df)
        df = self.validate_reference_ranges(df)
        df = self.add_clinical_context(df)
        df = self.remove_duplicates_intelligently(df)

        final_count = len(df)
        logger.info(f"Enhanced database: {final_count} records ({original_count - final_count} removed)")

        # Generate quality report
        quality_report = self.generate_quality_report(df)

        # Save enhanced data
        enhanced_path = self.csv_path.with_suffix('.enhanced.csv')
        df.to_csv(enhanced_path, index=False)
        logger.info(f"Saved enhanced data to {enhanced_path}")

        # Update main CSV
        df.to_csv(self.csv_path, index=False)
        logger.info(f"Updated main CSV: {self.csv_path}")

        # Save quality report
        report_path = self.output_dir / "quality_enhancement_report.json"
        with open(report_path, 'w') as f:
            json.dump(quality_report, f, indent=2)
        logger.info(f"Saved quality report to {report_path}")

        return df, quality_report

def main():
    enhancer = MedicalDataQualityEnhancer("/media/white-devil/Extended/dbsl_pharma_medicine_database")
    result = enhancer.enhance_database()

    if result:
        df, report = result
        print(f"\n✅ Successfully enhanced medical test database")
        print(f"📊 Final records: {len(df)}")
        print(f"📈 Quality improvements:")
        print(f"   • High confidence records: {report['quality_scores']['high_confidence']}")
        print(f"   • Records with reference ranges: {report['data_completeness']['with_reference_ranges']}")
        print(f"   • Records with units: {report['data_completeness']['with_units']}")
        print(f"   • Records with clinical significance: {report['data_completeness']['with_clinical_significance']}")

        print(f"\n📊 Category distribution:")
        for category, count in list(report['categories'].items())[:10]:
            print(f"   • {category}: {count}")

        print(f"\n🔬 Sample enhanced records:")
        sample = df.head(5)[['name', 'category', 'adult_range', 'unit', 'clinical_significance']]
        print(sample.to_string(index=False, max_colwidth=50))

if __name__ == "__main__":
    main()