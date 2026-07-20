# Claude Implementation File
# Odoo Installment + Investment + Royalty Feature

## Purpose
This file is for Claude / developer implementation. Build a new investment and royalty feature inside the existing Odoo installment module.

The current module already has installment/payment logic. The new requirement is different: customers/investors invest money into a product that belongs to a project, then receive royalty after a defined implementation period and royalty duration.

---

## Business Scenario Summary

The client company is a real estate / land development / property developer company. The company has real estate projects such as land development projects, apartment projects, commercial building projects, and plot/block projects. Each project can contain one or more investment products. A customer/investor invests money in a product, and that product is connected to a specific real estate project.

The investor does not directly invest only in the project. The investor invests in a product, and that product is linked with a project.

Example:

- Project: Green Valley Land Development Project
- Product: Green Valley 3 Katha Plot Development Investment Package
- Investor: Mr. Rahman
- Investment Amount: BDT 10,00,000
- Implementation Period: 20 days
- Royalty Cycle: 1 year
- Royalty Rate: 12%
- Royalty Start Date: Payment Date + 20 days
- First Royalty Due Date: Payment Date + 20 days + 1 year

So if the investor pays on 01 July 2026, the company gets 20 days for initial land/project implementation work such as land preparation, boundary planning, file processing, or project mobilization. Implementation ends on 21 July 2026, royalty starts from 21 July 2026, and the first royalty payment is due on 21 July 2027.

There is also long-term royalty. Example: an investor may invest in a commercial building, apartment development, land share, or plot development package and receive royalty for 6 years, every 6 months or every 1 year depending on the product/project rule.

---

## Important Business Rules

### 1. Product-Based Investment

Investment configuration must be available on the product page.

Each investment product should have:

- Is Investment Product
- Linked Project
- Minimum Investment Amount
- Maximum Investment Amount, optional
- Default Implementation Duration
- Implementation Duration Unit: days/months
- Royalty Duration
- Royalty Duration Unit: months/years
- Royalty Payment Interval: monthly, quarterly, half-yearly, yearly
- Royalty Rate Type: percentage or fixed amount
- Royalty Rate / Fixed Royalty Amount
- Total Royalty Tenure, for example 6 years
- Active/inactive status

### 2. Investment Contract

When an investor gives money, create an investment contract/record.

The contract must store:

- Investor/Customer
- Product
- Project from product
- Investment Amount
- Investment Date
- Implementation Duration
- Implementation End Date
- Royalty Start Date
- Royalty Frequency
- Royalty Duration / Tenure
- Royalty Rate
- Expected Royalty Amount
- Status
- Related Accounting Receipt / Payment

### 3. Implementation Period

After the investor pays, royalty does not start immediately.

Royalty start calculation:

```text
Royalty Start Date = Investment Payment Date + Implementation Duration
```

Royalty due date calculation:

```text
First Royalty Due Date = Royalty Start Date + Royalty Payment Interval
```

Example:

```text
Payment Date: 01 July 2026
Implementation Period: 20 days
Royalty Interval: 1 year
First Royalty Due Date: 21 July 2027
```

### 4. Royalty Schedule

System must auto-generate royalty schedule lines after the investment is confirmed.

Each royalty schedule line should contain:

- Investment Contract
- Investor
- Project
- Product
- Due Date
- Royalty Amount
- Royalty Rate
- Period Start Date
- Period End Date
- Payment Status: draft, due, paid, cancelled
- Related Accounting Payment / Receipt
- Internal Transfer Reference, if applicable

Example for 6 years with yearly royalty:

| Year | Due Date | Royalty Amount |
|---|---|---|
| Year 1 | Royalty Start + 1 year | Amount based on rule |
| Year 2 | Royalty Start + 2 years | Amount based on rule |
| Year 3 | Royalty Start + 3 years | Amount based on rule |
| Year 4 | Royalty Start + 4 years | Amount based on rule |
| Year 5 | Royalty Start + 5 years | Amount based on rule |
| Year 6 | Royalty Start + 6 years | Amount based on rule |

Example for 6 years with half-yearly royalty:

- Total royalty lines = 12
- Each due date every 6 months after royalty start date

### 5. Royalty Amount Calculation

Support two calculation types.

#### Percentage Based

```text
Royalty Amount = Investment Amount × Royalty Percentage
```

Example:

