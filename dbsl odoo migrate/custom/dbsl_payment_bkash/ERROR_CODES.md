# bKash Payment Gateway API Error Codes

Complete reference guide for all bKash API error codes and their interpretations.

## Error Code Reference

| Error Code | Error Description |
|------------|-------------------|
| **2001** | Invalid App Key |
| **2002** | Invalid Payment ID |
| **2003** | Process failed |
| **2004** | Invalid firstPaymentDate |
| **2005** | Invalid frequency |
| **2006** | Invalid amount |
| **2007** | Invalid currency |
| **2008** | Invalid intent |
| **2009** | Invalid Wallet |
| **2010** | Invalid OTP |
| **2011** | Invalid PIN |
| **2012** | Invalid Receiver MSISDN |
| **2013** | Resend Limit Exceeded |
| **2014** | Wrong PIN |
| **2015** | Wrong PIN count exceeded |
| **2016** | Wrong verification code |
| **2017** | Wrong verification limit exceeded |
| **2018** | OTP verification time expired |
| **2019** | PIN verification time expired |
| **2020** | Exception Occurred |
| **2021** | Invalid Mandate ID |
| **2022** | The mandate does not exist |
| **2023** | Insufficient Balance |
| **2024** | Exception occurred |
| **2025** | Invalid request body |
| **2026** | The reversal amount cannot be greater than the original transaction amount |
| **2027** | The mandate corresponding to the payer reference number already exists and cannot be created again |
| **2028** | Reverse failed because the transaction serial number does not exist |
| **2029** | Duplicate for all transactions |
| **2030** | Invalid mandate request type |
| **2031** | Invalid merchant invoice number |
| **2032** | Invalid transfer type |
| **2033** | Transaction not found |
| **2034** | The transaction cannot be reversed because the original transaction has been reversed |
| **2035** | Reverse failed because the initiator has no permission to reverse the transaction |
| **2036** | The direct debit mandate is not in Active state |
| **2037** | The account of the debit party is in a state which prohibits execution of this transaction |
| **2038** | Debit party identity tag prohibits execution of this transaction |
| **2039** | The account of the credit party is in a state which prohibits execution of this transaction |
| **2040** | Credit party identity tag prohibits execution of this transaction |
| **2041** | Credit party identity is in a state which does not support the current service |
| **2042** | Reverse failed because the initiator has no permission to reverse the transaction |
| **2043** | The security credential of the subscriber is incorrect |
| **2044** | Identity has not subscribed to a product that contains the expected service or the identity is not in Active status |
| **2045** | The MSISDN of the customer does not exist |
| **2046** | Identity has not subscribed to a product that contains requested service |
| **2047** | TLV Data Format Error |
| **2048** | Invalid Payer Reference |
| **2049** | Invalid Merchant Callback URL |
| **2050** | Agreement already exists between payer and merchant |
| **2051** | Invalid Agreement ID |
| **2052** | Agreement is in incomplete state |
| **2053** | Agreement has already been cancelled |
| **2054** | Agreement execution pre-requisite hasn't been met |
| **2055** | Invalid Agreement State |
| **2056** | Invalid Payment State |
| **2057** | Not a bKash Account |
| **2058** | Not a Customer Wallet |
| **2059** | Multiple OTP request for a single session denied |
| **2060** | Payment execution pre-requisite hasn't been met |
| **2061** | This action can only be performed by the agreement or payment initiator party |
| **2062** | The payment has already been completed |
| **2063** | Mode is not valid as per request data |
| **2064** | This product mode currently unavailable |
| **2065** | Mandatory field missing |
| **2066** | Agreement is not shared with other merchant |
| **2067** | Invalid permission |
| **2068** | Transaction has already been completed |
| **2069** | Transaction has already been cancelled |
| **2116** | The agreement execution has already been completed |
| **2117** | The payment execution has already been completed |
| **2118** | The Platform value is invalid |
| **2119** | The authorized payment has already been processed |
| **503** | System is undergoing maintenance. Please try again later |

