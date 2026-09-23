## 19.0.1.8.0 (2026-09-22) — deleting an investment entered by mistake

INV/2026/00442 was entered twice on 20 September. Terminate only cancelled its
unpaid royalty schedule: the ৳1,00,000 funding stayed in the books, 195
commissions stayed pending, and 10 approved commissions (৳12,250) sat in eight
agents' balances, withdrawable, on a terminated investment.

### Added — Delete Investment
- **New right "Investment: Delete"** (Extra Rights checkbox), implied by
  Investment Manager and Administrator, so one user can be given it without
  making them a manager. The button is on the investment form; the server
  refuses the call without the right, not just the button.
- **A confirmation that shows the money first**: the posted entries it will
  reverse (each with its amount), how many commissions will be cancelled and
  how much of that is approved and sitting in balances, the royalty periods and
  renewal years, and — when some commission has already been paid out — a table
  of those employees with the amount and their current balance. A reason is
  required.
- **What Delete does**, in one transaction:
  - reverses the posted funding accounting — the funding entry, the Paid
    receipt invoice and its IFR settlement — each reversal reconciled with its
    original, so every account nets to zero and both sides stay in the audit
    trail;
  - reverses posted in-charge pool allocations through the pool's own flow;
  - cancels every commission that has not been paid out — pending, partial and
    approved alike — so it leaves the employees' balances;
  - for commission already paid out (in a withdrawal), asks: **recover it** (a
    debit "Correction" balance adjustment per employee, left in Draft if the
    balance cannot take it and negative balances are off) **or leave it paid**;
  - cancels the unpaid royalty periods and renewal years;
  - keeps the investment, marks it **Deleted** and archives it: gone from every
    list, report and total, still openable by an administrator, showing who
    deleted it, when, why, and a summary of everything undone (also in chatter).
- **Refused when royalty was already paid to the investor** — that money has
  left the company, so it is not a data-entry mistake: reverse those royalty
  payments first. The confirmation says BLOCKED and offers no Delete button.
- `investment.record` gains `active` (every existing row active) — that is what
  takes a deleted investment out of searches and totals everywhere at once.

### Held on production, before this existed
The 10 approved commissions of the terminated INV/2026/00442 (৳12,250 across 8
agents) were set back to Pending so they could not be withdrawn. Nothing was
deleted; the Delete flow above is what finishes the job.

### Tests
`tests/shell/test_investment_delete.py` — 10 checks, run against a COPY OF
PRODUCTION with production's own installment_management 19.0.2.1.92, on the
real INV/2026/00442: the right, the confirmation contents, the three reversals
netting every account to zero with the receipt invoice reading Reversed, 205
commissions cancelled and exactly ৳12,250 leaving 8 balances, the record kept
as Deleted and hidden, no second delete, both answers to the paid-out question,
and the paid-royalty block. The purpose (14), two-step (13) and Employee Query
(11) suites were re-run on the same copy: 48/48. Browser walk: button,
confirmation, refusal without a reason, deletion, ribbon and summary.

