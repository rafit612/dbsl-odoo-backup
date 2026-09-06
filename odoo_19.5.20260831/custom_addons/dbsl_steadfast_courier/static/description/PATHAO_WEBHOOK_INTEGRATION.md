# 📱 Pathao Webhook Integration Documentation

## Overview
This document provides comprehensive information about integrating Pathao webhooks with the Bangladesh Delivery Hub module. Pathao webhooks enable real-time status updates for your delivery orders directly into your Odoo system.

## 🔧 Webhook Configuration

### Required Headers
When Pathao sends webhook requests to your system, they will include the following headers:

| Header Name | Header Value | Description |
|-------------|--------------|-------------|
| `X-PATHAO-Signature` | Your secret key | Secret provided by you during integration for authentication |
| `Content-Type` | `application/json` | Indicates JSON payload format |

### Webhook Endpoints

Your system provides the following webhook endpoints for Pathao integration:

#### 1. Status Update Endpoint
- **URL**: `https://your-domain.com/pathao/webhook/status_update`
- **Method**: `POST`
- **Content-Type**: `application/json`
- **Purpose**: Receives delivery status updates from Pathao

#### 2. Test Endpoint
- **URL**: `https://your-domain.com/pathao/webhook/test`
- **Method**: `POST`
- **Content-Type**: `application/json`
- **Purpose**: For webhook integration testing

## 🔐 Authentication & Security

### Webhook Secret Configuration
1. Navigate to: **Bangladesh Delivery Hub → Pathao Courier → Configuration**
2. Set your **Webhook Secret** in the configuration form
3. This secret must match the `X-PATHAO-Signature` header value sent by Pathao

### Security Requirements
- ✅ Your webhook URL must be reachable from Pathao's servers
- ✅ Your URL should resolve within 3 redirections
- ✅ If using HTTPS, your SSL certificate must be valid
- ✅ Your endpoint must respond within 10 seconds
- ✅ **Must return HTTP status code 202** for successful processing
- ✅ Must return proper `X-PATHAO-Signature` header in response

## 📥 Webhook Payload Structure

### Delivery Status Update Payload
```json
{
  "consignment_id": "PX123456789",
  "merchant_order_id": "ORDER-001",
  "event": "order.delivered",
  "updated_at": "2025-09-25T08:00:00Z",
  "timestamp": "2025-09-25T08:00:00Z",
  "store_id": 123,
  "collected_amount": 1500,
  "reason": ""
}
```

#### Payload Fields Description

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `consignment_id` | String | ✅ Yes | Pathao consignment tracking ID |
| `merchant_order_id` | String | ✅ Yes | Your internal order reference |
| `event` | String | ✅ Yes | Status event type (see Event Types below) |
| `updated_at` | String | ✅ Yes | ISO 8601 timestamp of status update |
| `timestamp` | String | ✅ Yes | ISO 8601 timestamp of webhook creation |
| `store_id` | Integer | ✅ Yes | Pathao store ID |
| `collected_amount` | Decimal | ❌ No | Amount collected on delivery (for COD orders) |
| `reason` | String | ❌ No | Additional reason/note for status change |

## 📋 Event Types

The following event types are supported in the `event` field:

### Order Lifecycle Events

| Event | Internal Status | Description |
|-------|----------------|-------------|
| `order.created` | `draft` | Order created in Pathao system |
| `order.pickup-requested` | `pickup_requested` | Pickup request submitted |
| `order.assigned-for-pickup` | `assigned_for_pickup` | Assigned to pickup agent |
| `order.pickup` | `pickup` | Package picked up from merchant |
| `order.pickup-cancelled` | `pickup_cancelled` | Pickup was cancelled |
| `order.at-sorting-hub` | `at_sorting_hub` | Package at sorting facility |
| `order.in-transit` | `in_transit` | Package in transit to destination |
| `order.received-at-last-mile-hub` | `received_at_last_mile` | Package at final delivery hub |
| `order.assigned-for-delivery` | `assigned_for_delivery` | Assigned to delivery agent |
| `order.delivered` | `delivered` | Successfully delivered |
| `order.partial-delivery` | `partial_delivery` | Partially delivered |
| `order.delivery-failed` | `delivery_failed` | Delivery attempt failed |
| `order.return` | `returned` | Package returned to sender |

### Special Events

| Event | Description |
|-------|-------------|
| `webhook_integration` | Test event for webhook verification |

## 📤 Response Format

Your webhook endpoint must respond with:

### Success Response
```json
{
  "status": "success",
  "message": "Webhook processed successfully",
  "timestamp": "2025-09-25T08:00:00Z"
}
```

### Error Response
```json
{
  "status": "error",
  "message": "Error description",
  "timestamp": "2025-09-25T08:00:00Z"
}
```

### Required Response Headers
```
HTTP/1.1 202 Accepted
Content-Type: application/json
X-PATHAO-Signature: your-webhook-secret
```

## 🔄 Webhook Processing Flow

