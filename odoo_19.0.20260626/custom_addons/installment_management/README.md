# Installment Management

**Version:** 19.0.2.1.10
**Odoo:** 19.0 Enterprise
**License:** LGPL-3
**Author:** Dot BD Solutions Limited
**Website:** https://www.dotbdsolutions.com

---

## Overview

Comprehensive Odoo 19 Enterprise module for managing installment plans, payments, commissions, and customer relationships. Perfect for real estate, land development, retail, electronics, furniture, and vehicle dealerships.

### Key Benefits

- Flexible installment plans with custom durations (3/6/12/24/36 months)
- Hybrid payment recording (from installment module or Odoo Accounting)
- Real-time payment sync with triple-layer detection
- Upfront payments (booking money, down payment, processing fees)
- Multi-level hierarchical commission system with target-based tiered rates
- Admin withdrawal wizard with auto-invoicing
- Automated SMS + email payment reminders (6 types)
- Auto portal access for customers and employees
- Real-time dashboard with org chart, analytics, and PDF export
- Public portals (no login required) for customers and employees
- Bangladesh MFS support (bKash, Nagad, Rocket, Upay)

---

## Dependencies

```
base, sale_management, stock, hr, account, documents, sign, sms, accountant, portal
```

## Installation

1. Copy module to `custom_addons/` directory
2. Restart Odoo server
3. Update module list: Settings > Apps > Update Apps List
4. Search for "Installment Management" and click Install

### Automatic Setup (Post-Installation)

The module automatically creates:

**Payment Journals:**
- Customer Invoices (INV), Vendor Bills (BILL), Cash (CASH), Bank (BANK)
- bKash (BKASH), Nagad (NAGAD), Rocket (ROCKT), Upay (UPAY)

**Chart of Accounts:**
- Commission Expense Account (Code: 62010)
- Receivable/Payable accounts (if missing)
- Income/Expense accounts (if missing)

No manual accounting setup required - everything works out of the box.

### Module Upgrade

```bash
python -m odoo -c odoo.conf -u installment_management --stop-after-init
```

---

## Configuration

### 1. Commission Configuration
**Path:** Commission > Configuration > Commission Config

- Create new commission configuration
- Set commission method (Hierarchy/Product/Mixed)
- Enable hierarchical commission
- Configure commission base (Total Amount/Profit)
- Set minimum withdrawal amount

### 2. Job/Designation Setup
**Path:** HR > Configuration > Job Positions
**OR:** Commission > Commission Rates > Designation Rates

Two-way sync: changes in either location auto-update the other.

For each job position:
- Enable Commission checkbox
- Set Direct Sales Commission % (e.g., 15%)
- Set Hierarchy Commission % (e.g., 5%)
- Set Hierarchy Level (0-5)

### 3. Interest Rates
**Path:** Installments > Configuration > Interest Rates

Recommended: 3mo=2%, 6mo=5%, 12mo=10%, 24mo=15%, 36mo=20%

### 4. Payment Types
**Path:** Installments > Configuration > Payment Types

Defaults: Booking Money, Down Payment, Construction Payment 1-3

### 5. Auto-Check Payment Settings
**Path:** Settings > Installment Management

- Enable Auto-Check Installment Payments (default: ON)
- Enable Auto-Check Upfront Payments (default: ON)
- Enable Payment Sync Cron Job (default: OFF, real-time is sufficient)

### 6. Portal & Reminder Settings
**Path:** Settings > Installment Management

- Enable/disable auto portal creation for customers and employees
- Enable/disable SMS and email reminders
- Set daily cron run time for reminders
- Customize SMS templates for all 6 reminder types

---

## Usage

### Creating Installment Plans

1. Navigate to: Installments > Installment Plans > Create
2. Fill in: Customer, Sales Employee, Products, Payment Structure, Duration
3. Click "Generate Schedule" to create payment timeline
4. Review schedule dates and amounts
5. Click "Confirm" to activate (creates Sales Order + schedules)

