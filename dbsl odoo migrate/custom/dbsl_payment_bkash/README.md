# bKash Payment Gateway for Odoo 19

![bKash Logo](static/description/images/bkash_logo.png)

Complete integration module for bKash, Bangladesh's largest mobile financial service provider. Built specifically for Odoo 19 Enterprise with advanced payment features, webhooks, and comprehensive financial management.

## 🚀 Key Features

### Payment Processing
- **Multi-Mode Support**: Tokenized (0001), URL-based (0011), and Agreement (0000) payment modes
- **One-Click Payments**: Tokenized checkout for returning customers
- **Guest Checkout**: Quick payments without registration
- **Agreement Management**: Secure storage of customer payment preferences
- **Multi-Channel Support**: API, QR Code, USSD, Mobile App, Bank transfers

### Advanced Capabilities
- **Refund System**: Partial and full refunds (up to 10 per transaction)
- **Refund Status Tracking**: Real-time monitoring of refund requests
- **Transaction Search**: Advanced search across 11 transaction types
- **Coupon Payments**: Automatic handling of promotional transactions
- **Multi-Currency**: Primary BDT with automatic conversion support

### Webhook Integration
- **AWS SNS Integration**: Real-time payment notifications
- **Auto-Subscription**: Automatic SNS topic subscription
- **Signature Verification**: X.509 certificate-based validation
- **IPN Logging**: Complete audit trail for all transactions
- **Odoo Notifications**: Bus.bus integration for real-time alerts

### Disbursement & Payouts
- **B2C Payouts**: Direct customer payments
- **B2B Transfers**: Business-to-business merchant payouts
- **Intra-Account Transfers**: Move funds between wallets
- **Balance Queries**: Real-time wallet balance checks
- **Batch Processing**: Bulk disbursement operations

### Financial Management
- **Dual Wallet System**: Separate collection and disbursement wallets
- **Balance Tracking**: Real-time balance queries
- **Transaction History**: Comprehensive logs with search/filter
- **Reconciliation Tools**: Detailed data for accounting
- **Multi-Account Support**: Handle multiple merchants
- **Automatic Payment Tracking**: Auto-link payments to invoices and sales orders
- **Invoice Payment Links**: Send payment links for manual invoices
- **E-commerce Integration**: Seamless checkout for online orders

## 📋 Supported Transaction Types

The module supports all 11 bKash transaction channels:

| Code | Description |
|------|-------------|
| 10002294 | Payment via API |
| 10003126 | Payment via QR Code |
| 10002175 | Payment via USSD |
| 10002809 | Redeem Voucher |
| 10002264 | M2M Transfer via API |
| 10003209 | M2M Transfer via QR |
| 10002177 | M2M Transfer via USSD |
| 10003476 | Payment via Bank |
| 10003237 | BC2M - Wallet to Merchant Plus |
| 10003236 | D2BC - Distributor to Collection Wallet |
| 10004036 | DSO to Merchant Plus via API |

## 🔐 Security Features

- **JWT Token Management**: Automatic generation and refresh
- **Grant Token System**: Secure authorization lifecycle
- **AWS SNS Signature Verification**: Certificate-based validation
- **SSL/TLS Encryption**: All communications over HTTPS
- **Credential Protection**: Secure storage of API keys
- **API Key Rotation**: Update credentials without downtime

## ⚙️ Requirements

- **Odoo**: Version 19.0 Enterprise
- **Python**: 3.8 or higher
- **Python Packages**:
  - `requests >= 2.28.0`
  - `cryptography >= 41.0.0`
- **bKash Account**: Merchant account with Tokenized Checkout API access
- **SSL Certificate**: Valid certificate for production webhooks

## 📦 Installation

### Step 1: Install Module

```bash
# Copy module to custom addons directory
cp -r payment_bkash /path/to/odoo/custom_addons/

# Update Odoo apps list
python3 odoo-bin -c odoo.conf -d your_database --stop-after-init

# Install via Odoo UI
# Settings → Apps → Update Apps List → Search "bKash" → Install
```

### Step 2: Install Python Dependencies

```bash
pip install requests>=2.28.0 cryptography>=41.0.0
```

### Step 3: Configure Payment Provider

1. Go to **Settings → Payment Providers**
2. Find **bKash** and click to configure
3. Enter your credentials:
   - **Username**: Your bKash merchant username
   - **Password**: Your bKash merchant password
   - **App Key**: Your bKash app key
   - **App Secret**: Your bKash app secret
4. Set **State** to:
   - **Test Mode**: For sandbox testing
   - **Enabled**: For production
5. Configure **Callback URLs** (auto-generated):
   - Success URL: `https://yourdomain.com/payment/bkash/return`
   - Failure URL: `https://yourdomain.com/payment/bkash/return`
   - Cancel URL: `https://yourdomain.com/payment/bkash/return`
   - Webhook URL: `https://yourdomain.com/payment/bkash/webhook`

### Step 4: Configure Webhook in bKash Portal

1. Login to bKash Merchant Portal
2. Navigate to **IPN Settings**
3. Enter your webhook URL: `https://yourdomain.com/payment/bkash/webhook`
4. Select **AWS SNS** as notification method
5. Save settings

The module will automatically confirm SNS subscription when bKash sends the confirmation request.

## 🎯 Usage

### For Customers (Frontend)

1. **Select bKash** at checkout
2. **Choose Payment Mode** (if multiple modes enabled):
   - Quick Payment (0011): Full verification
   - Saved Method (0001): PIN-only for returning customers
3. **Complete Payment** in bKash interface
4. **Return to Store** after successful payment

### For Merchants (Backend)

