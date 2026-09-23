# TODO.md — Pending Work

## 2026-09-10 — Module description redesign

- [x] Redesign the app description for desktop/mobile and synchronize the displayed module price with the manifest.

- [x] Use a module-specific offer banner and retain the original backup; export at 1600 × 800 without cropping.

## 2026-09-09 — Odoo 20 Fest Offer

- [x] Add the Odoo 20 Fest Offer banner, eligibility terms, 15 days of Odoo 20 support, and invoice contact links to the app description.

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
  promotion, renewal schedule + declining rates + cron, balance check both directions,
  commission deduction precedence + frozen-at-earn + net withdrawal + 2-line invoice split,
  in-charge (equation guard, share-100 guard, year-1 + renewal distribution, above_base,
  plan per-payment, renewal-year company adjustment).
- [ ] **Multi-currency journal entries** for funding/royalty (`amount_currency` handling),
  then remove/relax `_check_company_currency`.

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

### Description character encoding fix — 2026-09-10

Converted non-ASCII description characters to numeric HTML entities so bullets, check marks, and punctuation survive parsers that default to Windows-1252. Visible text is unchanged. All 30 descriptions passed UTF-8/default and Windows-1252 parsing equivalence checks. Generator serialization now uses ASCII entities. Odoo runtime checks remain unavailable because the documented Odoo installation is missing; this change only affects store description encoding.

### Store theme refinement — 2026-09-10

Completed: native list bullets without duplicate decorative icons, preserved meaningful table check marks, subtle section backgrounds, accent card borders, and equal-height feature cards in responsive grids. Generator retains ASCII entity serialization to prevent garbled characters. All 30 pages passed encoding and source paragraph checks; all 60 desktop/mobile browser checks passed. Reviewed Odoo Apps vendor guidelines (https://apps.odoo.com/apps/vendor-guidelines): Bootstrap 4 and inline styling, no injected JavaScript. Existing requested promotions/external contact links remain documented exceptions. Runtime tests remain unavailable in the missing Odoo environment; only description presentation changed.

### September offer release clarification — 2026-09-10

Added the shared local September offer graphic and clarified: buy the Odoo 19 module now during the offer and receive the same module for Odoo 20 free when Odoo 20 is released, including 15 days of Odoo 20 support. Existing invoice contacts remain. Verified one identical image per paid module, no offer on free modules, and ASCII-safe HTML. Product banners and backups are unchanged. Odoo runtime tests remain unavailable in the documented environment; this is description-only work.