## Error Categories

### Authentication & Authorization Errors (2001, 2043, 2067)
- **2001**: Invalid App Key - Check your bKash merchant credentials in payment provider settings
- **2043**: Security credential incorrect - Verify username and password
- **2067**: Invalid permission - Contact bKash to enable required API permissions

### Payment Processing Errors (2002, 2003, 2006-2009, 2025)
- **2002**: Invalid Payment ID - Payment reference doesn't exist
- **2003**: Process failed - Generic processing error, check logs
- **2006**: Invalid amount - Amount must be positive and within limits
- **2007**: Invalid currency - Only BDT is supported
- **2008**: Invalid intent - Must be 'sale' or 'authorization'
- **2009**: Invalid Wallet - Customer wallet number is incorrect
- **2025**: Invalid request body - Check API request format

### OTP & PIN Verification Errors (2010-2019)
- **2010**: Invalid OTP - Customer entered wrong OTP
- **2011**: Invalid PIN - Customer entered wrong PIN
- **2014**: Wrong PIN - Retry with correct PIN
- **2015**: Wrong PIN count exceeded - Customer locked out, contact bKash support
- **2016**: Wrong verification code - OTP/PIN is incorrect
- **2017**: Wrong verification limit exceeded - Too many failed attempts
- **2018**: OTP verification time expired - Customer must request new OTP
- **2019**: PIN verification time expired - Customer must restart payment

### Refund/Reversal Errors (2026, 2028, 2034, 2035, 2042)
- **2026**: Reversal amount exceeds original - Refund amount too high
- **2028**: Transaction serial number doesn't exist - Invalid transaction reference
- **2034**: Transaction already reversed - Cannot reverse twice
- **2035**: No permission to reverse - Only initiator can reverse
- **2042**: No permission to reverse transaction - Authorization issue

### Agreement/Mandate Errors (2021-2022, 2027, 2030, 2036, 2050-2055)
- **2021**: Invalid Mandate ID - Agreement reference is wrong
- **2022**: Mandate doesn't exist - Agreement not found
- **2027**: Mandate already exists - Duplicate payer reference
- **2030**: Invalid mandate request type - Wrong agreement type
- **2036**: Mandate not in Active state - Agreement is cancelled/expired
- **2050**: Agreement already exists - Cannot create duplicate
- **2051**: Invalid Agreement ID - Agreement reference is wrong
- **2052**: Agreement incomplete - Customer hasn't approved
- **2053**: Agreement cancelled - Cannot use cancelled agreement
- **2054**: Agreement pre-requisite not met - Additional steps required
- **2055**: Invalid Agreement State - Agreement in wrong status

### Account & Wallet Errors (2037-2041, 2044-2046, 2057-2058)
- **2037**: Debit account state prohibits transaction - Customer account restricted
- **2038**: Debit identity tag prohibits transaction - Customer blocked
- **2039**: Credit account state prohibits transaction - Merchant account restricted
- **2040**: Credit identity tag prohibits transaction - Merchant blocked
- **2041**: Identity state doesn't support service - Account type mismatch
- **2044**: Identity not subscribed or not Active - Account inactive
- **2045**: Customer MSISDN doesn't exist - Invalid phone number
- **2046**: Identity not subscribed to service - Service not enabled
- **2057**: Not a bKash Account - Number is not registered with bKash
- **2058**: Not a Customer Wallet - Account is not a personal wallet

### Transaction State Errors (2033, 2060, 2062, 2068-2069, 2116-2117, 2119)
- **2033**: Transaction not found - Invalid transaction reference
- **2060**: Payment pre-requisite not met - Additional steps required
- **2062**: Payment already completed - Cannot modify completed payment
- **2068**: Transaction already completed - Payment finalized
- **2069**: Transaction already cancelled - Payment was cancelled
- **2116**: Agreement execution completed - Already executed
- **2117**: Payment execution completed - Already processed
- **2119**: Authorized payment already processed - Cannot reprocess

