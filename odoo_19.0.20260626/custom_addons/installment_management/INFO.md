# INFO.md — Module Overview

What `installment_management` is and how its pieces fit. For dev conventions read
AGENTS.md; for the roadmap PLAN.md; for the work log TASKS.md; for manual testing
QA_GUIDE.md.

**Version 19.0.2.1.10 · Odoo 19 CE · ~30,000 lines · 60+ models**
Accounting sits on standard `account` (works with the free `om_account_accountant` suite).

## What it does (business view)

A real-estate company sells two ways:

1. **Installment plans** — customer buys a plot/flat and pays monthly (booking
   money, down payment, monthly installments, penalties, reminders, portal).
2. **Investments** — an investor buys a share/product, pays the full amount up
   front, earns yearly **royalty**, and may renew until maturity.

Both feed one commission system:

```
Sale/payment happens
 ├─ Designation commissions  → seller's manager chain (MLM cascade), rates per
 │                             designation per payment-type, FROZEN at sale
 ├─ In-charge commissions    → small pool (e.g. 1%) split among the in-charge
 │                             employees added on the record (shares total 100%)
 ├─ Amount Split (investment)→ Company / Agency / In-charge / Special Bonus
 │                             (configured, SB pre-fills each sale) / Commission
 │                             (auto-fills as the remainder) — total 100%
 └─ Company deduction        → 12.5% (configurable) retained from EVERY
                               commission before payout (service charge)
Withdrawal → vendor bill: Dr Commission Expense (gross)
                          Cr Commission Retention Income (deduction)
                          Cr Account Payable (net)   → Withdrawal Slip PDF
```

**The money rules (enforced, blocking):**
- Company% + Agency% + In-charge% + Special Bonus% + Commission% = 100 (product
  level, project overrides). Commission% is a **real computed field** (100 −
  Company − Agency − In-charge − SB), recomputed on every save regardless of
  how the record was edited — not just an onchange suggestion (v19.0.2.1.4
  fixed a bug where the onchange-only version could look correct on screen but
  silently fail to save). Special Bonus's configured value is a DEFAULT that
  pre-fills onto each sale, where it stays editable; if a sale overrides it,
  Company absorbs exactly the difference so that sale's total is still exactly
  100.
- Commission% must equal the sum of designation Investment-Sale rates — but
  (v19.0.2.1.5) this is enforced ONLY when editing a designation rule LINE,
  never when saving the project/product itself. Setting up a project/product
  never blocks on the rules screen being out of sync; the project/product form
  shows a live, informational (non-blocking) status of the rules total vs.
  Commission % instead. Intended flow: set the project/product split first
  (Commission auto-computes), then align the designation rules to match.
- In-charge shares per record must total exactly 100 when recipients are
  selected. With no recipient, the full configured amount is frozen as an
  Unallocated In-charge Pool — and auto-allocated + auto-posted at funding to
  the project's **Unsettled Amount Destination** (Company or Agency). Global
  Settings are only the default for new projects; each project's final choice
  and agency partner are frozen on the investment at confirmation. Special
  Bonus's own undistributed remainder follows the same frozen route.
- Percentage/rate fields use the named **Commission Rate** Decimal Accuracy.
  Calculations and 100% validations use that same live precision, while money
  continues to use currency rounding; increasing rate decimals therefore does
  not corrupt accounting totals.
- "**Paid as sold**": everything (cascade, first-year rates, the single Year-2-onward renewal structure, in-charge rates, and unsettled routing) freezes at confirmation — promotions/edits never change past contracts.
- Year 2 onward repeats one lower frozen designation/in-charge structure; the saving vs Year 1 is recorded to the company bucket with a structured breakdown and note (no journal entry — no money moves).

## Access levels (v19.0.2.1.6)

Two INDEPENDENT axes, each User → Manager → Administrator, assignable per
employee on Settings → Users (shown as two separate app selectors, e.g. an
employee can be Installment Manager but only Investment User):