1. **Receive Webhook**: Pathao sends POST request to your endpoint
2. **Validate Headers**: Check `X-PATHAO-Signature` matches your configured secret
3. **Parse Payload**: Extract consignment and event information
4. **Find Consignment**: Locate matching consignment in database
5. **Update Status**: Update consignment status based on event type
6. **Log Activity**: Create webhook log entry for audit trail
7. **Send Response**: Return 202 status with confirmation

## 🔍 Troubleshooting

### Common Issues & Solutions

#### 1. "Invalid webhook signature" Error
- **Cause**: `X-PATHAO-Signature` header doesn't match configured secret
- **Solution**: Verify webhook secret in Pathao Configuration matches Pathao's settings

#### 2. "Consignment not found" Warning
- **Cause**: Webhook received for consignment not in your database
- **Solution**: Check if consignment ID exists in Pathao Consignments

#### 3. "Webhook integration is rejected" Error
- **Cause**: Your endpoint doesn't meet Pathao's requirements
- **Solutions**:
  - Ensure endpoint returns HTTP 202 status code
  - Verify `X-PATHAO-Signature` header is included in response
  - Check endpoint responds within 10 seconds
  - Validate SSL certificate if using HTTPS

#### 4. Connection Timeout
- **Cause**: Your server doesn't respond quickly enough
- **Solution**: Optimize webhook processing to respond within 10 seconds

## 📊 Webhook Logging & Monitoring

### Viewing Webhook Logs
Navigate to: **Bangladesh Delivery Hub → Configuration → Advanced Configuration → 📱 Pathao Webhook Logs**

### Log Information Captured
- ✅ Request headers and payload
- ✅ Response status and data
- ✅ Processing time and status
- ✅ Error messages and stack traces
- ✅ IP address and user agent
- ✅ Related consignment records

### Filtering Options
- Filter by date range (Today/This Week/This Month)
- Filter by processing status (Success/Warning/Error)
- Filter by HTTP status codes (2xx/3xx/4xx/5xx)
- Search by consignment ID or merchant order ID

## 🧪 Testing Your Integration

### 1. Test Endpoint
Make a POST request to your test endpoint:
```bash
curl -X POST https://your-domain.com/pathao/webhook/test \
  -H "Content-Type: application/json" \
  -H "X-PATHAO-Signature: your-secret-key" \
  -d '{"event": "webhook_integration"}'
```

### 2. Status Update Test
Test with sample payload:
```bash
curl -X POST https://your-domain.com/pathao/webhook/status_update \
  -H "Content-Type: application/json" \
  -H "X-PATHAO-Signature: your-secret-key" \
  -d '{
    "consignment_id": "TEST123",
    "merchant_order_id": "ORDER001",
    "event": "order.delivered",
    "updated_at": "2025-09-25T08:00:00Z",
    "timestamp": "2025-09-25T08:00:00Z",
    "store_id": 123,
    "collected_amount": 1500
  }'
```

### Expected Test Results
- ✅ HTTP 202 Accepted response
- ✅ Response includes `X-PATHAO-Signature` header
- ✅ JSON response with success status
- ✅ Log entry created in webhook logs

## 📋 Integration Checklist

### Pre-Integration Setup
- [ ] Configure Pathao API credentials
- [ ] Set up webhook secret in Pathao Configuration
- [ ] Verify webhook URL is accessible from internet
- [ ] Test SSL certificate (if using HTTPS)

### Pathao Dashboard Setup
- [ ] Add your webhook URL in Pathao merchant dashboard
- [ ] Configure webhook secret to match your system
- [ ] Enable required webhook events
- [ ] Test webhook integration using Pathao's test tool

### Post-Integration Verification
- [ ] Test webhook with sample data
- [ ] Verify consignment status updates work
- [ ] Check webhook logs for any errors
- [ ] Monitor webhook performance and response times
- [ ] Validate that COD amounts are captured correctly

## 🆘 Support & Troubleshooting

### System Logs
Check webhook logs at: **Bangladesh Delivery Hub → 📡 Webhook Logs**

### Log Analysis
- **Success**: Green entries indicate successful processing
- **Warning**: Yellow entries show issues but processing continued
- **Error**: Red entries indicate failed processing requiring attention

### Performance Monitoring
Monitor these metrics in webhook logs:
- Response time (should be < 10 seconds)
- Success rate (should be > 95%)
- Error patterns and frequency

### Getting Help
1. Check webhook logs for detailed error information
2. Verify Pathao configuration settings
3. Test with sample payloads
4. Contact system administrator if issues persist

---

## 📚 Additional Resources

- [Pathao Merchant API Documentation](https://pathao.com/api-docs)
- [Bangladesh Delivery Hub User Guide](./USER_GUIDE.md)
- [System Configuration Manual](./CONFIGURATION.md)

---

*This documentation is part of the Bangladesh Delivery Hub - Multi-Courier Management System v19.0.1.0.0*