```text
Investment Amount = 100,000
Royalty Rate = 12%
Royalty Amount = 12,000
```

#### Fixed Amount Based

```text
Royalty Amount = Fixed Royalty Amount
```

### 6. Accounting Receipt / Payment Integration

The investment money received from the investor must connect with Odoo Community accounting/invoicing.

Required flow:

1. Investor creates/pays investment.
2. System creates or links an accounting receipt/payment entry.
3. The investment contract must show payment status.
4. Royalty withdrawal/payment to investor should also create or link an accounting payment entry.

Suggested implementation options:

- Incoming investment money: use `account.payment` with inbound payment type, or customer invoice/payment if current module already follows invoice flow.
- Royalty withdrawal/payment: use `account.payment` with outbound payment type to investor.

Do not hard-code accounting journals. Add configuration for:

- Investment Receipt Journal
- Royalty Payment Journal
- Investment Liability Account / Income Account, depending on accounting decision
- Royalty Expense Account

### 7. Withdrawal Flow

When royalty becomes due, investor/company can process withdrawal/payment.

Royalty withdrawal should:

- Show due royalty lines
- Allow creating payment from due line
- Mark royalty line as paid after payment is posted/reconciled
- Store payment reference
- Show paid date
- Prevent duplicate payment for same royalty line

Possible statuses:

- Draft
- Confirmed
- Running
- Royalty Due
- Paid
- Completed
- Cancelled

### 8. Internal Project/Product Transfer

This is a key feature.

Sometimes company wants to internally transfer an investor's investment from one project/product to another project/product.

There are two transfer types:

#### A. Company Internal Transfer / Private Transfer

The company can move/reallocate the investment internally from one real estate project/product to another, for example from a land development package to an apartment construction package.

Important rule:

- Investor will NOT see this transfer.
- Investor portal/report should still show original investment product/project, unless business manually decides otherwise.
- Company backend users can see full transfer history.
- Royalty calculation must continue based on original investor agreement unless the company chooses to recalculate internally.

Example:

Original:

```text
Investor: Mr. Rahman
Original Project: Green Valley Land Development Project
Original Product: Green Valley 3 Katha Plot Development Package
Investment: 1,000,000
Royalty: 12% yearly
```

Company internally transfers investment to:

```text
New Project: Lake City Apartment Development Project
New Product: Lake City Apartment Construction Investment Package
```

Investor still sees:

```text
Green Valley Land Development Project / Green Valley 3 Katha Plot Package
Royalty schedule unchanged
```

Company sees:

```text
Original allocation: Green Valley Land Development Project
Current internal allocation: Lake City Apartment Development Project
Transfer Type: Company Private Transfer
```

#### B. Investor Requested Transfer / Visible Transfer

If investor requests transfer from one project/product to another, this transfer should be visible to investor.

Rules:

- Investor can see transfer request/status.
- Company can approve/reject.
- Royalty schedule may be recalculated if new product/project has different royalty rule.
- System must store old and new schedule history.
- Investor should see updated investment after approval.

### 9. Transfer Data Requirements

Create a transfer model with fields:

- Transfer Reference
- Investment Contract
- Investor
- Transfer Type: internal_private / investor_requested
- Old Project
- Old Product
- New Project
- New Product
- Transfer Date
- Effective Date
- Reason
- Visibility to Investor: boolean
- Recalculate Royalty: boolean
- Old Royalty Rule Snapshot
- New Royalty Rule Snapshot
- Status: draft, submitted, approved, rejected, cancelled
- Approved By
- Approved Date
- Notes

### 10. Transfer Logic

For company private transfer:

```text
visibility_to_investor = False
Do not change investor-facing product/project fields.
Update internal allocation fields only.
Royalty schedule remains unchanged by default.
```

For investor requested transfer:

```text
visibility_to_investor = True
After approval, update investor-facing product/project if required.
If recalculate_royalty = True, cancel future unpaid royalty lines and generate new schedule from effective date.
Paid royalty lines must never be modified.
```

### 11. Investor Portal / Investor View

Investor should see:

- Investment amount
- Product name
- Project name, only if allowed
- Investment date
- Implementation end date
- Royalty start date
- Royalty schedule
- Paid royalty history
- Due royalty
- Withdrawal/payment status
- Visible transfer requests only

Investor should NOT see:

