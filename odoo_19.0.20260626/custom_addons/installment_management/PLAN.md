# PLAN.md — Investment & Commission Roadmap

Business goal: full real-estate investment lifecycle — investors buy shares/products,
money is split (Company / Agency / Commission), employees earn designation-based
commissions instantly and yearly, investors earn royalty — all frozen "as sold" and
fully connected to accounting.

## The money model (agreed with owner)

Every investment amount splits into exactly 100%:

```
Investment Amount (100%)
├── Company Amount  %   (e.g. 81) — company keeps (absorbs rounding remainder)
├── Agency Amount   %   (e.g. 6)  — agent/agency cut
├── In-charge       %   (e.g. 1)  — pool split among per-record in-charge lines
│                                    (shares must total exactly 100%); only the
│                                    'percent' method is in this equation — the
│                                    'above_base' method lives on the premium
│                                    above base price, outside the 100%
├── Special Bonus   %   (e.g. 1)  — DEFAULT on product/project (v19.0.2.1.3);
│                                    pre-fills each sale, editable per sale;
│                                    pool split among selected skipped
│                                    same-designation uplines, remainder to company
└── Commission      %   (auto = 100 - above) — SHOULD equal Σ designation INVEST
                                     rates; AUTO-FILLED as the remainder,
                                     read-only in the form
```

Percentages live on **product**, **project overrides** if set. Commission % is
computed, not entered. Validation is blocking only on THIS side's own 100%
total (v19.0.2.1.5, one-way): saving the project/product never blocks on
designation rates being out of sync — that's shown as an informational status
instead. The match is enforced from the OTHER side only: editing a designation
rule's rate that would desync an affected project/product is still blocked.
Intended flow: set the project/product split first (Commission auto-computes),
then align the designation rules to match it.

At the SALE, the admin can override the pre-filled SB % per investment/plan;
Company absorbs exactly the difference from the configured default, so the
5-way total for that specific sale is still always exactly 100.

Separately from the 100% split:
- **Renewal Commission** (INVEST_TRAIL): yearly from year 2 to maturity on the FULL
  amount, one Year-2-onward rate/amount per designation repeated until maturity. NOT part of the 100% equation.
- **Royalty** to the investor per royalty schedule; staff royalty share cascades.

## Phases

### Done (see TASKS.md for detail)
1. Investment core review + 10 bug fixes (money-integrity guards, savepoints, ACL, portal).
2. Amount Split records + smart buttons + dedicated page + PDF/Excel date-range report wizard.
3. Investment Sale commission (INVEST) at CONFIRM + frozen commission snapshot ("paid as sold").
4. 100% balance validation, both directions, with `skip_commission_balance_check` escape hatch.
5. Renewal Commission (INVEST_TRAIL): one static Year-2-onward structure, yearly schedule to maturity, cron, frozen at confirmation.
6. Company Commission Deduction: company retains a % (default 12.5) of every commission
   (installment AND investment) before payout — system default with project/product override,
   frozen at earn time, net-based withdrawal balance, 2-line accounting split (gross expense
   debit / retention income credit).
7. Withdrawal Slip PDF (gross / deduction / net per commission line).
8. **In-charge Commission** (both modules): pool on product/project (project overrides),
   two methods (percent-of-amount inside the 100% equation / above-base-price on the
   premium outside it), per-record in-charge lines whose shares must total exactly 100,
   one Renewal In-charge % from Year 2 onward (copied unchanged to every frozen renewal line),
   per-payment distribution on installment plans (rate frozen at confirm), renewal-year
   savings recorded as company-amount adjustment records with notes, record pages +
   date-range PDF/Excel wizard under both menus. NOTE: the owner's spec evolved —
   in-charge is now its OWN bucket beside Commission (not inside it).

9. Maryland2 QA report (2026-07-16): 6 bugs fixed (theme contrast, empty customer
   list, aggregates crash, zero-royalty confirm, in-charge type, receipt journal) +
   5 enhancements (investment presets + default in-charge distribution + save-time
   validation, first-period dividend override, reset-to-draft, cancelled-line
   filtering, duplicate-recipient warning); per-record deduction rounding documented
   as policy.
