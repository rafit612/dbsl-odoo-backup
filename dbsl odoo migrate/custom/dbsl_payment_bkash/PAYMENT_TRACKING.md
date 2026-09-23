# bKash Payment Tracking for Sales Orders & Invoices

## Overview

The bKash payment module **automatically tracks** all payment information for both **e-commerce orders** and **manual invoices/sales orders**. This tracking is handled by Odoo's standard modules (`account_payment` and `sale`) and works seamlessly with bKash payments.

## ✓ No Configuration Required

Payment tracking works **out-of-the-box** for:
- ✓ E-commerce purchases from your website
- ✓ Manual invoices sent to customers
- ✓ Sales orders with payment links
- ✓ Direct invoice payments

The linking is **100% automatic** - you don't need to do anything!

## How It Works

### Automatic Linking

When a customer pays using bKash:

1. **From Website (E-commerce)**:
   - Customer adds products to cart → Creates Sales Order
   - Clicks "Pay Now" → Payment transaction created with `sale_order_ids` link
   - Completes bKash payment → Transaction marked as "done"
   - Sales order auto-confirmed → Invoice auto-generated (if enabled)
   - Payment reconciled with invoice

2. **From Manual Invoice Link**:
   - You create Sales Order/Invoice manually
   - Send invoice payment link to customer
   - Customer clicks link → Payment transaction created with `invoice_ids` link
   - Completes bKash payment → Transaction marked as "done"
   - Payment automatically reconciled with invoice

### What Gets Tracked

Every bKash payment transaction automatically records:

| Field | Description | Source Module |
|-------|-------------|---------------|
| **bkash_trx_id** | bKash transaction ID (unique from bKash) | payment_bkash |
| **bkash_payment_id** | bKash payment ID (for API calls) | payment_bkash |
| **payment_id** | Odoo payment journal entry | account_payment |
| **sale_order_ids** | Linked sales orders | sale |
| **invoice_ids** | Linked invoices | account_payment |
| **bkash_customer_msisdn** | Customer's bKash wallet number | payment_bkash |
| **reference** | Odoo transaction reference | payment |
| **provider_reference** | bKash provider reference | payment |

## Where to View Payment Tracking

### Option 1: From bKash Transaction

Navigate to: **Accounting → bKash → bKash Transactions**

In the transaction form view, you'll see:

```
┌─────────────────────────────────────────┐
│ Transaction Details                      │
│ ├─ Reference: TX-12345                  │
│ ├─ Amount: ৳1,500.00                    │
│ └─ State: Confirmed                     │
├─────────────────────────────────────────┤
│ bKash Details                           │
│ ├─ bKash TrxID: 8JK7L6M5N4             │
│ ├─ bKash Payment ID: TR0011abc123      │
│ ├─ Customer Phone: 01712345678          │
│ └─ Payment Mode: 0011 (Checkout)        │
├─────────────────────────────────────────┤
│ Payment Tracking                         │
│ ├─ Payment: PAY/2025/00123              │
│ ├─ Sales Orders: [SO123]                │
│ ├─ Invoices: [INV/2025/00456]          │
│ ├─ # Sales Orders: 1                    │
│ └─ # Invoices: 1                        │
└─────────────────────────────────────────┘
```

### Option 2: From Sales Order

Navigate to: **Sales → Orders → Sales Orders**

Open any sales order, go to "Other Info" tab:
- **Transactions**: Shows all payment transactions
- Click transaction to see bKash details

### Option 3: From Invoice

Navigate to: **Accounting → Customers → Invoices**

Open any invoice:
- **Payment Status**: Shows if paid via bKash
- **Payments**: Click to see payment details
- **Transactions**: Shows linked bKash transaction

### Option 4: From Payment

Navigate to: **Accounting → Customers → Payments**

- Filter by payment provider: "bKash"
- See all bKash payments with linked invoices/sales orders

## Tracking for Manual Invoices

When you send an invoice payment link to a customer:

### Before Payment
```
Invoice: INV/2025/00123
Status: Posted (Unpaid)
Amount Due: ৳1,500.00
Payment Transaction: None
```

### During Payment
Customer clicks payment link → Redirected to bKash → Enters PIN → Completes payment

### After Payment
```
Invoice: INV/2025/00123
Status: Paid
Amount Due: ৳0.00
Payment Transaction: TX-12345
  ├─ bKash TrxID: 8JK7L6M5N4
  ├─ Payment: PAY/2025/00123
  ├─ State: Confirmed
  └─ Customer: John Doe (01712345678)
```

## Where to Find Tracking Information

### In bKash Transaction View

Navigate to: **Accounting → bKash → bKash Transactions**

The bKash transaction view shows:

**List View (Table Columns)**:
- **bKash TrxID** ✓ (visible by default)
- **Reference**: Odoo transaction reference
- **Partner**: Customer name
- **Amount**: Payment amount
- **State**: Payment status

**Form View (Detail Page)**:
- **Transaction Details**: Reference, amount, partner, state
- **bKash Details**: TrxID, Payment ID, payment mode, customer phone
- **Refund Information**: Refund amounts and status

### In Standard Odoo Views

The payment/invoice/sales order linking is visible in Odoo's standard views:

**From Payment Transaction** (any payment provider):
- Navigate to: Accounting → Payments → Transactions
- Open transaction → See linked invoices and sales orders in standard fields
- These fields are added by `account_payment` and `sale` modules

**From Invoice**:
- Open invoice → See "Transactions" smart button at top
- Click to view all payment transactions for this invoice

