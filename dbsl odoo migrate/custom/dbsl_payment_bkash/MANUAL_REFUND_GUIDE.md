# Manual Refund Guide - bKash Payment Gateway

## Problem Solved

**Issue**: Transactions from QR/USSD/Bank channels don't have Payment ID stored in Odoo, making refunds impossible via the standard flow.

**Solution**: Added manual Payment ID entry field for refunding non-website transactions.

---

## Changes Made

### 1. **Model Changes** (`models/bkash_refund.py`)

#### Added Field:
```python
manual_payment_id = fields.Char(
    string="Payment ID (Manual Entry)",
    help="Enter Payment ID manually for non-website transactions (QR/USSD/Bank). "
         "Get this from bKash Merchant Panel if not available in system."
)
```

#### Updated Logic:
- **3-tier Payment ID resolution**:
  1. Check linked transaction
  2. Search by Transaction ID
  3. Use manual_payment_id field

#### Enhanced Error Message:
```
❌ Payment ID Required for Refund

Transaction ID: BFD90JRLST

⚠️ This transaction was not created via website (likely QR/USSD/Bank payment),
so the Payment ID is not stored in the system.

📋 How to find Payment ID:
1. Login to bKash Merchant Panel (https://merchant.bka.sh)
2. Go to 'Transaction History' or 'Reports'
3. Search for Transaction ID: BFD90JRLST
4. Copy the 'Payment ID' from transaction details
5. Paste it in the 'Payment ID (Manual Entry)' field above

💡 Payment ID format: TR0001xxxxxxxxxxxxxxx

Note: Both Transaction ID and Payment ID are required by bKash API for refunds.
```

---

### 2. **View Changes** (`views/bkash_refund_views.xml`)

#### Form View:
- Added `manual_payment_id` field (visible only for manual refunds)
- Added informative alert box with step-by-step instructions
- Added link to bKash Merchant Panel

#### List View:
- Added `original_trx_id` column
- Added `manual_payment_id` column (optional/hidden by default)
- Added `is_manual` column
- Added color coding for refund states

---

### 3. **Transaction Search Integration** (`models/bkash_transaction_search.py`)

#### New Action:
```python
def action_create_manual_refund(self):
    """
    Create a manual refund for non-website transactions.
    This opens a manual refund form where Payment ID can be entered.
    """
```

#### View Updates (`views/bkash_transaction_search_views.xml`):
- **Quick Refund (Website)**: For transactions with stored Payment ID
- **Manual Refund (QR/USSD/Bank)**: Opens manual refund form with Payment ID entry

---

## How to Use

### Scenario 1: Website Transaction (Has Payment ID)

1. Go to **Accounting → bKash → Transaction Search**
2. Search transaction by TrxID
3. Click **"Quick Refund (Website)"** button
4. Refund processes automatically ✅

---

### Scenario 2: QR/USSD/Bank Transaction (No Payment ID)

#### Step 1: Search Transaction
1. Go to **Accounting → bKash → Transaction Search**
2. Enter Transaction ID (e.g., `BFD90JRLST`)
3. Click **"Search Transaction"**

#### Step 2: Get Payment ID from bKash
1. Login to **bKash Merchant Panel**: https://merchant.bka.sh
2. Navigate to **Transaction History** or **Reports**
3. Search for Transaction ID: `BFD90JRLST`
4. Copy **Payment ID** (e.g., `TR0001xt7mXxG1718274354990`)

#### Step 3: Create Manual Refund
1. Click **"Manual Refund (QR/USSD/Bank)"** button
2. Odoo opens refund form with pre-filled data:
   - ✅ Original Transaction ID
   - ❌ Payment ID (Manual Entry) - **EMPTY**
   - ✅ Amount (from search result)

#### Step 4: Complete Refund
1. **Paste Payment ID** in "Payment ID (Manual Entry)" field
2. Enter **Refund Reason** (required)
3. Optionally enter **SKU**
4. Click **"Process Refund"** button
5. Done! ✅