### Recording Payments

#### From Installment Module (Recommended)
1. Open Plan > Installment Schedules tab
2. Double-click the installment > Click "Record Payment"
3. Fill: Date, Amount, Method (Cash/Bank/bKash/Nagad/Rocket/etc.), Reference
4. Click "Confirm Payment"

**What happens automatically:**
- Journal entry created and posted
- Invoice automatically reconciled
- Schedule status updated to "Paid"
- Commission auto-approved
- SMS sent to customer and employee

#### From Accounting Module
Invoices can also be paid via: Accounting > Customers > Invoices > Register Payment

Real-time auto-sync detects payment and updates everything instantly.

#### Multi-Month Payment
- Enable "Apply to Multiple Installments"
- Enter amount covering multiple months
- System distributes across unpaid installments automatically

### Upfront Payments (Booking Money, Down Payment)

1. Open Plan > Upfront Payments tab
2. Click "Record Payment" on the line
3. Same payment wizard as installments
4. Commission generated automatically

### Commission Generation

**Automatic:** Triggers when invoice is paid - creates records, distributes to hierarchy levels.

**Manual:** Dashboard > "Generate Commissions" button, or open paid invoice > Action > "Generate Commission"

### Commission Targets

**Path:** Commission > Targets

- Set monthly sales targets per employee
- Tiered commission rates: 0-50%, 50-80%, 80-100%, 100%+
- Auto-generated monthly via cron job
- Achievement computed from posted invoices in period

### Commission Withdrawals

**Employee-initiated:** Commission > Withdrawals > Create
**Admin wizard:** Commission > Create Withdrawal (manager-only)

Workflow: Draft > Submitted > Approved > In Payment > Paid

Auto-sync with invoice payment state - no manual "Mark as Paid" needed.

---

## Commission System

### Commission Methods

1. **Hierarchical Commission** - Distributes through employee hierarchy (up to 5 levels)
2. **Product-based Commission** - Different rates per product/category
3. **Mixed Method** - Hierarchy + Product combined

### Commission Workflow

```
Plan Created > Commission Pending
    > Invoice Generated > Commission Linked
    > Payment Received > Commission Approved
    > Invoice Paid > Withdrawal Paid (auto-synced)
```

### Target-Based Tiered Rates

Commission targets define tiered rates based on achievement:
- 0-50% achievement: Base rate (default 1%)
- 50-80%: Mid rate (default 2%)
- 80-100%: High rate (default 3%)
- 100%+: Bonus rate (default 5%)

---

## Portal Access

### Public Installment Lookup
**URL:** `/installment/check`
Search by: Customer Mobile, Plan Number, or Employee ID (no login required)

### Employee Commission Portal
**URL:** `/my/commission`
Search by: Employee ID or Mobile Number (no login required)

Features: Commission balance, history, withdrawal requests, sales tracking, customer list, products sold

### Customer Installment Portal
**URL:** `/my/installments`
Search by: Customer Mobile Number (no login required)

Features: View plans, payment schedule, payment history, PDF reports, progress tracking

### Auto Portal User Creation
When a plan is confirmed:
- Customer gets portal user account automatically (if email exists)
- Employee gets portal access on first sale
- Email + SMS invitations sent automatically
- Smart duplicate prevention

---

## Dashboard

**Path:** Commission > Dashboard

### Statistics Cards (18 metrics)
- Sales & Plans: Total Sales, Confirmed Plans, Booking Records, Completed Plans
- Payments: Total Paid, Pending, Overdue, Schedules Count
- Receipts & Refunds: Counts and amounts
- Commission: Total Earned, Pending, Withdrawn
- Others: Invoices, SMS Sent/Failed, Collection Rate %

All cards are clickable - one click navigates to filtered views.

### Quick Actions
- Generate All Commissions
- Approve All Pending Commissions
- Approve All Submitted Withdrawals

