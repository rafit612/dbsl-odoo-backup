# Investment Management Functional Testing Guide

**Module:** Installment EMI Management (`installment_management`)  
**Feature Scope:** Investment, Royalty, Investor Transfer, Investor Portal, Investment Accounting  
**Odoo Version:** Odoo 19 Community  
**Module Version:** 19.0.2.0.7  
**Audience:** Functional QA Developer / Functional Tester  
**Prepared:** 2026-06-25

## 1. Purpose and How to Use This Document

This guide is for testing the investment part of the `installment_management` module only. It verifies project-based investment rules, investment products, investor contracts, funding, royalty schedules, royalty payments, transfers, portal visibility and accounting integration.

Do not request new features while executing this guide. Mark each case as Pass or Fail based on the expected result. For every failure, capture the exact record reference, screenshot, user role, steps performed and error message.

Test first as Administrator or Installment Manager. Then repeat the portal cases as an investor portal user.

## 2. Scope

### 2.1 In Scope

- Project-level investment and royalty defaults
- Product-level fallback investment and royalty rules
- Customer-specific investor transfer permission
- Investment contract creation and confirmation
- Funding posting
- Royalty schedule generation and calculation
- Royalty due processing
- Royalty payment posting
- Internal/private transfers
- Investor-visible transfers
- Transfer schedule recalculation
- Investor portal list/detail visibility
- Investment accounting settings and entries
- Security and access behavior for investment records

### 2.2 Out of Scope

- Normal installment sale workflow
- Sale order payment structure
- Installment EMI schedule testing
- Product real estate specification testing except fields needed for investment
- Employee commission withdrawal workflow except royalty/referral records created from investment
- SMS/email delivery testing
- Full accounting report testing

## 3. Environment and Access

| Item | Value |
|---|---|
| Odoo URL | `http://localhost:8069` |
| Database | `odoo19ce` |
| Module | `installment_management` |
| Required user | Administrator or Installment Manager |
| Portal user | Investor contact with portal access |

Before test execution, confirm the module is installed and upgraded:

| Check | Expected Result |
|---|---|
| Apps module version | `19.0.2.0.7` or newer |
| Main menu | Installment Management appears |
| Investment menus | Investments menu contains Investor Stakes, Investment Transfers, Royalty Configuration and Royalty Lines. Investment Tiers may appear as a legacy menu, but it is not required for the new project-first flow. |
| Project menu | Real Estate Projects appears under Installment Management |

## 4. Business Rule Summary

### 4.1 Rule Priority

Investment contracts copy rules in this order:

1. Customer transfer override
2. Project investment rule
3. Product fallback rule

If a product is linked to a real estate project, project values have priority over product values. Product values are used only where project values are empty.

### 4.2 Customer Transfer Permission

On the investor contact, field **Investor Transfer Permission** controls investor-visible transfers:

| Value | Behavior |
|---|---|
| Use Project/Product Rule | Use normal project/product transfer permission |
| Always Allow | This investor can do investor-visible transfer even if project/product blocks it |
| Block | This investor cannot do investor-visible transfer even if project/product allows it |

### 4.3 Royalty Formula

For percentage royalty:

`Cycle Royalty = Investment Amount x Annual Royalty Percent x Interval Months / 12`

Example:

| Input | Value |
|---|---|
| Investment Amount | 1,000,000 |
| Annual Royalty Percent | 12% |
| Royalty Interval | 6 months |
| Cycle Royalty | 60,000 |

Calculation:

`1,000,000 x 12% x 6 / 12 = 60,000`

For fixed royalty:

`Cycle Royalty = Fixed Royalty Amount`

## 5. Base Test Data

Create this data before executing the test cases.

### 5.1 Project

Menu:

`Installment Management > Real Estate Projects`

Create project:

