{
    'name': "Universal Bangladesh Delivery",
    'summary': " Revolutionary Universal BD Delivery with Comprehensive Bangla Language Support | Steadfast, Pathao, RedX Integration",
    'description': """
    Universal Bangladesh Delivery - Multi-Courier Management System 🇧🇩

    Revolutionary Odoo 18 Enterprise module that transforms e-commerce delivery through the groundbreaking
    Universal Bangladesh Delivery system with comprehensive Bangla language support and intelligent
    multi-courier management.

    REVOLUTIONARY Universal Bangladesh  DELIVERY SYSTEM:
    • Single Unified Delivery Method: One delivery option for all customers instead of multiple courier methods
    • Store-Based Intelligent Pricing: Location-aware pricing (inside city, suburban, outside city)
    • Manual Consignment Control: Choose courier manually when ready to ship (no automatic creation)
    • Comprehensive Bangla Language Support: Bengali script, phonetic, and English city name recognition

    🇧🇩 ADVANCED BANGLA LANGUAGE FEATURES:
    • ✅ Bengali Script Support: ঢাকা, চট্টগ্রাম, সিলেট, খুলনা, রাজশাহী, বরিশাল
    • ✅ Phonetic Variations: daka, chittagang, silet, kulna, rajshahi, barishal
    • ✅ English Variations: Dhaka, Chittagong, Sylhet, Khulna, Rajshahi, Barisal
    • ✅ Smart Normalization: 40+ Bangladesh cities with automatic standardization
    • ✅ Intelligent Location Detection: Inside city, suburban, and outside city pricing

    🚚 FULLY INTEGRATED COURIER SERVICES:
    • 🚀 Steadfast Courier: Complete API, External Log System (30min auto-updates), Bulk Processing
    • 📱 Pathao Courier: Enhanced Pricing Logic, External Log System (1hr auto-updates), Smart Address
    • 📦 RedX Courier: Full API Integration, Area-based Delivery, Webhook Support
    • 🛡️ DGSL Fraud Checker: Phone Verification, Risk Assessment, Multi-courier Database

    💰 INTELLIGENT PRICING SYSTEM:
    • 🏙️ Inside City Pricing: Same city as store location with base rate
    • 🏘️ Suburban Pricing: Areas like Gazipur, Savar, Narayanganj around Dhaka
    • 🌆 Outside City Pricing: Different cities from store location
    • ⚖️ Weight-Based Calculations: Base price + (Extra KG × Per KG Rate)
    • 🎯 Manual Rate Configuration: Fallback pricing for custom rates

    🔄 EXTERNAL CONSIGNMENT TRACKING SYSTEM:
    • 📦 Steadfast Log Consignments: Track non-sales order consignments with Kanban workflow
    • 📱 Pathao Log Consignments: External consignment monitoring with status-based columns
    • 🎯 Auto-Update Cron Jobs: Steadfast (30min), Pathao (1hr) automatic status checking
    • 🔄 Webhook Fallback Creation: Auto-create log consignments from webhook notifications
    • 👁️ Visual Pipeline: Kanban stages for delivery status management

    🎯 UNIVERSAL DELIVERY WORKFLOW:
    1. Customer selects "Universal Bangladesh Delivery" at checkout
    2. System calculates delivery charge using store-based pricing with Bangla support
    3. Merchant receives order with NO automatic consignment creation
    4. Merchant manually creates consignment with preferred courier when ready
    5. Real-time tracking and status updates across all couriers

    🚀 ADVANCED AUTOMATION FEATURES:
    • 📊 Bulk Operations: Process 500+ orders simultaneously
    • 🔄 Real-time Tracking: Cross-courier shipment monitoring
    • 📡 Webhook Integration: Automatic status synchronization
    • 💰 COD Management: Complete Cash on Delivery tracking
    • 🛡️ Fraud Protection: Built-in phone verification and risk assessment
    • 📨 Customer Notifications: SMS/Email alerts for status updates
    • 🎯 Smart Address System: Cascading city → zone → area selection

    📱 CUSTOMER EXPERIENCE:
    • 🌟 Simple Checkout: Single "Universal Bangladesh Delivery" option
    • 🇧🇩 Language Flexibility: Type city names in Bengali, phonetic, or English
    • 💰 Accurate Pricing: Location-aware delivery charges
    • 📍 Real-time Tracking: Track orders across all couriers
    • 🔄 Return Management: Easy return request submission

    🎯 BUSINESS BENEFITS:
    • ✅ Simplified Setup: One delivery method instead of multiple courier-specific methods
    • ✅ Enhanced Customer Experience: Serve customers who type in Bengali or phonetic
    • ✅ Operational Control: Manual courier selection based on location/preference
    • ✅ Cost Optimization: Intelligent pricing based on actual store-to-customer distance
    • ✅ Unified Management: Single dashboard for all courier operations
    • ✅ Automated Updates: Real-time status synchronization across platforms

    📊 REPORTING & ANALYTICS:
    • 📈 Delivery Performance Analytics across all couriers
    • 💰 Financial summaries and COD collection reports
    • 🛡️ Fraud check analytics and risk assessment reports
    • 📦 Consignment tracking and status analytics
    • 🎯 Multi-courier comparison and performance metrics

    🔧 TECHNICAL SPECIFICATIONS:
    • 🏢 Odoo 18 Enterprise Compatible
    • 🐍 Python 3.8+ with modern API integrations
    • 🔌 REST API and JSON webhook support
    • 🗄️ PostgreSQL database with optimized queries
    • 🎨 Responsive Bootstrap CSS design
    • 🇧🇩 Advanced Bangla language processing algorithms

    🌟 REVOLUTIONARY FEATURES SUMMARY:
    This module represents a paradigm shift from traditional multi-courier complexity to a unified,
    intelligent delivery system that understands Bangladesh's linguistic diversity while providing
    merchants complete control over their delivery operations.
    """,
    'author': "Dot BD Solutions Limited",
    'website': "https://www.dotbdsolutions.com",
    'category': 'Shipping Connectors',
    'version': '19.0.1.0.0',
    'sequence': 5,
    'depends': ['stock_delivery', 'sale', 'website', 'website_sale', 'account', 'mail', 'portal'],
    'images': [
        'static/description/icon.png',
        'static/description/images/banner.png',
        'static/description/images/bannerfeature.png',
        'static/description/images/bannertwo.png',
        'static/description/images/banner_intregration_feature.png',
        'static/description/images/steadfast.jpg',
        'static/description/images/Pathao-Courier-Delivering-in-64-Districts-1024x536.jpeg',
        'static/description/images/redx.webp',
        'static/description/gifs/steadfast.gif',
        'static/description/gifs/pathao.gif',
        'static/description/gifs/redx.gif',
    ],

    'license': 'OPL-1',
    'maintainer': 'Dot BD Solutions Limited',
    'contributors': [
        'Dot BD Solutions Limited (Primary Development Team)',
        'Rafiur Rahman Rafit (Lead Developer & Technical Consultant)',
        'Claude AI Assistant (Universal BD System & Bangla Language Implementation)',
    ],

    'data': [
        # Security
        'security/ir.model.access.csv',
        'security/steadfast_security.xml',
        'security/pathao_security.xml',
        'security/redx_security.xml',
        'security/force_open_access.xml',

        # Data
        'data/steadfast_data.xml',
        'data/redx_data.xml',
        'data/sample_configuration_data.xml',
        'data/pathao_cron_jobs.xml',
        'data/courier_pricing_data.xml',
        'data/fix_redx_url.xml',

        # Universal BD & External Tracking Data
        'data/steadfast_log_cron_data.xml',
        'data/steadfast_balance_cron_data.xml',
        'data/pathao_log_cron_data.xml',
        'data/pathao_log_stage_data.xml',

        # Core Views
        'views/steadfast_configuration_views.xml',
        'views/steadfast_delivery_views.xml',
        'views/steadfast_consignment_views.xml',
        'views/steadfast_return_request_views.xml',
        'views/steadfast_pricing_views.xml',
        'views/sale_order_views.xml',

        # Universal BD Delivery Views
        'views/delivery_carrier_views.xml',
        'views/delivery_carrier_form_views.xml',

        'views/portal_tracking_templates.xml',
        'views/fraud_check_configuration_views.xml',
        'views/fraud_check_log_views.xml',
        'views/webhook_log_views.xml',

        # External Consignment Tracking Views
        'views/steadfast_delivery_status_wizard_views.xml',
        'views/steadfast_log_consignment_views.xml',
        'views/steadfast_balance_checker_views.xml',

        # Pathao Integration Views
        'views/pathao_configuration_views.xml',
        'views/pathao_consignment_views.xml',
        'views/pathao_log_consignment_views.xml',
        'views/pathao_delivery_status_wizard_views.xml',

        # Universal Pricing & Store Views
        'views/courier_pricing_views.xml',
        'views/delivery_charge_wizard_views.xml',
        'views/delivery_price_adjustment_wizard_views.xml',
        'views/delivery_cod_log_views.xml',
        'views/store_information_views.xml',

        # RedX Integration Views
        'views/redx_configuration_views.xml',
        'views/redx_consignment_views.xml',
        'views/redx_pickup_store_views.xml',
        'views/redx_tracking_views.xml',

        # Bangladesh Localization Views
        'views/partner_bangladesh_views.xml',
        'views/website_checkout_bangladesh.xml',

        # Navigation Menus (Cleaned Up)
        'views/steadfast_menu.xml',
        'views/pathao_menu.xml',
        'views/redx_menu.xml',

        # Professional Reports
        'reports/steadfast_delivery_report.xml',
        'reports/steadfast_consignment_report.xml',
        'reports/pathao_consignment_report.xml',
        'reports/redx_consignment_report.xml',

        # System Configuration Data
        'data/steadfast_provider_data.xml',
        'data/steadfast_post_install_data.xml',
        'data/user_groups_data.xml',
    ],

    'assets': {
        'web.assets_backend': [
            'dbsl_steadfast_courier/static/src/css/steadfast_backend.css',
            'dbsl_steadfast_courier/static/src/js/steadfast_tracking.js',
            'dbsl_steadfast_courier/static/src/js/pathao_sync_progress.js',
            'dbsl_steadfast_courier/static/src/js/city_autocomplete_bangladesh.js',
            'dbsl_steadfast_courier/static/src/xml/pathao_sync_progress.xml',
        ],
        'web.assets_frontend': [
            'dbsl_steadfast_courier/static/src/css/steadfast_frontend.css',
            'dbsl_steadfast_courier/static/src/js/steadfast_tracking_portal.js',
            'dbsl_steadfast_courier/static/src/js/website_city_autocomplete.js',
        ],
    },

    'external_dependencies': {
        'python': ['requests', 'json', 'rlPyCairo', 'freetype-py'],
    },

    'price': 69.99,
    'currency': 'USD',
    'live_test_url': 'https://www.dotbdsolutions.com/demo',
    'support': 'info@dotbdsolutions.com',

    'installable': True,
    'application': True,
    'auto_install': False,
    'bootstrap': True,

    'post_init_hook': '_post_install_hook',
    'uninstall_hook': '_uninstall_hook',
}