#### Managing Transactions
- Navigate to **Accounting → bKash → Transactions**
- View all payment transactions
- Search by reference, amount, customer
- Filter by status, date, payment mode

#### Processing Refunds
- Open transaction to refund
- Click **Create Refund**
- Enter refund amount (partial or full)
- Add reason for refund
- Click **Process Refund**
- Monitor status in **Accounting → bKash → Refunds**

#### Checking Balances
- Navigate to **Accounting → bKash → Wallet Balance**
- Click **Check Balance**
- View collection and disbursement wallet balances

#### Managing IPNs
- Navigate to **Accounting → bKash → Instant Payment Notifications**
- View all webhook notifications
- Check **All IPN Logs** for complete history
- Monitor **Pending Notifications** for processing issues
- Review **Failed Notifications** for troubleshooting

#### Processing Disbursements
- Navigate to **Accounting → bKash → B2C Payouts**
- Click **Create Payout**
- Enter recipient wallet number
- Enter amount and reference
- Click **Process Payout**

#### Tracking Invoice Payments
- **Automatic Linking**: All payments auto-link to invoices and sales orders
- **E-commerce Orders**: Website purchases auto-create sales order → payment → invoice
- **Manual Invoices**: Send payment link → customer pays → auto-reconciled
- **View Tracking**:
  - From transaction: See linked invoices/orders in standard Odoo fields
  - From invoice: See "Transactions" smart button
  - From sales order: See linked payments in "Other Info" tab
- See `PAYMENT_TRACKING.md` for complete guide

## 📊 Module Structure

```
payment_bkash/
├── __init__.py
├── __manifest__.py
├── controllers/
│   ├── main.py           # Payment processing
│   └── webhook.py        # Webhook handling
├── models/
│   ├── payment_provider.py
│   ├── payment_transaction.py
│   ├── bkash_agreement.py
│   ├── bkash_refund.py
│   ├── bkash_disbursement.py
│   ├── bkash_ipn_log.py
│   └── bkash_transaction_search.py
├── views/
│   ├── payment_provider_views.xml
│   ├── payment_transaction_views.xml
│   ├── bkash_agreement_views.xml
│   ├── bkash_refund_views.xml
│   ├── bkash_disbursement_views.xml
│   ├── bkash_ipn_log_views.xml
│   └── bkash_transaction_search_views.xml
├── data/
│   ├── payment_provider_data.xml
│   ├── payment_method_data.xml
│   ├── bkash_sequence.xml
│   └── bkash_menu.xml
├── security/
│   └── ir.model.access.csv
├── static/
│   ├── src/
│   │   ├── css/
│   │   │   ├── bkash_payment.css
│   │   │   └── bkash_backend.css
│   │   └── js/
│   │       ├── bkash_payment.js
│   │       └── bkash_backend.js
│   └── description/
│       ├── icon.png
│       ├── index.html
│       └── images/
│           └── bkash_logo.png
└── bkash/
    └── sns_validator.py  # AWS SNS signature verification
├── PAYMENT_TRACKING.md     # Payment tracking guide
└── ERROR_CODES.md          # bKash error code reference
```

## 🔧 Configuration Options

### Payment Provider Settings

| Field | Description | Required |
|-------|-------------|----------|
| Username | bKash merchant username | Yes |
| Password | bKash merchant password | Yes |
| App Key | bKash application key | Yes |
| App Secret | bKash application secret | Yes |
| State | Test/Enabled | Yes |
| Payment Mode | Default payment mode (0000/0001/0011) | Yes |
| Success URL | Return URL after successful payment | Auto |
| Failure URL | Return URL after failed payment | Auto |
| Cancel URL | Return URL after cancelled payment | Auto |
| Webhook URL | IPN notification endpoint | Auto |

### Advanced Settings

- **Enable Agreements**: Allow saving payment methods
- **Enable Refunds**: Allow refund processing
- **Enable Disbursements**: Allow B2C/B2B payouts
- **Auto-Capture**: Automatically capture authorized payments
- **Debug Logging**: Enable detailed API logging

## 🐛 Troubleshooting

### Common Issues

**Issue**: Payment not redirecting to bKash
- **Solution**: Check API credentials are correct
- **Solution**: Verify base URL is accessible
- **Solution**: Check Odoo logs for API errors

**Issue**: Webhook not receiving notifications
- **Solution**: Ensure webhook URL is public and accessible
- **Solution**: Check SSL certificate is valid
- **Solution**: Verify SNS subscription is confirmed

**Issue**: Refund failing
- **Solution**: Check transaction is eligible for refund
- **Solution**: Verify refund amount doesn't exceed remaining amount
- **Solution**: Check disbursement wallet has sufficient balance

**Issue**: IPN showing as pending
- **Solution**: Check IPN log for error details
- **Solution**: Verify transaction reference exists
- **Solution**: Click "Reprocess IPN" button

### Debug Mode

Enable debug logging:
1. Go to **Settings → Technical → System Parameters**
2. Create parameter: `payment_bkash.debug = True`
3. Check Odoo logs for detailed API requests/responses

## 📞 Support

- **Developer**: Rafiur Rahman Rafit
- **Company**: Dot BD Solutions Limited
- **Email**: info@dotbdsolutions.com
- **Website**: https://www.dotbdsolutions.com

For enterprise support, custom development, or integration assistance, please contact us.

## 📄 License

LGPL-3.0 - See LICENSE file for details

## 🙏 Credits

Developed by **Dot BD Solutions Limited** for the Odoo community.

bKash is a registered trademark of bKash Limited, Bangladesh.

---

**Version**: 19.0.1.3  
**Last Updated**: October 2025  
**Compatible with**: Odoo 19.0 Enterprise