| Field | Value |
|---|---|
| Name | Green Valley Project |
| Real Estate / Investment Project | Enabled |
| Minimum Investment | 1,000,000 |
| Maximum Investment | 5,000,000 |
| Implementation Duration | 90 |
| Implementation Duration Unit | Days |
| Royalty Interval | 6 |
| Royalty Interval Unit | Months |
| Royalty Tenure | 5 |
| Royalty Tenure Unit | Years |
| Royalty Type | Percentage |
| Annual Royalty Percent | 12 |
| Allow Investor Transfer | Enabled |

### 5.2 Product

Menu:

`Products > Products`

Create product:

| Field | Value |
|---|---|
| Product Name | Green Valley 5 Year Investment |
| Investment Product | Enabled |
| Real Estate Project | Green Valley Project |
| Minimum Investment | 500,000 |
| Maximum Investment | 4,000,000 |
| Implementation Duration | 30 Days |
| Royalty Interval | 1 Year |
| Royalty Tenure | 2 Years |
| Annual Royalty Percent | 10 |
| Allow Investor Transfer | Disabled |

Expected priority:

Project values must win over product values because the product belongs to Green Valley Project.

### 5.3 Investor Contact

Menu:

`Contacts`

Create contact:

| Field | Value |
|---|---|
| Name | Mr. Karim |
| Email | karim.investor@example.test |
| Phone | 01700000001 |
| Investor Transfer Permission | Use Project/Product Rule |

### 5.4 Optional Referrer Employee

Create or identify an employee if referral commission needs to be tested.

| Field | Value |
|---|---|
| Employee | Sales Referrer A |
| Manager | Any manager employee |
| Job Position | A designation with referral/royalty commission rule |

## 6. Functional Test Cases

### TC-INV-001: Module Menus Are Visible

| Item | Detail |
|---|---|
| Priority | High |
| Role | Administrator / Installment Manager |
| Precondition | Module installed |

Steps:

1. Log in as Administrator.
2. Open Installment Management.
3. Check Real Estate Projects menu.
4. Open Investments menu.
5. Check Investor Stakes, Investment Transfers, Royalty Configuration and Royalty Lines.

Expected Result:

- New investment menus are visible. If Investment Tiers is present, treat it as legacy compatibility only.
- Menus open without server error.

Evidence:

- Screenshot of menu list.

### TC-INV-002: Investment Accounting Defaults Auto Set

| Item | Detail |
|---|---|
| Priority | High |
| Role | Administrator |
| Precondition | Module installed or upgraded |

Steps:

1. Go to Settings.
2. Open Installment Management settings.
3. Find Accounting Configuration.
4. Check Investment & Royalty Accounting fields.

Expected Result:

| Field | Expected |
|---|---|
| Receipt Journal | Bank or Cash journal auto-selected |
| Royalty Journal | Bank or Cash journal auto-selected |
| Investment Account | Investment Liability or suitable liability/income account |
| Royalty Expense | Royalty Expense or suitable expense account |

Pass Criteria:

- No field is empty.
- User can manually change fields if needed.
- Upgrade does not overwrite an already selected value.

### TC-INV-003: Project Rule Can Be Configured

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Open `Installment Management > Real Estate Projects`.
2. Create or open Green Valley Project.
3. Enter all values from section 5.1.
4. Save.
5. Reopen the project.

Expected Result:

- All investment royalty fields save correctly.
- Monetary fields use company currency.
- Boolean Allow Investor Transfer saves correctly.

### TC-INV-004: Product Fallback Rule Can Be Configured

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Open `Products > Products`.
2. Create Green Valley 5 Year Investment.
3. Enable Investment Product.
4. Link Real Estate Project to Green Valley Project.
5. Enter fallback product values from section 5.2.
6. Save and reopen.

Expected Result:

- Product saves successfully.
- Product is available in Investment Product field on investor contract.
- Product note informs that project rules are used first.

### TC-INV-005: Project Rule Has Priority Over Product Rule

| Item | Detail |
|---|---|
| Priority | Critical |
| Role | Installment Manager |
| Precondition | Sections 5.1, 5.2 and 5.3 completed |