| Axis | User | Manager | Administrator |
|---|---|---|---|
| **Installment** | view/create own plans | confirm, cancel, all installment ops | everything Manager can (no extra restricted field yet) |
| **Investment** | view/create investments, edit royalty tenure/interval | + post royalty (incl. early), terminate/reset, in-charge pool allocation, funding, transfer approve/reject | + see/set **Royalty Type, Royalty Percent, Fixed Royalty Amount** — the rate that determines investor payout |

The Royalty rate fields are fully **hidden** (not just readonly) from anyone
below Investment Administrator, on the investment form AND on the product/
project preset forms (gating both closes the bypass of editing the preset
instead of the investment). Royalty Tenure/Interval stay open to Investment
User/Manager. A handful of genuinely shared actions (commission approval/
withdrawal/balance-adjustment, the combined Help page, dashboard PDF) accept
EITHER Installment or Investment Manager/User.

Existing users were auto-migrated on upgrade to hold both axes at their prior
tier (nobody lost access); the new Administrator tier was NOT auto-granted to
anyone — assign it explicitly to whoever should see the royalty rate.

## Feature map → where in the UI

| Feature | Menu / place |
|---|---|
| Installment plans, schedules, payments | Installments |
| Commission records / withdrawals / targets / dashboard | Commissions |
| Balance Adjustments (loans/tickets/bonuses/penalties) + Employee Balances | Commissions (+ dashboard button) |
| Commission Rules (all streams + one Renewal Rate from Year 2 onward; formerly "Designation Commission Rules") | Commissions |
| In-charge Commissions + In-charge Report | Commissions AND Investments |
| Investment records, royalty, transfers, tiers | Investments |
| Royalty Withdraw (investor balances + payouts) | Investments → Royalty Withdraw |
| Amount Splits + Amount Split Report | Investments |
| Split/in-charge/renewal/deduction configuration | Product form + Project form |
| System defaults (deduction %, accounts, journals) | Settings → Installment Management |
| Customer/investor/employee portals | /my/… + public /installment/check |

## Commission streams (commission.record.stream_type)

booking · down · installment (plan payments) · invest_sale (at investment
confirm) · invest_renewal (yearly, same frozen Year-2-onward structure, cron) · incharge (both sides) ·
special_bonus (investment: skipped same-designation uplines, Year-1 + renewal) ·
royalty (investor payout) · referral/legacy (historic).

Every record stores gross `commission_amount`, frozen `deduction_percent`,
`deduction_amount`, `net_amount`. Withdrawal balances are NET.

## Key models (the ones you'll touch most)

| Model | Role |
|---|---|
| installment.plan / installment.schedule | plan + monthly schedule lifecycle |
| investment.record | investor stake: confirm → post funding + auto-activate → mature/terminate |
| investment.royalty.line / investment.renewal.line | yearly payout schedules (crons) |
| designation.commission.rule / .line | per-designation rate config (`.year.rate` kept only for legacy migration) |
| installment.plan.commission.structure / investment.commission.structure | frozen snapshots |
| mlm.commission.engine | all cascade/distribution logic (AbstractModel) |
| investment.amount.split | initial splits + renewal-year company adjustments |
| investment.incharge.pool / .allocation | frozen unassigned in-charge liability + later allocations/reversals |
| investment.incharge.line / installment.plan.incharge.line | in-charge (`incharge.year.rate` kept only for legacy migration) |
| commission.record → commission.withdrawal → account.move | earn → payout → books |

## Accounting objects (auto-provisioned by hooks.py on install/upgrade)

- Investment Liability account (23010 range) — credited at funding
- Royalty Expense account (62030 range)
- Commission Expense account — withdrawal bill debit
- Commission Retention Income account (41010 range) — the company's deduction cut
- Investor Royalty Payable account (23210 range) — credited per investor at
  royalty posting, debited by Royalty Withdrawals
- Investment journal + configured purchase journal for withdrawal bills
- No silent fallbacks: missing config raises a UserError naming the setting

