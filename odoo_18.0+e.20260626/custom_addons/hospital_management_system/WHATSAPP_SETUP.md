# WhatsApp API Integration Setup Guide

## Overview
This hospital management system now includes WhatsApp API integration to automatically send welcome messages to patients when they register successfully.

## Features
- ✅ Automatic WhatsApp welcome messages on patient registration
- ✅ Configurable message templates with dynamic variables
- ✅ Bangladesh phone number format support (+880)
- ✅ Message delivery status tracking
- ✅ Error logging and statistics
- ✅ Test connection functionality
- ✅ Admin panel for configuration

## Prerequisites

### 1. WhatsApp Business API Access
You need a WhatsApp Business API account. You can get this through:
- **Meta Business (Facebook)**: https://business.facebook.com/
- **WhatsApp Business Platform**: https://developers.facebook.com/docs/whatsapp
- **Third-party providers**: Like Twilio, MessageBird, etc.

### 2. Required Information
- `API URL`: Usually `https://graph.facebook.com/v18.0`
- `API Token`: Your WhatsApp Business API access token
- `Phone Number ID`: Your WhatsApp Business phone number ID

### 3. Python Dependencies
Ensure `requests` library is installed:
```bash
pip install requests
```

## Setup Instructions

### Step 1: Install/Update the Module
1. Update your Odoo module
2. Restart your Odoo server
3. Update the module in Apps menu

### Step 2: Configure WhatsApp Service
1. Go to **Hospital → Configuration → WhatsApp → WhatsApp Service**
2. Open the default WhatsApp service record
3. Fill in your API credentials:
   - **API URL**: `https://graph.facebook.com/v18.0`
   - **API Token**: Your WhatsApp Business API token
   - **Phone Number ID**: Your WhatsApp Business phone number ID
4. Set **Active** to `True`
5. Keep **Send on Registration** checked
6. Click **Test Connection** to verify your setup

### Step 3: Customize Message Template (Optional)
In the **Message Templates** tab, you can customize the welcome message using these variables:
- `{hospital_name}` - Your hospital/company name
- `{patient_name}` - Patient's full name
- `{patient_id}` - Generated patient ID
- `{registration_date}` - Registration date and time
- `{contact_number}` - Patient's contact number

Example template:
```
🏥 Welcome to {hospital_name}!

Hi {patient_name},

Thank you for registering with us! Your patient ID is: {patient_id}

📋 Registration Details:
• Patient ID: {patient_id}
• Registration Date: {registration_date}
• Contact: {contact_number}

We look forward to serving you!

Best regards,
{hospital_name} Team
```

### Step 4: Test the Integration
1. Register a new patient with a valid Bangladesh mobile number (11 digits)
2. Check **Hospital → Configuration → WhatsApp → Message Logs** for delivery status
3. Verify the patient receives the WhatsApp message

## Phone Number Format
The system automatically formats Bangladesh mobile numbers:
- Input: `01712345678` → Output: `+8801712345678`
- Input: `8801712345678` → Output: `+8801712345678`
- Supports all Bangladesh mobile prefixes: 013, 014, 015, 016, 017, 018, 019

## Monitoring and Logs

### Message Logs
Go to **Hospital → Configuration → WhatsApp → Message Logs** to view:
- All sent messages
- Delivery status
- Error messages
- Patient details

### Statistics
The WhatsApp Service configuration shows:
- Total messages sent
- Total failed messages
- Last message sent date

## Troubleshooting

### Common Issues

1. **"Connection failed" error**
   - Verify your API token is correct
   - Check if your WhatsApp Business account is active
   - Ensure API URL is correct

2. **Messages not sending**
   - Check if WhatsApp service is active
   - Verify patient has valid phone number
   - Check message logs for error details

3. **Phone number format errors**
   - Ensure patient phone numbers are 11 digits
   - Must start with 01 (Bangladesh format)

### Error Codes
Common WhatsApp API error codes:
- `131026`: Message undeliverable
- `131047`: Re-engagement message
- `131051`: Unsupported message type
- `100`: Invalid parameter

## Security Notes
- Store API tokens securely
- Never expose API credentials in logs
- Regular token rotation is recommended
- Monitor usage to prevent quota exhaustion

## Advanced Configuration

### Custom Templates
You can create different message templates for different scenarios by modifying the template field in the service configuration.

### Multiple Services
You can create multiple WhatsApp services for different purposes, but only one should be active at a time.

### Integration with Other Modules
The WhatsApp service can be extended to send notifications for:
- Appointment reminders
- Payment confirmations
- Treatment schedules
- Follow-up messages

## Support
For technical support or issues:
1. Check the Odoo logs for detailed error messages
2. Verify WhatsApp Business API documentation
3. Contact your system administrator

## API Documentation
- [WhatsApp Business Platform](https://developers.facebook.com/docs/whatsapp)
- [Send Messages API](https://developers.facebook.com/docs/whatsapp/cloud-api/guides/send-messages)
- [Error Codes](https://developers.facebook.com/docs/whatsapp/cloud-api/support/error-codes)