Steps:

1. Go to `Installment Management > Investments > Investor Stakes`.
2. Create a new investment.
3. Select Investor = Mr. Karim.
4. Select Investment Product = Green Valley 5 Year Investment.
5. Enter Investment Amount = 1,000,000.
6. Check the auto-filled fields before saving.

Expected Result:

The investment record uses project values:

| Field | Expected Value |
|---|---|
| Visible Project | Green Valley Project |
| Implementation Duration | 90 |
| Implementation Unit | Days |
| Royalty Interval | 6 |
| Royalty Interval Unit | Months |
| Royalty Tenure | 5 |
| Royalty Tenure Unit | Years |
| Royalty Type | Percentage |
| Annual Royalty Percent | 12 |
| Allow Investor Transfer | Enabled |

Fail Condition:

- If product values 30 days, 1 year, 2 years or 10% appear when project values are filled.

### TC-INV-006: Product Fallback Works When Project Rule Is Empty

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Create a second project named Fallback Test Project.
2. Enable Real Estate / Investment Project.
3. Leave project royalty fields empty or zero.
4. Create a product linked to this project.
5. Fill product royalty values:
   - Implementation Duration = 45 Days
   - Royalty Interval = 3 Months
   - Royalty Tenure = 2 Years
   - Annual Royalty Percent = 9
6. Create an investment using that product.

Expected Result:

- Investment copies product values because project rule is empty.
- Project still fills the Visible Project field.

### TC-INV-007: Minimum Investment Validation

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Create investment using Green Valley 5 Year Investment.
2. Enter Amount = 500,000.
3. Save or Confirm.

Expected Result:

- Odoo blocks the record.
- Error says amount is below minimum.
- Minimum is checked from project rule: 1,000,000.

### TC-INV-008: Maximum Investment Validation

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Create investment using Green Valley 5 Year Investment.
2. Enter Amount = 6,000,000.
3. Save or Confirm.

Expected Result:

- Odoo blocks the record.
- Error says amount exceeds maximum.
- Maximum is checked from project rule: 5,000,000.

### TC-INV-009: Confirm Investment Generates Royalty Schedule

| Item | Detail |
|---|---|
| Priority | Critical |
| Role | Installment Manager |

Steps:

1. Create investment:
   - Investor = Mr. Karim
   - Product = Green Valley 5 Year Investment
   - Amount = 1,000,000
   - Investment Date = 2026-06-25
2. Save.
3. Click Confirm.
4. Open Royalty Schedule tab.

Expected Result:

- State changes to Confirmed.
- Royalty lines are generated.
- Royalty Schedule tab is read-only; manual line creation is not available.
- Total line count = 10.
- Each line expected amount = 60,000.
- First due date is based on investment date until funding is posted.

Calculation:

`1,000,000 x 12% x 6 / 12 = 60,000`

### TC-INV-010: Post Funding Creates Accounting Entry

| Item | Detail |
|---|---|
| Priority | Critical |
| Role | Installment Manager |
| Precondition | Confirmed investment exists |

Steps:

1. Open confirmed investment.
2. Click Post Funding.
3. Open Funding Entry smart button.

Expected Result:

- Funding Status = Funded.
- Funding Date is set to today.
- Accounting move is posted.
- Move has two lines:

| Debit/Credit | Account |
|---|---|
| Debit | Bank/Cash journal liquidity account |
| Credit | Investment Liability / configured investment account |

- Move is linked to investment contract.
- Royalty schedule is regenerated from funding date.

### TC-INV-011: Funding Regenerates Royalty Dates

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Use an investment confirmed before funding.
2. Note first royalty due date.
3. Click Post Funding.
4. Recheck implementation start, implementation end and first due date.

Expected Result:

Example if funding date is 2026-06-25:

| Field | Expected |
|---|---|
| Implementation Start | 2026-06-25 |
| Implementation End | Around 2026-09-23 |
| First Royalty Due | Around 2027-03-23 |