- Company internal private transfer
- Internal allocation project/product
- Internal transfer reason
- Backend accounting configuration
- Hidden company notes

### 12. Company Backend View

Company users should see:

- Original investor agreement
- Current internal allocation
- Royalty schedule
- Payments/receipts
- Transfer history
- Internal/private transfer records
- Investor-visible transfer records
- Reports by original project/product
- Reports by current internal project/product

### 13. Reporting Requirements

Add reports/filters for:

- Total investment by project
- Total investment by product
- Total investment by investor
- Upcoming royalty due
- Overdue royalty
- Paid royalty
- Pending withdrawals
- Internal transfer history
- Investor requested transfer history
- Original project vs current internal project
- Project-wise liability
- Product-wise royalty obligation

### 14. Access Rights / Security

Suggested groups:

- Investment User
- Investment Manager
- Accounting User
- Investor Portal User

Rules:

- Investment User can create/view normal investment contracts.
- Investment Manager can approve investment, generate royalty schedule, and perform transfers.
- Accounting User can create/post receipt/payment entries.
- Investor Portal User can only see their own investment and visible transfers.
- Only manager can see private internal transfer.

---

## Suggested Technical Design for Odoo

### New / Extended Models

#### 1. `investment.project`

Represents a project where investment products belong.

Fields:

- `name`
- `code`
- `description`
- `date_start`
- `date_end`
- `status`
- `company_id`
- `active`

#### 2. Extend `product.template`

Add investment configuration.

Fields:

- `is_investment_product`
- `investment_project_id`
- `min_investment_amount`
- `max_investment_amount`
- `implementation_duration`
- `implementation_duration_unit`
- `royalty_interval`
- `royalty_interval_unit`
- `royalty_tenure`
- `royalty_tenure_unit`
- `royalty_type`
- `royalty_percentage`
- `fixed_royalty_amount`
- `royalty_auto_generate`

#### 3. `investment.contract`

Main investor agreement.

Fields:

- `name`
- `partner_id`
- `product_id`
- `project_id`
- `investment_amount`
- `investment_date`
- `payment_date`
- `implementation_duration`
- `implementation_duration_unit`
- `implementation_end_date`
- `royalty_start_date`
- `royalty_interval`
- `royalty_interval_unit`
- `royalty_tenure`
- `royalty_tenure_unit`
- `royalty_type`
- `royalty_percentage`
- `fixed_royalty_amount`
- `state`
- `receipt_payment_id`
- `company_id`
- `currency_id`
- `original_project_id`
- `original_product_id`
- `internal_project_id`
- `internal_product_id`

#### 4. `investment.royalty.line`

Royalty schedule/payment line.

Fields:

- `contract_id`
- `partner_id`
- `project_id`
- `product_id`
- `period_start_date`
- `period_end_date`
- `due_date`
- `royalty_amount`
- `state`
- `payment_id`
- `paid_date`
- `transfer_id`
- `company_id`
- `currency_id`

#### 5. `investment.transfer`

Internal/investor transfer history.

Fields:

- `name`
- `contract_id`
- `partner_id`
- `transfer_type`
- `old_project_id`
- `old_product_id`
- `new_project_id`
- `new_product_id`
- `transfer_date`
- `effective_date`
- `reason`
- `visible_to_investor`
- `recalculate_royalty`
- `state`
- `approved_by`
- `approved_date`
- `old_rule_snapshot`
- `new_rule_snapshot`
- `note`

#### 6. Settings Model

Add settings in `res.config.settings`:

- `investment_receipt_journal_id`
- `royalty_payment_journal_id`
- `investment_account_id`
- `royalty_expense_account_id`

---

## Main Methods / Functions Needed

### Product / Contract

- `_onchange_product_id()`
  - Pull project and default royalty rules from product.

- `_compute_implementation_end_date()`
  - Calculate payment/investment date + implementation duration.

- `_compute_royalty_start_date()`
  - Usually same as implementation end date.

- `action_confirm_investment()`
  - Validate amount.
  - Create/link accounting receipt.
  - Generate royalty schedule.
  - Move state to confirmed/running.

- `action_cancel_investment()`
  - Cancel only if no paid royalty or posted accounting restriction.

### Royalty

- `generate_royalty_schedule()`
  - Create schedule lines according to tenure and interval.

- `_calculate_royalty_amount()`
  - Percentage/fixed calculation.