## Reports (PDF unless noted)

Installment plan · schedule · comprehensive · customer analytics ·
Amount Split (record print + date-range wizard, also Excel) ·
In-charge Commission (date-range wizard, also Excel) · **Withdrawal Slip**
(gross/deduction/net per commission) · commission dashboard export.

## Employee balance & adjustments (v19.0.2.0.21)

- Balance = net approved unconsumed commissions + open credit adjustments − open
  debit adjustments − pending withdrawals. Same number on the employee form,
  the Employee Balances page, and the withdrawal form.
- **Debit adjustment** (loan/advance, ticket bought for the employee, penalty):
  recovered from commissions immediately at confirm — Dr Commission Expense
  (gross) / Cr Retention Income / Cr Employee Advances (net). Shortfall = the
  employee's negative balance (needs the Settings toggle), auto-settles as new
  commissions are approved.
- **Credit adjustment** (bonus/correction): Dr Adjustment Expense / Cr Employee
  Balance Clearing at confirm; paid out through a normal withdrawal whose bill
  carries the matching Dr Clearing line — clearing nets to zero per employee.
- Everything is manager-only to confirm, sequence-numbered (ADJ…), chattered,
  and visible per employee via the Adjustments smart button.

## When do commissions get approved? (v19.0.2.0.24)

Commissions are always CREATED at the sale event but only APPROVED (withdrawable)
when the backing money is confirmed in accounting:

| Commission | Created at | Auto-approved when |
|---|---|---|
| Installment (booking/down/installment) | invoice confirm | plan invoice paid / in payment |
| Investment year-1 (sale + referral + in-charge) | investment confirm | **every year-1 royalty payment posted** (funding approves nothing) |
| Investment renewal year N (employee + in-charge) | investment confirm (whole tenure generated up front) | **every royalty payment of year N (and all earlier years) is posted** |
| Royalty staff share / investor royalty | royalty payment | royalty payment posted |