### TC-INV-012: Activate Investment

| Item | Detail |
|---|---|
| Priority | Medium |
| Role | Installment Manager |

Steps:

1. Open confirmed/funded investment.
2. Click Activate.

Expected Result:

- State changes to Royalty Active.
- Referral commission is generated if referrer and commission rules exist.
- No duplicate referral commission is created if Activate is clicked again or repeated through edge paths.

### TC-INV-013: Royalty Cron Marks Lines Due

| Item | Detail |
|---|---|
| Priority | Medium |
| Role | Technical QA / Functional QA with developer mode |

Steps:

1. Find a royalty line with due date today or earlier.
2. Confirm line state is Upcoming.
3. Run scheduled action Investment: Distribute Due Royalties, or call the cron from developer mode.
4. Reopen the royalty line.

Expected Result:

- Line changes to Due.
- Royalty commission record is created for investor share.
- Staff royalty commission is created if royalty config and referrer hierarchy exist.
- No duplicate royalty commission should be created for the same line on repeated cron run.

### TC-INV-014: Post Royalty Payment

| Item | Detail |
|---|---|
| Priority | Critical |
| Role | Installment Manager |

Steps:

1. Go to `Installment Management > Investments > Royalty Lines`.
2. Open an Upcoming or Due royalty line.
3. Click Post Royalty Payment.
4. Open the payment accounting entry.

Expected Result:

- Royalty line state = Paid.
- Paid Amount = expected royalty amount.
- Paid Date is set.
- Accounting move is posted.
- Move has two lines:

| Debit/Credit | Account |
|---|---|
| Debit | Royalty Expense |
| Credit | Bank/Cash liquidity account |

- The move is linked to investment and royalty line.

### TC-INV-015: Paid Royalty Line Protection

| Item | Detail |
|---|---|
| Priority | Medium |
| Role | Normal Installment User and Manager |

Steps:

1. Log in as a normal installment user.
2. Open a paid royalty line.
3. Try to edit expected amount, period start, period end or due date.
4. Repeat as Installment Manager.

Expected Result:

- Normal user cannot edit protected values on paid line.
- Manager can edit if business permission allows it.

### TC-INV-016: Fixed Royalty Amount

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Create project Fixed Royalty Project.
2. Set Royalty Type = Fixed Amount.
3. Set Fixed Royalty Amount = 75,000.
4. Set Royalty Interval = 6 Months.
5. Set Royalty Tenure = 2 Years.
6. Create product linked to project.
7. Create investment amount = 1,000,000.
8. Confirm.

Expected Result:

- Schedule line count = 4.
- Each royalty line amount = 75,000.
- Amount is not calculated from annual percent.

### TC-INV-017: Internal Private Transfer

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Open `Installment Management > Investments > Investment Transfers`.
2. Create transfer for an existing investment.
3. Transfer Type = Company Private Transfer.
4. Select New Project.
5. Set Schedule Policy = Keep Royalty Schedule.
6. Enter reason.
7. Submit, Approve and Post Transfer.

Expected Result:

- Transfer state = Posted.
- Investment internal project/product changes.
- Investor-visible project/product does not change.
- Transfer is not visible in investor portal.
- Investor transfer permission is not required for this transfer type.

### TC-INV-018: Investor Requested Transfer Allowed by Project

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |
| Precondition | Project Allow Investor Transfer = Enabled; contact permission = Use Project/Product Rule |

Steps:

1. Create transfer.
2. Transfer Type = Investor Requested Transfer.
3. Select New Project.
4. Set Schedule Policy = Keep Royalty Schedule.
5. Submit, Approve and Post.

Expected Result:

- Transfer is posted.
- Investment visible project changes.
- Transfer visible to investor = True.
- Transfer appears in investor portal.

### TC-INV-019: Investor Requested Transfer Blocked by Project

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Disable Allow Investor Transfer on the project.
2. Keep investor permission = Use Project/Product Rule.
3. Create Investor Requested Transfer.
4. Try to save or submit.

