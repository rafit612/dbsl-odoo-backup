# TODO.md — Pending Work

Ordered by priority. Check PLAN.md for the reasoning behind each; check TASKS.md
before starting anything to avoid redoing finished work.

## Waiting on owner's go-ahead (do NOT start unprompted)

- [ ] **Special Bonus** (owner: "keep inactive, I will tell") — In-charge is DONE
  (v19.0.2.0.16); Special Bonus remains inactive. `split_special_bonus_percent`
  exists on project/product (readonly-0 in UI) and already participates in the
  100% equation. To activate: make the field editable, build distribution logic,
  ask owner who the payee is.
- [ ] **Agency entity** — an agent/agency partner field on `investment.record`
  (the 7% agency bucket currently has no payee). Consider agency payable journal
  entry at funding, and an Agency smart button/report.

## Ready to do (no blocker)

- [ ] **Commission pool overrun warning**: when total commission.record amounts for an
  investment exceed `amount_split.commission_amount`, warn (non-blocking) on the
  investment chatter and/or a dashboard indicator.
- [ ] **Port shell functional tests into `tests/`** (currently ad-hoc scripts; a
  consolidated 24-scenario master script exists — see TASKS.md 2026-07-10):
  amount split resolution/idempotency, INVEST cascade at confirm, paid-as-sold after
  promotion, renewal schedule + repeating Year-2-onward rates + cron, balance check both directions,
  commission deduction precedence + frozen-at-earn + net withdrawal + 2-line invoice split,
  in-charge (equation guard, share-100 guard, Year-1 + static Year-2-onward renewal distribution, above_base,
  plan per-payment, renewal-year company adjustment).
- [ ] **Multi-currency journal entries** for funding/royalty (`amount_currency` handling),
  then remove/relax `_check_company_currency`.

- [ ] **Maryland2 follow-ups**: extend presets/default-incharge copying to
  installment plans if the owner wants parity; consider a consolidated-payout
  preview widget for duplicate recipients (chatter warning exists).

- [ ] Consider porting the in-charge group-total constraint pattern
  (`_parent_field_name` on `incharge.line.mixin`) as documented prior art if a
  similar "sum must equal N" invariant is ever needed elsewhere (e.g. Special
  Bonus, if it's ever activated with its own per-record split).

## Small cleanups

- [ ] Duplicate field label warning: `royalty_schedule_count` and `royalty_line_ids`
  both labeled "Royalty Schedule" on investment.record.
- [ ] `commission.withdrawal._check_withdrawal_amount`: `@constrains` on non-writable
  computed field `available_balance` (warning at load).
- [ ] `sale.advance.payment.inv.advance_payment_method`: selection override should use
  `selection_add` (warning at load).
- [ ] Portal `/my/investments` pagination: `page` route param accepted but unused.
- [ ] Consider a smart button for renewal commissions on hr.employee (like Amount Splits).

## Explicitly rejected / parked (don't do without new instruction)

- Renewal (INVEST_TRAIL) rates inside the 100% balance equation — owner said the
  equation is about the sale-time split only.
- Splitting the funding journal entry into per-bucket credits (company/agency/commission
  liability accounts) — would double-count against the commission-expense-on-withdrawal
  flow; revisit only together with the Agency entity work.
