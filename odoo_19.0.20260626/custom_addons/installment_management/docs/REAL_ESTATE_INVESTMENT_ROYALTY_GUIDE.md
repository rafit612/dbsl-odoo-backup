# Real Estate Investment Royalty Guide

**Module:** `installment_management`
**Version:** `19.0.2.0.7`
**Audience:** Investment manager, accounts team, sales/referral users, portal support

## Purpose

This feature aligns the real estate investment workflow with the existing Installment Management module instead of creating a separate app. Investment products now carry the royalty rules, investment contracts copy those rules, accounting entries post funding and royalty payments, and the investor portal shows the investor-facing schedule.

## Alignment Plan

1. Project setup is the first rule source.
   - Use the Project form to mark a project as a real estate/investment project.
   - Configure project-level investment min/max, implementation duration, royalty interval, tenure, royalty type and transfer permission.

2. Product setup is the fallback rule source.
   - Use the Product form to mark a product as an investment product.
   - Link it with a real estate project.
   - Product investment rules are used only where the linked project rule is empty.

3. Investor/customer transfer permission can override project/product rules.
   - Use **Use Project/Product Rule** for normal behavior.
   - Use **Always Allow** for a specific investor even if project/product transfer is blocked.
   - Use **Block** for a specific investor even if project/product transfer is allowed.

4. Investment records are the contract layer.
   - Create the investor contract from Investments.
   - Select the investment product and investor.
   - The project/product rule fills visible project, implementation and royalty fields.
   - Confirm the record to generate the royalty schedule.

5. Funding is posted from the contract.
   - Use Post Funding when investor money is received.
   - The module creates an accounting entry: bank/cash debit and investment liability/income credit.
   - Funding date becomes the base date for implementation and royalty timing.

6. Royalty schedule is payable and auditable.
   - Royalty lines keep product, project, investor, due date and rate snapshots.
   - Due lines can be paid from the royalty line, creating an accounting entry.
   - Paid lines store paid amount, paid date and payment move.

7. Transfers are controlled separately.
   - Company private transfer changes internal project/product only.
   - Investor requested transfer changes the investor-visible project/product and can be shown in the portal.
   - Approved transfers can keep the old schedule or recalculate future unpaid lines.

8. Portal stays investor-facing.
   - Investors see investment product, project, funding date, implementation end, royalty start, first due date and schedule.
   - Only transfers marked visible to investor appear in the portal.

## Initial Setup Checklist

1. Go to **Settings > Installment Management > Accounting Configuration**.
2. Review the auto-filled investment accounting defaults:
   - **Receipt Journal**: bank/cash journal used for investor funding.
   - **Royalty Journal**: bank/cash journal used for investor royalty payments.
   - **Investment Account**: account credited when funds are received.
   - **Royalty Expense**: account debited when royalties are paid.
3. Change those defaults only if your accountant wants a different journal or account.
4. Go to **Projects** and open the real estate project.
5. Enable **Real Estate / Investment Project**.
6. Configure the project-level investment rule:
   - Minimum Investment
   - Maximum Investment
   - Implementation Duration
   - Royalty Interval
   - Royalty Tenure
   - Royalty Type
   - Annual Royalty Percent or Fixed Royalty Amount
   - Allow Investor Transfer
7. Go to **Products** and open the real estate product/package.
8. Enable **Investment Product**.
9. Link **Real Estate Project**.
10. Configure product fallback rules only when needed:
   - Minimum Investment
   - Maximum Investment
   - Implementation Duration
   - Royalty Interval
   - Royalty Tenure
   - Royalty Type
   - Annual Royalty Percent or Fixed Royalty Amount
   - Allow Investor Transfer
11. Save the product.

On module install or upgrade, the setup tries to auto-select a Bank journal first, then Cash. It also creates **Investment Liability** and **Royalty Expense** accounts if dedicated accounts do not already exist. Existing user-selected settings are kept.

## Rule Priority Example

Project: **Green Valley Project**

- Maximum Investment: 5,000,000
- Implementation Duration: 90 Days
- Royalty Interval: 6 Months
- Royalty Tenure: 5 Years
- Annual Royalty Percent: 12 percent
- Allow Investor Transfer: enabled

