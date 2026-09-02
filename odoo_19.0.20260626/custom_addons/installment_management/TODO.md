# TODO.md — Pending Work

Ordered by priority. Check PLAN.md for the reasoning behind each; check TASKS.md
before starting anything to avoid redoing finished work.

## Map (v19.0.2.1.96 shipped the survey sheet and the location)

- [ ] **The plot shapes are still a diagram.** `action_generate_schematic_map()`
  places every plot by block -> road -> plot number, which gets the adjacency
  and ordering right and the boundaries wrong. The approved survey sheet is now
  in the Survey plan tab beside it — tracing polygons from it into each plot's
  `map_shape` is what replaces the diagram, and the owner has said they will do
  this by hand rather than have it generated. A traced shape is never
  overwritten by the generator, so tracing can be done a road at a time.

- [ ] **Only one project has coordinates.** `map_lat`/`map_lng` are stamped on
  the largest land project by `migrations/19.0.2.1.96/`. Every other project's
  Location tab is absent until someone fills them in, which is the intended
  behaviour, not a gap to close automatically.

- [ ] **Flat map and 3D building are still stated placeholders.** They report
  live readiness counts rather than claiming to work.

## Multi-company follow-ups (v19.0.2.1.94 shipped the correctness half)

- [ ] **78 settings are still system-wide.** 19 of the 97 moved to `res.company`
  because they name an account, journal, partner or product — records a company
  owns, so a single global value posted company B into company A's ledger. The
  other 78 are behaviour toggles (cadences, reminder text, cron switches,
  feature flags). They name nothing company-owned, so they are not a
  correctness bug — but two companies cannot yet be configured to *behave*
  differently. Move them only when a second company actually needs different
  behaviour; the migration is mechanical but touches every settings reader.
- [ ] **`installment.project.type` is deliberately shared.** It has
  `UNIQUE(code)`, and a per-company unique would stop being unique among shared
  rows because Postgres treats NULLs as distinct. Revisit only if two companies
  need the same project-type code to mean different things.
- [ ] **Rows that predate v19.0.2.1.94 have a blank company** on the models that
  gained their own `company_id` (`investment.tier`, `promotion.rule`,
  `incharge.year.rate`, `installment.payment.min.max.rule`). Blank reads as
  "shared by every company", which is the safe outcome and why the upgrade
  changes no behaviour. Assign them explicitly before onboarding a second
  company, or that company inherits the first one's tiers and ladders.

## Waiting on owner's go-ahead (do NOT start unprompted)

- [x] ~~**Special Bonus** (owner: "keep inactive, I will tell")~~ — DONE.
  Built on both sides (v19.0.2.1.3), then **Auto Special Bonus** added
  (v19.0.2.1.15, default ON — eligible skipped uplines auto-assigned an equal
  share, editable, never overwrites manual picks), then given dedicated
  records + PDF/Excel report (v19.0.2.1.16). **Redesigned in v19.0.2.1.27**:
  per-designation rate table (`designation.sb.rule`, like commission rules)
  replaces the flat pool + manual/auto picking entirely — fully automatic,
  equal-split-per-designation. `auto_special_bonus` REMOVED (superseded).
  See TASKS.md/CHANGELOG.md for the full redesign.
- [ ] **Full Agency entity** — a first-class way to manage WHO the Agency is
  per investment/plan (own commission rules etc.), distinct from
  `referrer_employee_id`. A MINIMAL piece already exists (Agency Payable
  Account, Default Agency Partner setting, per-project Unsettled Amount
  Destination override) — that's NOT this full feature. Tracked in detail as
  PLAN.md "Next" item #17; don't duplicate scoping here, check there first.

## Ready to do (no blocker)

- [ ] **Commission pool overrun warning**: when total commission.record amounts for an
  investment exceed `amount_split.commission_amount`, warn (non-blocking) on the
  investment chatter and/or a dashboard indicator.
- [ ] **Port shell functional tests into `tests/`** (currently ad-hoc scripts; 11
  shell scripts / 196 scenarios total now, see `tests/shell/README.md`):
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

- [ ] **Two pre-existing shell test failures noticed while regression-testing v19.0.2.1.24**
  (unrelated to that fix — confirmed failing on unmodified code too): `test_followup_fixes.py`
  — `royalty_percentage` isn't reset to the product/project value at confirm as the test expects
  (manual write of 99 sticks instead of resolving back to 10); `test_permission_split.py` — an
  assertion around line 135 fails (not yet diagnosed). Investigate and fix separately.

## Small cleanups

- [ ] Duplicate field label warning: `royalty_schedule_count` and `royalty_line_ids`
  both labeled "Royalty Schedule" on investment.record.
- [ ] `commission.withdrawal._check_withdrawal_amount`: `@constrains` on non-writable
  computed field `available_balance` (warning at load).
- [ ] `sale.advance.payment.inv.advance_payment_method`: selection override should use
  `selection_add` (warning at load).
- [ ] Portal `/my/investments` pagination: `page` route param accepted but unused.
- [ ] Consider a smart button for renewal commissions on hr.employee (like Amount Splits).

## Blocked on external access (not a code task)

