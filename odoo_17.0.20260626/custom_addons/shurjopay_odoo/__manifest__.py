{
    'name': "shurjoPay Payment Gateway by DBSL",
    'version': '17.0.1.0.0',
    'category': 'Accounting/Payment Providers',
    'sequence': 357,
    'summary': "Complete shurjoPay Payment Integration - Bangladesh's Trusted Payment Gateway",
    'description': """
shurjoPay Payment Gateway - Complete Integration for Odoo 17
=============================================================

Full-featured integration with shurjoPay, one of Bangladesh's most trusted payment gateway providers,
offering secure and reliable payment solutions for e-commerce and business operations.

🎯 Core Payment Features
------------------------
* **Secure Checkout**: PCI DSS compliant payment processing with bank-grade security
* **Multi-Payment Methods**: Card payments, mobile banking (bKash, Nagad, Rocket), and internet banking
* **Real-time Processing**: Instant payment confirmation and verification
* **Guest Checkout**: Quick payments without customer registration required
* **Multi-Currency Support**: BDT primary with automatic currency conversion

💳 Payment Capabilities
-----------------------
* **Card Payments**: Visa, MasterCard, American Express support
* **Mobile Banking**: bKash, Nagad, Rocket, Upay, and other MFS providers
* **Internet Banking**: Direct bank account payments from major Bangladesh banks
* **Transaction Verification**: Real-time transaction status verification via API
* **Payment Tracking**: Complete transaction history with detailed logs

🔔 Webhook & Notifications
--------------------------
* **IPN (Instant Payment Notification)**: Real-time payment status updates
* **Automatic Reconciliation**: Auto-match payments with orders and invoices
* **IPN Logging**: Complete audit trail of all payment notifications
* **Status Tracking**: Track payment lifecycle from initiation to completion
* **Error Handling**: Comprehensive error logging and recovery mechanisms

📊 Financial Management
-----------------------
* **Transaction Search**: Advanced search with multiple filter options
* **Payment Reports**: Detailed transaction reports for reconciliation
* **Refund Support**: Process refunds through shurjoPay dashboard
* **Settlement Tracking**: Monitor payment settlements and clearances
* **Multi-Merchant Support**: Handle multiple shurjoPay merchant accounts

🔐 Security Features
--------------------
* **Token-based Authentication**: Secure API token management with auto-refresh
* **SSL/TLS Encryption**: All communications over HTTPS
* **Signature Verification**: Validate payment authenticity
* **Credential Protection**: Encrypted storage of merchant credentials
* **Fraud Prevention**: Integration with shurjoPay's fraud detection system

🎨 User Interface
-----------------
* **Branded Checkout**: shurjoPay-themed payment forms with official branding
* **Responsive Design**: Mobile-first design for seamless payment experience
* **Loading States**: Professional animations during payment processing
* **Error Messages**: User-friendly error handling in English and Bengali
* **Payment Status Page**: Clear payment confirmation and failure messages

📱 Technical Integration
-----------------------
* **Odoo 17 Enterprise Compatible**: Built for Odoo 17.0
* **RESTful API Client**: Full implementation of shurjoPay Checkout API v2
* **Webhook Controller**: HTTP endpoints for receiving payment callbacks
* **Database Models**: Comprehensive payment data management
* **Menu Integration**: Organized menu structure under Accounting/Invoicing
* **Automated Token Refresh**: Background token management

🔧 Administration Tools
----------------------
* **Payment Provider Settings**: Easy configuration in Odoo Settings
* **Test/Production Modes**: Separate sandbox and live environments
* **Debug Logging**: Comprehensive logging for troubleshooting
* **Transaction Management**: View and manage all shurjoPay transactions
* **Verification Tools**: Manual transaction verification capability
* **Bulk Export**: Export transaction data for external analysis

📋 Transaction Management
-------------------------
* **Transaction List**: View all shurjoPay transactions in one place
* **Search & Filter**: Advanced filtering by status, date, amount, customer
* **Transaction Details**: Complete payment information including:
  - shurjoPay Order ID and SP Order ID
  - Transaction status and bank status
  - Payment method (card type, mobile banking)
  - Bank transaction ID
  - Customer information
  - Transaction timestamps
* **Manual Verification**: Verify transaction status directly from Odoo

📦 Module Structure
-------------------
* 4 Models: payment.provider, payment.transaction, shurjopay.ipn.log, shurjopay.transaction.search
* 4 Views: Provider settings, transaction management, transaction search, IPN logs
* 1 Controller: Payment processing with success/fail/cancel callbacks
* 4 Data Files: Provider, payment method, sequences, menus
* 2 Templates: Payment form and redirect templates

⚙️ Requirements
---------------
* Odoo 17.0 Enterprise or Community
* Python 3.8+
* shurjoPay Merchant Account with API credentials
* Valid SSL certificate for production webhooks
* Python package: requests>=2.28.0

🚀 Installation
--------------
1. Place module in custom_addons directory
2. Update Apps List in Odoo
3. Install "shurjoPay Payment Gateway by DBSL"
4. Configure credentials in Settings → Payment Providers → shurjoPay
5. Set callback URLs in shurjoPay merchant portal
6. Test in sandbox mode before going live

📞 Support & Contact
-------------------
Author: Dot BD Solutions Limited
Developer: Rafiur Rahman Rafit
Email: info@dotbdsolutions.com
Website: https://www.dotbdsolutions.com
Support: Enterprise support available
Documentation: Complete API integration guide included

⚠️ Important Notes
------------------
* Test thoroughly in sandbox environment before production
* Ensure callback URLs are accessible from internet
* Keep API credentials secure
* Monitor IPN logs for payment reconciliation
* Regular token refresh is handled automatically

📄 License
----------
OPL-1 - Odoo Proprietary License v1.0
    """,
    'author': 'Dot BD Solutions Limited',
    'maintainer': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'support': 'info@dotbdsolutions.com',
    'tags': [
        'payment',
        'gateway',
        'shurjopay',
        'bangladesh',
        'bkash',
        'nagad',
        'rocket',
        'upay',
        'mobile banking',
        'online payment',
        'payment provider',
        'e-commerce',
        'checkout',
        'card payment',
        'internet banking',
        'emi',
        'invoice payment',
        'secure payment',
        'payment integration',
        'bangladeshi payment',
    ],
    'depends': ['payment', 'account_payment', 'sale'],
    'external_dependencies': {
        'python': ['requests'],
    },
    'data': [
        # Security
        'security/ir.model.access.csv',

        # Data files - Sequences first
        'data/shurjopay_sequence.xml',

        # Templates MUST come before data that references them
        'templates/payment_shurjopay_templates.xml',

        # Then provider and method data
        'data/payment_provider_data.xml',
        'data/payment_method_data.xml',
        'data/payment_provider_method_link.xml',

        # Views - Menu must be defined before views that reference it
        'views/shurjopay_transaction_search_views.xml',  # Contains menu_shurjopay_root definition
        'views/payment_provider_views.xml',
        'views/payment_transaction_views.xml',
        'views/shurjopay_ipn_log_views.xml',
        'views/account_move_views.xml',
        'views/sale_order_views.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'shurjopay_odoo/static/src/css/shurjopay_payment.css',
            'shurjopay_odoo/static/src/js/shurjopay_payment.js',
        ],
    },
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/2.png',
        'static/description/3.png',
        'static/description/4.png',
        'static/description/5.png',
        'static/description/6.png',
        'static/description/7.png',
        'static/description/8.png',
        'static/description/9.png',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'license': 'OPL-1',
    'price': 29,
    'currency': 'USD',
}