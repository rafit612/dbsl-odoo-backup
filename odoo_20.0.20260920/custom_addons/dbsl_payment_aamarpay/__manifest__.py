{
    'name': "aamarPay by DBSL",
    'version': '20.0.1.0',
    'category': 'Accounting/Payment Providers',
    'sequence': 356,
    'summary': "aamarPay Payment Gateway - Bangladesh's Leading Payment Solution",
    'description': """
aamarPay Payment Gateway Integration for Odoo
==============================================

This module integrates aamarPay, one of Bangladesh's leading payment gateway providers,
with Odoo's payment system, offering comprehensive payment solutions including:

Features:
---------
* **Secure Payments**: PCI DSS compliant payment processing
* **Multi-Currency Support**: Accept payments in BDT, USD, and other currencies
* **Multiple Payment Methods**: Card payments, mobile banking, and internet banking
* **Real-time Processing**: Instant payment confirmation
* **Refund Management**: Easy refund processing through the gateway
* **Test & Live Mode**: Sandbox environment for testing

Payment Methods Supported:
--------------------------
* Credit/Debit Cards (Visa, MasterCard, Amex)
* Mobile Banking (bKash, Nagad, Rocket, etc.)
* Internet Banking
* Digital Wallets

Security:
---------
* Secure signature-based authentication
* HTTPS/SSL encryption
* PCI DSS compliance
* Fraud detection and prevention

Requirements:
------------
* aamarPay merchant account
* Store ID and Signature Key from aamarPay
* Valid SSL certificate for production

Author: Dot BD Solutions Limited
Support: info@dotbdsolutions.com
    """,
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'support': 'info@dotbdsolutions.com',
    'depends': ['payment', 'account'],
    'external_dependencies': {
        'python': ['requests'],
    },
    'data': [
        # Security

        # Templates must be loaded first
        'views/payment_aamarpay_templates.xml',

        # Data files
        'data/aamarpay_sequence.xml',
        'data/payment_provider_data.xml',
        'data/payment_method_data.xml',

        # Views
        'views/payment_provider_views.xml',
        'views/payment_transaction_views.xml',
        'views/aamarpay_transaction_search_views.xml',
        'views/aamarpay_ipn_log_views.xml',
        'security/ir.access.csv',
    ],
    'assets': {
        'web.assets_frontend': [
            'dbsl_payment_aamarpay/static/src/css/aamarpay_payment.css',
            'dbsl_payment_aamarpay/static/src/js/aamarpay_payment.js',
        ],
    },
    'images': ['static/description/banner.png', 'static/description/icon.png'],
    'installable': True,
    'auto_install': False,
    'application': False,
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'license': 'OPL-1',
    'price': 10,
    'currency': 'USD',
}
