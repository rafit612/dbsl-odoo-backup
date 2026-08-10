# -*- coding: utf-8 -*-
{
    'name': "Pharma Medicine Database",
    'summary': "Complete Pharmaceutical Medicine Database Management System",
    'description': """
    Pharma Medicine Database - Complete Pharmaceutical Management System

    A comprehensive pharmaceutical medicine database management system designed for
    pharmacies, hospitals, and medical professionals to manage their medicine inventory
    and information effectively.

    🌟 KEY FEATURES:

    📋 COMPREHENSIVE MEDICINE MANAGEMENT:
    • Complete medicine database with brand names, generic names, and manufacturers
    • Detailed strength, dosage descriptions, and pricing information
    • Medical usage tracking and administration records
    • Advanced search capabilities by brand, generic, manufacturer, or medical use

    📊 ADVANCED CATEGORIZATION:
    • Medicine type classification (tablets, capsules, syrups, injections, etc.)
    • Category-based organization (antibiotics, analgesics, cardiac, diabetic, etc.)
    • Prescription requirements and controlled substance tracking
    • Usage frequency and popularity analytics

    🔍 POWERFUL SEARCH & FILTERING:
    • Multi-field search across all medicine attributes
    • Category-wise filtering and grouping
    • Frequently prescribed medicines tracking
    • Active/inactive medicine status management

    📈 ANALYTICS & REPORTING:
    • Medicine usage statistics and trends
    • Prescription frequency tracking
    • Popular medicines identification
    • Comprehensive medicine reports

    🚢 IMPORTED DRUGS MANAGEMENT:
    • Complete database of registered imported drugs in Bangladesh (1,156+ records)
    • Drug importer company management with license tracking
    • DAR registration number tracking and validity monitoring
    • Manufacturer and importer relationship management
    • Active/expired drug status monitoring
    • CSV import wizard for bulk imported drug data
    • Automated installer for complete imported drug database

    ⚙️ ADVANCED IMPORT & EXPORT FEATURES:
    • Bulk Import Wizard: Import Excel/CSV files with duplicate handling and validation
    • Batch Import Wizard: Optimized for large files (36K+ records) with progress tracking
    • CSV Import with Column Mapping: Flexible column configuration and data preview
    • Multiple file format support: Excel (.xlsx, .xls) and CSV files
    • Memory optimization: Efficient processing for very large datasets
    • Real-time progress tracking: Monitor import progress with percentage completion
    • Data validation and error handling: Comprehensive validation with detailed error logs

    🔐 SECURITY & SAFETY:
    • Prescription requirement tracking
    • Controlled substance identification
    • Safety information and contraindications
    • Side effects and warnings management

    💡 USER-FRIENDLY INTERFACE:
    • Intuitive medicine database management
    • Kanban, list, and form views
    • Advanced filtering and search options
    • Responsive design for all devices

    🎯 PERFECT FOR:
    • Pharmacies and drugstores
    • Hospitals and clinics
    • Medical professionals and doctors
    • Healthcare institutions
    • Pharmaceutical companies
    • Drug importing companies
    • Regulatory authorities
    • Healthcare policy makers

    🚀 EASY INSTALLATION & SETUP:
    • Simple one-click installation
    • Pre-loaded sample medicine data
    • Configurable settings and preferences
    • Comprehensive user documentation

    Transform your pharmaceutical operations with this powerful, easy-to-use
    medicine database management system that streamlines medicine information
    management and enhances patient care efficiency.

    🏢 COMPANY INFORMATION:
    • Company: Dot BD Solutions Limited (DBSL)
    • Website: https://www.dotbdsolutions.com
    • LinkedIn: https://www.linkedin.com/company/dot-bd-solutions-limited
    • Facebook: https://www.facebook.com/dotbdsolutions
    • YouTube: https://www.youtube.com/@DotBdSolutionsLimited
    • Technical Support: info@dotbdsolutions.com
    • Services: Odoo Development, ERP Implementation, Technical Consulting

    👨‍💻 DEVELOPMENT CREDITS:
    • Lead Developer: Rafiur Rahman Rafit (Technical and Functional Consultant)
    • Portfolio: https://rafit.dmanfashion.com
    """,
    'author': "Dot BD Solutions Limited (DBSL)",
    'website': "https://www.dotbdsolutions.com",
    'category': 'Healthcare/Pharmacy',
    'version': '18.0.1.0.0',
    'sequence': 10,
    'depends': ['base', 'mail'],
    'images': ['static/description/banner.png'],
    'icon': 'static/description/logo.png',

    # Module metadata
    'license': 'LGPL-3',
    'maintainer': 'Dot BD Solutions Limited (DBSL)',
    'contributors': [
        'Dot BD Solutions Limited (Company & Development Team)',
        'Rafiur Rahman Rafit (Lead Developer & Technical Consultant)',
    ],
    'support': 'info@dotbdsolutions.com',

    # Installation and compatibility
    'installable': True,
    'application': True,
    'auto_install': False,
    'external_dependencies': {
        'python': ['requests', 'pandas', 'openpyxl', 'xlrd'],
    },

    'data': [
        # Security
        'security/ir.model.access.csv',

        # Data Files
        'data/pharma_medicine_database_data.xml',
        'data/pharma_medicine_import_actions.xml',
        'data/cron_medicine_installer.xml',

        # Views
        'views/pharma_medicine_database_views.xml',
        'views/pharma_medicine_import_wizard_views.xml',
        'views/pharma_medicine_demo_installer_views.xml',
        'views/pharma_medicine_quick_installer_views.xml',
        'views/pharma_medicine_comprehensive_installer_views.xml',
        'views/allopathic_retail_pharmacy_views.xml',
        'views/allopathic_pharmacy_installer_views.xml',
        'views/drug_manufacturer_views.xml',
        'views/drug_manufacturer_installer_views.xml',
        'views/imported_drug_views.xml',
        'views/drug_importer_views.xml',
        'views/imported_drug_import_wizard_views.xml',
        'views/imported_drug_installer_views.xml',

        # Actions
        'views/pharma_medicine_database_actions.xml',
        'views/pharma_medicine_import_actions.xml',
        'views/allopathic_retail_pharmacy_actions.xml',
        'views/drug_manufacturer_actions.xml',
        'views/imported_drug_actions.xml',

        # Menu Structure
        'views/pharma_medicine_database_menu.xml',
    ],

    # Additional metadata for better discoverability
    'keywords': [
        'pharmacy', 'medicine', 'pharmaceutical', 'drug', 'medication', 'healthcare',
        'medical', 'prescription', 'database', 'inventory', 'management', 'odoo',
        'hospital', 'clinic', 'doctor', 'patient', 'treatment', 'dosage', 'generic',
        'brand', 'manufacturer', 'antibiotic', 'analgesic', 'cardiac', 'diabetic',
        'bulk import', 'batch import', 'CSV import', 'Excel import', 'column mapping',
        'data validation', 'progress tracking', 'enterprise', 'rafit', 'dotbd',
        'imported drugs', 'drug importer', 'dar registration', 'bangladesh', 'regulatory'
    ],

    # Price and currency (if commercial)
    'price': 0.00,
    'currency': 'USD',

    # Demo data
    'demo': [
        'demo/demo_medicine_data.xml',
    ],

    # Development status
    'development_status': 'Production/Stable',

    # Maturity level
    'maturity': 'Production/Stable',
}