**From Sales Order**:
- Open sales order → "Other Info" tab → "Transactions" field
- Shows all payment transactions linked to this order

## Example Scenarios

### Scenario 1: E-commerce Purchase

```
Customer: Jane Smith (01812345678)
Action: Buys 2 products from website for ৳2,500

Flow:
1. Website cart → Sales Order SO234 created
2. Checkout → bKash payment TX-789
3. bKash payment completed → SO234 confirmed
4. Invoice INV/2025/00789 auto-generated
5. Payment PAY/2025/00567 auto-reconciled

Result in bKash Transaction (TX-789):
├─ Sale Orders: SO234 (confirmed)
├─ Invoices: INV/2025/00789 (paid)
├─ Payment: PAY/2025/00567 (posted)
└─ bKash TrxID: 9MN8O7P6Q5
```

### Scenario 2: Manual Invoice Payment

```
Customer: Ahmed Khan (01912345678)
Action: You create invoice for service, send payment link

Flow:
1. Create sales order SO456 manually
2. Confirm order → Invoice INV/2025/00890 generated
3. Send invoice → Customer receives email with payment link
4. Customer clicks "Pay" → Redirected to payment page
5. Selects bKash → Payment TX-890 created
6. Completes bKash payment → Invoice marked as paid
7. Payment PAY/2025/00678 auto-reconciled

Result in bKash Transaction (TX-890):
├─ Sale Orders: SO456 (confirmed)
├─ Invoices: INV/2025/00890 (paid)
├─ Payment: PAY/2025/00678 (posted)
└─ bKash TrxID: 7LK6J5H4G3
```

### Scenario 3: Manual Invoice WITHOUT Sales Order

```
Customer: Sarah Ali (01612345678)
Action: You create invoice directly (no sales order)

Flow:
1. Accounting → Invoices → Create
2. Add customer, products → Invoice INV/2025/00991
3. Confirm invoice → Send to customer
4. Customer clicks "Pay Online"
5. Selects bKash → Payment TX-991 created
6. Completes bKash payment
7. Payment PAY/2025/00789 auto-reconciled

Result in bKash Transaction (TX-991):
├─ Sale Orders: (empty - invoice created directly)
├─ Invoices: INV/2025/00991 (paid)
├─ Payment: PAY/2025/00789 (posted)
└─ bKash TrxID: 5HJ4K3L2M1
```

## Troubleshooting

### Q: Payment completed but not showing in invoice?

**Check:**
1. Transaction state is "Confirmed" (not pending/error)
2. Payment entry was created (check Payment ID field)
3. Invoice is in "Posted" state (not draft)

**Solution:**
- Navigate to transaction → Click "Reconcile Payment" button
- Or manually link: Accounting → Payments → Find payment → Add invoice

### Q: Sales order not linked to transaction?

**Possible causes:**
1. Payment was made for invoice only (invoice created without SO)
2. Multiple sales orders paid together (grouped payment)

**Note:** This is normal for manual invoices created directly without sales orders.

### Q: Customer paid but tracking info missing?

**Check:**
1. Payment provider is "bKash" (not another provider)
2. Transaction was processed (check bKash webhook logs)
3. IPN notification was received (Accounting → bKash → IPN Logs)

**Solution:**
- Check IPN logs for processing errors
- Manually query transaction: Transaction → "Search Transaction" button
- Check bKash merchant portal for payment status

## Benefits

### For Merchants
✓ **Complete Audit Trail**: Every payment tracked with bKash TrxID
✓ **Auto-Reconciliation**: Payments automatically matched with invoices
✓ **Easy Refunds**: Direct refund from transaction view
✓ **Customer Insights**: See customer's bKash wallet number

### For Accountants
✓ **Accurate Books**: All payments auto-posted to journal
✓ **Easy Reconciliation**: Invoices auto-reconciled with payments
✓ **Clear Reference**: bKash TrxID for verification
✓ **Export Ready**: All data available for reports

### For Customers
✓ **Instant Confirmation**: Payment reflected immediately
✓ **Clear Receipt**: Invoice shows bKash payment details
✓ **Easy Support**: You can track payment with bKash TrxID

## Technical Details

### Database Relations

```sql
-- Payment Transaction
payment.transaction
├─ id: 123
├─ reference: 'TX-789'
├─ bkash_trx_id: '8JK7L6M5N4'
├─ bkash_payment_id: 'TR0011abc123'
└─ payment_id → account.payment (id: 456)

-- Payment Links
account_invoice_transaction_rel
├─ transaction_id: 123
└─ invoice_id: 789

sale_order_transaction_rel
├─ transaction_id: 123
└─ sale_order_id: 234

-- Payment Entry
account.payment
├─ id: 456
├─ payment_transaction_id: 123
├─ invoice_ids: [789]
└─ memo: 'TX-789 - 8JK7L6M5N4'
```

### Module Dependencies

```python
# __manifest__.py
'depends': ['payment', 'account'],

# Auto-installed modules that add tracking:
# - account_payment: Adds invoice_ids field
# - sale: Adds sale_order_ids field
# - sale_management: Adds sales order confirmation
```

## Conclusion

All payment tracking is **automatic** for both:
- ✓ E-commerce orders from website
- ✓ Manual invoices sent via payment link

No additional configuration needed! The tracking information appears automatically in:
- bKash Transactions view
- Invoice view
- Sales Order view
- Payment view

---

**Last Updated**: October 2025
**Module Version**: 19.0.1.3
**Author**: Dot BD Solutions Limited