### Balance & Limit Errors (2013, 2023, 2059)
- **2013**: Resend limit exceeded - Too many OTP requests
- **2023**: Insufficient Balance - Customer/merchant has insufficient funds
- **2059**: Multiple OTP requests denied - Wait before requesting new OTP

### Validation Errors (2004-2005, 2012, 2029, 2031-2032, 2047-2049, 2063-2065)
- **2004**: Invalid firstPaymentDate - Date format or value incorrect
- **2005**: Invalid frequency - Recurring payment frequency invalid
- **2012**: Invalid Receiver MSISDN - Phone number format wrong
- **2029**: Duplicate transaction - Transaction already exists
- **2031**: Invalid merchant invoice number - Invoice format incorrect
- **2032**: Invalid transfer type - Transfer type not supported
- **2047**: TLV Data Format Error - Data structure incorrect
- **2048**: Invalid Payer Reference - Reference format wrong
- **2049**: Invalid Merchant Callback URL - Callback URL format invalid
- **2063**: Mode not valid for request - Payment mode mismatch
- **2064**: Product mode unavailable - Payment mode disabled
- **2065**: Mandatory field missing - Required field empty

### Permission Errors (2061, 2066)
- **2061**: Action only by initiator - Wrong merchant attempting action
- **2066**: Agreement not shared - Agreement belongs to different merchant

### System Errors (2020, 2024, 503)
- **2020**: Exception Occurred - Generic system error
- **2024**: Exception occurred - System processing error
- **503**: System maintenance - bKash system temporarily unavailable

### Platform Errors (2118)
- **2118**: Invalid Platform value - Platform parameter incorrect

## Troubleshooting Guide

### Common Error Scenarios

#### Error 2001 - Invalid App Key
**Cause**: Incorrect merchant credentials
**Solution**:
1. Go to Settings → Payment Providers → bKash
2. Verify App Key matches bKash merchant portal
3. Check if using sandbox vs production credentials
4. Ensure no extra spaces in credentials

#### Error 2023 - Insufficient Balance
**Cause**: Not enough funds for refund/disbursement
**Solution**:
1. Check wallet balance: Accounting → bKash → Wallet Balance
2. For refunds, ensure disbursement wallet has funds
3. For payouts, add funds to disbursement wallet
4. Contact bKash if balance seems incorrect

#### Error 2033 - Transaction Not Found
**Cause**: Invalid or expired transaction reference
**Solution**:
1. Verify transaction ID is correct
2. Check if transaction exists in system
3. Ensure transaction hasn't expired (24 hours for some operations)
4. Check transaction search: Accounting → bKash → Transaction Search

#### Error 2057 - Not a bKash Account
**Cause**: Customer phone number not registered with bKash
**Solution**:
1. Verify customer phone number format (01XXXXXXXXX)
2. Ask customer to verify bKash account is active
3. Customer should complete bKash registration
4. Use alternative payment method

#### Error 503 - System Maintenance
**Cause**: bKash system temporarily unavailable
**Solution**:
1. Wait 15-30 minutes and retry
2. Check bKash status page
3. Enable alternative payment methods temporarily
4. Notify customers via website banner

## Error Handling in Code

The module automatically handles these errors with appropriate messages. Check the logs:

```bash
# View Odoo logs for error details
tail -f /var/log/odoo/odoo.log | grep bKash

# Search for specific error code
grep "Error 2001" /var/log/odoo/odoo.log
```

## Getting Help

If you encounter errors not covered in this guide:

1. **Check Odoo Logs**: Enable debug mode in payment provider settings
2. **Review Transaction**: Check transaction details in Accounting → bKash → Transactions
3. **Contact bKash Support**: For errors 2037-2046 (account restrictions)
4. **Contact DBSL Support**: info@dotbdsolutions.com for module-specific issues

---

**Document Version**: 1.0
**Last Updated**: October 2025
**Module Version**: 19.0.1.3