- `action_create_royalty_payment()`
  - Create outbound account payment.

- `action_mark_paid()`
  - Mark royalty line paid after payment confirmation.

### Transfer

- `action_submit_transfer()`
- `action_approve_transfer()`
- `action_reject_transfer()`
- `action_cancel_transfer()`
- `_apply_private_internal_transfer()`
- `_apply_investor_visible_transfer()`
- `_recalculate_future_royalties()`

Important: never modify already paid royalty lines during transfer.

---

## Workflow Diagram

```mermaid
flowchart TD
    A[Create Investment Product] --> B[Link Product with Project]
    B --> C[Investor Invests Money]
    C --> D[Create Investment Contract]
    D --> E[Create/Link Accounting Receipt]
    E --> F[Calculate Implementation End Date]
    F --> G[Calculate Royalty Start Date]
    G --> H[Generate Royalty Schedule]
    H --> I[Royalty Due]
    I --> J[Create Royalty Payment / Withdrawal]
    J --> K[Mark Royalty Paid]
```

---

## Timeline Diagram

```mermaid
gantt
    title Investment Royalty Timeline
    dateFormat  YYYY-MM-DD
    section Investment
    Investor Payment           :milestone, pay, 2026-07-01, 0d
    Implementation Period      :impl, 2026-07-01, 20d
    Royalty Starts             :milestone, start, 2026-07-21, 0d
    First Royalty Cycle        :cycle1, 2026-07-21, 365d
    First Royalty Due          :milestone, due1, 2027-07-21, 0d
```

---

## Transfer Diagram

```mermaid
flowchart TD
    A[Existing Investment Contract] --> B{Transfer Type?}
    B -->|Company Private Transfer| C[Update Internal Project/Product Only]
    C --> D[Investor Cannot See Transfer]
    C --> E[Royalty Schedule Usually Unchanged]
    B -->|Investor Requested Transfer| F[Submit Transfer Request]
    F --> G[Manager Approval]
    G --> H{Recalculate Royalty?}
    H -->|No| I[Update Visible Project/Product Only]
    H -->|Yes| J[Cancel Future Unpaid Royalty Lines]
    J --> K[Generate New Future Royalty Schedule]
    I --> L[Investor Can See Transfer]
    K --> L
```

---

## Example Scenarios

### Scenario 1: Land Development Investment with 20 Days Implementation and Yearly Royalty

Input:

- Company Type: Real estate / land developer company
- Investor: Mr. Rahman
- Project: Green Valley Land Development Project
- Product: Green Valley 3 Katha Plot Development Investment Package
- Investment Amount: BDT 10,00,000
- Payment Date: 01 July 2026
- Implementation Period: 20 days
- Implementation Work Meaning: land preparation, boundary planning, project file processing, utility planning, and initial mobilization
- Royalty Interval: 1 year
- Royalty Rate: 12%
- Tenure: 6 years

Expected:

- Implementation End Date: 21 July 2026
- Royalty Start Date: 21 July 2026
- First Royalty Due Date: 21 July 2027
- Royalty Amount Per Year: BDT 1,20,000 if the 12% rate is yearly
- Total Royalty Lines: 6 yearly royalty lines
- Investor statement shows the real estate project/product selected in the contract.

### Scenario 2: Apartment Development Project with 6-Year Half-Yearly Royalty

Input:

- Investor: Ms. Farhana
- Project: Lake City Apartment Tower Project
- Product: Apartment Construction Investment Package - Unit Share
- Investment Amount: BDT 20,00,000
- Royalty Rate: 9% yearly
- Tenure: 6 years
- Payment Interval: Every 6 months

Expected:

- Total royalty lines: 12
- If `royalty_rate_period_type = annual_rate`, yearly royalty is BDT 1,80,000 and each half-yearly line is BDT 90,000.
- If `royalty_rate_period_type = per_interval`, each half-yearly line is BDT 1,80,000.
- Recommended default: annual_rate. For half-yearly payments, yearly royalty amount should be divided by 2.
- Report should show project-wise royalty liability for Lake City Apartment Tower Project.

### Scenario 3: Company Private Internal Transfer Between Real Estate Projects

Input:

