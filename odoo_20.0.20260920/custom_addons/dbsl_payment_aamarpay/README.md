# aamarPay Payment Gateway for Odoo 19

## 🚀 **Complete aamarPay Integration Module**

This comprehensive Odoo module integrates aamarPay, Bangladesh's trusted payment gateway provider, with Odoo's payment system. Built following Odoo's payment provider patterns and aamarPay's API specifications.

---

## 📋 **Table of Contents**

- [Features](#features)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [API Documentation](#api-documentation)
- [Troubleshooting](#troubleshooting)
- [Support](#support)

---

## ⭐ **Features**

### **Core Payment Features**
- ✅ **Secure Payment Processing**: PCI DSS compliant payment gateway
- ✅ **Real-time Processing**: Instant payment confirmation
- ✅ **Multi-Currency Support**: Accept payments in BDT, USD, and other currencies
- ✅ **Multiple Payment Methods**: Cards, mobile banking, internet banking
- ✅ **Transaction Search**: Comprehensive monitoring and reporting
- ✅ **IPN Webhooks**: Real-time payment notifications
- ✅ **Refund Management**: Easy refund processing

### **Payment Methods Supported**
- **Credit/Debit Cards**: Visa, MasterCard, American Express
- **Mobile Banking**: bKash, Nagad, Rocket, Upay
- **Internet Banking**: All major Bangladesh banks
- **Digital Wallets**: Multiple wallet options

### **Advanced Capabilities**
- 🔐 **Signature-Based Authentication**: Secure API access
- 🔄 **Automatic Retry Logic**: Robust error handling
- 📊 **Comprehensive Analytics**: Payment statistics and monitoring
- 🌐 **Multi-Language Support**: English and Bengali
- 🛡️ **Security**: Enterprise-grade security features

---

## 🛠 **Installation**

### **Prerequisites**

1. **Odoo 19** running instance
2. **aamarPay Merchant Account** with API access
3. **SSL Certificate** for production webhooks
4. **Python Dependencies**:
   ```bash
   pip install requests
   ```

### **Installation Steps**

1. **Download Module**:
   ```bash
   cd /path/to/odoo/addons
   git clone <repository> payment_aamarpay
   ```

2. **Install Dependencies**:
   ```bash
   pip install -r payment_aamarpay/requirements.txt
   ```

3. **Update App List**:
   - Go to **Apps** menu in Odoo
   - Click **Update Apps List**

4. **Install Module**:
   - Search for "aamarPay Payment Gateway"
   - Click **Install**

---

## ⚙️ **Configuration**

### **1. aamarPay Credentials Setup**

Navigate to: **Accounting → Configuration → Payment Providers → aamarPay**

Fill in your aamarPay credentials:
- **Store ID**: Your aamarPay merchant store ID
- **Signature Key**: Your aamarPay signature key for authentication

### **2. Environment Configuration**

Choose your environment:
- **Test Mode**: Use sandbox credentials for testing
  - Store ID: `aamarpaytest`
  - Signature Key: `dbb74894e82415a2f7ff0ec3a97e4183`
- **Production Mode**: Use live credentials from aamarPay

### **3. Webhook Configuration**

Configure webhook URLs:
- **IPN URL**: Provide to aamarPay support for webhook setup
- **Success URL**: Where customers are redirected after successful payment
- **Fail URL**: Where customers are redirected after failed payment
- **Cancel URL**: Where customers are redirected if payment is cancelled

### **4. Test Connection**

Click **Test Connection** to verify your setup.

---

## 🎯 **Usage**

### **For Customers**

#### **Making Payment**:
1. Select aamarPay as payment method
2. Click "Pay Now"
3. Choose payment method (card, mobile banking, etc.)
4. Complete payment on aamarPay's secure page
5. Return to merchant site with payment confirmation

### **For Merchants**

#### **Transaction Monitoring**:
- View all transactions: **Accounting → aamarPay → Transactions**
- Monitor payment status in real-time
- Detailed transaction analytics

#### **Transaction Search**:
- Search specific transactions: **Accounting → aamarPay → Search Transactions**
- Enter merchant transaction ID
- Get complete transaction details from aamarPay

#### **IPN Logs**:
- View webhook notifications: **Accounting → aamarPay → IPN Logs**
- Monitor real-time payment updates
- Debug webhook issues

#### **Processing Refunds**:
- Go to transaction view
- Click **Refund** button
- Process full refunds through aamarPay

---

## 📚 **API Documentation**

### **Payment Flow**

```python
# 1. Create Payment Request
payment_data = {
    'store_id': provider.aamarpay_store_id,
    'signature_key': provider.aamarpay_signature_key,
    'amount': transaction.amount,
    'currency': transaction.currency_id.name,
    'tran_id': transaction.reference,
    'success_url': provider.aamarpay_success_url,
    'fail_url': provider.aamarpay_fail_url,
    'cancel_url': provider.aamarpay_cancel_url,
    'desc': transaction.reference,
    'cus_name': partner.name,
    'cus_email': partner.email,
    'cus_phone': partner.phone,
}

# 2. Customer Completes Payment (aamarPay hosted page)

# 3. Callback Processing
# - Success: Update transaction to 'done'
# - Failed: Update transaction to 'error'
# - Cancel: Update transaction to 'cancel'

# 4. Webhook Notification (Real-time via IPN)
```

### **Transaction Search**

```python
# Search Transaction on aamarPay
search_params = {
    'request_id': merchant_txn_id,
    'store_id': provider.aamarpay_store_id,
    'signature_key': provider.aamarpay_signature_key,
    'type': 'json'
}

response = requests.get(search_url, params=search_params)
```

---

## 🔧 **Troubleshooting**

### **Common Issues**

#### **1. Invalid Signature**
```
Error: Signature verification failed
```
**Solution**: Check signature_key in configuration matches aamarPay dashboard

#### **2. Transaction Not Found**
```
Error: Transaction not found
```
**Solution**: Ensure merchant transaction ID is correct and exists on aamarPay

#### **3. Webhook Not Working**
```
Error: IPN webhook not receiving notifications
```
**Solution**:
- Verify IPN URL is provided to aamarPay support
- Ensure URL is publicly accessible with valid SSL
- Check IPN logs for incoming requests

#### **4. Payment Redirect Issues**
```
Error: Redirect URL not working
```
**Solution**:
- Verify callback URLs are properly configured
- Ensure base URL is correct (HTTPS for production)
- Check URL whitelist in aamarPay dashboard

### **Debug Mode**

Enable debug logging in `odoo.conf`:
```ini
[options]
log_level = debug
log_handler = :DEBUG
```

Monitor logs at: `/var/log/odoo/odoo.log`

---

## 📞 **Support**

### **Documentation**
- 📖 **aamarPay Docs**: [aamarPay Documentation](https://aamarpay.com)
- 📘 **Odoo Payment Docs**: [Odoo Payment Documentation](https://www.odoo.com/documentation)

### **Contact**
- 🏢 **Dot BD Solutions Limited**
- 🌐 **Website**: https://www.dotbdsolutions.com
- 📧 **Email**: info@dotbdsolutions.com
- 📞 **Phone**: +880 9617171533
- 📍 **Address**: 57, SEL Trident Tower, Naya Paltan, Dhaka-1000, Bangladesh

### **Issues**
Report bugs and feature requests through our support channels.

---

## 🏗 **Technical Architecture**

### **Module Structure**
```
payment_aamarpay/
├── __manifest__.py              # Module definition
├── models/                      # Data models
│   ├── payment_provider.py      # aamarPay provider
│   ├── payment_transaction.py   # Enhanced transactions
│   ├── aamarpay_transaction_search.py  # Transaction search
│   └── aamarpay_ipn_log.py      # IPN logging
├── controllers/                 # HTTP controllers
│   └── main.py                  # Payment callbacks & webhooks
├── views/                       # UI views
│   ├── payment_aamarpay_templates.xml
│   ├── payment_provider_views.xml
│   ├── payment_transaction_views.xml
│   ├── aamarpay_transaction_search_views.xml
│   └── aamarpay_ipn_log_views.xml
└── data/                        # Data files
    ├── payment_provider_data.xml
    ├── payment_method_data.xml
    └── aamarpay_sequence.xml
```

### **Security Features**
- 🔐 **Signature Verification**: All API calls authenticated
- 🛡️ **Webhook Validation**: IPN signature verification
- 🚫 **Input Validation**: Protection against injection attacks
- 📝 **Audit Logging**: Comprehensive transaction and IPN logging

---

## 📈 **Performance**

### **Optimizations**
- ⚡ **Efficient API Calls**: Optimized request handling
- 🔄 **Smart Caching**: Reduced redundant API calls
- 📊 **Database Indexing**: Fast transaction lookups
- 🎯 **Efficient Queries**: Optimized database operations

### **Scalability**
- 🏢 **Multi-tenant Support**: Multiple aamarPay accounts
- 🌍 **Load Balancing**: Distributed webhook handling
- 📈 **High Throughput**: Designed for enterprise scale

---

## 🔄 **Version History**

### **v19.0.1.0** (Current)
- ✅ Complete aamarPay API integration
- ✅ Multi-currency support
- ✅ Transaction search feature
- ✅ IPN webhook system
- ✅ Comprehensive error handling
- ✅ Refund management

---

## 📄 **License**

This module is licensed under LGPL-3. See LICENSE file for details.

---

## 🙏 **Acknowledgments**

- **aamarPay Limited**: For comprehensive API support
- **Odoo Community**: For payment provider frameworks
- **Dot BD Solutions Limited**: For development and testing

---

**Built with ❤️ for the Bangladeshi e-commerce ecosystem**
