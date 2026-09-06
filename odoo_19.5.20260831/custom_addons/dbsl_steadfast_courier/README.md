# 🇧🇩 Bangladesh Delivery Hub - Universal Multi-Courier Management System

[![Odoo Version](https://img.shields.io/badge/Odoo-19.0-blue.svg)](https://odoo.com)
[![License](https://img.shields.io/badge/License-LGPL--3-green.svg)](https://www.gnu.org/licenses/lgpl-3.0)
[![Python](https://img.shields.io/badge/Python-3.8%2B-blue.svg)](https://python.org)
[![Bangla Support](https://img.shields.io/badge/Language-Bangla%20%7C%20English-green.svg)](https://github.com)

A revolutionary Odoo 19 Enterprise integration module that transforms e-commerce and sales order fulfillment through **Universal Bangladesh Delivery** method with comprehensive **Bangla language support** and intelligent multi-courier management.

## 🌟 **Revolutionary Universal BD Delivery System**

### 🎯 **One Method, All Couriers**
Instead of managing separate delivery methods for each courier, the **Universal Bangladesh Delivery** system provides:
- ✅ **Single Delivery Method**: One unified delivery option for all customers
- ✅ **Store-Based Pricing**: Intelligent location-aware pricing (inside city, suburban, outside city)
- ✅ **Manual Control**: Create consignments manually with preferred courier when ready
- ✅ **Bangla Language Support**: Comprehensive city name recognition in Bengali, phonetic, and English

### 🇧🇩 **Advanced Bangla Language Support**

| Input Format | Examples | Recognition |
|-------------|----------|-------------|
| **Bengali Script** | ঢাকা, চট্টগ্রাম, সিলেট, খুলনা | ✅ Full Support |
| **Phonetic Variations** | daka, chittagang, silet, kulna | ✅ Auto-Normalized |
| **English Variations** | Dhaka, Chittagong, Sylhet, Khulna | ✅ Standard Format |

**Smart City Recognition System:**
- 40+ Bangladesh cities with comprehensive variation mapping
- Automatic normalization for consistent pricing calculations
- Location-based delivery zone detection (inside city, suburban, outside city)

### 💰 **Intelligent Pricing System**

| Zone Type | Description | Pricing Logic |
|-----------|-------------|---------------|
| **🏙️ Inside City** | Same city as store location | Base inside city rate |
| **🏘️ Suburban** | Gazipur, Savar, Narayanganj areas | Suburban rate |
| **🌆 Outside City** | Different cities from store | Outside city rate |
| **⚖️ Weight-Based** | Additional KG beyond 1st KG | Base + (Extra KG × Per KG Rate) |

## 🚛 **Integrated Courier Services**

| Courier | Status | Features |
|---------|--------|----------|
| **🚀 Steadfast Courier** | ✅ Fully Integrated | Complete API, Webhooks, Bulk Processing, External Log System |
| **📱 Pathao Courier** | ✅ Fully Integrated | Smart Address System, External Log Tracking, Enhanced Pricing Logic |
| **📦 RedX Courier** | ✅ Fully Integrated | Area-based Delivery, Webhooks, Charge Calculator |
| **🛡️ DGSL Fraud Checker** | ✅ Fully Integrated | Phone Verification, Risk Assessment, Multi-courier Database |

## 📦 **Core Features**

### 🎯 **Universal Order Management**
- **Single Delivery Method**: Universal Bangladesh Delivery for all orders
- **Manual Consignment Creation**: Choose courier manually when ready to ship
- **Store-Based Pricing**: Intelligent location-aware calculations
- **Bangla City Recognition**: Handle customer input in any format

### 🔄 **External Consignment Tracking**
- **Steadfast Log System**: Track external consignments with 30-minute auto-updates
- **Pathao Log System**: Track external consignments with hourly auto-updates
- **Kanban Workflow**: Visual delivery pipeline with status-based columns
- **Webhook Integration**: Real-time status updates with fallback log creation

### 🎯 **Smart Automation**
- **Bulk Operations**: Process up to 500 orders simultaneously
- **Real-time Tracking**: Cross-courier shipment monitoring
- **Webhook Integration**: Automatic status synchronization
- **COD Management**: Complete Cash on Delivery tracking

### 🛡️ **Advanced Security**
- **Fraud Protection**: Built-in phone verification and risk assessment
- **API Security**: Encrypted API keys and HTTPS communication
- **Webhook Verification**: Signature-based webhook security
- **Data Protection**: PII compliance and secure endpoints

## 🛠️ **Installation & Setup**

### **System Requirements**
- Odoo 19.0 Enterprise Edition
- Python 3.8 or higher
- PostgreSQL database
- Internet connection for API integration

### **Quick Installation**

1. **Download Module**
   ```bash
   # Extract steadfast_dbsl to your Odoo addons directory
   /path/to/odoo/addons/steadfast_dbsl/
   ```

2. **Install Dependencies**
   ```bash
   pip install requests rlPyCairo freetype-py
   ```

3. **Install in Odoo**
   - Apps → Update Apps List
   - Search "Bangladesh Delivery Hub"
   - Click Install

### **Universal BD Configuration**

1. Navigate to **🇧🇩 Bangladesh Delivery Hub → 🚚 Delivery Providers → 🇧🇩 Universal BD Methods**
2. Create new Universal BD delivery method:
   ```
   Name: Universal Bangladesh Delivery
   Provider Type: Universal Bangladesh Delivery
   Enable Store-Based Pricing: ✅ Yes
   ```

3. **Configure Pricing Rates**:
   ```
   🏙️ Inside City Price: 60 BDT
   🏘️ Suburban Price: 80 BDT
   🌆 Outside City Price: 120 BDT
   ⚖️ Per KG Price: 15 BDT (after 1st KG)
   ```

4. **Store Information Setup**:
   - Go to **🏪 Store Information → 📋 Store Management**
   - Configure your store location for accurate pricing calculations

### **Courier API Configuration**

#### **Steadfast Setup**
```
Navigation: 🚀 Steadfast Courier → ⚙️ Configuration
API Key: [Your Steadfast API Key]
Secret Key: [Your Steadfast Secret Key]
Base URL: https://portal.steadfast.com.bd/api/v1
Webhook URL: https://yourdomain.com/steadfast/webhook
```

#### **Pathao Setup**
```
Navigation: 📱 Pathao Courier → ⚙️ Configuration
Client ID: [Your Pathao Client ID]
Client Secret: [Your Pathao Client Secret]
Username: [Your Pathao Username]
Password: [Your Pathao Password]
Webhook URL: https://yourdomain.com/pathao/webhook/status_update
```

#### **RedX Setup**
```
Navigation: 📦 RedX Courier → ⚙️ Configuration
API Access Token: [Your RedX API Token]
Secret Key: [Your RedX Secret Key]
Base URL: https://openapi.redx.com.bd/v1.0.0-beta
Webhook URL: https://yourdomain.com/redx/webhook/status_update
```

## 🚀 **Usage Guide**

### **Universal BD Delivery Workflow**

1. **Customer Places Order**:
   - Customer selects "Universal Bangladesh Delivery" at checkout
   - System calculates delivery charge using store-based pricing
   - Bangla city names automatically normalized for accurate pricing

2. **Order Processing**:
   - Sale order confirmed with Universal BD delivery method
   - NO automatic consignment creation (manual control)
   - Merchant chooses when and which courier to use

3. **Manual Consignment Creation**:
   ```
   Option 1: From Sale Order
   • Open confirmed sale order
   • Click "Send to Steadfast/Pathao/RedX" button
   • Choose preferred courier and create consignment

   Option 2: Direct Creation
   • Navigate to chosen courier section
   • Create consignment manually
   • Link to sale order if needed
   ```

### **External Consignment Tracking**

#### **Track Non-Sales Order Consignments**

**For Steadfast:**
1. **🚀 Steadfast Courier → 🔍 Check Delivery Status**
2. Select search type (Consignment ID/Invoice ID/Tracking Code)
3. Enter search value and click **🔍 Search Status**
4. Click **💾 Save as Log Entry** for auto-tracking
5. Monitor in **📦 Log Consignments** kanban view

**For Pathao:**
1. **📱 Pathao Courier → 🔍 Check Delivery Status**
2. Enter Pathao Consignment ID
3. Click **🔍 Search Status**
4. Click **💾 Save as Log Entry** for auto-tracking
5. Monitor in **📦 Log Consignments** kanban view

#### **Kanban Workflow Management**

**Steadfast Stages (8 Columns):**
```
📦 Pending → 🚚 In Transit → 🏪 At Destination Hub →
👨‍💼 Assigned to Agent → ✅ Delivered → 🔄 Return →
❌ Cancelled → ❓ Unknown Status
```

**Pathao Stages (10 Columns):**
```
📦 Pending → ❌ Pickup Cancel → 🏢 At Sorting Hub →
🚚 In Transit → 🏪 At Last Mile Hub → 👨‍💼 Assigned for Delivery →
✅ Delivered → 📦 Partial Delivery → 🔄 Return → ❌ Delivery Failed
```

### **Bangla Language Examples**

The system automatically recognizes and normalizes these city name variations:

**Dhaka Variations:**
- Bengali: ঢাকা
- Phonetic: daka, dhakā, dháka
- English: Dhaka, dhaka

**Chittagong Variations:**
- Bengali: চট্টগ্রাম
- Phonetic: chittagang, chattagam, chattogram
- English: Chittagong, Chattogram

**All variations automatically map to standard English for consistent pricing calculations.**

## 📡 **API Endpoints & Webhooks**

### **Public Tracking APIs**
```
GET /track/{tracking_code}                 # Steadfast tracking
GET /pathao/track/{consignment_id}          # Pathao tracking
GET /redx/track/{tracking_id}              # RedX tracking
```

### **Webhook Endpoints**
```
POST /steadfast/webhook                     # Steadfast status updates
POST /pathao/webhook/status_update          # Pathao status updates
POST /redx/webhook/status_update           # RedX status updates
```

### **Utility APIs**
```
GET /pathao/api/cities                     # Pathao city list
GET /pathao/api/zones/{city_id}            # Pathao zones
GET /pathao/api/areas/{zone_id}            # Pathao areas
GET /redx/api/areas                        # RedX delivery areas
POST /redx/api/calculate-charge            # RedX charge calculator
```

## 🔧 **Advanced Features**

### **Fraud Protection System**
- **Phone Number Verification**: Real-time validation via DGSL Fraud Checker
- **Delivery History Analysis**: Cross-courier fraud database
- **Risk Level Assessment**: Automated scoring system
- **Multi-courier Data**: Consolidated fraud detection

### **Bulk Operations**
- **Bulk Consignment Creation**: Process 500+ orders simultaneously
- **Bulk Status Sync**: Update multiple consignments at once
- **Bulk Return Processing**: Handle returns efficiently

### **Automated Workflows**
- **Cron Jobs**: Auto-status updates (Steadfast: 30min, Pathao: 1hr)
- **Webhook Fallbacks**: Auto-create log consignments from webhooks
- **Balance Monitoring**: Automatic courier balance checking

## 🐛 **Troubleshooting**

### **Common Issues & Solutions**

**Universal BD Not Calculating Prices:**
- ✅ Enable "Store-Based Pricing" in delivery method configuration
- ✅ Configure store information with correct city name
- ✅ Check pricing rate configuration

**Bangla City Names Not Recognized:**
- ✅ System supports 40+ cities with variations
- ✅ Check city name spelling in supported list
- ✅ Use closest variation (ঢাকা, daka, Dhaka all work for Dhaka)

**Webhook Not Receiving Updates:**
- ✅ Verify webhook URLs in courier dashboards
- ✅ Check server accessibility from external sources
- ✅ Review webhook secret configuration

**API Connection Failed:**
- ✅ Verify API credentials and base URLs
- ✅ Check internet connectivity
- ✅ Review server logs for detailed errors

### **Debug Mode**
Enable detailed logging:
```python
import logging
_logger = logging.getLogger(__name__)
_logger.setLevel(logging.DEBUG)
```

## 📊 **System Benefits**

### **For Merchants**
- **Simplified Setup**: One delivery method instead of multiple courier-specific methods
- **Bangla Support**: Serve customers who type in Bengali script or phonetic
- **Manual Control**: Choose courier manually based on customer location or preference
- **Cost Effective**: Intelligent pricing based on actual store-to-customer distance

### **For Customers**
- **Easy Checkout**: Single "Universal Bangladesh Delivery" option
- **Language Flexibility**: Type city names in Bengali, phonetic, or English
- **Accurate Pricing**: Location-aware delivery charges
- **Real-time Tracking**: Track orders across all couriers

### **For Operations**
- **Unified Interface**: Manage all couriers from single dashboard
- **External Tracking**: Monitor non-sales order consignments
- **Automated Updates**: Real-time status synchronization
- **Fraud Protection**: Built-in security and verification

## 🆘 **Support & Documentation**

### **Professional Support**
**Dot BD Solutions Limited**
- 🌐 Website: [www.dotbdsolutions.com](https://www.dotbdsolutions.com)
- 📧 Email: info@dotbdsolutions.com
- 🇧🇩 Specialized in Bangladesh E-commerce & Delivery Solutions

### **Self-Help Resources**
- 📚 Complete Documentation: `/static/description/index.html`
- 🎯 Session Summary: `CLAUDE_SESSION_SUMMARY.md`
- 🔧 API Documentation: Built into code comments
- 📋 Setup Guides: Available in module views

## 📄 **License & Attribution**

This project is licensed under the **LGPL-3.0 License**.

### **Acknowledgments**
- **Steadfast Courier**: API support and development partnership
- **Pathao Courier**: API integration and testing support
- **RedX Courier**: API documentation and implementation guidance
- **DGSL Fraud Checker**: Fraud detection service integration
- **Odoo Community**: Framework support and best practices

## 🔄 **Version History**

### **v19.0.1.0.0 - Universal Edition (Current)**

#### **🌟 Major Features**
- ✅ **Universal Bangladesh Delivery System**: Revolutionary unified delivery method
- ✅ **Comprehensive Bangla Language Support**: Bengali script, phonetic, and English variations
- ✅ **Store-Based Intelligent Pricing**: Location-aware delivery calculations
- ✅ **Manual Consignment Control**: Choose courier manually when ready

#### **🚚 Courier Integration**
- ✅ **Steadfast Integration**: Complete API with external log system (30min auto-updates)
- ✅ **Pathao Integration**: Enhanced pricing logic with external log tracking (1hr auto-updates)
- ✅ **RedX Integration**: Full API integration with Odoo 19 compatibility
- ✅ **DGSL Fraud Checker**: Comprehensive fraud detection and verification

#### **⚡ Advanced Features**
- ✅ **Webhook Integration**: Real-time updates with fallback log creation
- ✅ **Kanban Workflow**: Visual delivery pipeline with status-based columns
- ✅ **Bulk Operations**: Process 500+ orders simultaneously
- ✅ **External Tracking**: Monitor non-sales order consignments
- ✅ **Professional Documentation**: Complete index.html with banner integration

#### **🐛 Bug Fixes**
- ✅ **Pathao Pricing**: Fixed outside Dhaka city pricing calculations
- ✅ **Odoo 19 Compatibility**: Updated all deprecated features and APIs
- ✅ **Float Conversion**: Resolved API response processing errors
- ✅ **Website COD**: Fixed Cash on Delivery amount calculation for website orders

---

**🇧🇩 Made with ❤️ in Bangladesh by Dot BD Solutions Limited**

*Transform your delivery operations with the world's most advanced Universal Bangladesh Delivery system - now with comprehensive Bangla language support!*