- Investor originally invested in: Green Valley 3 Katha Plot Development Investment Package.
- Original visible project: Green Valley Land Development Project.
- Company internally reallocates the fund to: Lake City Apartment Construction Investment Package.
- New internal project: Lake City Apartment Tower Project.
- Reason: internal project cash-flow planning, land acquisition delay, construction priority, or management decision.
- Transfer type: Company Private Internal Transfer.

Expected:

- Investor portal still shows Green Valley Land Development Project and Green Valley 3 Katha Plot Development Investment Package.
- Investor royalty schedule remains based on the original agreement unless manager selects a future recalculation policy.
- Backend shows original visible project/product and current internal allocation project/product.
- Private transfer is visible only to Investment Manager/Admin users.
- Investor must not see the internal project movement in portal, statement, PDF, or API/RPC access.

### Scenario 4: Investor Requested Transfer to Another Property Project

Input:

- Investor requests transfer from Green Valley Land Development Project / 3 Katha Plot Development Package.
- Target project: Riverside Commercial Plaza Project.
- Target product: Commercial Space Revenue Share Investment Package.
- Manager approves.
- Recalculate royalty enabled.

Expected:

- Investor can see transfer request, submitted date, approval status, old project/product, and new approved project/product.
- Paid royalty lines remain unchanged and locked.
- Future unpaid royalty lines are cancelled or replaced according to the approved transfer policy.
- New royalty lines are generated from the effective transfer date.
- Contract visible project/product is updated because this is investor-requested and approved.

## Validation Rules

- Investment amount cannot be less than product minimum amount.
- Investment amount cannot exceed product maximum amount if maximum is set.
- Product must be marked as investment product.
- Investment product must have linked project.
- Royalty percentage must be greater than or equal to 0.
- Implementation duration cannot be negative.
- Tenure must be greater than 0.
- Royalty interval must be greater than 0.
- Do not allow duplicate royalty payment for the same line.
- Do not edit paid royalty lines.
- Do not expose private transfer in portal.
- Do not allow transfer approval without new project/product.

---

## Menus Needed

Main menu: Investment Management

Submenus:

- Projects
- Investment Products, can open product filtered by investment products
- Investment Contracts
- Royalty Schedule
- Royalty Payments / Withdrawals
- Investment Transfers
- Reports
- Configuration

---

## Views Needed

### Product Form

Add new notebook/page: Investment Configuration

### Investment Contract

Views:

- Tree
- Form
- Search
- Kanban optional

Smart buttons:

- Royalty Lines
- Receipt/Payment
- Transfers

### Royalty Schedule

Views:

- Tree
- Form
- Pivot/Graph optional

Filters:

- Due this month
- Overdue
- Paid
- Unpaid
- By investor
- By project

### Transfer

Views:

- Tree
- Form
- Search

Filters:

- Private Transfer
- Investor Requested
- Pending Approval
- Approved
- Rejected

---

## Portal Requirements, Optional but Recommended

Portal pages:

- My Investments
- Investment Details
- Royalty Schedule
- Royalty Payment History
- Transfer Requests, only visible transfer

Portal must filter by logged-in partner only.

---

## Development Notes

- Follow Odoo 19 coding style if the module is for Odoo 19.
- Avoid hard-coded IDs.
- Use sequences for investment contract and transfer reference.
- Add chatter/thread tracking on contract and transfer models.
- Add access CSV and record rules.
- Add demo data for real estate examples: Green Valley Land Development Project, Lake City Apartment Tower Project, Riverside Commercial Plaza Project; products such as 3 Katha Plot Development Package, Apartment Construction Investment Package, and Commercial Space Revenue Share Package; at least two investors and sample royalty schedules.
- Add unit tests for date calculation, royalty generation, and transfer visibility.

---

## Test Cases

### Test 1: Royalty Date Calculation

Payment Date: 2026-07-01  
Implementation: 20 days  
Interval: 1 year  
Expected first due date: 2027-07-21

### Test 2: Yearly Royalty Lines

Tenure: 6 years  
Interval: yearly  
Expected lines: 6

### Test 3: Half-Yearly Royalty Lines

Tenure: 6 years  
Interval: 6 months  
Expected lines: 12

### Test 4: Private Transfer Visibility

Create private internal transfer.  
Expected: visible in backend for manager, hidden from investor portal.

### Test 5: Investor Transfer Recalculation

Approve investor transfer with recalculation.  
Expected: paid lines unchanged, future unpaid lines cancelled, new lines generated.

### Test 6: Duplicate Payment Prevention