Expected Result:

- Odoo blocks the investor-visible transfer.
- Error explains transfer is not allowed for investor/contract.
- Company Private Transfer remains allowed.

### TC-INV-020: Customer Always Allow Override

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Keep project Allow Investor Transfer disabled.
2. Open investor contact.
3. Set Investor Transfer Permission = Always Allow.
4. Create Investor Requested Transfer.
5. Submit, Approve and Post.

Expected Result:

- Transfer is allowed because customer override has priority.
- Transfer is visible in investor portal.

### TC-INV-021: Customer Block Override

| Item | Detail |
|---|---|
| Priority | High |
| Role | Installment Manager |

Steps:

1. Enable project Allow Investor Transfer.
2. Open investor contact.
3. Set Investor Transfer Permission = Block.
4. Create Investor Requested Transfer.
5. Try to save or submit.

Expected Result:

- Transfer is blocked because customer override has priority.
- Error appears.

### TC-INV-022: Recalculate Future Unpaid Royalty Lines

| Item | Detail |
|---|---|
| Priority | Critical |
| Role | Installment Manager |

Steps:

1. Create and confirm investment with 10 royalty lines.
2. Mark/pay the first royalty line.
3. Create Investor Requested Transfer.
4. Set Schedule Policy = Recalculate Future Unpaid Lines.
5. Set Effective Date after the first paid line.
6. Approve and Post Transfer.
7. Open investment royalty schedule.

Expected Result:

- Paid line remains Paid and unchanged.
- Future unpaid lines from effective date are cancelled.
- New future lines are generated using the new product/project rule.
- New lines have transfer reference.

### TC-INV-023: Terminate Investment

| Item | Detail |
|---|---|
| Priority | Medium |
| Role | Installment Manager |

Steps:

1. Open an active or confirmed investment with unpaid royalty lines.
2. Click Terminate.

Expected Result:

- Investment state = Terminated.
- Pending/Due royalty lines become Cancelled.
- Paid lines remain Paid.

### TC-INV-024: Mature Investment

| Item | Detail |
|---|---|
| Priority | Medium |
| Role | Installment Manager |

Steps:

1. Open active investment.
2. Click Mark Matured.

Expected Result:

- Investment state = Matured.
- Existing paid history remains unchanged.

### TC-INV-025: Investor Portal List

| Item | Detail |
|---|---|
| Priority | High |
| Role | Portal Investor |

Steps:

1. Grant portal access to Mr. Karim.
2. Log in as Mr. Karim.
3. Open My Account.
4. Click Investments.

Expected Result:

- Only Mr. Karim investment records are visible.
- List shows reference, product, project, amount, first royalty and status.
- Investor cannot see another investor's investment.

### TC-INV-026: Investor Portal Detail

| Item | Detail |
|---|---|
| Priority | High |
| Role | Portal Investor |

Steps:

1. Open an investment from portal list.

Expected Result:

- Detail page shows:
  - Product
  - Project
  - Amount
  - Investment date
  - Funding date
  - Implementation end
  - Royalty start
  - First royalty due
  - Royalty paid
  - Royalty pending
  - Schedule lines

### TC-INV-027: Portal Transfer Visibility

| Item | Detail |
|---|---|
| Priority | High |
| Role | Portal Investor |

Steps:

1. Create one Company Private Transfer.
2. Create one Investor Requested Transfer.
3. Log in as investor.
4. Open investment detail page.

Expected Result:

- Investor Requested Transfer is visible.
- Company Private Transfer is hidden.

### TC-INV-028: Access Rights for Normal User

| Item | Detail |
|---|---|
| Priority | Medium |
| Role | Normal Installment User |

Steps:

1. Log in as a user in Installment / User group.
2. Open investment menus.
3. Try to create or edit investment records and transfers.
4. Try to approve transfer.

Expected Result:

- User access follows access rights.
- Only manager can approve/reject transfers.
- User cannot unlink restricted records.