### Visualizations
- Organization chart (employee hierarchy with commission data)
- Top performers by sales
- Top customers by purchase amount
- Top products by revenue
- Employee target achievement progress
- Commission analytics (monthly/quarterly/yearly trends via Chart.js)

### PDF Export
Set date filters > Select period > Click "Download PDF"

---

## Payment Reminders

6 automated reminder types:
1. 3 days before due date
2. 1 day before due date
3. On due date
4. 1 day overdue (with penalty amount)
5. 3 days overdue (with total due)
6. 7 days overdue (urgent notice)

Features: No duplicate reminders, customizable SMS templates, variable substitution ({customer_name}, {amount}, {due_date}), daily cron job

---

## API Reference

### Dashboard APIs (JSON)
```
POST /commission/dashboard/statistics        - KPI statistics
POST /commission/dashboard/hierarchy_data    - Employee hierarchy tree
POST /commission/dashboard/analytics         - Commission analytics
POST /commission/dashboard/top_performers    - Top performers list
```

### Portal Routes
```
GET  /installment/check                    - Public lookup
GET  /my/commission                        - Employee portal
GET  /my/commission/records                - Commission records
POST /my/commission/withdrawal/request     - Withdrawal request
GET  /my/sales                             - Employee sales
GET  /my/customers                         - Employee customers
GET  /my/installments                      - Customer plans
GET  /my/installment/<plan_id>             - Plan details
GET  /my/installment/<plan_id>/print       - PDF download
```

---

## Database Schema

### Key Tables

| Table | Key Fields |
|-------|-----------|
| `installment_plan` | partner_id, employee_id, total_amount, financed_amount, installment_months, state |
| `installment_schedule` | plan_id, amount, paid_amount, due_date, paid_date, state |
| `installment_payment_structure` | plan_id, payment_type_name, amount, is_paid, invoice_id |
| `commission_record` | employee_id, installment_plan_id, invoice_id, commission_amount, state |
| `commission_withdrawal` | employee_id, withdrawal_amount, state, invoice_id |
| `commission_target` | employee_id, period_start, period_end, target_amount, achieved_amount, active_rate |

---

## Troubleshooting

### Dashboard Shows All Zeros
```sql
SELECT COUNT(*), state FROM installment_plan GROUP BY state;
SELECT COUNT(*) FROM installment_payment_structure;
SELECT COUNT(*), state FROM installment_schedule GROUP BY state;
```

### Commission Not Generating
1. Check commission config exists: `SELECT * FROM commission_config WHERE active = true;`
2. Check rates are non-zero: `SELECT * FROM commission_rate_hierarchy;`
3. Check employee commission enabled: `UPDATE hr_employee SET enable_commission = true WHERE id = X;`
4. Check job position configured: `SELECT id, name, enable_commission FROM hr_job;`

### Portal Access Errors
- Verify mobile number format in database
- Check employee identification_id exists
- Ensure plans are confirmed (not draft)

---

## Performance Tips

- Database indexes added on: plan(partner+state, employee+state), schedule(plan+state, due_date+state), commission(employee+state, plan+state)
- Dashboard uses `read_group()` for commission/withdrawal aggregations
- Archive plans closed > 2 years, paid commissions > 1 year
- Run overdue checks at night, batch SMS sending

---

## Security

### Access Rights
- **Manager:** Full access to all records
- **User:** View/edit own data, limited create/delete
- **Portal (Employee):** Mobile/ID verification required
- **Portal (Customer):** Mobile verification required

### Data Protection
- No direct database access from portal
- Sudo() used with strict validation
- CSRF protection on all forms

---

## Support

- **Email:** info@dotbdsolutions.com
- **WhatsApp:** +880 1810-025181
- **Website:** https://www.dotbdsolutions.com
- **YouTube:** https://www.youtube.com/@DotBdSolutionsLimited

See `CHANGELOG.md` for version history.