Try to create payment twice for same royalty line.  
Expected: system blocks second payment.

---

## Real Estate Demo Data Recommendation

Use real-estate-specific demo records so the client can understand the flow clearly:

| Type | Example |
|---|---|
| Project 1 | Green Valley Land Development Project |
| Project 2 | Lake City Apartment Tower Project |
| Project 3 | Riverside Commercial Plaza Project |
| Product 1 | Green Valley 3 Katha Plot Development Investment Package |
| Product 2 | Apartment Construction Investment Package - Unit Share |
| Product 3 | Commercial Space Revenue Share Investment Package |
| Investor 1 | Mr. Rahman |
| Investor 2 | Ms. Farhana |
| Private Transfer Example | Green Valley Land Development -> Lake City Apartment Tower |
| Investor Visible Transfer Example | Green Valley Plot Package -> Riverside Commercial Plaza Package |

## Final Expected Outcome

After implementation, the module should support:

1. Investment products linked with projects.
2. Customer/investor investment contracts.
3. Implementation period before royalty starts.
4. Auto-generated royalty schedules.
5. Royalty payments/withdrawals connected with accounting.
6. Long-term royalty tenure, such as 6 years.
7. Flexible royalty interval: monthly, quarterly, half-yearly, yearly.
8. Company private internal transfer hidden from investor.
9. Investor requested transfer visible to investor.
10. Reports for investment, royalty, payment, and transfer tracking.
---

## Requirement Checklist and Acceptance Proof

This section is the agreed requirement checklist for the investment, royalty, and transfer feature. It is added for scope proof so the client and development team can clearly see what is included, what is optional, and what is not included.

**Client sign-off rule:** After approval of this checklist, any new requirement not listed here, or any item marked Optional / Phase 2 / Out of Scope / Change Request, must be treated as a separate change request with separate timeline and cost.

**Build Status Values:** `Pending`, `Implemented`, `Not Implemented`, `Deferred`, `Change Request`.

