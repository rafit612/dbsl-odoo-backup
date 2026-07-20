==========================
shurjoPay Payment Gateway by DBSL
==========================

Accept Payments Seamlessly with Bangladesh's Trusted Payment Gateway
=====================================================================

shurjoPay is Bangladesh's most reliable payment gateway, enabling businesses to accept online payments
securely and efficiently. This module brings complete shurjoPay integration to your Odoo system,
making it easy to accept payments from customers across Bangladesh.


Why Choose shurjoPay?
=====================

**Trusted Banking Partnerships**
  shurjoPay maintains trusted affiliations with 30+ renowned Bangladesh banks including
  Dutch-Bangla Bank, Eastern Bank, Islami Bank Bangladesh, Prime Bank, and Standard Chartered,
  ensuring reliable and secure payment processing.

**Multiple Payment Options**
  Accept payments through various methods your customers already use:

  * Mobile Financial Services: bKash, Nagad, Rocket, Upay
  * Credit & Debit Cards: Visa, MasterCard, American Express
  * Internet Banking: Direct bank transfers from major Bangladesh banks
  * EMI Options: Available through 30+ partner banks

**Secure & Compliant**
  Bank-grade security ensures your customers' payment information is always protected.
  shurjoPay does not handle credit card information directly - only banks have access
  to sensitive card numbers, ensuring maximum security.

**Local & International Payments**
  Accept payments from both local and international customers. Support for multiple
  currencies allows your customers to pay in their preferred currency.

**Flexible Fund Management**
  Payments can be withdrawn weekly after verification. No separate merchant bank account
  required - funds transfer directly to your existing business or personal account.


What You Get
============

Complete Payment Solution
--------------------------

This module provides everything you need to accept payments in Bangladesh:

* **Easy Checkout**: Customers can pay quickly using their preferred payment method
* **Real-time Updates**: Know instantly when payments are received
* **Automatic Processing**: Payments are automatically matched with orders and invoices
* **Guest Payments**: Customers can pay without creating an account

Professional Management
-----------------------

Manage all your payments from one place:

* **Transaction Dashboard**: View all your shurjoPay transactions at a glance
* **Payment History**: Complete records of every transaction with detailed information
* **Search & Filter**: Find any transaction quickly using powerful search tools
* **Transaction Verification**: Verify payment status directly from Odoo

Peace of Mind
-------------

* **Automatic Notifications**: Get instant alerts when payments are received
* **Complete Audit Trail**: Every payment is logged for your records
* **Error Handling**: Clear error messages help resolve issues quickly
* **Test Mode**: Try everything in sandbox mode before going live


Getting Started
===============

Installation
------------

1. Install the "shurjoPay Payment Gateway" module from Odoo Apps
2. The module will be ready to configure

Setup (Simple 5-Step Process)
------------------------------

**Step 1: Get Your shurjoPay Account**
  Sign up for a shurjoPay merchant account at https://shurjopay.com.bd
  You'll receive your merchant credentials (username, password, and key prefix)

**Step 2: Configure in Odoo**
  Go to: **Accounting → Configuration → Payment Providers**

  Open **shurjoPay** and enter your credentials:

  * Merchant Username
  * Merchant Password
  * Merchant Key Prefix

**Step 3: Test Your Connection**
  Click the **"Test Connection"** button to verify your credentials are working correctly

**Step 4: Configure Webhooks (Optional but Recommended)**
  In your shurjoPay merchant dashboard, add this webhook URL:

  ``https://yourdomain.com/payment/shurjopay/ipn``

  This enables automatic payment notifications

**Step 5: Go Live**
  Once you've tested payments in Test mode, change the status to **"Enabled"** to start
  accepting real payments


How It Works
============

For Your Customers
------------------

The payment process is simple and familiar:

1. **Select Payment Method**: Customer chooses shurjoPay at checkout
2. **Choose Payment Option**: Customer selects their preferred payment method (bKash, card, etc.)
3. **Complete Payment**: Customer completes payment on the secure shurjoPay page
4. **Instant Confirmation**: Customer is returned to your store with payment confirmation

For You (Business Owner)
------------------------

Everything happens automatically:

1. **Payment Received**: You're notified instantly when a payment is received
2. **Order Updated**: The order or invoice is automatically marked as paid
3. **Records Kept**: Complete transaction details are saved in your system
4. **Ready to Ship**: You can fulfill the order immediately

For Administrators
------------------

Manage everything from Odoo:

* **View All Transactions**: Accounting → Payments → Transactions
* **Search Transactions**: Accounting → shurjoPay → Search Transactions
* **View Payment Logs**: Accounting → shurjoPay → IPN Notifications
* **Verify Payments**: Use the "Verify with shurjoPay" button to confirm any transaction