Product: **Green Valley 5 Year Investment**

- Linked Project: Green Valley Project
- Maximum Investment: 4,000,000
- Implementation Duration: 30 Days
- Annual Royalty Percent: 10 percent

When an investment contract uses this product, the contract uses the project values:

- Maximum Investment: 5,000,000
- Implementation Duration: 90 Days
- Royalty Interval: 6 Months
- Royalty Tenure: 5 Years
- Annual Royalty Percent: 12 percent
- Investor Transfer: allowed

Customer-specific transfer override:

- If investor **Mr. Karim** has **Investor Transfer Permission = Block**, investor-visible transfer is blocked even though the project allows transfer.
- If investor **Mr. Rahman** has **Investor Transfer Permission = Always Allow**, investor-visible transfer is allowed even if the project/product blocks transfer.

## Product Rule Examples

### Annual percentage royalty

- Investment amount: 1,000,000
- Annual royalty percent: 12 percent
- Royalty interval: 1 year
- Royalty tenure: 5 years
- Royalty per line: 120,000

### Half-yearly prorated royalty

- Investment amount: 1,000,000
- Annual royalty percent: 12 percent
- Royalty interval: 6 months
- Royalty tenure: 5 years
- Royalty per line: 60,000

### Fixed cycle royalty

- Fixed royalty amount: 50,000
- Royalty interval: 3 months
- Royalty tenure: 2 years
- Royalty per line: 50,000

## Contract Workflow

1. Open **Investments > Investor Stakes**.
2. Create a new investment.
3. Select **Investor**.
4. Select **Investment Product**.
5. Enter **Investment Amount**.
6. Confirm the auto-filled project, implementation and royalty rule.
7. Click **Confirm**.
8. Review the generated royalty schedule. Do not add royalty schedule lines manually; the module creates them from the selected project/product rule.
9. Click **Post Funding** once the investor payment is received.
10. Click **Activate** when the contract is ready for referral commission and normal royalty processing.

## Royalty Payment Workflow

1. Open **Investments > Royalty Schedule**.
2. Filter due or upcoming lines by due date.
3. Open a due royalty line.
4. Click **Post Royalty Payment**.
5. The module posts the accounting entry:
   - Debit: Royalty Expense
   - Credit: Bank or Cash
6. The line becomes paid and stores the payment entry.

## Transfer Workflow

1. Open **Investments > Investment Transfers** or use the Transfers smart button on an investment.
2. Select the investment contract.
3. Choose transfer type:
   - **Company Private Transfer** for internal allocation changes.
   - **Investor Requested Transfer** for visible investor-facing changes.
4. Select the new project and optional new investment product.
5. Choose schedule policy:
   - **Keep Royalty Schedule** to keep existing unpaid schedule.
   - **Recalculate Future Unpaid Lines** to cancel future unpaid lines and generate new ones from the effective date.
6. Submit the transfer.
7. A manager approves it.
8. Post the transfer.

## Investor Portal

Investors can open **My Account > Investments** to see:

- Reference
- Investment product
- Visible project
- Investment amount
- First royalty due date
- Maturity date
- Status
- Full royalty schedule
- Investor-visible transfer requests

Private company transfers are not shown in the portal.

## Operating Notes

- Product rules are copied onto the investment record so each contract keeps an audit-friendly snapshot.
- Changing the product on an investment refreshes product-based rule fields.
- Existing legacy tier-based investments still work when no investment product is selected, but tiers are not required for the new project-first investment product flow.
- Paid royalty lines are protected from normal user edits.
- Future unpaid royalty lines are cancelled and regenerated only when a transfer uses the recalculate policy.

## Quick Test Checklist

1. Create an investment product with project, royalty interval and tenure.
2. Create an investment record using that product.
3. Confirm it and verify royalty lines are generated.
4. Post funding and verify the funding accounting entry.
5. Mark a royalty line due and post royalty payment.
6. Create a private transfer and confirm the portal does not show it.
7. Create an investor requested transfer and confirm the portal shows it.
8. Recalculate future royalty lines from a transfer and confirm paid lines are preserved.