10. Payment-side hardening + Employee Balance Adjustments (2026-07-19): sudo'd the
    payment-triggered commission chain (CRITICAL: commissions silently never created /
    stuck pending for non-manager payers); NEW balance-adjustment subsystem — loans/
    purchases recovered from commissions with real journal entries, bonuses granted via a
    clearing account and paid out through withdrawals, optional self-recovering negative
    balance, Employee Balances page + dashboard button.
11. Owner follow-up (2026-07-19): closed the in-charge 100% bypass at its root
    (hard save-time constraint on all 3 line models, not just a confirm-time check);
    royalty fields readonly once a product is selected; Reset to Draft extended to
    installment plans (cancels the auto-confirmed Sales Order); product type
    auto-syncs off "Goods"; "Commission Rules" rename; Referred By required;
    First-Period Extra % relocated from project (policy cap only) to investment
    (the actual per-contract delay + approval decision, frozen, manager-only).

12. GitHub issues 56–63 (2026-07-19, external ChatGPT session): First/Next Year
    Rate on the INVEST line (#63), royalty payment posting + reversal + archive-only
    (#58/#62), royalty cron (#60), partial #61 gate, unique active royalty periods
    (#59), funding auto-activates (#57), Unallocated In-charge Pool (#56).
13. Royalty-driven commission approval (2026-07-19, v19.0.2.0.24): year-1
    commissions approve at FUNDING posting; renewal-year employee + in-charge
    commissions approve at their backing ROYALTY payment (date-based pairing:
    renewal year N ↔ royalty periods due on/before it, i.e. through year N-1),
    linked via royalty_line_id and shown on the royalty form; #61 gate completed
    for renewal commissions; in-charge split bucket now always resolves from the
    same owner as the payout; in-charge people + live pool preview shown in real
    time on the investment form; dashboard renames (Commission Rules,
    Installment Plan + new Investment Plan button).

14. **Special Bonus (SB) — DONE on BOTH sides (v19.0.2.1.3, 2026-07-20).**
    Normal commission pays only the nearest employee per designation (frozen at
    snapshot, paid as sold); skipped duplicate-designation uplines are the only
    ones eligible for SB. SB % is CONFIGURED on Project/Product (below the
    In-charge field, project overrides product) as a DEFAULT that pre-fills onto
    each sale and stays editable per sale (v19.0.2.1.3 — reversed the earlier
    "not on product/project" design after owner feedback). Commission %
    auto-fills as the remainder of Company/Agency/In-charge/SB. Investment:
    Year-1 + Year-2-onward rates; Company absorbs the difference between the
    sale's SB % and the configured default, keeping the split at exactly 100 for
    every sale; approves with its year's royalty payment. Installment plan:
    per-payment distribution (mirrors plan in-charge), approves with each
    collected payment. Undistributed SB stays with the company on both sides.
    Owner invariant: company + agency + commission + in-charge + SB = 100 exactly
    (next-year differences go to company).

15. **One-way designation validation + Unsettled Amount Destination (v19.0.2.1.5,
    2026-07-20).** Owner clarified the intended flow: configure the
    project/product's split first (Commission auto-computes), THEN align
    designation rules to match — the previous two-way validation (project
    blocked on rule mismatch, rule blocked on project mismatch) forced a
    specific edit order. Saving a project/product now only enforces its own
    100% total; the designation-rule match is enforced ONLY when editing a
    rule line (unchanged there), shown informationally (non-blocking) on the
    project/product form otherwise. Separately, client-requested: admin picks
    where unassigned pool money goes by default — Company (default) or
    Agency, one global setting — applied to Special Bonus's undistributed
    remainder and to the In-charge pool when no employee is selected (now
    auto-allocated + auto-posted at funding instead of sitting open for manual
    allocation later; the manual workflow itself is untouched for other cases).

16. **Installment/Investment permission split + Royalty rate gating
    (v19.0.2.1.6, 2026-07-22).** Owner wanted independent access levels per
    axis (an employee can be Installment Manager but only Investment User) —
    previously one shared group gated manager actions on both sides. Two
    independent User→Manager→Administrator hierarchies now exist
    (`group_installment_*` / `group_investment_*`); Investment Manager keeps
    every action the old shared manager group had, Investment Administrator
    adds exactly one new thing: see/set Royalty Type, Royalty Percent, and
    Fixed Royalty Amount (hidden entirely, not just readonly, from anyone
    below Admin — gated on the investment AND on the product/project preset,
    closing the bypass of editing the preset instead). Royalty Tenure/Interval
    remain open to Investment User/Manager (owner's explicit instruction).
    Existing users were auto-migrated to hold both axes at their current
    tier; nobody was auto-granted the new Administrator tier.

19. **Referral search widening + Investment Plan PDF (2026-07-25, v19.0.2.1.11).**
   `hr.employee.name_search` now also matches mobile/work phone and work/private
   email everywhere an employee is picked (Referred By, Sales Representative),
   plus the legacy Agent ID (`legacy_agent_code`) ONLY when
   `employee_information_a2z` is installed — a soft dependency detected via
   `'legacy_agent_code' in self._fields`, not a hard `depends`. New Investment
   Plan PDF report (Print button, `binding_type=report`) mirrors the existing
   Installment Plan report: investor info, investment/royalty summary, full
   royalty schedule, investor + authorized-representative signature blocks.
   See TASKS.md for the `res.partner` has-no-`mobile`-field gotcha this hit.
20. **Customer search by agent + Referral Upline display (2026-07-25, v19.0.2.1.12).**
   `res.partner.name_search` widened to also find a customer via their referring
   agent's mobile/work phone/Agent ID (cross-checks `investment.record`/
   `installment.plan`, sudo'd for the derivation only — never exposes those
   models' data to a user without access to them). Both Investment and
   Installment Plan forms now show a live, non-frozen "Referred By" upline
   chain — inline arrow text plus a full "Referral Hierarchy" tab — reusing
   `hr.employee.get_hierarchy_chain()`. See TASKS.md for detail.
21. **List-view search bar root-cause fix (2026-07-25, v19.0.2.1.13).** An
   owner-requested full audit ("read every py/xml file") found that the
   v19.0.2.1.11/.12 search widening only worked in the Many2one PICKER
   dropdown, not the list-view search bar (different ORM code path — relational
   `ilike` domains resolve to `display_name`, bypassing `name_search`).
   Added dedicated search-only fields (`referrer_contact_search`,
   `investor_contact_search`/`customer_contact_search`) with real `search=`
   methods on both `investment.record` and `installment.plan`, and gave
   `investment.record` a proper search view (it had none before). This is
   the release that actually delivers mobile/email/Agent-ID search from list
   browsing. See TASKS.md and AGENTS.md gotcha #19 for the ORM detail.

### Next (owner will trigger; do NOT build unopposed)
17. **Full Agency entity** — a first-class way to manage WHO the Agency is per
   investment/plan (not just a single global default), with its own commission
   rules etc., distinct from `referrer_employee_id`. NOTE: a MINIMAL piece of
   this already exists (`default_agency_partner_id` setting, v19.0.2.1.5) —
   just enough to let the Unsettled Amount Destination feature post a valid
   accounting entry when routing to Agency. That is NOT this full feature;
   don't treat its existence as this item being done.
18. **Commission pool overrun warning** — warn when actual commissions issued for an
   investment exceed its recorded Commission Amount (split.commission_amount).
   Concrete case (2026-07-20 CSV forensics, INV/2026/00059): a referrer chain
   with duplicate designations (2× Joint Director, 2× Board Director) paid
   11,200 designation commission against an 11,000 bucket — the rule-sum
   validation counts each designation once, the cascade pays each PERSON.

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

- **Installment and Investment are INDEPENDENT permission axes (v19.0.2.1.6)**
  — `group_installment_user/manager/admin` and `group_investment_user/manager/
  admin`, neither implies the other. Do not merge them back into one shared
  group. Investment Manager has every action the old shared manager group
  had; Investment Administrator adds ONLY the Royalty Type/Percent/Fixed
  Amount visibility+edit right. A handful of genuinely shared actions
  (commission approval/withdrawal/balance-adjustment, the Help page,
  dashboard PDF) accept EITHER axis's Manager/User — don't narrow those back
  to one axis, that would lock out legitimate single-axis staff.
- Commission APPROVAL events (v19.0.2.0.29): investment commissions — year-1 AND
  every renewal year — approve ONLY when their backing royalty payments are all
  posted (year-1 ↔ year-1 periods; renewal year N ↔ royalty year N periods, strictly
  sequential; gated server-side, Partial state while a year is partially paid). Funding approves NOTHING. The whole tenure of commission records is
  generated at CONFIRM. Installment commissions approve when the plan invoice is
  paid/in-payment. Nothing else auto-approves.

- The investor's own royalty payout is `commission_type='investor_royalty'`
  (v19.0.2.0.32), kept distinct from `'direct'` ("Direct Sales", an
  employee's own sale) — it has no `employee_id` and must never be counted
  in employee-facing "Direct Sales" totals or groupings.

- Normal designation commission on investments pays only the NEAREST upline per
  designation (v19.0.2.1.0). Duplicate-designation uplines are skipped and become
  the Special Bonus eligible pool. This is frozen at the commission snapshot
  (paid as sold); the live-rule fallback for pre-snapshot legacy contracts is NOT
  deduped (their behaviour stays frozen). Do not reintroduce paying every
  duplicate — that was the pool overrun.
- Special Bonus % is CONFIGURED on product/project (v19.0.2.1.3 — reversed the
  earlier "sale-only" design), part of the 100% equation there, and PRE-FILLS
  onto each new sale where it stays editable. Company + agency + commission +
  in-charge + SB = 100 EXACTLY on every sale (owner's hard invariant): at config
  time the four buckets sum to 100 with Commission auto-filled as the remainder;
  at sale time, if the admin overrides SB away from the configured default,
  Company absorbs exactly that difference (`company += config_sb - sale_sb`) so
  the total for that specific sale is still exactly 100 (next-year/undistributed
  differences still go to the company). Recipients must be eligible skipped
  uplines and can never also be a normal-commission recipient; shares may total
  up to (not exactly) 100 of the SB pool, remainder to the company. Investment
  SB approves with its year's royalty payment (reuses the royalty-driven gate);
  installment-plan SB is distributed per collected payment (mirrors plan
  in-charge) and approved with it.

- Sale commission fires at **CONFIRM** (investor pays full money up front), not funding/activation.
- Snapshot-first engines; live rules only for pre-snapshot records.
- `expected_amount` on royalty lines = investor payout; staff share ON TOP via ratio.
- Renewal schedule length always equals royalty tenure; one frozen Year-2-onward designation structure repeats for every renewal line. Legacy exact-year snapshots remain supported for already-confirmed contracts. Renewal
  years anchor on royalty_start_date AND are hard-capped at the royalty
  schedule's max year (v19.0.2.0.31) — an implementation delay must never add
  a renewal year with no royalty year behind it.
- Renewal start offset default 1 year; project > product override.
- No silent accounting fallbacks; `hooks.py` auto-provisions defaults instead.
- Commission deduction % resolves **project > product > system default** (same precedence
  pattern as everything else), frozen into `commission.record` at earn time — never
  recomputed retroactively when config/project/product changes later.
- Deduction applies uniformly to installment and investment commissions (same `commission.record` model, same fields).
- In-charge is a per-record distribution (lines with share %), NOT a designation cascade.
  Its rate/pool base freeze at confirmation (renewal lines carry the same frozen Year-2-onward values;
  installment plans carry a frozen plan rate). The company deduction applies to in-charge
  commissions like any other stream.
- Renewal-year savings (year-1 commission+in-charge pool minus what was actually paid that
  year) are recorded as `investment.amount.split` records of type 'renewal_adjustment'
  with an explanatory note — deliberately NO journal entry, because no money moves.
- In-charge share totals are validated on EVERY create/write of a line (investment, plan,
  or project-default), not only at confirm — a bad total can never be persisted. Confirm-time
  checks stay as a second layer (they also validate the "config set but no lines" case).
- Per-investment decisions (First-Period Extra %, delayed days) never live on the project —
  only reusable POLICY (presets, caps, defaults) belongs there. This keeps every contract's
  decision frozen and independent of later project edits.