- [ ] **Sync production server** (`161.248.188.208:8090`, `/opt/odoo19`) — out of
  date since before v19.0.2.1.14; three confirmed partial-sync/upgrade errors so
  far (missing `wizard/sb_report_wizard.py`; `KeyNotFoundError:
  commission_dashboard_action` — that JS file, `static/src/js/dashboard/
  commission_dashboard.js`, is correctly in the manifest here but evidently
  never made it to production, or the compiled asset bundle was never
  regenerated after syncing; and a real bug in v19.0.2.1.18 — see below — that
  is now fixed in v19.0.2.1.20). No SSH/SFTP access configured in this
  environment; whoever has access needs to push a FULL folder sync (every
  file, not incrementally, and sync straight to **v19.0.2.1.23** — do not stop
  at .18 or .19, both would hit the upgrade-blocking bug below), then retry
  Apps → Update, then restart the Odoo service (or clear the cached asset
  bundle `ir.attachment` records) and hard-refresh the browser so the new JS
  bundle is actually served. See AGENTS.md gotchas #26/#27, TASKS.md
  2026-08-03/2026-08-04 entries.
- [x] ~~**v19.0.2.1.18 blocked the production upgrade outright**~~ — FIXED in
  v19.0.2.1.20. Production has a manually-created "Company" job at
  hierarchy_level 1, colliding with this module's own default "Chairman" (also
  level 1) — the hierarchy_level uniqueness constraint from v19.0.2.1.18 fired
  during the module's own routine data resync and blocked
  `button_immediate_upgrade` with a ParseError, before the migration that
  flags such duplicates ever got a chance to run. No longer an issue once
  synced to v19.0.2.1.20 — but the underlying duplicate-level data (Chairman/
  Company both @1, Managing Director/Board Director both @2, Executive
  Director/Director both @3, Deputy Director/Joint Director both @4) still
  needs fixing for the actual commission-stacking feature to work on those
  ranks — see the next item.
- [ ] **Fix the commission-line Scope, then repair the 2 broken investments** —
  ROOT CAUSE FOUND 2026-08-06 by auditing the real database: all 5 commission
  lines have Scope = "Project" -> Malibagh Green Heritage, so INV/2026/00006 and
  INV/2026/00007 (project "test") resolve NO rate and paid ZERO designation
  commission (4,625 each, unnoticed). Fix: set those lines' Scope to
  "All Products" (or add lines for project "test"), THEN open each investment and
  click **Regenerate Commission** (new in v19.0.2.1.23). Verified on the real
  data to produce 4,250 year-1 + 11,000 renewal each, leaving in-charge/SB
  untouched. The one-shot 19.0.2.1.17 migration can no longer help here (it
  already ran and found nothing, because the rates genuinely didn't apply) —
  the button is the supported route. Confirming a new investment in this state
  is now blocked outright, so it cannot recur.
- [ ] **Installment Plan backfill** (lower priority, only if the same symptom
  shows up there) — the 19.0.2.1.17 migration deliberately does not cover
  installment plans with an empty `commission_structure_ids`: plan commission
  is generated per-payment/per-invoice over the plan's life, not one
  point-in-time snapshot, so a safe backfill needs to replay actual payment
  history rather than just re-running a cascade. Build only if actually
  needed — check first whether any confirmed plan on production has this gap.
- [ ] **Fix duplicate `hierarchy_level` job positions on production** — NOW ONE CLICK
  (v19.0.2.1.23): Job Positions list > **Renumber Hierarchy Levels**. Verified on the
  real database to produce exactly the approved order (1 Chairman, 2 Company,
  3 Managing Director, 4 Board Director, 5 Executive Director, 6 Director,
  7 Deputy Director, 8 Joint Director, 9 Assistant Director, 10 Marketing Manager).
  NOTE (superseded by v19.0.2.1.24's nearest-claim-only fix): renumbering exposes
  rank-inversion on Md. Rafiqul Islam (Joint Director) relative to Jushna Islam below
  him — his Joint Director slot is now correctly bridged onto Md. Babul Hossain
  (the nearest real winner) instead of hopping to Md. Abdul Kadir Sikder further up
  the same chain. Md. Abdul Kadir Sikder becomes Special-Bonus-eligible instead.
  Pool total unchanged; verified on real data, see CHANGELOG.md v19.0.2.1.24.
- [ ] **Reconcile project Commission % vs designation rule total** — Malibagh Green
  Heritage promises Commission % = 10.25 but the designation rules total 10.00, so
  0.25% (250 per 100,000) goes unclaimed on every sale. Either lower the project's
  Commission % to 10.00 or raise a designation rate by 0.25. The new partial-shortfall
  chatter warning (v19.0.2.1.23) now surfaces this on every confirmation.

## Explicitly rejected / parked (don't do without new instruction)

- Renewal (INVEST_TRAIL) rates inside the 100% balance equation — owner said the
  equation is about the sale-time split only.
- Splitting the funding journal entry into per-bucket credits for Company/Agency/
  Commission specifically — UPDATE (2026-08-02): this was revisited and DONE for
  the new Administration bucket only (v19.0.2.1.14, its own payable account
  reclassified in the same funding entry, explicitly requested by the owner).
  Company/Agency/Commission themselves still stay lumped into the single
  Investment Liability line — extending that further to those three remains
  parked; only do it if asked, and only together with the Agency entity work
  above (Agency needs a real payee before a dedicated Agency journal line means
  anything).
