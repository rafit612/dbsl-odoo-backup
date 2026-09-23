# PLAN.md — Investment & Commission Roadmap

## 2026-09-10 — Module description redesign

Completed: modernize the module description using Bootstrap 4-compatible layout and inline styling, with static readable sections rather than JavaScript-dependent panels.

Completed: replace the generic festival graphic with a restrained promotion matching the existing banner; export a 2:1 cover with proportional fit and padding.

## 2026-09-09 — Odoo 20 Fest Offer

Completed the app-description promotion with locally packaged artwork and invoice submission links for the Odoo 20 Fest Offer.

Business goal: full real-estate investment lifecycle — investors buy shares/products,
money is split (Company / Agency / Commission), employees earn designation-based
commissions instantly and yearly, investors earn royalty — all frozen "as sold" and
fully connected to accounting.

## The money model (agreed with owner)

Every investment amount splits into exactly 100%:

```
Investment Amount (100%)
├── Company Amount  %   (e.g. 82) — company keeps (absorbs rounding remainder)
├── Agency Amount   %   (e.g. 7)  — agent/agency cut
├── Commission      %   (e.g. 10) — MUST equal Σ designation INVEST rates (enforced)
├── In-charge       %   (e.g. 1)  — pool split among per-record in-charge lines
│                                    (shares must total exactly 100%); only the
│                                    'percent' method is in this equation — the
│                                    'above_base' method lives on the premium
│                                    above base price, outside the 100%
└── Special Bonus   %   (0)       — INACTIVE placeholder (owner: "keep inactive")
```

Percentages live on **product**, **project overrides** if set. Validation is blocking
in BOTH directions (editing split % or editing designation rates).

Separately from the 100% split:
- **Renewal Commission** (INVEST_TRAIL): yearly from year 2 to maturity on the FULL
  amount, declining per-year rates per designation. NOT part of the 100% equation.
- **Royalty** to the investor per royalty schedule; staff royalty share cascades.

## Phases

### Done (see TASKS.md for detail)
1. Investment core review + 10 bug fixes (money-integrity guards, savepoints, ACL, portal).
2. Amount Split records + smart buttons + dedicated page + PDF/Excel date-range report wizard.
3. Investment Sale commission (INVEST) at CONFIRM + frozen commission snapshot ("paid as sold").
4. 100% balance validation, both directions, with `skip_commission_balance_check` escape hatch.
5. Renewal Commission (INVEST_TRAIL): yearly declining rates, schedule to maturity, cron, frozen per-year.
6. Company Commission Deduction: company retains a % (default 12.5) of every commission
   (installment AND investment) before payout — system default with project/product override,
   frozen at earn time, net-based withdrawal balance, 2-line accounting split (gross expense
   debit / retention income credit).
7. Withdrawal Slip PDF (gross / deduction / net per commission line).
8. **In-charge Commission** (both modules): pool on product/project (project overrides),
   two methods (percent-of-amount inside the 100% equation / above-base-price on the
   premium outside it), per-record in-charge lines whose shares must total exactly 100,
   optional declining renewal-year rate table (frozen per year on renewal lines),
   per-payment distribution on installment plans (rate frozen at confirm), renewal-year
   savings recorded as company-amount adjustment records with notes, record pages +
   date-range PDF/Excel wizard under both menus. NOTE: the owner's spec evolved —
   in-charge is now its OWN bucket beside Commission (not inside it).

### Next (owner will trigger; do NOT build unopposed)
9. **Special Bonus** — still INACTIVE ("keep inactive, I will tell"). The
   `split_special_bonus_percent` field exists on project/product (readonly-0 in the UI)
   and already participates in the 100% equation, so activating it later is: make the
   field editable + build its distribution logic + decide its payee.
10. **Agency entity** — who the 7% agency amount is paid to. Likely `res.partner` (external),
   distinct from `referrer_employee_id`. Then: agency payable accounting entry at funding.
11. **Commission pool overrun warning** — warn when actual commissions issued for an
   investment exceed its recorded Commission Amount (split.commission_amount).

### Later / known debt
- Multi-currency journal entries (currently refused by `_check_company_currency`).
- `expected_amount` semantics for LEGACY (tier/royalty.config) contracts still uses the
  investor-gets-all interpretation after the Issue-1 fix; if legacy pool semantics are
  ever needed, they must be re-specified.
- Renewal rates inside the 100% equation? Owner said no for now.
- Cosmetic: duplicate label warning (royalty_schedule_count vs royalty_line_ids),
  `@constrains` on non-writable `available_balance` in commission.withdrawal.
- Automated tests for investment/split/renewal flows currently live as shell scripts
  (see AGENTS.md testing checklist) — porting them into `tests/` would lock them in CI.

## Key architecture decisions (do not silently reverse)

- Sale commission fires at **CONFIRM** (investor pays full money up front), not funding/activation.
- Snapshot-first engines; live rules only for pre-snapshot records.
- `expected_amount` on royalty lines = investor payout; staff share ON TOP via ratio.
- Renewal schedule length always equals royalty tenure; missing year-rate ⇒ that
  designation earns 0 that year, schedule continues.
- Renewal start offset default 1 year; project > product override.
- No silent accounting fallbacks; `hooks.py` auto-provisions defaults instead.
- Commission deduction % resolves **project > product > system default** (same precedence
  pattern as everything else), frozen into `commission.record` at earn time — never
  recomputed retroactively when config/project/product changes later.
- Deduction applies uniformly to installment and investment commissions (same `commission.record` model, same fields).
- In-charge is a per-record distribution (lines with share %), NOT a designation cascade.
  Its rate/pool base freeze at confirmation (renewal lines carry frozen per-year values;
  installment plans carry a frozen plan rate). The company deduction applies to in-charge
  commissions like any other stream.
- Renewal-year savings (year-1 commission+in-charge pool minus what was actually paid that
  year) are recorded as `investment.amount.split` records of type 'renewal_adjustment'
  with an explanatory note — deliberately NO journal entry, because no money moves.

### Description character encoding fix — 2026-09-10

Converted non-ASCII description characters to numeric HTML entities so bullets, check marks, and punctuation survive parsers that default to Windows-1252. Visible text is unchanged. All 30 descriptions passed UTF-8/default and Windows-1252 parsing equivalence checks. Generator serialization now uses ASCII entities. Odoo runtime checks remain unavailable because the documented Odoo installation is missing; this change only affects store description encoding.

### Store theme refinement — 2026-09-10

Completed: native list bullets without duplicate decorative icons, preserved meaningful table check marks, subtle section backgrounds, accent card borders, and equal-height feature cards in responsive grids. Generator retains ASCII entity serialization to prevent garbled characters. All 30 pages passed encoding and source paragraph checks; all 60 desktop/mobile browser checks passed. Reviewed Odoo Apps vendor guidelines (https://apps.odoo.com/apps/vendor-guidelines): Bootstrap 4 and inline styling, no injected JavaScript. Existing requested promotions/external contact links remain documented exceptions. Runtime tests remain unavailable in the missing Odoo environment; only description presentation changed.

### September offer release clarification — 2026-09-10

Added the shared local September offer graphic and clarified: buy the Odoo 19 module now during the offer and receive the same module for Odoo 20 free when Odoo 20 is released, including 15 days of Odoo 20 support. Existing invoice contacts remain. Verified one identical image per paid module, no offer on free modules, and ASCII-safe HTML. Product banners and backups are unchanged. Odoo runtime tests remain unavailable in the documented environment; this is description-only work.
