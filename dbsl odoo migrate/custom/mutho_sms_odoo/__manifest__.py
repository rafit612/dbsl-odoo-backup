# -*- coding: utf-8 -*-
{
    'name': "MuthoSMS Integration for Odoo",
    'summary': "Complete MuthoSMS API integration for sending SMS notifications and marketing campaigns",
    'description': """
    MuthoSMS Integration for Odoo
    ===============================

    A comprehensive SMS integration module that provides seamless MuthoSMS API connectivity
    for Odoo applications. This module enables businesses to send SMS notifications, marketing
    campaigns, and automated communications directly from their Odoo system.

    🌟 Key Features:
    ================

    📱 SMS Service Management:
    • Complete MuthoSMS API integration with JWT token authentication
    • Single SMS and Bulk SMS API support
    • Real-time SMS cost calculation (GSM-7/Unicode encoding detection)
    • Account balance monitoring with low balance warnings
    • SMS masking support for branded communications
    • Comprehensive SMS statistics and analytics

    📋 SMS Templates & Automation:
    • Flexible SMS template system with variable replacement
    • Pre-defined templates for common business scenarios
    • Support for both English and Bangla (Unicode) messages
    • Template variables for dynamic content generation

    🔗 CRM Integration:
    • Direct SMS sending from CRM opportunities/leads
    • SMS wizard with message preview and cost estimation
    • Automatic SMS logging in CRM chatter/timeline
    • Template selection for professional communications

    📊 Monitoring & Analytics:
    • Detailed SMS logs with delivery status
    • Cost tracking and spending analytics
    • Success/failure rate monitoring
    • API response logging for troubleshooting
    • Real-time balance updates

    🔧 Advanced Features:
    • Automatic mobile number formatting for Bangladesh
    • Multi-segment SMS handling with accurate cost calculation
    • IP whitelisting support and validation tools
    • Bulk SMS campaign management
    • Test SMS functionality with detailed error reporting

    💼 Business Benefits:
    ====================
    • Reduce manual communication efforts
    • Improve customer engagement through automated SMS
    • Professional branded SMS communications
    • Cost-effective bulk messaging for marketing campaigns
    • Real-time delivery tracking and analytics
    • Seamless integration with existing Odoo workflows

    🛠️ Technical Specifications:
    ============================
    • Built for Odoo 17.0
    • RESTful API integration with MuthoSMS
    • Secure JWT token authentication
    • Real-time balance and delivery tracking
    • Comprehensive error handling and logging
    • Mobile-responsive interface design

    Perfect for businesses looking to enhance their customer communication
    strategy with reliable, cost-effective SMS messaging capabilities.
    """,
    'author': "Dot BD Solutions Limited",
    'company': "Dot BD Solutions Limited",
    'website': "https://www.dotbdsolutions.com",
    'category': 'Marketing/SMS',
    'version': '17.0.1.0.0',
    'sequence': 10,
    'depends': ['base', 'mail', 'sms'],
    'images': ['static/description/icon.png',
                'static/description/2.jpg',
                'static/description/3.jpg',
                'static/description/4.jpg',
                'static/description/5.jpg',
                'static/description/6.jpg',
                'static/screenshots/7.png',
                'static/screenshots/8.png',
                'static/screenshots/9.png',
                'static/screenshots/10.png',
                'static/screenshots/11.png',
                'static/screenshots/12.png',
                'static/screenshots/13.png',
                'static/screenshots/14.png',
                'static/screenshots/15.png',
                'static/screenshots/16.png',
                'static/screenshots/17.png',
                'static/screenshots/18.png',
                'static/screenshots/19.png',
                'static/screenshots/20.png',
                'static/screenshots/21.png',
                'static/screenshots/22.png',
                'static/screenshots/23.png',
               'static/description/banner.png'],

    # Module metadata
    'license': 'LGPL-3',
    'maintainer': 'Your Company',
    'support': 'support@yourcompany.com',

    # Installation and compatibility
    'installable': True,
    'application': True,
    'auto_install': False,
    'external_dependencies': {
        'python': ['requests', 'phonenumbers'],
    },

    'data': [
        # Security
        'security/mutho_sms_groups.xml',
        'security/ir.model.access.csv',

        # Data
        'data/mutho_sms_data.xml',

        # Views
        'views/mutho_sms_views.xml',
        'views/sms_send_wizard_views.xml',

        # Menu
        'views/mutho_sms_menu.xml',

        # Note: Template data removed - Use Odoo's built-in sms.template instead
    ],

    # Additional metadata for better discoverability
    'keywords': [
        'sms', 'mutho', 'muthosms', 'messaging', 'communication', 'marketing', 'crm',
        'notification', 'automation', 'bangladesh', 'bulk sms', 'api integration','sms api','sms api bd','bd sms','sms bd','SMS Sender for Bangladesh','SMS Bangladesh','Bangladesh SMS','Bangladesh SMS gateway'
    ],

    # Price and currency (if commercial)
    'price': 0.00,
    'currency': 'USD',

    # Demo data
    'demo': [],

    # Development status
    'development_status': 'Production/Stable',

    # Maturity level
    'maturity': 'Production/Stable',
}