| Req ID | Requirement / Client Scenario | Scope Decision | Acceptance Criteria / Proof | Build Status |
|---|---|---|---|---|
| REQ-001 | Investment product configuration must be available on product page. | In Scope | Product form contains investment settings: is investment product, project, implementation duration, royalty interval, royalty duration, royalty rate/fixed amount. | Pending |
| REQ-002 | Investment product must be linked with a specific project. | In Scope | Investment contract stores both product_id and project_id copied from product configuration. | Pending |
| REQ-003 | Customer/investor can invest in a product under a project. | In Scope | Investment contract can be created for investor, product, project, amount, receipt date, and status. | Pending |
| REQ-004 | Investor funding receipt must be recorded before royalty schedule starts. | In Scope | Funding receipt/accounting reference is linked before contract confirmation or before schedule activation. | Pending |
| REQ-005 | Implementation/grace period must delay royalty start. | In Scope | Royalty start calculation includes implementation days/months before the first royalty interval. | Pending |
| REQ-006 | First royalty due date formula must be correct. | In Scope | First due date = funding/receipt date + implementation duration + royalty interval. | Pending |
| REQ-007 | Royalty tenure/duration must be configurable. | In Scope | System supports duration such as 1 year, 6 years, or other configured duration. | Pending |
| REQ-008 | Royalty interval must be configurable. | In Scope | Monthly, quarterly, six-monthly, and yearly intervals can be supported/configured. | Pending |
| REQ-009 | Royalty/interest amount must be calculated from configured rule. | In Scope | Royalty lines calculate amount using rate or fixed amount defined on product/contract. | Pending |
| REQ-010 | Royalty schedule lines must be generated automatically. | In Scope | Schedule is generated after contract confirmation according to duration and interval. | Pending |
| REQ-011 | Long-term royalty plan must support 6 years with 6-month or 1-year payments. | In Scope | Six-year yearly plan creates 6 lines; six-year half-yearly plan creates 12 lines. | Pending |
| REQ-012 | Investor money receive flow must connect with Odoo Community accounting receipt/payment. | In Scope | Contract stores account payment/move reference for money received from investor. | Pending |
| REQ-013 | Royalty withdrawal/payment must connect with accounting. | In Scope | Royalty line can create/link accounting payment or journal entry and store posted reference. | Pending |
| REQ-014 | Duplicate royalty withdrawal/payment must be prevented. | In Scope | System blocks second accounting payment for the same paid royalty line. | Pending |
| REQ-015 | Manager must see full investment, royalty, and transfer information. | In Scope | Backend menu/report access for authorized users only. | Pending |
| REQ-016 | Investor must see only allowed investment/royalty information. | In Scope | Portal/partner visibility must be filtered by logged-in investor/partner. | Pending |
| REQ-017 | Company private internal project transfer must be hidden from investor. | In Scope | Private transfer is visible in backend only and never shown in portal/investor statement. | Pending |
| REQ-018 | Private internal transfer must not reduce investor royalty rights. | In Scope | Investor continues receiving royalty based on original agreed contract unless business policy explicitly changes future lines. | Pending |
| REQ-019 | Investor-requested transfer must be visible to investor. | In Scope | Investor transfer request has status tracking: draft/submitted/approved/rejected/cancelled. | Pending |
| REQ-020 | Approved transfer can affect future royalty schedule according to policy. | In Scope | Paid lines remain locked; unpaid future lines may be recalculated/cancelled/regenerated based on transfer policy. | Pending |
| REQ-021 | Transfer log/history must be preserved. | In Scope | Transfer records include source project/product, target project/product, reason, requester, approver, date, and chatter/history. | Pending |
| REQ-022 | Access rights and record rules must protect private transfer data. | In Scope | Only internal authorized users can read private transfers; investor users cannot access them via portal or RPC. | Pending |
| REQ-023 | Reports must cover investment, royalty due/paid/unpaid, project exposure, and transfer. | In Scope | Tree/pivot/search filters or reports available for managers. | Pending |
| REQ-024 | Installment/EMI logic and investment/royalty logic must remain separate. | In Scope | Separate models/fields/methods are used to avoid calculation mistakes. | Pending |
| REQ-025 | Product configuration changes must not silently change existing contracts. | In Scope | Product values are copied/snapshotted into investment contract at confirmation. | Pending |
| REQ-026 | Accounting payment cancellation/reversal must update royalty status. | In Scope | If accounting reference is cancelled, linked royalty line returns to unpaid/cancelled-payment state as defined. | Pending |
| REQ-027 | Taxes, VAT, TDS, or deduction handling. | Optional / Change Request | Not included unless client gives exact tax/deduction rules and accounts. | Pending |
| REQ-028 | Principal return/refund at maturity. | Optional / Change Request | Not included unless client confirms principal return policy. | Pending |
| REQ-029 | Partial transfer of only part of investment amount. | Optional / Phase 2 | Not included in first phase unless separately approved. | Pending |
| REQ-030 | External payment gateway, automatic bank reconciliation, e-signature, or legal contract PDF. | Out of Scope | Not part of current module scope unless separately estimated. | Pending |

### Not Included Unless Separately Approved

| ID | Item | Scope Status |
|---|---|---|
| NI-001 | Automatic bank reconciliation with bank statements | Out of Scope |
| NI-002 | Online payment gateway integration | Out of Scope |
| NI-003 | Legal agreement PDF/e-signature workflow | Out of Scope |
| NI-004 | Dynamic profit-sharing based on actual project profit/loss | Out of Scope unless client replaces fixed royalty rule |
| NI-005 | Tax/VAT/TDS deduction automation | Change Request unless tax rules are confirmed |
| NI-006 | Principal refund or buy-back at maturity | Change Request unless business policy is confirmed |
| NI-007 | Partial transfer/split of one investment into multiple projects | Phase 2 unless approved |
| NI-008 | Multi-company or multi-currency special handling | Change Request unless required |
| NI-009 | Mobile app for investor | Out of Scope |
| NI-010 | Any feature not listed in this checklist | Change Request |

### Final Client Acceptance Statement

- The client confirms that the requirements listed above are the agreed scope for the investment and royalty feature.
- The client understands that private internal transfers are for company backend reporting only and must not be visible to investors.
- The client understands that investor-requested transfers are visible to the investor and must follow approval workflow.
- The client understands that accounting integration means linking receipts/payments/journal entries in Odoo Community accounting; advanced bank automation is not included unless separately approved.
- Any requirement not listed in this checklist will be considered a change request.

Client Name: ____________________  Date: ____________________

Client Signature: _______________  Company Representative: ____________________

Developer/Implementer: __________  Date: ____________________
