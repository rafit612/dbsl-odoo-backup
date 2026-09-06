# -*- coding: utf-8 -*-
{
    'name': "Bangladesh Health & Pharma Database (BHPD)",
    'summary': "Bangladesh Pharmaceutical & Healthcare Database Management System",
    'description': """
     Bangladesh Health & Pharma Database (BHPD) - Complete Healthcare Ecosystem

    The most comprehensive pharmaceutical and healthcare database management system
    designed specifically for Bangladesh. BHPD centralizes medicines, doctors, hospitals,
    medical tests, pharmacies, manufacturers, and importers into a unified ecosystem.

    ⚠️ IMPORTANT LICENSING NOTE:
    Premium databases (44K+ medicines, 168K+ pharmacies, 38.8K+ hospitals, 673+ doctors,
    738+ medical tests, 636+ manufacturers, 1.1K+ imported drugs) are licensed datasets
    available for purchase from Dot BD Solutions Limited.

    👉 Purchase License: info@dotbdsolutions.com | Visit: https://www.dotbdsolutions.com
    👉 Custom Database Development: Available for healthcare organizations

   🌟 COMPREHENSIVE FEATURES:

    📋 MEDICINE & DRUG DATABASE (44K+ Records):
    • Complete allopathic, ayurvedic, herbal & homeopathic medicines
    • Brand & generic names with manufacturer details
    • DAR registration tracking & prescription requirements
    • Imported drug registry (1,150+ drugs with validity monitoring)
    • Advanced search by category, usage, strength & dosage

    🏥 HEALTHCARE NETWORK (38.8K+ Facilities):
    • Complete hospital & clinic registry across Bangladesh
    • Medical facility categorization by type & ownership
    • Government & private healthcare institutions
    • Division-wise facility management & contact tracking
    • Operational status monitoring & capacity management

    👨‍⚕️ MEDICAL PROFESSIONALS (673+ Doctors):
    • Comprehensive doctor database with specializations
    • BMDC registration tracking & practice status
    • Chamber locations & appointment fee information
    • Professional qualifications & experience tracking
    • Practice area & referral pattern analysis

    🧪 MEDICAL LABORATORY TESTS (738+ Tests):
    • Complete diagnostic test database with pricing
    • 13 categories: Hematology, Diabetes, Liver, Kidney, Thyroid, Cardiac, etc.
    • Sample requirements & reporting time information
    • Reference ranges for different demographics
    • Clinical significance & test methodology details

    💊 PHARMACY NETWORK (177K+ Pharmacies):
    • Allopathic retail pharmacies (168K+) with license tracking
    • Multi-type pharmacy registry (Ayurvedic, Herbal, Homeopathic, Unani)
    • License validity monitoring & expiry alerts
    • Wholesale & retail pharmacy categorization
    • Geographic distribution & contact management

    🏭 MANUFACTURER & IMPORTER REGISTRY (636+ Companies):
    • Drug manufacturers by medicine type
    • Company status monitoring (Functional/Suspended)
    • Manufacturing license tracking & compliance
    • Import company registry with DAR details
    • Production capacity & regulatory compliance

    📊 ADVANCED ANALYTICS & REPORTING:
    • Healthcare facility distribution analysis
    • Medicine prescription & usage trends
    • Pharmacy network coverage mapping
    • Doctor specialization distribution
    • Regulatory compliance monitoring
    • Cost analysis for medical tests & procedures

    🔍 INTELLIGENT SEARCH SYSTEM:
    • Multi-field search across all databases
    • Smart filters for location, specialization, price range
    • Category-wise organization with intuitive navigation
    • Cross-reference between medicines, doctors & facilities
    • Real-time search with instant results

    🚀 ENTERPRISE-GRADE IMPORT SYSTEM:
    • Bulk CSV/Excel import with 200K+ record capacity
    • Progress tracking with detailed installation logs
    • Error handling & validation with skip/update options
    • Batch processing to prevent timeout issues
    • Column mapping & data preview before import

    🔐 REGULATORY COMPLIANCE & SECURITY:
    • DGDA regulation compliance tracking
    • Controlled substance identification
    • License validity monitoring & alerts
    • Data integrity & audit trail maintenance
    • Role-based access control

    🎯 TARGET ORGANIZATIONS:
    • Healthcare institutions (hospitals, clinics, diagnostic centers)
    • Pharmaceutical companies & distributors
    • Government health departments & regulatory bodies
    • Medical professionals & practitioners
    • Research institutions & policy makers
    • Healthcare technology companies

    🖥️ USER EXPERIENCE:
    • Modern responsive interface design
    • Intuitive navigation with category-based menus
    • Advanced filtering & search capabilities
    • Export functionality for data analysis
    • Mobile-friendly design for field use

    📈 BUSINESS IMPACT:
    • Streamlined healthcare data management
    • Improved decision-making with comprehensive data
    • Enhanced regulatory compliance tracking
    • Reduced operational costs through automation
    • Better patient care through informed choices

    🏢 DEVELOPED BY:
    • Company: Dot BD Solutions Limited (DBSL)
    • Website: https://www.dotbdsolutions.com
    • Email: info@dotbdsolutions.com
    • Lead Developer: Rafiur Rahman Rafit
    • Portfolio: https://rafit.dmanfashion.com

    Transform Bangladesh's healthcare sector with BHPD — the most comprehensive
    pharmaceutical and healthcare database management system ever built.
    """,
    'author': "Dot BD Solutions Limited (DBSL)",
    'website': "https://www.dotbdsolutions.com",
    'category': 'Healthcare/Pharmacy',
    'version': '19.0.1.0.3',
    'sequence': 10,
    'depends': ['base', 'mail'],
    'images': ['static/description/banner.png'],
    'icon': 'static/description/icon.png',

    # Module metadata
    'license': 'OPL-1',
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
        'data/preinstalled_medicine_data.xml',  # Pre-installed data (optional)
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
        'views/retail_pharmacy_views.xml',
        'views/retail_pharmacy_installer_views.xml',
        'views/medical_facility_views.xml',
        'views/medical_doctor_views.xml',
        'views/medical_facility_installer_views.xml',
        'views/medical_test_views.xml',
        'views/medical_test_installer_views.xml',
        'views/doctor_installer_views.xml',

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
    'price': 249.99,
    'currency': 'USD',

    # Demo data
    'demo': [
        'demo/demo_medicine_data.xml',
    ],

    # Development status
    'development_status': 'Production/Stable',

    # Maturity level
    'maturity': 'Production/Stable',

    # Hooks
    'post_init_hook': 'post_init_hook',
}