The investor's own royalty payout is `commission_type = 'investor_royalty'`
("Investor Royalty"), distinct from `'direct'` ("Direct Sales", an
employee's own sale) since v19.0.2.0.32 — it has no `employee_id` and no
longer shows under a "None" group or inflates Direct-Sales analytics.

Renewal commissions link to the backing royalty line (`royalty_line_id`) and are
listed on the royalty schedule form ("Linked Commissions" page). Approving them
earlier — manually, in bulk, by import or RPC — is blocked server-side until the
royalty payment posts. A commission year can be backed by several royalty
periods (quarterly = 4); the Renewal Commissions tab shows "X of Y paid — N
left" per year, and approval happens only when the whole year is paid. The
first payment of a year GENERATES the year's commission records in the new
**Partial** state (full-year amounts, not withdrawable); the last payment
approves them — the chain repeats every year until maturity.

Renewal years are anchored on `royalty_start_date` and hard-capped at the
royalty schedule's last year (v19.0.2.0.31): a 3-year tenure gives renewal
years [2, 3] exactly, regardless of implementation delay — there is never a
renewal-commission year without a royalty year behind it.

The investment form's In-charge tab shows the project's default in-charge people
the moment a product is selected, plus a Live Pool Preview (Year-1 %, Year-2+ %,
pool amount, and which owner — project or product — the config resolves from).
Dashboard quick-nav: "Installment Plan" + "Investment Plan" create buttons, and
the "Commission Rules" card (formerly Designation Rules).

## Conventions QA should know

- **Deduction rounding** is per commission record (each is separately payable to
  a specific employee) — summed deductions may differ from "12.5% of summed
  gross" by cents, exactly like per-line tax rounding on invoices.
- **Investment Type presets** (project): Normal = 15-day implementation delay,
  Shareholder = 75 days; both propose the standard 82/6/11/1 allocation +
  12.5% service charge and require a complete allocation to save.
- **Reset to Draft** exists for confirmed, unfunded, nothing-paid investments
  AND for confirmed installment plans (manager only in both cases) — it removes
  confirm-time artifacts for reconfiguration; the plan variant also cancels the
  auto-confirmed Sales Order (unlike investment funding, a plan's SO is never
  left in draft, so there's nothing to "keep").
- Cancelled royalty lines are hidden by default (filter reaches them); the
  smart-button count shows active lines only.
- **In-charge totals are enforced at SAVE time** on all three line models
  (investment, plan, project-default) via a hard constraint, not just at
  confirm — a bad total (e.g. 90 or 110) can never be persisted, closing the
  gap where a project's own default distribution had never been validated.
- **First-Period Extra %** (delayed-implementation royalty compensation) lives
  on the INVESTMENT, not the project. The project only holds an optional policy
  cap (`first_period_extra_max_percent`). The investment records the actual
  delay (`delayed_days`, computed from `actual_implementation_end_date`) and the
  approval decision (`first_period_extra_percent`/`reason`/`approved_by`/
  `approved_date`, manager-only, auto-stamped) — naturally frozen since nothing
  is recomputed from the project.
- `royalty_percentage`/`royalty_type`/`fixed_royalty_amount`/interval/tenure
  fields are readonly in the UI once a product is selected — they're always
  overwritten from the product/project at confirm, so editing them was a no-op
  that's now honestly reflected instead of silently discarded.
- `referrer_employee_id` (Referred By) is required in the UI and blocks confirm
  if empty — it drives the entire commission cascade.

## Special Bonus (SB) — investments AND installment plans (v19.0.2.1.3)

SB rewards upline employees who were skipped from normal commission. Its
percentage is **configured on Project/Product** (directly below the In-charge
field, project overrides product) as a **default**, part of the 100% split
equation there — and it **pre-fills onto each sale** (investment or plan),
where the admin can still adjust it per sale, same UX as In-charge.

- **Nearest-per-designation normal commission**: when the seller's chain holds
  two employees of the same designation, only the nearest is paid that
  designation's commission. The farther one is skipped and becomes SB-eligible.
  Frozen at the commission snapshot (paid as sold) — this also fixed the
  duplicate-designation pool overrun.
- **Investment SB**: `sb_percent` (Year 1) + `sb_renewal_percent` (Year 2
  onward) on the investment, editable in draft, pre-filled from
  `project.split_special_bonus_percent` / `renewal_special_bonus_percent`
  (product overridden by project). If the sale keeps the configured default,
  Company is unchanged; if the admin overrides SB per sale, **Company absorbs
  exactly that difference**, so `company + agency + commission + in-charge + SB
  = 100` exactly for every sale. Admin picks recipients from the eligible
  skipped uplines and assigns shares (up to 100%); the undistributed remainder
  is retained by the company (`sb_adjustment` amount split per year, no
  journal — no cash moves). SB commissions are generated at confirm (Pending)
  and approve with their year's royalty payment, exactly like in-charge; 12.5%
  deduction applies.
- **Installment-plan SB**: `sb_percent` on the plan, pre-filled the same way;
  per-payment distribution (mirrors plan in-charge) — every collected payment
  carves `sb_percent` of the payment and shares it among the selected skipped
  uplines; the undistributed part stays with the company residual. Generated
  and approved with each collected payment.
- **Eligibility is enforced** on both sides: recipients must be eligible
  skipped uplines and can never be a normal-commission recipient.
- UI: a **Special Bonus tab** on both the investment and the plan form (SB rate
  input, eligible skipped-upline list, recipients); Special Bonus % fields on
  the product & project forms, under In-charge.
- Models: `investment.sb.candidate` / `investment.sb.line`,
  `installment.plan.sb.candidate` / `installment.plan.sb.line`. Stream
  `special_bonus`, commission type `sb_bonus`.

## Explicitly inactive / parked

- Special Bonus is now built on BOTH sides. Nothing SB-related is parked.
- Agency payee entity, multi-currency journal entries, pool-overrun warning:
  see TODO.md.
