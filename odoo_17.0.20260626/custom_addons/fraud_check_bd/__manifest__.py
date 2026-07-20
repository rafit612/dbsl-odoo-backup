{
    'name': "Bangladesh Courier Fraud Checker",
    'version': '17.0.1.0.0',
    'category': 'Sales',
    'summary': "Check customer COD fraud risk via FraudChecker.link or BD Courier before confirming orders",
    'description': """
Bangladesh Courier Fraud Checker
=================================

Checks a customer's delivery/cancellation history across Bangladeshi courier services
(Pathao, Steadfast, RedX, PaperFly, CarryBee, ParcelDex...) before confirming a Cash on
Delivery order, using one of two third-party services:

* FraudChecker.link (fraudchecker.link)
* BD Courier (app.courier.com.bd)

Features
--------
* Cash on Delivery is enabled automatically for every company/website on install/upgrade
* Automatic fraud check on order confirmation when paid via a Cash on Delivery method
* Manual "Check Fraud Status" button on quotations/orders at any time
* Smart button + chatter logging of the customer's delivery/cancellation history
* Dedicated "Fraud Check" menu with full history and filters
* Per-company and per-website provider/API key configuration
* Clear warnings when the API key is invalid or the plan's call limit is exceeded

This module only retrieves the fraud check provider's response and never blocks order
confirmation; the result is informational so staff can decide whether to call the
customer before dispatching a COD shipment.

Credits
-------
This module is a client integration for two independent third-party services. All
fraud-check data, plans, and API access are provided by them, not by this module's
author:

* FraudChecker.link - https://fraudchecker.link
* BD Courier - https://app.courier.com.bd

A valid account and API key with one of these providers is required to use this module.
    """,
    'author': 'Dot BD Solutions Limited',
    'depends': ['sale_management', 'payment', 'payment_custom', 'website'],
    'external_dependencies': {
        'python': ['requests'],
    },
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'data/ir_sequence_data.xml',
        'views/fraud_check_record_views.xml',
        'views/sale_order_views.xml',
        'views/payment_provider_views.xml',
        'views/res_config_settings_views.xml',
        'views/website_views.xml',
    ],
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
    'license': 'OPL-1',
    'price': 9.99,
    'currency': 'USD',
}