### TC-INV-029: Accounting Community Compatibility

| Item | Detail |
|---|---|
| Priority | Medium |
| Role | Administrator |

Steps:

1. Confirm Odoo Community `account` app is installed.
2. Optionally install Odoo 19 Accounting Community module if required by business.
3. Recheck investment accounting settings.
4. Post funding and royalty payment.

Expected Result:

- Feature works with standard Community accounting records.
- Extra accounting community modules are not mandatory.
- Funding and royalty payment moves post successfully.

### TC-INV-030: Upgrade Safety

| Item | Detail |
|---|---|
| Priority | High |
| Role | Administrator / QA Developer |

Steps:

1. Note existing investment accounting settings.
2. Upgrade module with `-u installment_management`.
3. Reopen settings.

Expected Result:

- Existing selected settings are preserved.
- Missing settings are auto-filled.
- Existing investment records remain accessible.
- Existing royalty lines retain state and amounts.

## 7. Negative and Edge Test Cases

| Case ID | Scenario | Expected Result |
|---|---|---|
| NEG-001 | Investment amount is 0 | Validation error |
| NEG-002 | Product has no project and investment requires project | Validation error |
| NEG-003 | Royalty interval is 0 | Validation error |
| NEG-004 | Royalty tenure is shorter than interval | Validation error |
| NEG-005 | Fixed royalty type with amount 0 | Validation error |
| NEG-006 | Post funding twice | Error: funding already posted |
| NEG-007 | Pay already paid royalty line | Error: already paid |
| NEG-008 | Pay cancelled royalty line | Error: cancelled line cannot be paid |
| NEG-009 | Investor-visible transfer when blocked | Validation/UserError |
| NEG-010 | Portal user opens another investor investment URL | Redirect or access denied |

## 8. Test Execution Report Template

| Field | Value |
|---|---|
| Tester Name | |
| Test Date | |
| Odoo Version | |
| Module Version | |
| Database | |
| Browser | |
| User Roles Tested | |
| Total Test Cases | |
| Passed | |
| Failed | |
| Blocked | |
| Notes | |

## 9. Defect Report Template

| Field | Value |
|---|---|
| Defect ID | |
| Test Case ID | |
| Severity | Critical / High / Medium / Low |
| Module Area | Project / Product / Investment / Royalty / Transfer / Portal / Accounting |
| Steps to Reproduce | |
| Expected Result | |
| Actual Result | |
| Screenshot/Video | |
| Record Reference | |
| User Role | |
| Browser/Environment | |
| Log Snippet | |
| Retest Result | |

## 10. QA Sign-Off Checklist

| Checklist Item | Pass/Fail | Notes |
|---|---|---|
| Project investment rules save correctly | | |
| Product fallback rules save correctly | | |
| Project rules override product rules | | |
| Customer transfer override works | | |
| Investment contract confirms and generates schedule | | |
| Funding accounting entry posts | | |
| Royalty calculation is correct | | |
| Royalty payment accounting entry posts | | |
| Private transfer works and stays hidden from portal | | |
| Investor transfer permission blocks/allows correctly | | |
| Future line recalculation preserves paid lines | | |
| Investor portal list/detail works | | |
| Access rights and manager approval work | | |
| Module upgrade preserves existing data | | |

## 11. Quick Smoke Test

Use this when there is not enough time for full regression.

1. Open Settings and confirm investment accounting defaults are set.
2. Create Green Valley Project with 12% annual royalty, 6 month interval, 5 year tenure.
3. Create Green Valley 5 Year Investment product linked to the project.
4. Create Mr. Karim contact.
5. Create investment for 1,000,000.
6. Confirm investment.
7. Verify 10 royalty lines, each 60,000.
8. Post funding.
9. Post one royalty payment.
10. Create one private transfer and one investor transfer.
11. Verify portal shows investor transfer only.

Smoke test passes if all 11 steps complete without server error and expected values match.