---

## API Flow

### Standard Flow (Website Transactions)
```
Create Payment API
  ↓
paymentID: TR0001abc123 (stored in Odoo)
  ↓
Refund API (uses stored paymentID)
```

### Manual Flow (QR/USSD/Bank Transactions)
```
Payment via QR/USSD/Bank
  ↓
Webhook → Only sends trxID: BFD90JRLST
  ↓
paymentID: NOT STORED ❌
  ↓
Manual Entry: User gets paymentID from Merchant Panel
  ↓
Refund API (uses manual paymentID)
```

---

## Payment ID Formats

| Channel | Transaction ID | Payment ID |
|---------|----------------|------------|
| **Website** | `CJ260NINP2` | `TR0001xt7mXxG1718274354990` ✅ Stored |
| **QR Code** | `BFD90JRLST` | `TR0001xxxxxxx` ❌ Not stored |
| **USSD** | `8JK7L6M5N4` | `TR0001xxxxxxx` ❌ Not stored |
| **Bank** | `9MN8O7P6Q5` | `TR0001xxxxxxx` ❌ Not stored |

---

## Field Visibility Rules

| Field | Website Refund | Manual Refund |
|-------|----------------|---------------|
| Transaction ID | ✅ Required | ⚪ Optional |
| Original TrxID | ⚪ Auto-filled | ✅ Required |
| Payment ID (Manual) | ❌ Hidden | ✅ Visible |
| Amount | ✅ Required | ✅ Required |
| Reason | ✅ Required | ✅ Required |

---

## Validation & Error Handling

### Validation 1: Missing Payment ID
```
❌ Error shows with helpful instructions
→ Directs user to Merchant Panel
→ Shows exact steps to find Payment ID
```

### Validation 2: Invalid Amount
```
❌ Cannot exceed max refundable amount
✅ Pre-filled with maximum amount from search
```

### Validation 3: Transaction Status
```
❌ Only 'Completed' transactions can be refunded
✅ Status checked before allowing refund
```

---

## Testing Checklist

- [ ] Website transaction refund (Quick Refund button)
- [ ] QR transaction refund (Manual Refund button)
- [ ] USSD transaction refund (Manual Refund button)
- [ ] Bank transaction refund (Manual Refund button)
- [ ] Error message appears when Payment ID missing
- [ ] Info box shows in manual refund form
- [ ] Manual Payment ID saves correctly
- [ ] Refund processes successfully with manual Payment ID
- [ ] List view shows manual_payment_id column
- [ ] Search → Manual Refund flow works end-to-end

---

## Troubleshooting

### Q: Button "Manual Refund (QR/USSD/Bank)" not visible?
**Check:**
- Transaction must be searched (state = 'searched')
- max_refundable_amount must be > 0
- Transaction status must be 'Completed'

### Q: Refund fails with "Cannot find Payment ID"?
**Solution:**
1. Click "Manual Refund (QR/USSD/Bank)" button
2. In the form, enter Payment ID from Merchant Panel
3. Click "Process Refund"

### Q: Where to find Payment ID in bKash Merchant Panel?
**Steps:**
1. Login: https://merchant.bka.sh
2. Go to: **Reports** → **Transaction Report** or **Transaction History**
3. Filter by date or search Transaction ID
4. Click on transaction to see details
5. Copy **Payment ID** field

### Q: What if I don't have access to Merchant Panel?
**Options:**
1. Contact bKash Support with Transaction ID
2. Ask merchant admin to provide Payment ID
3. Use bKash mobile app (for personal accounts)

---

## Summary

✅ **Manual Payment ID field added**
✅ **Helpful error messages with step-by-step guide**
✅ **Transaction Search integration with 2 refund buttons**
✅ **Info box in manual refund form**
✅ **3-tier Payment ID resolution (transaction → search → manual)**
✅ **Complete validation and error handling**

---

**Module Version**: 18.0.1.1+manual-refund
**Author**: Dot BD Solutions Limited
**Last Updated**: December 2025
