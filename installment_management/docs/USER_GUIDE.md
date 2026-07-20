# Installment Management Module — User Guide
**Version:** 19.0.2.0.0 | **Platform:** Odoo 19 | **Company:** Dot BD Solutions Limited

---

## Table of Contents

1. [Module Overview](#1-module-overview)
2. [First-Time Setup](#2-first-time-setup)
3. [User Roles & Access](#3-user-roles--access)
4. [Products — Real Estate Setup](#4-products--real-estate-setup)
5. [Selling Price History](#5-selling-price-history)
6. [Cost Price & Margin](#6-cost-price--margin)
7. [Payment Types — Min/Max Rules](#7-payment-types--minmax-rules)
8. [Project & Product Level Overrides](#8-project--product-level-overrides)
9. [Distribution Shares (Company / Director)](#9-distribution-shares-company--director)
10. [Creating an Installment Plan](#10-creating-an-installment-plan)
11. [Property Specs Snapshot on Plan](#11-property-specs-snapshot-on-plan)
12. [Area Conversions](#12-area-conversions)
13. [Resale Workflow](#13-resale-workflow)
14. [Transfer Workflow](#14-transfer-workflow)
15. [History & Tracking Menus](#15-history--tracking-menus)
16. [Units of Measure Setup](#16-units-of-measure-setup)
17. [Quick Reference Card](#17-quick-reference-card)

---

## 1. Module Overview

**Rahman Real Estate Ltd.** uses this module to manage:

- Installment plans for flats, plots, and commercial spaces
- Selling price history and cost/margin tracking
- Payment type rules (min/max booking, down payment, etc.)
- Fixed company/director share from every customer payment
- Resale and transfer of cancelled or assigned properties
- Full audit trail of price changes, transfers, and resales

**Real scenario this module handles:**

> Mr. Rahman has 100 flats in "Rahman Heights, Bashundhara". Salesperson Karim sells Flat 5A to customer Sarah for 96 lakh BDT on 36-month installment. Sarah defaults after 18 months. Rahman cancels her plan and resells Flat 5A to Rahim at the new price of 9,000 BDT/sqft. Every step — price history, cancellation reason, resale link, and money distribution — is recorded.

---

## 2. First-Time Setup

### Step 1 — Enable Units of Measure
> **Apps → search "Units of Measure" → Install**

Then go to any product → Real Estate Specs tab → click **"Add Missing Land Units"**.
This creates: Sq Ft, Sq Meter, Katha, Decimal, Bigha, Acre, Feet, Inch, Cm, Meter, Km.

### Step 2 — Create Your Project
> **Installment → Configuration → Projects → New**

| Field | Example |
|---|---|
| Name | Rahman Heights, Bashundhara |
| Project Type | Residential |
| Is Real Estate | ✅ |
| Total Units | 100 |

### Step 3 — Configure Payment Types
> **Installment → Configuration → Payment Types**

Default types: Booking Money, Down Payment, Construction Payment, Installment.
Add min/max rules and distribution shares to each (see Sections 7 and 9).

### Step 4 — Create Products (Properties)
> **Inventory → Products → New** (or from the Installment module)

Fill in RE Specs tab fully — type, size, location, legal info, pricing.

### Step 5 — Add Users & Assign Groups
> **Settings → Users → open each user → Groups tab**

Assign appropriate groups (see Section 3).

---

## 3. User Roles & Access

### Built-in Groups

| Group | Example User | What They Can Do |
|---|---|---|
| **Installment / User** | Karim (salesperson) | Create plans, view own plans, record payments |
| **Installment / Manager** | Fatima (manager) | See all plans, approve, cancel, configure |

### New Groups (Field-Level Access)

| Group | Who Gets It | What They See |
|---|---|---|
| **RE Specs / Viewer** | All sales, managers | Real Estate Specs tab on product and plan |
| **RE Specs / Editor** | Project managers, legal | Can edit Khatian, RAJUK, deed info on products |
| **Pricing / Viewer** | Managers, accountants | Cost price, margin %, selling price history |
| **Pricing / Editor** | CEO, Finance head | Can add/edit price history entries |

### How to Assign

1. Go to **Settings → Users**
2. Open the user (e.g. Karim)
3. Scroll to **Groups** section
4. Tick the groups you want

**Example assignments:**

| Employee | Groups to Tick |
|---|---|
| Karim (junior sales) | Installment User, RE Specs Viewer |
| Fatima (senior manager) | Installment Manager, RE Specs Editor, Pricing Viewer |
| Rahim (accountant) | Installment User, Pricing Viewer |
| Mr. Rahman (CEO) | Installment Manager, RE Specs Editor, Pricing Editor |

> ⚠️ **Junior salespeople should NOT get Pricing Viewer** — they will see cost price and margin which is confidential.

---

## 4. Products — Real Estate Setup

### Where
> **Inventory → Products → [open product] → Real Estate Specs tab**

### Property Type
Select from 20+ types:
- **Residential:** Apartment, Flat, Ready Flat, Duplex, Villa
- **Plots:** Residential Plot, Commercial Plot, Gated Community
- **Land:** Land
- **Commercial:** Office Space, Shop Space, Warehouse

Selecting a type reveals the relevant fields only (e.g. Bedrooms only shows for Residential types).

### Example — Setting up "Flat 5A"

```
Property Type:       Flat
Size:                1,200   Unit: Sq Ft
Location:            Block-C, Bashundhara R/A, Dhaka
Unit Number:         5A
Floor:               5       Total Floors: 12
Bedrooms:            3       Bathrooms: 2    Balconies: 1
Parking:             ✅      Lift: ✅        Generator: ✅    Gas: ✅
Facing:              South
Availability:        Available
Handover Date:       2027-06-30
Ownership:           Freehold
Building Plan:       ✅ Approved   Approval No: RAJUK-2025-4521
Developer:           Rahman Builders Ltd.
Construction:        Premium

--- Legal ---
Mouza:               Bashundhara
Khatian No:          4521
Dag No:              112
CS Verified:         ✅    RS Verified: ✅    BS Verified: ✅
RAJUK Approved:      ✅    Mutation Done: ✅   Deed Done: ✅
Deed Type:           Sale Deed
Non-Encumbrance:     ✅

--- Pricing ---
Selling Price / Unit:   8,000 BDT
Total Selling Price:    96,00,000 BDT   (auto-calculated)
Cost Price / Unit:      5,500 BDT       (confidential)
Total Cost:             66,00,000 BDT   (auto-calculated)
Margin Amount:          30,00,000 BDT   (auto-calculated)
Margin %:               31.25%          (auto-calculated)
```

---

## 5. Selling Price History

### Why
Property prices change over time. This tracks every price change and links each installment plan to the exact price used when the plan was created.

### Where
> Product form → **Real Estate Specs** tab → **Selling Price History** section *(Pricing Viewer only)*

### How to Add a Price Change

1. Click **Add a line** in the Selling Price History table
2. Set:
   - **Effective Date:** today (or future date)
   - **Price / Unit:** new price (e.g. 9,000)
   - **Reason:** "Q3 2026 market revision"
3. Save

The **Selling Price / Unit** field at the top is now informational — the history is your source of truth.

### Example Price History for Flat 5A

| Date | Price/sqft | Reason | Plans Used |
|---|---|---|---|
| 2026-01-01 | 8,000 | Launch price | 12 |
| 2026-07-01 | 9,000 | Q3 revision | 3 |
| 2027-01-01 | 9,500 | Q1 2027 | 0 |

### Smart Button
Click the **arrow icon** (→) on any history row → opens all installment plans that used that exact price.

> **Example:** 12 plans used the 8,000 price. You can see all Sarah's, Rahim's, etc. plans with that price in one click.

---

## 6. Cost Price & Margin

### Where
> Product form → **Real Estate Specs** tab → **Pricing** section → **Internal Cost** group *(Pricing Viewer only)*

### Fields

| Field | Description | Who Sees |
|---|---|---|
| **Selling Price / Unit** | Current selling price per sqft/katha | Everyone |
| **Total Selling Price** | Size × Selling Price | Everyone |
| **Cost Price / Unit** | Company's actual cost | Pricing Viewer only |
| **Total Cost** | Size × Cost Price | Pricing Viewer only |
| **Margin Amount** | Total Selling − Total Cost | Pricing Viewer only |
| **Margin %** | Margin / Total Selling × 100 | Pricing Viewer only |

### Example
> Flat 5A: 1,200 sqft × 8,000 BDT/sqft = **96,00,000 BDT selling**
> Cost: 1,200 sqft × 5,500 BDT/sqft = **66,00,000 BDT cost**
> **Margin = 30,00,000 BDT (31.25%)**

---

## 7. Payment Types — Min/Max Rules

### Where
> **Installment → Configuration → Payment Types → [open a type] → Amount Rules tab**

### Amount Basis Options

| Basis | When to Use | Example |
|---|---|---|
| **% of Total Plan Amount** | Booking/DP as % of plan value | Booking: 5–10% of 96 lakh = 4.8–9.6 lakh |
| **% of Selling Price** | When price-based (not plan-based) | DP: 15% of property sell price |
| **Fixed Amount** | Fixed range regardless of property | Min 50,000 – Max 5,00,000 BDT |
| **Per Unit Area** | Construction milestone payments | 500 BDT per Katha |

### Setting Up Booking Money

1. Open **Booking Money** payment type
2. **Amount Rules** tab:
   - Amount Basis: `% of Total Plan Amount`
   - Min %: `5`
   - Max %: `10`
3. Save

Now if a salesperson enters booking of 2,00,000 BDT on a 96 lakh plan:
- Min allowed = 5% × 96,00,000 = **4,80,000 BDT**
- Entered = 2,00,000 BDT → **Error: Booking amount is below the minimum 4,80,000**

### Setting Up Construction Milestone (Per Unit)

1. Open **Construction Payment** type
2. Amount Basis: `Per Unit Area`
3. Amount per Unit: `500`
4. Per Unit UoM: `Katha`
5. For a 1.67 Katha flat → required = 500 × 1.67 = **835 BDT per milestone**

---

## 8. Project & Product Level Overrides

### Why
Project sets defaults. A premium flat may need a higher down payment minimum.

### Priority Order
```
Product-level rule  →  Project-level rule  →  Payment Type default
     (highest)                                      (lowest)
```

### Project-Level Rules
> **Project form → Payment Min/Max Rules tab**

Add rules that apply to ALL products in this project:

| Payment Type | Basis | Min | Max |
|---|---|---|---|
| Booking Money | % of Total | 5% | 10% |
| Down Payment | % of Total | 15% | 25% |
| Construction | Fixed | 50,000 | — |

### Product-Level Overrides
> **Product form → Investment/Installment tab → Payment Min/Max Overrides**

For "Flat 5A (Penthouse)" only:

| Payment Type | Basis | Min | Max |
|---|---|---|---|
| Booking Money | % of Total | 20% | 30% |
| Down Payment | % of Total | 30% | 40% |

### Result
- Regular flat buyer → Booking 5–10% (project rule)
- Penthouse buyer (Flat 5A) → Booking 20–30% (product override)

---

## 9. Distribution Shares (Company / Director)

### What It Does
Every time a customer pays (booking, down payment, installment), the money is **automatically split** according to the percentages you configure. This happens BEFORE commission calculation.

### Where
> **Installment → Configuration → Payment Types → [open a type] → Distribution Shares tab**

Also viewable at: **Installment → History & Tracking → Distribution Shares**

### Example — Booking Money Distribution

| Type | Beneficiary | Account | % |
|---|---|---|---|
| Company | (blank = company) | Main Bank Account | 40% |
| Director | Mr. Rahman (partner) | Director Bonus A/C | 10% |
| Director | Mr. Hasan (partner) | Director Bonus A/C | 5% |
| Fund | Marketing Fund | Marketing A/C | 3% |
| Fund | Office Maintenance | Office A/C | 2% |
| **Total** | | | **60%** |
| **Remainder** | → Commission pool + reserve | | **40%** |

### How to Set Up

1. Open **Booking Money** payment type
2. Go to **Distribution Shares** tab
3. Click **Add a line** for each recipient:
   - Select **Type** (Company / Director / Fund / Other)
   - Select **Beneficiary** (a partner record — create the "Marketing Fund" as a partner if needed)
   - Select **Account** (the GL account to credit when money comes in)
   - Enter **%**
4. Watch the **Total Allocated %** and **Remainder %** at the bottom
5. Save — system blocks save if total > 100%

### What Happens When Customer Pays

> Sarah pays 5,00,000 BDT booking →
> - 2,00,000 BDT → Main Bank (40%)
> - 50,000 BDT → Director Rahman (10%)
> - 25,000 BDT → Director Hasan (5%)
> - 15,000 BDT → Marketing Fund (3%)
> - 10,000 BDT → Office Maintenance (2%)
> - 2,00,000 BDT → Commission pool (remaining 40%)

Each split posts as a journal entry automatically.

> ⚠️ **Note:** The account field on each share line must be configured. Ask your accountant to map each share to the correct GL account.

---

## 10. Creating an Installment Plan

### Where
> **Installment → Plans → New**

### Step-by-Step

1. **Customer:** Select Sarah (res.partner)
2. **Salesperson:** Karim auto-fills from logged-in user
3. **Products tab:** Click Add a line → select "Flat 5A"
   - Price auto-fills from product list price
   - RE Specs automatically snapshot into the plan (see Section 11)
4. **Installment Details tab:**
   - Duration: 36 Months
   - Interest: 10% Flat
   - Billing Date: 1st of month
5. **Payment Structure tab** (if Use Payment Structure is ON):
   - Add line: Booking Money → 5,00,000 BDT
   - System validates: 5,00,000 ÷ 96,00,000 = 5.2% → ✅ within 5–10%
   - Add line: Down Payment → 15,00,000 BDT → 15.6% → ✅ within 15–25%
6. Click **Confirm**
7. Plan is now active — schedule auto-generated

### Common Errors During Confirmation

| Error | Cause | Fix |
|---|---|---|
| "Booking amount below minimum" | Booking < 5% of total | Increase booking amount |
| "Down payment exceeds maximum" | DP > 25% | Reduce down payment |
| "No product lines" | Products tab empty | Add at least one product |

---

## 11. Property Specs Snapshot on Plan

### What It Does
When you add a product to a plan, **all RE specs are copied** into the plan automatically. Changes on the plan do NOT affect the product. Changes on the product do NOT affect existing plans.

### Where
> **Installment Plan form → Property Specs tab**

*(Tab only appears if the product has a Real Estate Type set)*

### Example

**Product "Flat 5A" (master record):**
- Bedrooms: 3, Bathrooms: 2, Size: 1,200 sqft

**Plan for Sarah (snapshot):**
- Bedrooms: 3, Bathrooms: 2, Size: 1,200 sqft
- **Customer-Specific Notes:** "Customer requested Italian tiles in master bath, extra storage room on same floor"

**6 months later — product updated:**
- Flat 5A: Bathrooms updated to 3 (after renovation)

**Sarah's plan still shows:** Bathrooms: 2 (as at time of sale)

This is the correct behavior — the plan records what Sarah bought, not what the property became later.

### Fields on Property Specs Tab

| Section | Fields |
|---|---|
| **Property Details** | Type, Size, Unit, Location, Facing, Road Width, Availability, Handover, Ownership |
| **Unit Details** (residential) | Unit No, Floor, Bedrooms, Bathrooms, Balcony, Parking, Lift, Generator, Gas |
| **Plot & Land** (plots) | Plot No, Block/Sector, Mouza, Khatian, Dag No, RAJUK, Mutation, Deed |
| **Building** | Developer, Building Plan No, Construction Quality |
| **Area Conversions** | Sq Ft, Katha, Decimal, Bigha, Acre, Sq Meter |
| **Customer-Specific Notes** | Free text — negotiated extras, special conditions |

---

## 12. Area Conversions

### Where
> **Plan form → Property Specs tab → Area Conversions section**

### How It Works
No manual input needed. Enter size in the product, select the unit (Sq Ft / Katha etc.) — all conversions calculate automatically.

### Conversion Table (Bangladesh Standard)

| Unit | = Sq Ft | = Katha |
|---|---|---|
| 1 Sq Ft | 1.00 | 0.00139 |
| 1 Sq Meter | 10.76 | 0.01496 |
| **1 Katha** | **720** | **1.00** |
| 1 Decimal | 435.6 | 0.605 |
| 1 Bigha | 14,400 | 20.00 |
| 1 Acre | 43,560 | 60.50 |

### Example

> Flat 5A: 1,200 Sq Ft
> → **1.667 Katha**
> → **2.755 Decimal**
> → **0.0000833 Bigha**
> → **111.48 Sq Meter**

### Project Dashboard Usage
The project dashboard shows **total area sold** across all plans in all these units — useful for reporting to investors.

---

## 13. Resale Workflow

### When to Use
Customer cancels (default, voluntary surrender) and the company resells the property to a new customer. This keeps the audit trail — both plans are linked.

### Step-by-Step

**Part A — Cancel the original plan:**

1. Open Sarah's plan for Flat 5A
2. Click **Cancel** button (top of form)
3. Enter **Cancellation Reason:** "Customer defaulted — 6 consecutive missed payments"
4. Confirm
5. Plan state → `Cancelled`
6. **Flat 5A availability automatically flips back to "Available"**

**Part B — Create Resale Plan:**

1. On the same cancelled plan, click **Resell** button
2. Wizard opens — fill in:
   - **New Customer:** Rahim
   - **New Salesperson:** Karim (or change to another)
3. Tick **Use Current Selling Price** → picks latest price history (e.g. 9,000 BDT/sqft)
4. Click **Confirm Resale**
5. New plan for Rahim opens automatically

### What Gets Carried Over

| Item | Carried to New Plan | Notes |
|---|---|---|
| Product | ✅ | Same property |
| RE Specs | ✅ | Fresh snapshot at resale date |
| Selling Price | Current price (not Sarah's price) | Uses latest history line |
| Original Plan Link | ✅ | `original_plan_id` = Sarah's plan |
| Payment Structure | ✅ | Same structure, re-configured as needed |
| Sarah's paid amounts | ❌ | Stays with Sarah's plan for refund tracking |

### Result

**Sarah's plan:**
- State: Cancelled
- Reason: "Defaulted — 6 missed payments"
- **Resale Plans tab:** shows Rahim's new plan

**Rahim's plan:**
- State: Draft (ready to configure and confirm)
- **Other Info tab → Original Plan:** links to Sarah's plan
- Badge: "Resale"

**Flat 5A product:**
- Smart button **"Resales: 1"** → click to see all resale plans for this property
- Availability: Available (until Rahim's plan is confirmed → flips to Booked/Sold)

### Viewing All Resales
> **Installment → History & Tracking → Resale Plans**

Shows every resale across all projects with: new customer, original plan, property type, location, sale value, salesperson.

---

## 14. Transfer Workflow

### When to Use
Customer wants to transfer ownership to someone else BEFORE the plan is complete (e.g. gift to family member, sale of installment rights). Same plan, new customer.

**Difference from Resale:**
- **Resale** = old plan cancelled + new plan created (2 plan numbers)
- **Transfer** = same plan, partner changed (1 plan number, full audit trail)

### Step-by-Step

1. Open Karim's active plan for Flat 3B
2. Click **Transfer** button
3. Wizard opens — fill in:
   - **New Customer:** Karim's Son
   - **Reason:** "Ownership transferred to family member"
   - **Amount Already Paid:** shows auto-calculated total paid so far
   - **Amount to Refund:** 0 BDT (son takes over, no refund)
   - **Amount Carried Forward:** = Paid − Refund (shown automatically)
4. Click **Confirm Transfer**

### After Transfer

- Plan `partner_id` = Karim's Son
- **Other Info tab → Transfer History** shows:

| Date | From | To | Paid | Refunded | Carried Forward | Reason |
|---|---|---|---|---|---|---|
| 2026-08-15 | Karim | Karim's Son | 25,00,000 | 0 | 25,00,000 | Family transfer |

### Viewing All Transfers
> **Installment → History & Tracking → Transfer History**

All transfer events company-wide with amounts and parties.

---

## 15. History & Tracking Menus

### Where
> **Installment → History & Tracking**

### 5 Sub-Menus

#### 1. Resale Plans
All plans created via resale. Filter, search, group by project or property type.

**Key columns:** New Customer | Original Plan | Property Type | Location | Plan Value | Price Used | Salesperson | Status

#### 2. Cancelled Plans
All cancelled plans. Shows whether each one was resold.

**Key columns:** Customer | Property | Cancelled On | Reason | Resold To (if any) | Plan Value

**Color coding:**
- Normal = cancelled but not resold (property back in inventory)
- Muted = cancelled and resold (fully resolved)

#### 3. Transfer History
Every plan transfer event. Full audit log.

**Key columns:** Date | Plan | From Customer | To Customer | Total Paid | Refunded | Carried Forward | Reason | Processed By

#### 4. Price Change History *(Pricing Viewer only)*
All selling price changes across all products.

**Key columns:** Product | Effective Date | Price/Unit | Plans Used | Reason | Changed By

**Group by:** Product, Month, Changed By

**Drill-down:** Click → button on any row to see all plans that used that price.

#### 5. Distribution Shares *(Managers only)*
All company/director share lines across all payment types.

**Key columns:** Payment Type | Type (Company/Director/Fund) | Beneficiary | Account | %

**Group by:** Payment Type, Beneficiary Type

---

## 16. Units of Measure Setup

### One-Time Setup

1. Install **Units of Measure** app from Odoo Apps
2. Go to any product → Real Estate Specs tab
3. Click **"Add Missing Land Units"** button
4. All land units are created automatically — safe to click multiple times (no duplicates)

### Available Units After Setup

**Land Area** (rooted at Sq Ft):

| Unit | Equals |
|---|---|
| Sq Ft | Base unit |
| Sq Inch | 1/144 Sq Ft |
| Sq Meter | 10.7639 Sq Ft |
| Katha | 720 Sq Ft |
| Decimal | 435.6 Sq Ft |
| Bigha | 14,400 Sq Ft |
| Acre | 43,560 Sq Ft |

**Land Length** (rooted at Feet):

| Unit | Equals |
|---|---|
| Feet | Base unit |
| Inch | 1/12 Feet |
| Cm | 1/30.48 Feet |
| Meter | 3.28 Feet |
| Km | 3,280.84 Feet |

### Viewing/Editing Units
> **Installment → Real Estate Specs tab → "View Units of Measure" button**

Or: **Inventory → Configuration → Units of Measure** (if UoM app menu is enabled)

---

## 17. Quick Reference Card

### Daily Operations

| Task | Where |
|---|---|
| Create installment plan | Installment → Plans → New |
| Record booking payment | Plan form → Payment Structure → Record Payment |
| Cancel a plan | Plan form → Cancel button |
| Resell a cancelled property | Plan form → Resell button |
| Transfer a plan to new owner | Plan form → Transfer button |
| View all resales | History & Tracking → Resale Plans |
| View all transfers | History & Tracking → Transfer History |
| View cancelled plans | History & Tracking → Cancelled Plans |

### Configuration (Manager/CEO)

| Task | Where |
|---|---|
| Set payment type min/max | Configuration → Payment Types → Amount Rules tab |
| Set project-level overrides | Project form → Payment Min/Max Rules tab |
| Set product-level overrides | Product form → Investment/Installment tab |
| Add company/director share | Configuration → Payment Types → Distribution Shares tab |
| View all shares | History & Tracking → Distribution Shares |
| Add selling price change | Product → RE Specs → Selling Price History → Add line |
| View price change history | History & Tracking → Price Change History |
| Set cost price | Product → RE Specs → Internal Cost section |
| Assign user groups | Settings → Users → Groups tab |

### Key Business Rules

| Rule | Detail |
|---|---|
| **Booking validation** | System blocks amount outside min–max for that payment type |
| **Resale price** | Always uses latest selling price history (not original plan price) |
| **Plan specs** | Editing specs on a plan never changes the product |
| **Transfer** | Same plan, new partner — full history preserved |
| **Cost price** | Hidden from anyone without Pricing Viewer group |
| **Distribution shares** | Sum must be ≤ 100% — system blocks save if over |
| **Area conversions** | All automatic — just enter size + unit on the product |

---

*Documentation version: 2026-05-21 | Prepared by Dot BD Solutions Limited*
*For support: rajib@dotbdsolutions.com*
