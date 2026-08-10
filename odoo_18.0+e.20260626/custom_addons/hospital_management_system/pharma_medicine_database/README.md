# Pharma Medicine Database

💊 **Complete Pharmaceutical Medicine Database Management System for Odoo 18**

## Overview

A comprehensive pharmaceutical medicine database management system designed for pharmacies, hospitals, and medical professionals to manage their medicine inventory and information effectively.

## Features

### 📋 Comprehensive Medicine Management
- Complete medicine database with brand names, generic names, and manufacturers
- Detailed strength, dosage descriptions, and pricing information
- Medical usage tracking and administration records
- Advanced search capabilities by brand, generic, manufacturer, or medical use

### 📊 Advanced Categorization
- Medicine type classification (tablets, capsules, syrups, injections, etc.)
- Category-based organization (antibiotics, analgesics, cardiac, diabetic, etc.)
- Prescription requirements and controlled substance tracking
- Usage frequency and popularity analytics

### 🔍 Powerful Search & Filtering
- Multi-field search across all medicine attributes
- Category-wise filtering and grouping
- Frequently prescribed medicines tracking
- Active/inactive medicine status management

### 📈 Analytics & Reporting
- Medicine usage statistics and trends
- Prescription frequency tracking
- Popular medicines identification
- Comprehensive medicine reports

### ⚙️ Advanced Import & Export Features
- **Bulk Import Wizard**: Import Excel/CSV files with duplicate handling and validation
- **Batch Import Wizard**: Optimized for large files (36K+ records) with progress tracking
- **CSV Import with Column Mapping**: Flexible column configuration and data preview
- **Multiple file format support**: Excel (.xlsx, .xls) and CSV files
- **Memory optimization**: Efficient processing for very large datasets
- **Real-time progress tracking**: Monitor import progress with percentage completion
- **Data validation and error handling**: Comprehensive validation with detailed error logs

### 🔐 Security & Safety
- Prescription requirement tracking
- Controlled substance identification
- Safety information and contraindications
- Side effects and warnings management

## Installation

1. Download or clone this module to your Odoo addons directory
2. Update your apps list in Odoo
3. Install the "Pharma Medicine Database" module
4. The module will create sample medicine data automatically

## Usage

### Navigation
- Go to the main menu and find "💊 Pharma Medicine Database"
- Use the sub-menus to browse medicines by category or search

### Adding Medicines
1. Go to "⚙️ Manage Database"
2. Click "Create" to add a new medicine
3. Fill in the required fields (Manufacturer, Generic Name, Strength)
4. Add optional information like brand name, pricing, and safety data

### Searching Medicines
1. Use "🔍 Medicine Search" for quick searches
2. Filter by medicine type, category, or prescription requirements
3. Group results by various criteria

### Import Data
#### Option 1: Basic Import Wizard
1. Go to "📤 Import/Export" → "📄 Import Medicine Data"
2. Upload your Excel or CSV file
3. Configure import options (skip duplicates, update existing)
4. Click "Import Data" and review results

#### Option 2: Batch Import (Large Files)
1. Go to "📤 Import/Export" → "🗂️ Batch Import (Large Files)"
2. Upload your large file (36K+ records supported)
3. Configure batch size and processing options
4. Click "Analyze File" to preview import details
5. Click "Start Batch Import" and monitor progress

#### Option 3: CSV Import with Column Mapping
1. Go to "📤 Import/Export" → "📊 CSV Import with Mapping"
2. Upload your CSV file and configure format (delimiter, encoding)
3. Map CSV columns to medicine fields
4. Preview data to validate mapping
5. Import with custom column configuration

## Configuration

### Security
The module provides basic access rights. You can create custom user groups and assign specific permissions as needed.

### Data
The module includes sample medicine data that you can modify or delete. Add your own medicine database as needed.

## Technical Details

- **Main Model**: `pharma.medicine.database`
- **Import Models**:
  - `pharma.medicine.import.wizard`
  - `pharma.medicine.batch.import.wizard`
  - `pharma.medicine.csv.import.wizard`
- **Dependencies**: `base`, `mail`
- **External Dependencies**: `pandas`, `openpyxl`, `xlrd`
- **Compatibility**: Odoo 18.0
- **License**: LGPL-3

## 🏢 Company

**Dot BD Solutions Limited (DBSL)**
*Your Trusted Technology Partner*

### 📞 Contact Information
- **Email**: info@dotbdsolutions.com
- **Website**: [www.dotbdsolutions.com](https://www.dotbdsolutions.com)

### 🌐 Social Media
- **LinkedIn**: [Dot BD Solutions Limited](https://www.linkedin.com/company/dot-bd-solutions-limited)
- **Facebook**: [Dot BD Solutions](https://www.facebook.com/dotbdsolutions)
- **YouTube**: [Dot BD Solutions Limited](https://www.youtube.com/@DotBdSolutionsLimited)

### 💼 Services
- Odoo Implementation & Customization
- ERP Solutions & Consulting
- Business Process Automation
- Custom Software Development
- Technical Training & Support

## 👨‍💻 Developer Credits

**Rafiur Rahman Rafit**
*Lead Developer & Technical Consultant*

- **Portfolio**: [rafit.dmanfashion.com](http://rafit.dmanfashion.com)
- **Expertise**: Odoo Development, ERP Implementation, Technical Consulting
- **Role**: Lead developer responsible for module architecture and implementation

## 🎯 About This Module

This Pharma Medicine Database module represents the pinnacle of pharmaceutical data management for Odoo. Developed by Dot BD Solutions Limited with enterprise-grade features including advanced bulk import capabilities, real-time progress tracking, and comprehensive data validation - making it perfect for pharmacies, hospitals, and healthcare institutions of all sizes.

---

🚀 **Transform your pharmaceutical operations with this powerful, enterprise-grade medicine database management system!**