{
    'name': "bKash Payment Gateway by DBSL",
    'version': '18.0.1.1',
    'category': 'Accounting/Payment Providers',
    'sequence': 355,
    'summary': "Complete bKash Payment Integration - Bangladesh's #1 Mobile Financial Service",
    'description': """
bKash Payment Gateway - Complete Integration for Odoo 19
=========================================================

Full-featured integration with bKash, Bangladesh's largest mobile financial service provider,
offering enterprise-grade payment solutions with advanced features for e-commerce and business operations.

🎯 Core Payment Features
------------------------
* **Multi-Mode Payment Support**: Tokenized (0001), URL-based (0011), and Agreement (0000) modes
* **Tokenized Checkout**: One-click payments for returning customers with saved payment methods
* **Agreement Management**: Secure storage and management of customer payment agreements
* **Guest Checkout**: Quick payments without customer registration
* **Multi-Currency Support**: BDT primary with automatic currency conversion

💳 Advanced Payment Capabilities
--------------------------------
* **Refund System**: Partial and full refunds with support for up to 10 refunds per transaction
* **Refund Status Tracking**: Real-time status monitoring for refund requests
* **Transaction Search**: Advanced search with 11 transaction type filters
* **Multi-Channel Payments**: API, QR, USSD, Mobile App, Bank, and B2B channels
* **Coupon Payment Handling**: Automatic processing of promotional and coupon-based payments

🔔 Webhook & Notifications
--------------------------
* **AWS SNS Integration**: Real-time payment notifications via Amazon SNS
* **Automatic Subscription**: Auto-confirm SNS subscription for webhook endpoints
* **IPN Logging**: Complete audit trail with all 11 transaction types
* **Odoo In-App Notifications**: Bus.bus integration for real-time payment alerts
* **Signature Verification**: Cryptographic validation of webhook authenticity using X.509 certificates

💰 Disbursement & Payouts
-------------------------
* **B2C Payouts**: Direct customer payments with wallet validation
* **B2B Transfers**: Business-to-business merchant payouts
* **Intra-Account Transfers**: Move funds between collection and disbursement wallets
* **Organization Balance Queries**: Real-time balance checks for target organizations
* **Batch Processing**: Support for bulk disbursement operations

📊 Financial Management
-----------------------
* **Wallet Balance Management**: Separate tracking for collection and disbursement wallets
* **Real-time Balance Queries**: Check balances across both wallet types
* **Transaction History**: Complete transaction logs with search and filtering
* **Reconciliation Support**: Detailed transaction data for accounting reconciliation
* **Multi-Wallet Support**: Handle multiple bKash merchant accounts

🔐 Security Features
--------------------
* **JWT Token Management**: Automatic token generation and refresh
* **Grant Token System**: Secure authorization with automatic token lifecycle management
* **AWS SNS Signature Verification**: Certificate-based webhook validation
* **SSL/TLS Encryption**: All API communications over HTTPS
* **Credential Protection**: Secure storage of merchant credentials
* **API Key Rotation**: Support for credential updates without downtime

🎨 User Interface
-----------------
* **Branded Checkout**: bKash-themed payment forms with official branding
* **Responsive Design**: Mobile-first design for all payment interfaces
* **Loading States**: Professional loading animations during payment processing
* **Error Handling**: User-friendly error messages in English and Bengali
* **Payment Method Selection**: Clean interface for choosing payment modes
* **Dark Mode Support**: Automatic theme adaptation

📱 Technical Integration
-----------------------
* **Odoo 19 Enterprise Compatible**: Built for latest Odoo version
* **RESTful API Client**: Full implementation of bKash Tokenized Checkout API
* **Webhook Controller**: HTTP endpoint for receiving payment notifications
* **Database Models**: 7+ models for comprehensive payment data management
* **Menu Integration**: Organized menu structure under Accounting/Invoicing
* **Scheduled Actions**: Automated token refresh and status updates

🔧 Administration Tools
----------------------
* **Payment Provider Settings**: Easy configuration in Odoo Settings
* **Test/Production Modes**: Separate sandbox and live environments
* **Debug Logging**: Comprehensive logging for troubleshooting
* **Status Indicators**: Visual indicators for payment and refund statuses
* **Bulk Operations**: Mass actions for transaction management
* **CSV/Excel Export**: Export transaction data for external analysis

📋 IPN Management (Instant Payment Notification)
------------------------------------------------
* **11 Transaction Types**: Complete support for all bKash transaction channels
  - Payment via API (10002294)
  - Payment via QR (10003126)
  - Payment via USSD (10002175)
  - Redeem Voucher (10002809)
  - M2M Transfer via API (10002264)
  - M2M Transfer via QR (10003209)
  - M2M Transfer via USSD (10002177)
  - Payment via Bank (10003476)
  - BC2M - Wallet to Merchant Plus (10003237)
  - D2BC - Distributor to Collection Wallet (10003236)
  - DSO to Merchant Plus via API (10004036)

* **IPN Features**:
  - Readonly audit logs (no manual editing)
  - Automatic transaction linking
  - Failed IPN reprocessing
  - Kanban, List, Pivot, and Graph views
  - Advanced search and filtering

🎯 Supported Transaction Types
------------------------------
* Standard Payments (Sale, Refund)
* Agreement-based Payments
* Tokenized Transactions
* QR Code Payments
* USSD Payments
* Mobile App Payments
* Bank Transfers
* B2B Collections
* Distributor Payments

📦 Module Structure
-------------------
* 7 Models: payment.provider, payment.transaction, bkash.agreement, bkash.refund,
  bkash.disbursement, bkash.ipn.log, bkash.transaction.search
* 11 Views: Provider settings, transaction management, agreements, refunds,
  disbursements, IPN logs, wallet balance, B2B payouts, intra-transfers
* 2 Controllers: Payment processing, webhook handling
* 4 Data Files: Provider, payment method, sequences, menus
* AWS SNS Validator: Cryptographic signature verification

⚙️ Requirements
---------------
* Odoo 19.0 Enterprise
* Python 3.8+
* bKash Merchant Account with Tokenized Checkout API access
* Valid SSL certificate for production webhooks
* Python packages: requests>=2.28.0, cryptography>=41.0.0

🚀 Installation
--------------
1. Place module in custom_addons directory
2. Update Apps List in Odoo
3. Install "bKash Payment Gateway by DBSL"
4. Configure credentials in Settings → Payment Providers → bKash
5. Set up webhook URL in bKash merchant portal

📞 Support & Contact
-------------------
Author: Dot BD Solutions Limited
Developer: Rafiur Rahman Rafit
Email: info@dotbdsolutions.com
Website: https://www.dotbdsolutions.com
Documentation: Full API documentation included
Support: Enterprise support available

⚠️ Important Notes
------------------
* Test thoroughly in sandbox environment before going live
* Ensure webhook URL is accessible from internet
* Keep API credentials secure and rotated regularly
* Monitor IPN logs for payment reconciliation
* Review disbursement requests before approval

📄 License
----------
LGPL-3.0 - See LICENSE file for details
    """,
    'author': 'Dot BD Solutions Limited',
    'maintainer': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'support': 'info@dotbdsolutions.com',
    'depends': ['payment', 'account'],
    'external_dependencies': {
        'python': ['requests', 'cryptography'],
    },
    'data': [
        # Security
        'security/ir.model.access.csv',

        # Templates must be loaded first
        'views/payment_bkash_templates.xml',

        # Data files - Provider must be loaded before method
        'data/payment_provider_data.xml',
        'data/payment_method_data.xml',
        'data/enable_multi_currency.xml',
        'data/bkash_sequence.xml',

        # Other Views - Order matters: actions must be defined before they're referenced
        # Transaction search views must be loaded FIRST as it defines the root menu
        'views/bkash_transaction_search_views.xml',
        'views/bkash_agreement_views.xml',
        'views/bkash_refund_views.xml',
        'views/bkash_disbursement_views.xml',
        'views/bkash_intra_transfer_views.xml',
        'views/bkash_b2b_payout_views.xml',
        'views/bkash_ipn_log_views.xml',
        'views/bkash_wallet_balance_views.xml',
        'views/payment_provider_views.xml',
        'views/payment_transaction_views.xml',

        # Menu must be loaded AFTER views since it references actions defined in views
        'data/bkash_menu.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dbsl_payment_bkash/static/src/css/bkash_payment.css',
            'dbsl_payment_bkash/static/src/js/bkash_payment.js',
        ],
        'web.assets_backend': [
            'dbsl_payment_bkash/static/src/css/bkash_backend.css',
            'dbsl_payment_bkash/static/src/js/bkash_backend.js',
        ],
    },
    'images': [
        'static/description/images/bkash_with_odoo.png',
        'static/description/images/img.png',
        'static/description/icon.png',
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'license': 'OPL-1',
    'price': 89.00,
    'currency': 'USD',
}