**About the "Verify with shurjoPay" button**
  On any shurjoPay transaction's form, this button (restricted to Accounting Managers) calls
  shurjoPay's *Verify Payment Transaction* API directly, re-fetching the transaction's true
  status from shurjoPay's servers and updating the local record (state, bank status, payment
  method, etc.) accordingly.

  In normal operation you won't need it - successful payments already get auto-verified via
  the success-redirect callback and the IPN webhook. It exists as a manual fallback for when
  that automatic flow doesn't complete as expected, for example:

  * A customer says they paid, but the order is stuck in *Pending*/*Authorized* (the
    success-redirect or IPN webhook never reached your server - network issue, IPN URL not
    configured in your shurjoPay merchant dashboard, etc.)
  * Manual reconciliation or troubleshooting before relying on a transaction's status
  * A general safety net against the automatic callback flow silently failing

  Clicking it on an already-confirmed transaction is harmless - it just re-confirms the same
  status.


Key Features
============

Payment Capabilities
--------------------

* Accept all major payment methods in Bangladesh
* Support for BDT (Bangladeshi Taka) currency
* Guest checkout for faster payments
* Automatic currency handling
* Secure payment processing

Management Tools
----------------

* Complete transaction history
* Advanced search and filtering
* Manual transaction verification
* Payment status tracking
* Comprehensive reporting

Automation
----------

* Instant payment notifications (IPN)
* Automatic order/invoice updates
* Auto-reconciliation of payments
* Real-time status synchronization
* Error notifications

Security
--------

* PCI DSS compliant payment processing
* Secure token-based authentication
* SSL/TLS encryption for all communications
* Payment authenticity verification
* Protected credential storage


Supported Payment Methods
==========================

Mobile Financial Services (MFS)
--------------------------------
* bKash - Bangladesh's most popular mobile wallet
* Nagad - Government-backed mobile payment service
* Rocket - Dutch-Bangla Bank mobile banking
* Upay - UCB's mobile financial service

Cards
-----
* Visa (Credit & Debit)
* MasterCard (Credit & Debit)
* American Express
* All major Bangladesh bank cards

Internet Banking
----------------
* Direct bank transfers
* All major Bangladesh banks supported

EMI (Easy Monthly Installment)
-------------------------------
* Available through 30+ partner banks
* Includes Dutch-Bangla Bank, Eastern Bank, Islami Bank Bangladesh, Prime Bank, Standard Chartered, and more
* Convenient payment plans for customers

International Payments
----------------------
* Accept payments from international customers
* Multi-currency support
* Receive international payments (as per Bangladesh Bank regulations)


What Customers See
==================

Your customers will have a smooth, professional payment experience:

1. **Branded Payment Page**: Professional shurjoPay payment interface
2. **Multiple Options**: Choice of payment methods they already use
3. **Secure Process**: Clear security indicators throughout
4. **Mobile Friendly**: Works perfectly on phones and tablets
5. **Quick Payment**: Fast, streamlined payment process
6. **Clear Confirmation**: Immediate payment confirmation


Support & Help
==============

Need Assistance?
----------------

**Developer**: Dot BD Solutions Limited

**Contact Us**:
  * Email: info@dotbdsolutions.com
  * Website: https://www.dotbdsolutions.com

**For shurjoPay Account Support**:
  * Visit: https://shurjopay.com.bd
  * Contact shurjoPay customer support for merchant account issues


Frequently Asked Questions
===========================

**Q: Do I need a shurjoPay merchant account?**
  Yes, you need to sign up for a merchant account at shurjopay.com.bd

**Q: What currencies are supported?**
  The module supports BDT (Bangladeshi Taka) as the primary currency, with multi-currency support
  for international payments as per shurjoPay's capabilities.

**Q: Can I test before going live?**
  Yes! Use Test mode to try everything with sandbox credentials before accepting real payments.

**Q: Are there transaction fees?**
  shurjoPay charges transaction fees per their merchant agreement. Contact shurjoPay for current rates.

**Q: How long does setup take?**
  Once you have your merchant credentials, setup takes about 5-10 minutes.

**Q: What if a payment fails?**
  Failed payments are logged with error details. Customers can retry, and you can verify status in Odoo.

**Q: Can customers pay without an account?**
  Yes! Guest checkout is fully supported.

**Q: When can I withdraw funds?**
  Payments can be withdrawn weekly after verification, as per shurjoPay's withdrawal schedule.

**Q: Do I need a separate merchant bank account?**
  No! Funds transfer directly to your existing business or personal bank account after verification.

**Q: Can I accept international payments?**
  Yes! shurjoPay supports receiving international payments as per Bangladesh Bank regulations.


About This Module
=================

**Version**: 18.0.1.0

**Category**: Accounting / Payment Providers

**License**: OPL-1 (Odoo Proprietary License v1.0)

**Author**: Dot BD Solutions Limited

**Developed By**: Rafiur Rahman Rafit

**Compatible With**: Odoo 18.0 Enterprise & Community


Changelog
=========

Version 18.0.1.0 (Initial Release)
-----------------------------------

* Complete shurjoPay payment gateway integration
* Support for all shurjoPay payment methods
* Real-time payment notifications (IPN)
* Transaction search and verification tools
* Comprehensive logging and audit trail
* Test and production mode support
* Automatic payment reconciliation
* Professional payment interface