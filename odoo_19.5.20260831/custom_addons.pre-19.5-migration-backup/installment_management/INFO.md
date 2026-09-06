# INFO.md — Module Overview

What `installment_management` is and how its pieces fit. For dev conventions read
AGENTS.md; for the roadmap PLAN.md; for the work log TASKS.md; for manual testing
QA_GUIDE.md.

**Version 19.0.2.0.16 · Odoo 19 CE · ~30,000 lines · 60+ models**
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
 ├─ Amount Split (investment)→ Company / Agency / Commission / In-charge /
 │                             Special Bonus buckets — must total 100%
 └─ Company deduction        → 12.5% (configurable) retained from EVERY
                               commission before payout (service charge)
Withdrawal → vendor bill: Dr Commission Expense (gross)
                          Cr Commission Retention Income (deduction)
                          Cr Account Payable (net)   → Withdrawal Slip PDF
```

**The money rules (enforced, blocking):**
- Company% + Agency% + Commission% + In-charge% + SpecialBonus% = 100
  (product level, project overrides).
- Commission% must equal the sum of designation Investment-Sale rates.
- In-charge shares per record must total exactly 100.
- "**Paid as sold**": everything (cascade, rates, renewal year tables, in-charge
  rate) freezes at confirmation — promotions/edits never change past contracts.
- Renewal years pay declining rates; the saving vs year 1 is recorded to the
  company bucket with a note (no journal entry — no money moves).

## Feature map → where in the UI

| Feature | Menu / place |
|---|---|
| Installment plans, schedules, payments | Installments |
| Commission records / withdrawals / targets / dashboard | Commissions |
| Designation Commission Rules (all streams + renewal year tables) | Commissions |
| In-charge Commissions + In-charge Report | Commissions AND Investments |
| Investment records, royalty, transfers, tiers | Investments |
| Amount Splits + Amount Split Report | Investments |
| Split/in-charge/renewal/deduction configuration | Product form + Project form |
| System defaults (deduction %, accounts, journals) | Settings → Installment Management |
| Customer/investor/employee portals | /my/… + public /installment/check |

## Commission streams (commission.record.stream_type)

booking · down · installment (plan payments) · invest_sale (at investment
confirm) · invest_renewal (yearly, declining, cron) · incharge (both sides) ·
royalty (investor payout) · referral/legacy (historic).

Every record stores gross `commission_amount`, frozen `deduction_percent`,
`deduction_amount`, `net_amount`. Withdrawal balances are NET.

## Key models (the ones you'll touch most)

| Model | Role |
|---|---|
| installment.plan / installment.schedule | plan + monthly schedule lifecycle |
| investment.record | investor stake: confirm → fund → activate → mature/terminate |
| investment.royalty.line / investment.renewal.line | yearly payout schedules (crons) |
| designation.commission.rule / .line / .year.rate | per-designation rate config |
| installment.plan.commission.structure / investment.commission.structure | frozen snapshots |
| mlm.commission.engine | all cascade/distribution logic (AbstractModel) |
| investment.amount.split | initial splits + renewal-year company adjustments |
| incharge.year.rate / investment.incharge.line / installment.plan.incharge.line | in-charge |
| commission.record → commission.withdrawal → account.move | earn → payout → books |

## Accounting objects (auto-provisioned by hooks.py on install/upgrade)

- Investment Liability account (23010 range) — credited at funding
- Royalty Expense account (62030 range)
- Commission Expense account — withdrawal bill debit
- Commission Retention Income account (41010 range) — the company's deduction cut
- Investment journal + configured purchase journal for withdrawal bills
- No silent fallbacks: missing config raises a UserError naming the setting

## Reports (PDF unless noted)

Installment plan · schedule · comprehensive · customer analytics ·
Amount Split (record print + date-range wizard, also Excel) ·
In-charge Commission (date-range wizard, also Excel) · **Withdrawal Slip**
(gross/deduction/net per commission) · commission dashboard export.

## Explicitly inactive / parked

- **Special Bonus**: field exists (readonly 0, in the equation) — owner will say
  when to activate, do not build unprompted.
- Agency payee entity, multi-currency journal entries, pool-overrun warning:
  see TODO.md.
