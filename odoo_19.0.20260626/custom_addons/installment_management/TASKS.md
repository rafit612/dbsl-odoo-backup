# TASKS.md — Completed Work Log

Reverse-chronological log of delivered features/fixes with the files they touched.
All items were verified on a scratch DB (module suite 0 failed + functional shell tests).

## 2026-08-10 — Designation Commission Rules: remove hard balance block, add universal total [v19.0.2.1.28]

Owner hit the hard "Commission % must equal designation rules total" block while trying to raise a
project's Agency % and a designation's rate at the same time, and asked directly: "remove flag
option, it is headache... instead of flag you will add a field... don't block them, just
softwarning." Deleted the whole blocking chain (`_check_invest_rate_keeps_balance` on
`designation.commission.line`, `_check_scope_change_keeps_balance` on
`designation.commission.rule`, and the now-dead `_check_affected_projects_still_balanced()` /
`_check_commission_percent_matches_designations()` methods) — the project/product side never
blocked on this mismatch in the first place (confirmed by reading the code before touching
anything), only the rule side did, and now neither does. Added
`designation_commission_universal_total` (new `_invest_percent_total_global()` helper, sums
GLOBAL-only rules) as a visible field next to the existing per-project effective total, on both
`project.project` and `product.template` — exactly mirroring the (already non-blocking) pattern
used for Special Bonus Rules a version earlier. Updated `master_test.py`'s scenario that had
asserted the old hard-block behavior (it now asserts the edit succeeds and the mismatch shows only
as an informational status). Full local suite re-verified: zero regressions.

Files: `models/designation_commission_rule.py`, `models/designation_commission_line.py`,
`models/project_project.py`, `models/product_template.py`, `views/project_project_views.xml`,
`views/product_template_views.xml`, `tests/shell/master_test.py`.

## 2026-08-10 — Special Bonus redesign: per-designation, fully automatic [v19.0.2.1.27]

Owner's request (mid-frustration with the client's repeated changes, but a genuine, well-formed
requirement): "SB will be set according to designation... total SB bonus (current SB field)...
people on that designation will get equal split amount, if SB of that designation is 1.5 and in
Deputy Director there are 10 people, so 1.5 percent will be split among them." Confirmed via
clarifying questions: eligibility population is per-sale (same `sb_candidate_ids` as today, not
company-wide), the rate table is per-project with a global fallback (like commission rules), and
manual recipient-picking is gone entirely — fully automatic.

Built: new `designation.sb.rule` model (models/designation_sb_rule.py) with `find_rule` mirroring
`designation.commission.rule`; new `mlm.commission.engine.generate_sb_lines()` (groups frozen
candidates by designation, splits each designation's rate equally, last member absorbs rounding);
`distribute_sb_pool()` rewritten to branch per-line between the new absolute-rate formula and the
untouched legacy pool/share formula (see CHANGELOG.md for the full backward-compatibility
reasoning — deliberately additive, no migration, chosen over a designed-then-rejected
rename-plus-data-conversion approach specifically to avoid any risk to already-confirmed or
in-flight payouts). Non-blocking `sb_designation_total`/`sb_designation_status` badge on
project/product mirrors the existing (also non-blocking) Commission % vs. designation-rules badge.
Removed `auto_special_bonus` entirely (dead once manual picking no longer exists) — grepped every
reference across models/views/settings/tests before removing.

Verified: full local shell suite (23 files) — zero regressions outside files explicitly touched
for the `auto_special_bonus` removal (`test_rank_inversion_sb.py`,
`test_agency_deduction_rename_and_sb_records.py` both updated to reflect the new always-on
mechanism, not because anything broke). New `tests/shell/test_sb_designation_rules.py`, 17
scenarios. Two pre-existing unrelated failures (`test_followup_fixes.py`, `test_permission_split.py`)
remain untouched, tracked separately in TODO.md.

Files: `models/designation_sb_rule.py` (new), `models/sb_line.py` (new fields + `InvestmentRenewalSbLine`),
`models/mlm_commission_engine.py`, `models/investment_record.py`, `models/installment_plan.py`,
`models/investment_renewal_line.py`, `models/project_project.py`, `models/product_template.py`,
`models/res_config_settings.py`, `views/designation_sb_rule_views.xml` (new),
`views/investment_views.xml`, `views/installment_plan_views.xml`, `views/project_project_views.xml`,
`views/product_template_views.xml`, `views/res_config_settings_views.xml`, `views/investment_menu.xml`,
`security/ir.model.access.csv`.

## 2026-08-08 — Nearest-claim-only rule for skipped designations [v19.0.2.1.24]

Owner's explicit correction, given after seeing v19.0.2.1.23's renumbering shift Joint
Director from Md. Rafiqul Islam to Md. Abdul Kadir Sikder: "why you change it — designation
does not matter, that is MLM business do like this way ... but in case commission, that time
it calculates according to that." Traced the exact mechanism on the real Md. Almas Ali chain
(restored `maryland2` again as a throwaway `maryland2_audit` copy, dropped after each check)
and reported back with a tree diagram. Owner's follow-up was unambiguous: "babul hossain will
get L8 and L9" — Babul (the nearest real winner) should absorb BOTH the Joint Director and
Assistant Director slots freed by skips further up the chain, and Abdul Kadir Sikder (a second,
more distant Joint Director) should NOT win it just because he wasn't the one who got skipped.

**Root cause**: `resolve_designation_winners()` only added a designation to `seen_designations`
when someone actually WON it — so if the nearest holder of a designation was skipped (duplicate
or rank-inversion), a farther holder of the SAME designation could still win it fresh, since
nothing recorded that the designation's fate had already been decided.

**Fix**: added `first_claim_by_designation` tracking — the FIRST occurrence of a designation in
the chain decides its fate once, permanently. If skipped, every later occurrence of that same
designation is also skipped (duplicate), and the designation stays out of `seen_designations` so
hierarchy-level-gap bridging (already existing since v19.0.2.1.18) correctly folds it onto the
nearest real winner below it. Verified on the real chain: Babul now gets Deputy Director (own) +
Joint Director (bridged) + Assistant Director (bridged); Abdul Kadir Sikder moves from winner to
Special-Bonus-eligible (6-way SB split instead of 5-way; pool total unchanged, still ৳750).

Files: `models/mlm_commission_engine.py` (`resolve_designation_winners`), `models/sb_line.py`
(duplicate-skip reason text, both investment and installment-plan sides). New regression test
`tests/shell/test_nearest_claim_only_skip.py` (8 scenarios). Full suite re-run: 58 scenarios
across the 5 most relevant existing test files, zero regressions. Two unrelated pre-existing
failures noticed in `test_followup_fixes.py` (royalty_percentage reset at confirm) and
`test_permission_split.py` — confirmed unrelated to this change (don't touch
`resolve_designation_winners` or any designation/rank logic at all) and confirmed already
failing on the untouched base code; not investigated further here, flagged in TODO.md.

## 2026-08-06 — Real-database audit: silent-zero-commission fixed + 2 repair tools [v19.0.2.1.23]

Owner supplied an actual production backup (`maryland2_2026-08-06_09-19-21.zip`) and asked to
verify on real data whether skipped-designation commission reaches the upline / Company /
Agency accounts and whether Extra Commission works. Restored it as a SEPARATE audit database
(`maryland2_audit`, dropped afterwards; the owner's own databases were never touched) and
tested against 637 real employees, 11 designations, 5 designation rules, 12 investments.

**Both features verified CORRECT on real data** (real chain: Md .Almas ali (Marketing Manager)
-> Md. Babul Hossain (Deputy Director) -> Masud Khan -> Anwar Sarif -> Kasem Sikder
(Assistant Director) -> ... -> MUHAMMAD ALI RIMON (Director), 100,000 investment):
- Skipped-designation destination, all four settings, totals always exactly 10,000 (the rule
  total): employee 10,000/0/0/0 | company 8,500/1,500/0/0 | administration 8,500/0/1,500/0 |
  agency 8,500/0/0/1,500. Kasem still receives his Special Bonus (300) in every case — that
  is a separate pool, correctly unaffected.
- Extra Commission: Md. Babul Hossain already had 2%/every-year configured live; he receives
  2,000 on top of his 1,500 designation commission, repeating every renewal year, correctly
  carrying the 12.5% Agency deduction and included in his withdrawal payout.
- Full money trail: royalty posted -> approved -> balance 0 -> 4,375 -> withdrawal produced a
  balanced journal (Dr Commission Expense 5,000 / Cr Agency Retention 625 / Cr Payable 4,375)
  -> balance back to 0.

**THREE REAL PROBLEMS FOUND AND FIXED (this is the code work):**

1. **Silent zero commission (the serious one).** Every `designation.commission.line` in
   production had Scope = "Project" -> Malibagh Green Heritage, but INV/2026/00006 and
   INV/2026/00007 were created on project "test". `find_rule()` matched (the RULE is global)
   so designations won their slots, but `get_commission_line()` resolved nothing for that
   project — empty frozen structure, ZERO designation commission, no error, nothing on
   screen. 4,625 promised per investment, paid to nobody, unnoticed on a live system.
   Fixed with `_validate_designation_commission_resolvable()` (new, called from
   `action_confirm`) + `_get_resolvable_designation_percent()`: BLOCKS confirmation when the
   Commission % pool is positive but nothing resolves, naming the designations and the Scope
   trap; posts a non-blocking chatter warning for a partial shortfall (a designation with no
   rate can be legitimate). Verified: the guard fires on both real broken records.

2. **No way to repair an already-confirmed zero-commission investment.**
   `_snapshot_commission_structure()` deliberately never re-runs once rows exist, and the
   19.0.2.1.17 backfill migration only runs once (and re-running produced nothing, because
   the rates genuinely did not apply to that project — confirmed by simulating it). Added
   `action_regenerate_commission_structure()` + a "Regenerate Commission" form button
   (Investment Manager only): rebuilds ONLY invest_sale/invest_renewal rows and their frozen
   structure, leaves in-charge/SB/royalty completely alone (own frozen lines), refuses if any
   designation commission is already paid/withdrawn/adjustment-consumed. Verified on the real
   records: both repaired to 4,250 year-1 + 11,000 renewal each, in-charge/SB untouched.

3. **Four duplicate hierarchy-level pairs were never fixed** (Chairman/Company at 1, Managing
   Director/Board Director at 2, Executive Director/Director at 3, Deputy Director/Joint
   Director at 4), so levels 2-4 could never resolve for hierarchy-level-gap bridging and that
   commission silently stayed unclaimed. Fixing them via the form is impossible — the
   uniqueness constraint rejects the target level because it is still occupied. Added
   `hr.job.action_renumber_hierarchy_levels()` + a "Renumber Hierarchy Levels" list-header
   button: renumbers serially 1..N preserving rank order, level 0 untouched, in ONE set-based
   SQL statement (a per-record loop either collides with an occupied level or needs temporary
   levels above the max of 50 — I hit that bug myself while writing it and fixed it), then
   re-asserts both constraints on the final state. The uniqueness error now points at the
   tool. Verified on the real data: produced exactly the mapping the owner approved
   (1 Chairman, 2 Company, 3 Managing Director, 4 Board Director, 5 Executive Director,
   6 Director, 7 Deputy Director, 8 Joint Director, 9 Assistant Director, 10 Marketing Manager).

**Behavioural consequence worth knowing** (re-verified after renumbering on real data): with
correct unique levels, the rank-inversion rule (v19.0.2.1.21) evaluates differently — Joint
Director shifted from Md. Rafiqul Islam to Md. Abdul Kadir Sikder, because Rafiqul is now
himself rank-inverted relative to the Deputy Director immediately below him. The pool total is
unchanged (still exactly 10,000 in all four destination modes); only WHO receives that slice
moves. That is the owner's own rule applied to correct data, not a defect.

**Also noted, config not code:** project Malibagh Green Heritage promises Commission % = 10.25
but the designation rules total 10.00, so 0.25% (250 per 100,000) stays unclaimed on every
sale. The new partial-shortfall warning now surfaces this on every confirmation.

Files: `models/investment_record.py`, `models/hr_job.py`, `views/investment_views.xml`,
`views/hr_job_views.xml`. New test `tests/shell/test_silent_zero_commission_fixes.py`
(13 scenarios covering all three fixes incl. their guards). Full regression: 272
`PASS`-labeled scenarios across 23 shell test files, 0 failures; clean upgrade on both the
scratch DB and the real restored production database. No schema change, no migration.

## 2026-08-04 — Master audit: full financial lifecycle (no code bugs found)

Owner: "master check — if someone buys investment, is commission properly done; if it
matured, is balance added to employee balance; if employee withdraws, does it hit journals —
think as accounting and admin officer." Ran a real end-to-end scenario (not just unit checks)
on the scratch DB: sale → funding journal → royalty-gated approval → renewal year → maturity →
withdrawal → invoice/journal → bank payment registration, combining normal designation
commission, in-charge, Agency/Administration deductions, and the new Extra Commission feature
together, asserting real numbers at every stage (see `tests/shell/test_master_audit_full_lifecycle.py`,
12/12 passed).

**Findings, all correct — no bugs found in the existing pipeline:**
- Commission generated at confirm exactly matches designation math (Seller 3000 + Manager
  2000 + Director 2000 = the 7% pool precisely); Extra Commission adds an additional,
  separately-tracked 1000 on top, confirmed to genuinely push total payout above the pool as
  designed, with Agency/Administration deductions correctly frozen on it too.
- Funding journal entry is balanced (debit = credit = the full investment amount) and
  untouched by Extra Commission, confirming it truly sits outside the 100% split.
- Commissions stay Pending until the relevant year's royalty payment posts, then auto-approve
  together (normal + in-charge + Extra Commission) — royalty gating applies uniformly.
- `employee.commission_balance` genuinely increases when a renewal year's royalty posts (not
  just a state flip) — checked with real before/after numbers.
- Withdrawal creation DOES produce a real `account.move` (in_receipt) with a gross commission
  expense line and Agency/Administration retention credit lines, and correctly includes Extra
  Commission in the same combined payout — not routed through some separate, forgotten path.
- **One useful discovery, not a bug**: `commission.withdrawal` auto-syncs its own state to
  'paid' the moment the linked invoice becomes operationally paid (see
  `_sync_state_from_invoice` in `models/commission_withdrawal.py`) — calling
  `action_mark_paid()` manually afterward is unnecessary (and errors, since the state has
  already moved past 'approved'). Worth remembering for future scripts/automation that touch
  withdrawals: check `state` after registering payment rather than always calling
  `action_mark_paid()`.

No code changes resulted from this audit — the existing pipeline (functions this session never
touched) held up correctly under a combined, realistic scenario.

## 2026-08-04 — Extra Commission [v19.0.2.1.22]

Owner: new field on the employee form, "Extra Commission" — when someone sells an investment
or installment product, check the upline; whichever employee(s) have a percentage set in
Extra Commission get that percentage as commission. "I don't know why client is changing or
giving new things, but he wants this now." Also asked for a "master check" — verify the whole
commission→maturity→balance→withdrawal→journal pipeline like an accounting/admin officer
(tracked separately below, not code work).

**Two design points confirmed via AskUserQuestion before building** (money-affecting):
(1) Money source — owner chose "extra, on top", explicitly NOT carved from the existing 100%
split. This is a deliberate, real cost that can push total payout above 100% of the investment
amount; not a reallocation like Special Bonus or the Skipped Designation Destination setting.
(2) Scope — owner said "keep both option, user can change it or select it" — so Extra
Commission Scope (Initial Sale Only vs Every Renewal/Royalty Year) is itself a per-employee
selectable field, not a single fixed system behavior.

**Implementation:** `hr.employee` gained `extra_commission_percent` (Float) and
`extra_commission_scope` (Selection, default 'initial'). Every employee in the FULL referral
upline chain is checked — deliberately NOT filtered by `resolve_designation_winners()`'s
winner/skipped distinction, since this is a personal override orthogonal to designation dedup
(two employees sharing a designation, or one with a rank-inversion skip, still each
independently get their own Extra Commission if configured). Frozen at confirmation into the
SAME `investment.commission.structure` / `installment.plan.commission.structure` tables used
for designation rows, tagged with a new `is_extra_commission` boolean, so "paid as sold"
applies here too. `mlm.commission.engine._investment_commission_vals()` and
`_cascade_from_snapshot()` tag these rows with the new `commission_type='extra'` /
`stream_type='extra_commission'` instead of direct/hierarchy. Investment side: one row for
Year 1, plus an INVEST_TRAIL trailing row (repeat_from_year) for `scope='every_year'`
employees, mirroring exactly how normal designation Year-2-onward rows already work.
Installment Plan side: no renewal concept, so instead applies once per payment-type stream
already active on the plan (Booking/Down/Installment) — same rate, same mechanism, no scope
distinction needed there.

Files: `models/hr_employee.py`, `models/investment_commission_structure.py`,
`models/commission_structure_snapshot.py`, `models/commission_record.py`,
`models/mlm_commission_engine.py`, `models/investment_record.py`, `models/installment_plan.py`,
`views/hr_employee_commission_views.xml`. New test `tests/shell/test_extra_commission.py` (9
scenarios: frozen structure shape, additive amounts confirmed to genuinely exceed the
Commission % pool, scope=initial not repeating vs scope=every_year repeating at renewal, a
0%% employee getting no extra row at all, and installment-plan parity). Full regression: 247
`PASS`-labeled scenarios across 21 shell test files, 0 failures, clean upgrade. No migration —
new fields default to 0%%/'initial', matching current behavior for every existing employee
exactly (nobody gets Extra Commission until an admin explicitly sets a percentage). Version
`19.0.2.1.22`.

## 2026-08-04 — Rank-inversion Special Bonus [v19.0.2.1.21]

Owner, from a real production investment (INV/2026/00013, referral chain Almas Ali
(Marketing Manager) → Babul Hossain (Deputy Director) → Masud Khan (Deputy Director,
duplicate) → Anwar Hossain Sarif (Deputy Director, duplicate) → Kasem Sikder (Assistant
Director)): "when assistant director is above deputy director... that person will also get
SB... because in designation his rank/level is low... and deputy director will get skipped
designation because of missing level, 2 levels are missing."

**The core insight, worked through with a live numeric example before building anything**
(verified via `odoo shell` against a reproduction of the exact chain, not just reasoned about):
Kasem Sikder's job title is "Assistant Director" (hierarchy_level 9) but he is the actual
org-chart manager of several "Deputy Director" (level 7) employees — an inversion, since level
9 should by definition be MORE JUNIOR than level 7. Two levels (Joint Director=8, Assistant
Director=9) sit between Almas (Marketing Manager, level 10) and Babul (Deputy Director, level
7). The v19.0.2.1.18 level-gap logic already correctly bridged Joint Director onto Babul, but
NOT Assistant Director — because Kasem, further up that same chain, was still legitimately
"winning" it in the ordinary nearest-wins sense (first Assistant Director in the chain).
Verified this precisely: Babul got only DD+JD (3500), Kasem got his own AD normally (1000).

Owner's fix: Kasem shouldn't win his own designation's commission the normal way, because his
own rank doesn't actually outrank the person he manages here. Confirmed via back-and-forth
(owner: "kasem sikder will get sb... deputy director will get skipped designation... 2 levels
are missing") that the resolution is: Kasem becomes SB-eligible (exactly like the pre-existing
duplicate-designation skip), which frees Assistant Director's slot for level-gap bridging onto
Babul — giving Babul all three (DD+JD+AD = 4500) and Kasem an SB slot instead of normal
commission. Confirmed this is financially safe (not double-paying): Special Bonus is drawn
from a SEPARATE pool (carved from Company), not the Commission % pool, so Assistant
Director's Commission-pool share goes to Babul exactly once, and Kasem's SB payout (if
selected as a recipient) comes from an entirely different bucket.

**Implementation:** new `mlm.commission.engine.resolve_designation_winners(chain, project)` —
single source of truth for "who actually wins their own slot in this chain", used everywhere
the old inline nearest-wins loop used to be duplicated separately (4 call sites across
investment/plan × eligibility/snapshot, plus the renewal-pool guard). An employee is now
skipped (SB-eligible) for either of two reasons: (1) duplicate — a nearer employee already won
the same designation (unchanged, original rule), or (2) rank inversion — this employee's own
`hierarchy_level` is numerically higher (more junior) than the `hierarchy_level` of the person
immediately below them in the chain. `investment.sb.candidate` / `installment.plan.sb.candidate`
gained `reason_type` (duplicate / rank_inversion) so the admin can see which applies, with a
tailored explanation for each.

Files: `models/mlm_commission_engine.py`, `models/investment_record.py`,
`models/installment_plan.py`, `models/sb_line.py`. New test `tests/shell/test_rank_inversion_sb.py`
(12 scenarios: draft eligibility, frozen structure shape, exact commission amounts on both
sides matching the real chain, `reason_type` tagging for both skip reasons, Kasem acceptable
as an SB recipient, plan-side parity, and a regression proving a normal properly-ranked chain
triggers no false positives). Full regression: 238 `PASS`-labeled scenarios across 20 shell
test files, 0 failures, clean upgrade. No migration — `reason_type` defaults to `'duplicate'`
for all existing frozen candidates, which is exactly what they already were under the old
logic. Version `19.0.2.1.21`.

## 2026-08-04 — URGENT: hierarchy_level constraint blocked production upgrade [v19.0.2.1.20]

Real production error, pasted directly from the field: `button_immediate_upgrade` on
`161.248.188.208:8090` failed with `odoo.tools.convert.ParseError` at
`data/investment_data.xml:81`, the exact `_check_hierarchy_level_unique` message I wrote for
v19.0.2.1.18 — "Hierarchy Level 1 is already used by Company." This is a serious regression I
introduced: I designed that constraint to "only fire on live create/write, never retroactively
block existing data" — but missed that `data/investment_data.xml` has `noupdate="0"` at the
root, meaning Odoo re-applies EVERY field on its 6 default designation records (Chairman,
Managing Director, Executive Director, Deputy Director, Assistant Director, Marketing
Manager) on **every single module upgrade**, regardless of whether anything actually changed.
Production already had an unrelated "Company" job manually sitting at level 1 (visible in the
owner's own screenshot from the 2026-08-03 conversation — this was a KNOWN pre-existing
duplicate, already flagged as needing manual cleanup). The moment v19.0.2.1.18 shipped, the
routine XML resync of "Chairman" at level 1 collided with it — and since this happens during
`load_data`, BEFORE the v19.0.2.1.18 migration (which flags duplicates) ever gets a chance to
run, the upgrade was blocked with no path forward. Self-inflicted: the safety feature broke
upgrading on exactly the servers it existed to help.

**Fix:** `_check_hierarchy_level_unique` now returns immediately when
`self.env.registry.ready` is False — the standard Odoo idiom for "a module install/upgrade is
in progress" (this flag only becomes True after every module has finished loading). Verified
by reproducing the exact scenario locally: created a duplicate job at hierarchy_level 1 via
raw SQL (bypassing the ORM, matching how such data predates any constraint), then ran a real
`-u installment_management` module upgrade — failed with the identical ParseError BEFORE the
fix, succeeded cleanly after. Confirmed live admin edits (create/write via the UI) are still
fully blocked once `registry.ready` is True again — the constraint isn't disabled, just
correctly scoped to when it's safe to enforce.

New test `tests/shell/test_hierarchy_level_constraint_upgrade_safe.py` (4 scenarios: setup
reproduces the collision, a write while `registry.ready = False` succeeds silently, a live
create at the same level right after is still blocked, an unrelated live write that never
touches `hierarchy_level`/`company_id` is unaffected). Full regression: 226 `PASS`-labeled
scenarios across 19 shell test files, 0 failures. No schema change, no migration — pure logic
fix. Version `19.0.2.1.20`.

**Lesson for future constraints on module-owned reference data**: any new blocking
`@api.constrains` must be checked against this module's own `noupdate="0"` data files before
shipping — a constraint that's safe for admin-entered data can still break on the exact
records the module ships by default if those records get re-synced on every upgrade.

## 2026-08-04 — Skipped Designation Destination setting [v19.0.2.1.19]

Owner: "also add settings, if admin want to add [money] of skipped designation to upper
designation or company account or administration account or agency account if he want to."
Direct follow-up to v19.0.2.1.17/.18 — both stacking mechanisms always folded the missing
designation's commission onto the bridging employee with no way to route it elsewhere.

**Two design points confirmed via AskUserQuestion before building** (money-affecting, worth
confirming rather than guessing): (1) project-overrides-product-overrides-system, same pattern
as every other split setting in this module — confirmed. (2) Installment Plans have no
upfront Company/Agency/Administration split like Investments do (commission is generated
per-payment, not as a point-in-time bucket split) — confirmed the simplest option: on plans,
routing to anything but Employee just means that commission is never created (stays as
ordinary company revenue, same as it already implicitly does), no new journal/split
machinery invented for a side that has nothing to hook it into.

**Implementation:**
- `res.config.settings` / `project.project` / `product.template` gained
  `skipped_designation_destination` (Employee default / Company / Administration / Agency),
  resolved via `investment.record._get_skipped_designation_destination()` and
  `installment.plan._get_skipped_designation_destination()` (project > product > system,
  identical resolver pattern to `_get_auto_special_bonus_enabled`).
- `investment.commission.structure` gained a `destination` field; `employee_id` is no longer
  `required=True` at the field level (relaxed to a `@api.constrains` that only requires it
  when `destination == 'employee'`) — a diverted row is frozen with `employee_id=False`,
  `destination=<chosen>`, exactly like every other stacked/bridged row otherwise ("paid as
  sold": the routing decision is frozen at confirmation, a later Settings change never
  rewrites an already-confirmed investment).
- `mlm.commission.engine.cascade_for_investment` / `distribute_renewal` / `_cascade_from_snapshot`
  all skip creating a `commission.record` for any row with no `employee_id` (defensive on the
  plan side, since plan rows are simply never created that way in the first place — see below).
- New `investment.amount.split` split type `skipped_designation_adjustment`, created via
  `investment.record._record_skipped_designation_adjustment()` — reuses the EXISTING
  company_amount/administration_amount/agency_amount fields (same convention as the
  pre-existing `renewal_adjustment`/`sb_adjustment` types), no new accounts, no journal entry
  (confirmed: even the *existing* Agency/Company buckets aren't posted to dedicated accounts
  at funding today — only Administration is; this stays consistent with that, it's a reporting
  entry on the Amount Splits page, not new cash movement). Year 1 posts at funding
  (`_backfill_skipped_designation_remainders`, alongside the existing SB-remainder backfill);
  renewal years post via a new `mlm.commission.engine._get_renewal_diverted_amounts()` helper —
  needed because, unlike the company-savings calculation (which sums ACTUAL paid commission
  records), a diverted row creates NO commission.record to recover the amount from later, so
  it must be recomputed from the frozen structure at the funding-time backfill.
- Installment-plan side (`installment.plan._snapshot_commission_structure`): when destination
  isn't Employee, the stacked/bridged row is simply never appended to the frozen structure at
  all — no `destination` field needed on `installment.plan.commission.structure`, no
  adjustment split (plans have none).
- Chatter messages on confirmation now branch on the destination — naming the employee who
  absorbs it (unchanged wording) vs. naming the bucket it was routed to instead.

New test `tests/shell/test_skipped_designation_destination.py` (9 scenarios: default behavior
unchanged, system-default company/administration routing with the correct frozen-row shape
and funding-time split amounts, renewal-year diversion, project-override-beats-system, and
the installment-plan "just doesn't get paid" behavior on both the frozen structure and the
actual cascade). Full regression: 222 `PASS`-labeled scenarios across 18 shell test files
(17 using the `ok()` harness + `test_commission_permissions.py`), 0 failures. No migration
script — new columns get ORM defaults automatically, no existing data needs transforming
(every existing frozen row simply becomes `destination='employee'`, matching what it already
was in practice). Version `19.0.2.1.19`.

## 2026-08-03 — Hierarchy-level-gap commission stacking [v19.0.2.1.18]

Owner: "you done great... but client wants more... it's his mistake, he didn't tell me."
A second, related-but-distinct puzzle piece: designation rules should follow `hr.job.
hierarchy_level`, and levels need to be unique so a "level" unambiguously means one
designation. The actual example given (Chairman Hasan / John, Deputy Director): if John
reports DIRECTLY to Chairman (skipping whatever designations normally sit between level 1
and level 4 — e.g. Managing Director at 2, Executive Director at 3), and John makes a sale,
Chairman should earn his own hierarchy commission PLUS the commission for every designation
level that's missing between them — "this same for all designations", i.e. a general rule,
not Chairman-specific.

**Distinguished from v19.0.2.1.17's stacking** (important — these are complementary, not
duplicates): the earlier feature covers a designation missing from the seller's own org
DOWNLINE (nobody junior participated in this sale at all). This one covers a designation
missing from BETWEEN two people who ARE both in the actual referral chain (an org-structure
gap in the middle of the chain, detected by hierarchy_level arithmetic, not org-subtree
walking). Both funnel through the same `seen_designations` guard so nothing is ever double-
counted across the two mechanisms.

**Design confirmed via AskUserQuestion before building** (asked which of downline-detection
vs. a fixed "base designation" setting the owner wanted for the earlier feature — this new
one reuses that same "no guessing, only what's genuinely absent" philosophy): a skipped level
only stacks when `hr.job.hierarchy_level` resolves to EXACTLY ONE designation — ambiguous
(duplicate-level) or entirely unconfigured levels are silently left unclaimed rather than
guessed. This is why the uniqueness constraint on `hierarchy_level` was added: without it,
"the designation for level N" would be undefined whenever two jobs share a level (real
production data already has 4 such pairs — Chairman/Company both @1, Managing Director/Board
Director both @2, Executive Director/Director both @3, Deputy Director/Joint Director both
@4 — visible in the owner's own screenshot). The constraint only fires going forward
(create/write of the touched record) so it can never retroactively break the upgrade or
existing data; a companion migration flags the existing duplicates with a To-Do activity
instead of silently leaving the admin unaware.

**Implementation:** `mlm.commission.engine` gained `_resolve_missing_designation_lines()`
(shared rule/line resolution, refactored out of v19.0.2.1.17's `_get_stackable_designation_
lines` so both mechanisms share one code path), `_get_level_gap_bridges()` (walks consecutive
pairs in an upline `chain`, checks the senior party actually won their own slot — not a
skipped SB duplicate — and that their hierarchy_level is more than 1 rank above the junior's,
resolves each skipped level to a unique designation), and `get_level_gap_stacked_lines()`.
`hr.job._check_hierarchy_level_unique` new constraint (0 exempt). Wired into both
`investment.record._snapshot_commission_structure()` (+ Year-2-onward INVEST_TRAIL mirror,
+ `_validate_renewal_commission_structure()` updated so the guard can't be bypassed by a
bridged renewal rate) and `installment.plan._snapshot_commission_structure()`.

Files: `models/hr_job.py`, `models/mlm_commission_engine.py`, `models/investment_record.py`,
`models/installment_plan.py`, `migrations/19.0.2.1.18/post-migrate.py`. New tests
`tests/shell/test_hierarchy_level_gap_stacking.py` (11 scenarios: the exact Chairman/John
example on both investment and installment-plan sides, renewal-year carry-through, three
regressions — uniqueness constraint blocks a new duplicate, level 0 stays exempt, adjacent
ranks never over-stack, an unconfigured gap is left unclaimed not guessed) and
`tests/shell/test_hierarchy_level_migration_19_0_2_1_18.py` (5 scenarios: no-op when nothing
is duplicated, flags an existing duplicate pair, level 0 never flagged, idempotent re-run).

Full regression: 213 `PASS`-labeled scenarios across the 16 shell test files (15 using the
`ok()` harness + `test_commission_permissions.py`), 0 failures. Version `19.0.2.1.18`.

## 2026-08-03 — Direct-sale designation stacking [v19.0.2.1.17]

Owner spotted this from a real production screenshot (INV/2026/00006, referred by Mst.
Masuda Thakur, Deputy Director): SB correctly identified her skipped-duplicate uplines, but
her OWN direct-sale commission was completely missing — the frozen "Commission Structure"
tab was empty for her, her upline manager, and the next unique designation up the chain.

**Root cause (not a bug in the SB logic — a real gap in the designation cascade):** SB
eligibility only needs `designation.commission.rule.find_rule()` to return a rule ROW for a
designation — it doesn't need that rule to actually have a configured commission LINE. So a
designation can correctly participate in the "nearest wins, farther is SB-eligible" dedup
while still producing zero actual commission if nobody ever set a rate for it. On the live
server this turned out to be exactly that: no INVEST line configured for Deputy Director/
Joint Director/Director on that project.

**Follow-up request (this is the actual code change):** the owner then asked for something
new — when the direct seller is senior to the "normal" (junior) rank that would usually make
that kind of sale, and their own org downline includes that junior rank, but nobody at that
rank actually took part in THIS sale's referral chain, fold that junior rank's commission
onto the direct seller instead of leaving it unclaimed. Example: Masuda's downline is two
Marketing Managers; neither is in her referral chain for this sale; she personally closed
it; so she now earns her own Deputy Director rate PLUS the Marketing Manager rate on top.

**Design (confirmed with the owner via AskUserQuestion before building):**
- Base designation = whatever is actually found in the seller's own org downline (recursive,
  deduplicated) — not a fixed configured "base rank". Simpler, no new setting needed.
- Only designations genuinely ABSENT from the actual referral chain qualify — anything
  already paid normally, or already skipped as an SB duplicate, is never stacked a second
  time (financially bounded: the project's Commission % pool is already defined as the sum
  of every designation's rate for that project, so stacking only reroutes unclaimed money,
  never exceeds the promised total).
- Scope: Investment Sale, Investment Renewal (Year 2+, frozen next_rate, validated against
  the Year-1 pool), and Installment Plan direct sales (Booking/Down/Installment) — all three,
  per the owner's explicit answer.

**Implementation:** `mlm.commission.engine._get_downline_designations()` (recursive
`child_ids` walk, own designation excluded) and `_get_stackable_designation_lines()` (filters
out anything already in the chain's `seen_designations`, resolves the rule/line per code).
Wired into `investment.record._snapshot_commission_structure()` (adds rows at
`cascade_level=0` for the referrer, including the INVEST_TRAIL year-2 mirror) and
`installment.plan._snapshot_commission_structure()` (same, no trail concept on that side).
`investment.record._validate_renewal_commission_structure()` updated to include the stacked
renewal amount in its Year-1-pool guard (it would otherwise under-count and let a stacked
renewal total silently exceed the pool). New chatter message on confirm names exactly which
designation(s) got folded in and onto whom.

Files: `models/mlm_commission_engine.py`, `models/investment_record.py`,
`models/installment_plan.py`. New test `tests/shell/test_direct_sale_designation_stacking.py`
(10 scenarios: helper correctness incl. recursive/dedup, frozen structure shape, actual
commission amounts sum exactly to the pool, chatter message, Year-2 renewal, two regressions
— a base-rank seller with no downline gets nothing extra, a designation already present in
the chain is never double-paid — and the installment-plan side).

**Migration added** (`migrations/19.0.2.1.17/post-migrate.py`) after a second real
production error surfaced (`commission_dashboard_action` KeyNotFoundError — a separate,
already-known asset-sync symptom, see the entry below) prompted the question "does this
release need a migration". Answer for the stacking code itself: no (no schema change). But
a genuinely separate gap needed one: Masuda's REAL, already-confirmed investment has an
empty frozen commission structure (the root-cause bug above), and nothing in the code ever
re-visits a confirmed investment's structure — so fixing the missing designation rates alone
would never retroactively pay her. Asked the owner how to backfill it (AskUserQuestion: a
manual per-record button vs. an automatic migration vs. do nothing); owner chose automatic.
The migration re-runs `_snapshot_commission_structure()` + the Year-1 cascade + a targeted
renewal-designation-only backfill (in-charge/SB left untouched — they use their own frozen
rate on the renewal line and were never affected) for every confirmed/active/matured
investment with a referrer, an empty structure, and ZERO existing designation commission.
Investments that already earned some designation commission are never touched; investments
whose rates are STILL unconfigured at upgrade time are left untouched (no crash). Does NOT
cover installment plans — their commission is generated per-payment over the plan's
lifetime, not as one point-in-time snapshot, so a safe backfill would need to replay actual
payment history; flagged as a manual follow-up in TODO.md if the same symptom ever appears
there. New test `tests/shell/test_backfill_migration_19_0_2_1_17.py` (10 scenarios,
including two regressions: an investment with existing commission is never touched, and one
with still-unconfigured rates is safely skipped).

Full regression: 197 `PASS`-labeled scenarios across the 14 shell test files (13 using the
`ok()` harness + `test_commission_permissions.py`, a smoke/inspection script with no PASS
counter), 0 failures. Version `19.0.2.1.17`.

## 2026-08-03 — Production error #2: `commission_dashboard_action` KeyNotFoundError

Same root cause as the production gap above, different symptom: the browser on
`161.248.188.208:8090` threw `KeyNotFoundError: Cannot find key "commission_dashboard_action"
in the "actions" registry`. That action is a JS client action registered in
`static/src/js/dashboard/commission_dashboard.js`; the manifest correctly lists it in both
`web.assets_backend` and `web.assets_web` on this dev copy, and the file correctly registers
the action — confirmed nothing is wrong in the code. The only way the browser's compiled
`web.assets_web.min.js` bundle wouldn't contain it is if that JS file was never actually
synced to production (same partial-transfer pattern as the earlier `sb_report_wizard.py`
error), or it's there but the compiled asset bundle cache was never regenerated after
syncing. No code fix possible from here — needs whoever has server access to confirm the
file is on disk, do a full folder re-sync (not partial), then restart the Odoo service (or
delete the cached `ir.attachment` asset bundle records) and hard-refresh the browser. See
AGENTS.md gotcha #26.

## 2026-08-03 — Production deployment gap discovered [blocks nothing locally, real server pending]

Every "deployed to live" entry below through v19.0.2.1.16 was verified against `odoo19ce`
running LOCALLY on the dev machine (`192.168.1.113`, `localhost:8069`) — **not** the real
production server. Discovered when an RPC_ERROR was
pasted from the field: production runs at `161.248.188.208:8090` from `/opt/odoo19`, a
completely separate host/path this environment has no access to (no SSH/SFTP credentials
configured here). The error itself: `security/ir.model.access.csv` was synced to production
referencing the new `sb.report.wizard` model, but `wizard/sb_report_wizard.py` (which
defines that model) was not synced alongside it — a partial file transfer broke
`button_immediate_upgrade`. Module upgrades are transactional, so production almost
certainly rolled back cleanly and is still running its pre-upgrade code, not in a broken
state — it just needs a FULL folder sync (not a partial one) of `installment_management`,
then Apps → Update retried on that server. See AGENTS.md gotcha #26.

**Action needed (outside this environment):** whoever has SFTP/SSH access to
`161.248.188.208` needs to sync the complete current `installment_management` folder from
this dev machine, especially every file added since the last successful production sync —
at minimum: `wizard/sb_report_wizard.py`, `report/sb_commission_report.py` +
`sb_commission_report.xml` + `sb_commission_report_template.xml`, `views/sb_views.xml`,
`migrations/19.0.2.1.14/`, `migrations/19.0.2.1.16/` (no `19.0.2.1.15/` migration exists —
that release added no accounts/journals, version bump alone was sufficient), plus the
updated `wizard/__init__.py`, `report/__init__.py`, `security/ir.model.access.csv`,
`__manifest__.py` (version `19.0.2.1.16`).

## 2026-08-02 — Agency Deduction rename + Special Bonus dedicated records [v19.0.2.1.16]

Owner request, three parts: (1) rename the 12.5% commission deduction — first said "Company
Deduction", then corrected mid-message to "Agency Deduction"; flagged the naming collision
with the module's existing, unrelated Agency %/Agency Payable concept and asked which one
they actually wanted — owner confirmed Agency Deduction despite the collision risk. (2) keep
dedicated records of all In-charge/SB/Company money, downloadable as PDF/Excel. (3) literally
asked "is it implemented or not" — audited before building.

**Audit findings** (reported, not just assumed):
- In-charge: **already fully implemented** — `views/incharge_views.xml` had dedicated
  "In-charge Commissions" list menus (Investment + Installment, filtered
  `commission.record` by `stream_type='incharge'`) AND an `incharge.report.wizard`
  (date-range, PDF/Excel) with its own menu items. Nothing to build.
- Special Bonus: **NOT implemented** — no dedicated menu, no report wizard existed at all
  for `stream_type='special_bonus'` records, despite SB being a fully working feature.
- Company money: **already covered** — the Amount Splits page + `investment.split.report.wizard`
  (PDF/Excel) already shows Company/Agency/Administration/Commission/In-charge/SB per
  investment. No new build needed.

**Rename** (`models/res_config_settings.py`, `product_template.py`, `project_project.py`,
`commission_record.py`, `commission_withdrawal.py`, `commission_balance_adjustment.py`,
`investment_incharge_pool.py`, `hooks.py`, `views/res_config_settings_views.xml`,
`views/commission_views.xml`): every user-facing string — field `string=`, help text, error
messages, the withdrawal invoice line text, the account.account's own `name` — changed from
"Commission Deduction"/"Commission Retention Income" to "Agency Deduction"/"Agency Retention
Income". Deliberately did NOT rename the Python field name (`commission_deduction_percent`)
or its `config_parameter` key — renaming either would orphan the live value already saved on
production (`installment_management.commission_deduction_percent = '12.5'`), since a
`config_parameter` is a literal string key lookup. New migration
`migrations/19.0.2.1.16/post-migrate.py` renames the EXISTING `account.account` row in place
(`Commission Retention Income` → `Agency Retention Income`) so the live account isn't
silently duplicated; `hooks.py`'s account-finder searches both names defensively.

**Special Bonus dedicated records** — built to exactly mirror the existing In-charge
pattern, file-for-file:
- `wizard/sb_report_wizard.py` (new) — copy of `incharge_report_wizard.py` with
  `stream_type='special_bonus'`; same date-range/source/employee/project filters, same
  PDF-or-Excel choice. SB commission records already carry `base_amount`=pool and
  `commission_rate`=share % (same fields In-charge uses), so the Excel columns needed no
  redesign.
- `report/sb_commission_report.py` + `.xml` + `_template.xml` (new) — copy of the In-charge
  PDF report/template, relabeled.
- `views/sb_views.xml` (new) — "Special Bonus" list menus under both Investments and
  Commissions root menus (Investment/Installment split, same as In-charge), plus "Special
  Bonus Report" wizard menu items in both places.
- `security/ir.model.access.csv`: two new ACL rows for `sb.report.wizard` (installment_user,
  investment_user), mirroring the two existing `incharge.report.wizard` rows.
- New test `tests/shell/test_agency_deduction_rename_and_sb_records.py` (11 scenarios):
  every renamed field's `.string` checked directly against the model's `_fields` dict
  (not just visually reading a view); the account.account row's actual `name` verified
  renamed; the underlying `config_parameter` key/value proven untouched; the two new SB
  actions/menus exist and are correctly wired; a confirmed investment (Auto Special Bonus
  producing real records) proven reportable via the new wizard in BOTH PDF and Excel.
  Hit and worked around a pre-existing documented gotcha (AGENTS.md #11): the first PDF
  print on a fresh DB wraps the report action in a "Configure your document layout"
  dialog — core Odoo behavior, not specific to this feature. Full regression: 196/196
  scenarios green across all 11 shell test files.

## 2026-08-02 — Auto Special Bonus [v19.0.2.1.15]

Owner request: "there is option to enable auto SB, so people who eligible will get sb, so
they will automatically assign in sb, by default it will be true, analyze first." Analysis
done before building (posted as a full write-up): SB was 100% manual before this — eligible
skipped-upline employees are computed automatically (`_get_sb_eligible_employee_ids`) but
NOTHING got distributed unless the admin manually added `sb_line_ids` rows; an empty line
set meant the whole pool fell through to Company. Two design questions resolved before
coding: split method for multiple eligible people = **equal share each, summing to exactly
100% of the pool** (owner's exact words: "equal 100 percent of 2 percent or given percent");
visibility = **pre-fill on the draft form, stays editable**, not silent-at-confirm-only.

- **`models/investment_record.py` / `models/installment_plan.py`**: new
  `_get_auto_special_bonus_enabled()` resolver (project > product > system default, same
  precedence idiom as every other toggle in this module) and `_auto_fill_sb_lines()` —
  computes eligible employees via the EXISTING `_get_sb_eligible_employee_ids()` /
  `_get_plan_sb_eligible_employee_ids()` methods (no duplication), splits 100% equally
  (`rate_round(100/N)` per line, last line absorbs the rounding remainder so the total is
  always exactly 100.0), and is a **strict no-op the moment any `sb_line_ids` row already
  exists** — auto-fill never adds to, removes from, or edits an admin's manual selection,
  even a partial one. Wired into `@api.onchange('referrer_employee_id'/'employee_id',
  'project_id')` for live draft pre-fill, AND into `action_confirm()` right before
  `_validate_sb_lines()` as a safety net for API/import/script paths that never fire onchange.
- **`models/project_project.py` / `models/product_template.py`**: new `auto_special_bonus`
  Selection field (`system`/`enabled`/`disabled`, default `system`) next to the existing
  `split_special_bonus_percent` fields — project overrides product overrides the system
  default. **`models/res_config_settings.py`**: new `auto_special_bonus` Boolean, default
  `True`, `config_parameter='installment_management.auto_special_bonus'`.
- Views: Settings gained an "Auto Special Bonus" toggle; project/product forms gained the
  override selector in the In-charge/Special Bonus group.
- New test `tests/shell/test_auto_special_bonus.py` (8 scenarios): system default is ON;
  a 3-Marketer-deep chain (nearest takes the normal slot, two skipped uplines both eligible)
  auto-fills an exact 50/50 split; confirming actually distributes the SB pool 50/50 to both
  auto-filled recipients (verified via real `commission.record` amounts, not just the line
  percentages); a manually-added line is NEVER touched by auto-fill (the trickiest thing to
  get right — verified the manual 70% share survives untouched); a project-level `disabled`
  override blocks auto-fill entirely, falling back to the pre-existing fully-manual behavior;
  a single eligible employee gets 100% (not a partial share); the installment.plan side
  behaves identically. Full regression: 177/177 scenarios green across all 10 shell test
  files — importantly `test_special_bonus.py` (27/27, pre-existing, written before Auto SB
  existed) still passes unchanged, confirming manual SB line scenarios are unaffected by the
  new default-ON behavior.

## 2026-08-02 — Administration Account [v19.0.2.1.14]

Owner request: add a 6th bucket to the money-split equation — "Company + Administration
Account + Agency + Commission = 100" (alongside the existing In-charge/SB buckets already
in that equation) — with the Administration Account having its own journal/account, and its
percentage applying to BOTH investment and installment. Two design questions were asked and
answered before building (posting timing = same moment as funding/payment; existing records
= 0%, no retroactive change) and a third (how it applies to installment, which has no
Company/Agency/Commission split concept at all) resolved to: mirror the existing Company
Commission Deduction mechanism (a uniform % taken from commission payouts on both modules).

- **Investment-side bucket** (`models/product_template.py`, `models/project_project.py`):
  new `split_administration_percent` field, same position/pattern as `split_agency_percent`
  (project overrides product). `_validate_split_percents` (shared static method) and both
  models' `_compute_split_commission_percent`/`_check_amount_split_percents` updated so
  Commission auto-computes as the remainder of all SIX buckets, and the sum-to-100 check
  includes Administration.
- **`models/investment_amount_split.py`**: new `administration_percent`/`administration_amount`
  fields; `_create_for_investment` computes the amount and folds it into what Company absorbs
  as remainder (Company + Agency + Administration + Commission + In-charge + SB = exact
  investment amount, verified in the new test).
- **`models/investment_record.py`**: `_get_amount_split_percents()`'s `_bucket_dict` includes
  `administration`; `_create_funding_receipt_move` reclassifies the Administration amount out
  of the main Investment Liability into a new Administration Payable account IN THE SAME
  funding journal entry — same treatment already used there for the unallocated in-charge
  pool's `reserved_amount`, just a new line/account, no new journal (posting happens at
  funding time, per the owner's chosen timing).
- **Commission-side deduction** (`models/commission_record.py`): new
  `administration_deduction_percent`/`administration_deduction_amount` fields, a
  `_resolve_administration_deduction_percent` resolver mirroring
  `_resolve_commission_deduction_percent` exactly (project > product > system default,
  frozen at `create()` time), `net_amount` now subtracts BOTH deductions.
  `models/project_project.py`/`product_template.py` gained the matching
  `administration_deduction_percent` override field; `res_config_settings.py` gained the
  system default (0.0) + the Administration Retention Income account setting.
- **Posting** (`models/commission_withdrawal.py`, `models/commission_balance_adjustment.py`):
  a new "Administration Retention" invoice line (mirroring the existing "Company Commission
  Retention" line exactly) at withdrawal payout, and a new administration-retention move line
  at balance-adjustment debit recovery. Partial-withdrawal commission SPLITTING (proration
  logic in both files) updated to carry `administration_deduction_amount` through
  consistently — this was the trickiest part: a commission record split for a partial
  withdrawal/adjustment must prorate BOTH deductions, or the split piece would silently drop
  or double the Administration share.
- **`hooks.py`**: two new accounts auto-provisioned on every install/upgrade — Administration
  Payable (liability, code range 23510–23590, right after Agency Payable's 23410–23490) and
  Administration Retention Income (income, code range 41110–41190, right after Commission
  Retention Income's 41010–41990) — same idempotent search-then-create pattern as every other
  account in this module. New migration `migrations/19.0.2.1.14/post-migrate.py` re-runs
  `_run_setup(env)` so existing (live) installations get the two new accounts without losing
  any admin-selected configuration.
- Views: Amount Split list/form/pivot show the new percent/amount; project/product forms show
  `split_administration_percent` next to Agency and `administration_deduction_percent` next to
  the existing Company Commission Deduction; commission record list/form show the new deduction
  fields; Settings gained an Administration Payable field and a full "Administration Deduction"
  section.
- New test `tests/shell/test_administration_account.py` (8 scenarios): both new accounts
  auto-provisioned; system default deduction is 0; Commission % auto-computes correctly with
  Administration in the equation; all SIX buckets sum to exactly the investment amount; the
  funding move actually credits Administration Payable for the right amount; a project with
  NO Administration % configured is completely unaffected (backward compatibility, explicitly
  tested); commission.record freezes both deductions correctly and `net_amount` subtracts
  both; an already-earned commission stays frozen after a later config change. Full
  regression: 169/169 scenarios green across all 9 shell test files.

## 2026-07-25 — List-view search bar root-cause fix [v19.0.2.1.13]

Owner asked me to read every .py/.xml file in the module and make sure the search-by-
mobile/email/Agent-ID feature was actually applied everywhere. Doing that audit surfaced a
real gap the earlier two releases missed: v19.0.2.1.11/.12 widened `name_search()` on
`hr.employee` and `res.partner`, which fixes the Many2one PICKER dropdown (typing into the
"Referred By" field while editing a record) — but the **list-view search bar** (Investments
list, Installment Plans list) does NOT call `name_search` for a plain relational-field
facet. Verified directly: `env['installment.plan'].search([('employee_id', 'ilike',
'+8801777001122')])` returned nothing even after the employee's mobile matched, because
Odoo's domain optimizer (`_optimize_relational_name_search` in `odoo/orm/domains.py`)
turns `(m2o_field, 'ilike', value)` into a `display_name` match, bypassing any
`name_search` override entirely.

- **Fix**: added dedicated search-only Char fields — `referrer_contact_search` /
  `investor_contact_search` on `investment.record`, `referrer_contact_search` /
  `customer_contact_search` on `installment.plan` — each `compute`d to `False` (never
  displayed) but with a real `search=` method that calls `hr.employee.name_search()` /
  `res.partner.name_search()` directly and turns the result into an `('field', 'in', ids)`
  domain. Since it calls `name_search` explicitly instead of going through the ORM's
  relational-`ilike` optimizer, it gets the full widened match (name + mobile + email +
  Agent ID) for real, even from list-view search-bar text.
- **`views/investment_views.xml`**: `investment.record` had **no search view at all**
  before this — added `view_investment_record_search` (Investor/Referrer/Product/Project
  fields + the new contact-search facets + state filters/group-bys), wired via
  `search_view_id` on `action_investment_record`.
- **`views/installment_plan_views.xml`**: added the two new contact-search facets to the
  existing search view, alongside `partner_id`/`employee_id`.
- Extended `tests/shell/test_referral_search_and_pdf.py` to 20 scenarios (was 13): direct
  domain-search assertions on all four new fields, `get_views` smoke on both search views.
  Full regression: 161/161 scenarios green.

## 2026-07-25 — Customer search by agent + Referral Upline display [v19.0.2.1.12]

Owner follow-up to the referral search feature: wanted the search-by feature applied
"everywhere" (confirmed already true for employee search — see v19.0.2.1.11 note below),
PLUS the ability to find a CUSTOMER by their referring agent's Agent ID/mobile, PLUS a
visual upline chain on the Investment/Installment Plan forms when a referrer is picked.

- **`models/res_partner.py`**: `name_search()` override on `res.partner` — after the normal
  name/phone/email match, looks up `hr.employee` records whose `mobile_phone`/`work_phone`/
  `legacy_agent_code` match the typed text, then finds every `investment.record`/
  `installment.plan` referred by those employees and adds their customers to the result set
  (never narrows, only widens). The employee and investment/plan lookups are `sudo()`'d
  deliberately — they're only used to derive a set of partner IDs, never to expose
  investment/plan field values to the caller, so a plain sales user without Investment/
  Installment access can still find a customer this way (verified: hit a real `AccessError`
  in testing before adding `sudo()`, since `investment.record` read access requires an
  Investment group).
- **`models/investment_record.py` / `models/installment_plan.py`**: new
  `referral_upline_ids` (Many2many hr.employee, compute) + `referral_upline_display` (Char,
  compute, arrow-joined `"Name (Designation) → Name (Designation) → ..."`) — both computed
  live via the existing `hr.employee.get_hierarchy_chain()` helper off `referrer_employee_id`
  / `employee_id` respectively. Deliberately NOT stored/frozen (unlike commission
  snapshots) — this is a live org-chart convenience display, not a contractual amount.
- **Views**: inline `referral_upline_display` line right under Referred
  By/Sales Representative (`invisible="not referrer_employee_id"` / `not employee_id`), plus
  a new "Referral Hierarchy" notebook tab on both forms showing the chain as a table
  (name, designation, mobile, email).
- Extended `tests/shell/test_referral_search_and_pdf.py` to 13 scenarios (was 7): customer
  search by agent mobile/Agent ID, non-HR user doesn't get `AccessError`, upline
  ids/display computed correctly across a 2-level manager chain, on both models. Full
  regression: 154/154 scenarios green.

## 2026-07-25 — Referral search widening + Investment Plan PDF [v19.0.2.1.11]

Owner request: when buying an investment or installment plan, the "Referred By" /
"Sales Representative" employee picker should also be searchable by mobile, email, and
Agent ID — Agent ID only if `employee_information_a2z` is installed (soft dependency, no
`depends` on it). Also wanted a PDF download button for both plan types, with details,
customer + authorized-person signature fields, and the royalty schedule.

- **`models/hr_employee.py`**: `name_search()` override — widens the match to
  `mobile_phone`, `work_phone`, `work_email` always, plus `private_email` and
  `legacy_agent_code` only when the current user has `hr.group_hr_user` (both fields are
  restricted to that group on the field itself; unconditionally searching them would raise
  `AccessError` for ordinary sales users). `legacy_agent_code` is only added to the search
  at all if `'legacy_agent_code' in self._fields` — true only when
  `employee_information_a2z` happens to be installed. Falls back to core `name_search` when
  no text is typed; never narrows the base name match.
- **`report/investment_record_report.xml` + `_template.xml`** (NEW): mirrors the existing
  `installment_plan_report` — investor info, investment/royalty summary, full royalty
  schedule table (`royalty_line_ids`), notes, investor + authorized-representative signature
  boxes. Registered with `binding_type=report` so it appears as a Print button on the
  investment form automatically, same pattern as the installment plan report.
- **Installment Plan PDF report already existed** (`report/installment_plan_report*.xml`,
  pre-dating this task) with signatures already in place — confirmed still renders
  (regression-tested), no changes needed there.
- Gotcha hit: this Odoo 19 build's `res.partner` has **no `mobile` field** (merged into
  `phone` in this version) — the new investment report template originally referenced
  `o.partner_id.mobile` and crashed with `AttributeError`. `installment_plan.py`'s existing
  `_compute_partner_mobile` already guards this with
  `'mobile' in self.env['res.partner']._fields`; the new report simply omits the row instead.
- New test `tests/shell/test_referral_search_and_pdf.py` (7 scenarios): mobile/email/name
  search, Agent ID search (skipped gracefully when the a2z module isn't installed, verified
  actually matching when it is), non-HR user never gets `AccessError`, both PDF reports
  render via `_render_qweb_pdf`. Full regression: 148/148 scenarios green.

## 2026-07-19 — Employee Balance Adjustments (loans / bonuses / negative balance) [v19.0.2.0.21]

Owner request: admins must be able to adjust employee withdraw balances (loans, tickets
bought on the employee's behalf, bonuses, penalties), with full activity records, an
Employee Balance page, a dashboard button, an optional negative balance that self-recovers,
and real accounting behind every movement.

**Model `commission.balance.adjustment`** (NEW, sequence ADJ, chatter, manager-only confirm):
- **Debit** (loan/purchase/penalty — recover from balance): confirming immediately CONSUMES
  the employee's available approved commissions like a mini-withdrawal paid against the
  claim instead of cash — posts `Dr Commission Expense (gross) / Cr Commission Retention
  Income (their 12.5%) / Cr Employee Advances (net)` and marks the consumed commission
  records paid + linked (`commission.record.balance_adjustment_id`). Partial fit splits a
  record exactly (same pattern as withdrawal approval). Any shortfall stays OPEN on the
  adjustment = the employee's **negative balance** — allowed only when the new Settings
  toggle "Allow Negative Commission Balance" is on, otherwise confirm is blocked.
- **Auto-recovery**: `commission.record.action_approve()` hook — every newly approved
  commission first settles open debit adjustments (savepoint-guarded) before becoming
  withdrawable. Verified: balance −2250 → new 4000 commission → +1250, loan settled.
- **Credit** (bonus/correction — add to balance): posts `Dr Employee Adjustment Expense /
  Cr Employee Balance Clearing` at confirm. The withdrawal that later pays it out consumes
  the credit (`register_credit_payout`, tracked in `settled/open_amount`) and its bill
  carries a matching `Dr Clearing` line — verified the clearing account **nets to exactly
  zero** per employee once paid, so nothing double-books.

**Balance formula** (now identical in `hr.employee.commission_balance` and
`commission.withdrawal.available_balance`): net approved unconsumed commissions + open
credits − open debits − pending withdrawals. (Employee-side switched from gross to NET —
it now matches what is actually withdrawable.)

**Accounting auto-provisioned** (`hooks._setup_balance_adjustment_accounting`, editable in
Settings): journal "Employee Balance Adjustments" (EBADJ, general) + accounts "Employee
Adjustment Expense" (expense 62060+), "Employee Advances" (asset_current 12610+),
"Employee Balance Clearing" (liability_current 23110+).

**UI**: Balance Adjustments page (Commissions menu) with type/category/open filters;
**Employee Balances** page (Commissions menu + a button on the dashboard's Withdrawals
card) — list of commission-enabled employees with earned/withdrawn/adjustments/balance,
negative balances in red; Adjustments smart button on the employee form; "Paid From
Balance Credits" line on the withdrawal form; Settings block with the toggle + journal +
3 accounts.

- Version `19.0.2.0.20 → 19.0.2.0.21`; `migrations/19.0.2.0.21/` re-runs setup; ACLs.
- **Verified** (`tests/shell/test_balance_adjustment.py`, 13/13): provisioning; ticket
  debit 5000 recovered instantly (8750→3750) with exact 3-line entry; over-balance debit
  blocked when toggle off; loan 6000 → partial 3750 + open 2250 → balance −2250; auto-
  recovery on next commission; bonus 2000 grant + withdrawal 3250 (1250 commissions +
  2000 credit) with `Dr Clearing 2000` on the bill and payable exactly 3250; clearing
  nets to 0; delete guard. Full suite + master 24/24 + follow-up 15/15 + permission test
  all green. Live DB upgraded to 19.0.2.0.21.

## 2026-07-19 — CRITICAL FIX: commissions silently stuck "pending" / never created [v19.0.2.0.20]

Owner report: create plan, assign referrer, confirm, pay it — commissions all show
"pending" (or, worse, don't appear at all). Root-caused via a direct reproduction: any
invoice payment recorded by a user who is NEITHER an Installment Manager NOR the
installment plan's own `user_id` hits two separate silent failures inside
`account_move.py`'s payment-triggered commission chain:

1. `installment_plan_user_rule` (ir.rule: `user_id = current user`) makes the PLAN
   itself invisible to that user, so `move.installment_plan_id` reads (schedule sync,
   commission generation) fail or return empty with NO exception surfaced.
2. `group_installment_user`'s ACL on `commission.record` is READ-ONLY (`1,0,0,0`) — the
   final `commission.action_approve()` write raises an AccessError
   ("...top-secret records...").

Both failures were caught by a blanket `except Exception` and logged as a WARNING
only — invisible anywhere in the UI. Net effect: commissions either never got created,
or got created and stayed stuck at 'pending' forever, for anyone paying invoices who
wasn't a manager or the plan's exact salesperson-user. Reproduced concretely: a
non-manager test user recording a payment produced **zero** commission records before
the fix, one **approved** record after.

- `models/account_move.py`: `_installment_invoice_change_hooks()` and
  `_generate_commissions_for_invoice()` now run their ENTIRE body under `.sudo()` —
  this is a SYSTEM side effect of money being collected (bank reconciliation, portal
  payment, any user with plain Invoicing rights), not a manual CRUD action that should
  be gated by the triggering user's own record visibility. `action_generate_commission_manual()`
  sudo'd too for consistency. Failures (if they ever happen now) are logged at ERROR
  and posted to the plan's chatter, not just the server log.
- `migrations/19.0.2.0.20/post-migrate.py` (NEW): backfills commission generation for
  every paid/in_payment invoice that has zero commission records (the historical
  casualties of this bug).
- Version `19.0.2.0.19 → 19.0.2.0.20`.
- **Verified**: `tests/shell/test_commission_permissions.py` (NEW, saved permanently) —
  a non-manager user pays an invoice; before the fix 0 commission records, after the
  fix 1 correctly-approved record. Automated suite + 24-scenario master test + 15-
  scenario follow-up test all re-run clean (0 regressions). Live DB (odoo19ce) upgraded.

## 2026-07-19 — Owner follow-up after Maryland2 QA [v19.0.2.0.18 + v19.0.2.0.19]

Owner tested the QA fixes directly and reported 8 more items (screenshot showed a
confirmed investment with in-charge shares totalling 110% — the actual production bug),
plus a scoped enhancement ticket that arrived mid-fix and reshaped item 2 below.

**[v19.0.2.0.18]**
1. **CRITICAL — in-charge total could be 90/110 and still confirm.** Root cause:
   `_validate_incharge_lines()` skipped its 100%-total check whenever `_get_incharge_config()`
   was falsy at that exact moment — so stale/copied lines (e.g. a project's own
   `default_incharge_line_ids` that itself added up to 110, unvalidated) sailed through.
   Fixed in two layers: (a) the confirm-time check no longer gates on live config — any
   existing lines get their total validated regardless; (b) NEW hard constraint
   `incharge.line.mixin._check_group_total` (keyed by a `_parent_field_name` each subclass
   declares) fires on every create/write of ANY in-charge line — investment, plan, AND
   project-default — so a bad total can never be persisted in the first place, closing the
   gap at the true root (the project's own default distribution was never validated before).
2. `royalty_percentage`/`royalty_type`/`fixed_royalty_amount`/interval/tenure/
   `allow_investor_transfer` made **readonly in the view** whenever a product is selected
   (owner: "doesn't work read only — shouldn't be able to change value, the project one is
   taken"). `_sync_product_defaults()` already silently overwrote these at every confirm;
   the fields now honestly reflect that instead of inviting a pointless edit.
3. `installment.plan.action_reset_to_draft()` (NEW) — same safety pattern as investment's:
   manager-only, blocked once anything is paid/invoiced. Plan confirmation always both
   creates AND CONFIRMS a Sales Order (`_create_sale_order` calls `action_confirm()`), so
   unlike investment there's no "still-draft SO" case — reset instead CANCELS the old SO
   and clears the link so re-confirming builds a fresh one; blocked if the SO already has a
   posted invoice.
4. `product.template`: reverse onchange (`is_installment_product`/`is_investment_product` →
   `type`) so ticking either checkbox also moves the product off the default "Goods", plus a
   `create()` override applying the same sync for API/import-based product creation (onchange
   never fires there). `type` field's own default changed to `'installment'`.
5. "Designation Commission Rules" renamed to **"Commission Rules"** everywhere user-visible
   (action name, hr.job form group, help page, product template comments).
6. `referrer_employee_id` (Referred By) made `required="1"` in the form view + a blocking
   `UserError` at `action_confirm()` (kept as an app-level check rather than a DB NOT NULL —
   live DB had exactly 1 pre-existing investment without a referrer; a hard constraint would
   have broken the upgrade for that row).
- Version `19.0.2.0.17 → 19.0.2.0.18`; `migrations/19.0.2.0.18/`: no data backfill (nothing
  to migrate), but logs a warning listing any pre-existing in-charge line groups that don't
  total 100% so the admin can find and fix them by hand.

**[v19.0.2.0.19] — First-Period Extra % relocated (owner enhancement ticket)**
The v19.0.2.0.17 first-period override put the extra %/reason directly on the PROJECT,
which the owner flagged as wrong: implementation delays differ per investment, and a later
project edit could retroactively look like it affects already-confirmed contracts. Redesigned:
- `project.project`: `first_period_extra_percent`/`first_period_extra_reason` REMOVED,
  replaced by `first_period_extra_max_percent` — an OPTIONAL POLICY CAP only, not a decision.
- `investment.record` (NEW fields): `actual_implementation_end_date` (admin-entered),
  `delayed_days` (computed: actual minus the standard `implementation_end_date`, floored at
  0 — informational, does not auto-set anything), `first_period_extra_percent`,
  `first_period_extra_reason`, `first_period_extra_approved_by` (auto-stamped
  `res.users`), `first_period_extra_approved_date` (auto-stamped). Manager-only to set
  (view group + a `write()`/`create()`-level `UserError` guard closing the API gap);
  validated 0–100 and against the project's optional cap.
- `_apply_first_period_royalty_extra()` now reads the INVESTMENT's own fields (not the
  project's) — naturally frozen since nothing here is recomputed from the project; verified
  a later project cap change does NOT alter an already-applied extra.
- New "First-Period Override" tab on the investment form (manager-only): standard vs. actual
  implementation end, delayed days, the approval fields.
- Version `19.0.2.0.18 → 19.0.2.0.19`; `migrations/19.0.2.0.19/`: no data to migrate (feature
  had zero live usage before the rename, confirmed on odoo19ce before removing the old field).
- **Verified**: 15/15 new functional checks (in-charge 110%/90% blocked at SAVE not just
  confirm, project default-lines 110% also blocked, valid 100% still saves, referrer required
  at confirm, royalty_percentage always resolves from product/project regardless of manual
  tampering, investment AND plan Reset to Draft both work — plan's cancels+unlinks the old SO
  and re-confirm creates a fresh one, first-period extra auto-stamps approver/date and respects
  the project cap and survives a later cap change, "Commission Rules" label). Existing 24-
  scenario master test + 13-scenario Maryland2 QA test both re-run clean (updated the latter's
  first-period fields to the new investment-level location). Automated suite: 0 failed. Live
  DB (odoo19ce) upgraded to 19.0.2.0.19.

## 2026-07-16 — QA bug-report fixes (Maryland2 report, 15 items) [v19.0.2.0.17]

Fixes for the QA team's spreadsheet (`Maryland2 bug report 16_7_26.xlsx`; GitHub repo is private).

- **BUG_001** (light theme faint text): `dashboard.scss` keyed its dark tokens on the OS
  `prefers-color-scheme` at `:root`, so a dark-OS user switching the dashboard to Light kept
  near-white labels on white cards. Tokens now scoped to `.o_commission_dashboard`, dark values
  only for `.dbsl-theme-dark` or OS-dark **without** an explicit `.dbsl-theme-light`.
- **BUG_002** (All Customers empty): action domain was `installment_plan_ids != False` while the
  dashboard KPI counts `customer_rank > 0` — list now matches the KPI; new "Has Installment
  Plans" search filter narrows it. (Also its monetary-sum list lacked `currency_id` — see next.)
- **BUG_008** (Royalty Schedule crash, `computeAggregates … reading 'id'`): monetary `sum=`
  columns without a currency field in the list. Swept ALL views: added invisible `currency_id`
  to 9 lists (royalty lines, investments, renewal, customers analytics, targets, commissions,
  withdrawals). Also added a proper royalty-line search view.
- **BUG_010** (royalty-active at 0.00%): `action_confirm` now blocks when the effective royalty
  is zero (`_check_effective_royalty_configured`, percent + fixed + legacy-tier aware).
- **BUG_012** (in-charge shown as "Direct Sales"): new `commission_type` value **In-Charge
  Commission**, used by `distribute_incharge_pool`; migration reclassifies existing records.
- **BUG_013** (Receipt Journal blank after funding): funding now writes the journal actually
  used onto `receipt_journal_id`; migration backfills funded records.
- **BUG_015** (deduction 22.67 vs 22.63): works-as-designed, now documented — deduction rounds
  PER RECORD (each is separately payable), like per-line tax rounding; noted in code + INFO.md.
- **ENH_003/004/005** (presets): `project.investment_preset` (Normal → 15-day, Shareholder →
  75-day implementation delay) with onchange proposing Company 82 / Agency 6 / Commission 11 /
  In-charge 1 + 12.5% service charge; NEW `project.incharge.line` default distribution copied
  onto new investments without their own lines.
- **ENH_006** (save-time validation): preset projects must have a complete allocation
  (`_check_preset_configuration_complete` names the missing fields; 100% total + designation
  balance already enforced).
- **ENH_007** (first-period dividend override): `first_period_extra_percent/reason` on project
  (manager-only group in the form); `_apply_first_period_royalty_extra` adds the extra to
  period 1 only, idempotent via `first_period_extra_applied` flag on the royalty line, with
  note + chatter trail.
- **ENH_009** (reset to draft): manager-only `action_reset_to_draft` on confirmed, unfunded,
  nothing-paid investments — removes unpaid commissions, frozen structure, royalty + renewal
  schedules so in-charge lines/terms can be edited and re-confirmed (confirm dialog in form).
- **ENH_011** (hide cancelled royalty lines): smart-button count excludes cancelled; royalty
  actions default to the "Active Schedules" filter with a "Cancelled" filter to reach them.
- **ENH_014** (duplicate recipients): `_warn_duplicate_commission_recipients` posts a chatter
  warning with combined INVEST % when one employee appears at several frozen cascade levels.
- Version `19.0.2.0.16 → 19.0.2.0.17`; `migrations/19.0.2.0.17/post-migrate.py` (journal
  backfill + in-charge reclassification); ACLs for `project.incharge.line`.

## 2026-07-16 — v19.0.2.0.17: stale split_chairman_percent cleanup migration

Client DB crashed on every investment.record list view (product many2one
display_name → product.template fetch) with
`UndefinedColumn: product_template.split_chairman_percent does not exist`;
a plain `-u installment_management` did NOT fix it because the field is a
leftover `ir_model_fields` row from an older build, not part of the current
field set.

- `migrations/19.0.2.0.17/pre-migrate.py` (NEW): deletes the stale
  `split_chairman_percent` row from `ir_model_fields` (+ its `ir_model_data`)
  on product.template / product.product / project.project and drops the
  orphan column if one exists. Runs before registry rebuild.
- `__manifest__.py`: version bump 19.0.2.0.16 → 19.0.2.0.17; CHANGELOG entry.
- Deploy: copy module to the server, then
  `python -m odoo -d <db> -u installment_management --stop-after-init`.
- Verified: automated suite on fresh scratch DB install — **24 tests, 0 failed,
  0 errors**; master functional shell test — **24/24 PASS**. Migration verified
  both via full `-u` upgrade (stale row injected, removed, version → 2.0.17)
  and by calling `migrate()` directly (row + orphan column removed).
- Known fresh-DB quirk (test env only, not a code change): installing the module
  on an empty DB with `--test-enable` runs the post-init hook BEFORE the chart
  of accounts template loads, so the COA load deletes the hook-created accounts
  and the 3 account config params dangle. Real client DBs have accounting set up
  first, so unaffected; re-running `hooks._run_setup(env)` heals it (params
  self-repair because the hook checks `.exists()`).

## 2026-07-10 — Master QA pass + QA_GUIDE.md + INFO.md

Full-module QA sweep requested by owner ("master demo and test").

- Structural read of all source: 121 .py + 83 .xml (~30k lines, 60+ models) — every
  file syntax-validated (py_compile + XML parse), 0 failures.
- **Master functional test** (scratch DB, rolled back): 24/24 scenarios pass in one
  script — payment types, rule setup, 100% equation + both guards, min/max guard,
  confirm+snapshot, sale commission 8%, in-charge 2%, idempotent cascades, funding +
  exact initial split, double-funding guard, royalty cron (investor gets full
  expected_amount), renewal cron (designation + in-charge + 60000 company saving),
  withdrawal invoice Dr 60000/Cr 7500/Cr 52500, withdrawal slip PDF, plan confirm
  (12 schedules, project in-charge 2% beats product 1%, frozen structure), BOOK
  cascade 4%, paid-as-sold after promotion, plan payment in-charge, both wizards'
  xlsx, 3 PDFs, terminate cancels schedules, get_views smoke on 8 models.
- Automated suite re-run: **0 failed, 0 errors** (use `--http-port 8070` when the
  live server holds 8069).
- **QA_GUIDE.md** (NEW): step-by-step manual test checklist for a human QA —
  config, both lifecycles, withdrawal accounting, reports, 10 guard-rail checks,
  cron watchlist.
- **INFO.md** (NEW): business + technical overview (money-flow diagram, feature→menu
  map, streams, key models, auto-provisioned accounting objects, parked items).

## 2026-07-09 — Main DB upgraded + DEMO data on odoo19ce

- Upgraded `installment_management` on the LIVE `odoo19ce` DB to 19.0.2.0.16 (exit 0).
- Created persistent DEMO data (all names prefixed "DEMO", using the company's real
  employees/designations): project **DEMO Green Valley Resort** (84+5+9.5+1.5=100 split,
  in-charge 1.5% declining y2=0.75/y3=0.5, royalty 8%/3yr), project-scoped designation
  rules (MM 5 / AD 2.5 / DD 1.5 / ED 0.5 = 9.5 INVEST + declining INVEST_TRAIL tables),
  products **DEMO Resort Share** / **DEMO Residential Plot 5 Katha**, partners
  **DEMO Investor - Rahim Traders** / **DEMO Customer - Karim Sheikh**.
- Demo flows executed & verified on live DB: investment INV/2026/00002 (20,00,000)
  confirmed+funded — designation cascade 160,000 across AB Barek's real upline, in-charge
  30,000 split 60/40, initial split sums exactly; year-2 renewal distributed (75,000 paid,
  145,000 company saving recorded with note); plan INS00010 confirmed (frozen 1%) with a
  100,000 demo payment (1% pool = 1,000 → 500/500 to the two in-charge employees);
  withdrawal WD00001 approved with invoice Dr Commission Expense 100,000 / Cr Retention
  Income 12,500 / Cr Payable 87,500; Withdrawal Slip PDF renders.
- Config fix on odoo19ce: `commission_expense_account_id` param was unset (invoices fell
  back to COGS) — pointed it at existing account **62010 Commission Expense** and moved the
  draft demo invoice's expense line there. Retention income account was already configured.

## 2026-07-09 — In-charge Commission (investment + installment) [v19.0.2.0.16]

A small pool (typically 1%, configurable; project overrides product) cut from every
sale and split among the "in-charge" employees added per investment / installment plan.
Two methods: `percent` (pool = % of full amount, INSIDE the 100% equation) and
`above_base` (pool = % of the premium above a configured base price; nothing when not
above it; OUTSIDE the 100% equation). Per-record shares must total exactly 100%
(blocking at confirm). The 100% equation is now:
**Company + Agency + Commission(designation) + In-charge + Special Bonus = 100**
(Special Bonus field exists as an INACTIVE readonly placeholder, always 0 — owner
said "keep inactive, I will tell").

- `models/incharge_line.py` (NEW): `incharge.year.rate` (declining renewal rates, year ≥ 2, owner = product OR project), `incharge.line.mixin` (+ `_validate_shares_total`), `investment.incharge.line`, `installment.plan.incharge.line`.
- `models/product_template.py` + `models/project_project.py`: `incharge_type`/`incharge_percent`/`incharge_base_price`/`incharge_declining`/`incharge_year_rate_ids` + `split_special_bonus_percent`; `_validate_split_percents` extended with `incharge`/`special_bonus` args (incharge counts only for 'percent' method).
- `models/investment_amount_split.py`: `split_type` (initial / renewal_adjustment), `year_number`, `incharge_percent/amount`, `special_bonus_percent/amount`, note→Text; **company now absorbs the rounding remainder** (commission must stay exactly the designation total); `_create_renewal_adjustment()`.
- `models/investment_record.py`: `incharge_line_ids`, `_get_incharge_config()` (project > product), `_get_incharge_pool_base()`, `_get_incharge_year_rate()`, `_validate_incharge_lines()` + `_cascade_incharge_commission()` at confirm; `_generate_renewal_schedule()` freezes `incharge_rate`/`incharge_pool_base` per year onto renewal lines; smart button.
- `models/investment_renewal_line.py`: frozen `incharge_rate` + `incharge_pool_base` fields.
- `models/mlm_commission_engine.py`: `distribute_incharge_pool()` (share%, last line absorbs remainder, stream 'incharge'); `distribute_renewal()` now also pays in-charge from the frozen line rate AND records the renewal-year saving via `_record_renewal_company_saving()` → company-amount adjustment split record with a full note (no journal entry — no money moves, the company just pays out less).
- `models/installment_plan.py`: `incharge_line_ids` + frozen `incharge_rate` (set by `_validate_and_freeze_incharge()` in `action_confirm`); `_cascade_incharge_for_payment()` hooked into `_calculate_hierarchical_commission_for_invoice` — every payment generates in-charge records of frozen-rate% of the payment.
- `models/commission_record.py`: new stream `incharge`. Company deduction (service charge) applies automatically (same `create()` freeze).
- `wizard/incharge_report_wizard.py` + `report/incharge_commission_report.(py|xml)` + template (NEW): date-range PDF/Excel download, filter by source (investment/installment), employee, project.
- `views/incharge_views.xml` (NEW): In-charge Commissions record pages + In-charge Report menu items under BOTH the Investment menu and the Commission menu.
- Views: In-charge tab + smart button on investment form and installment plan form; in-charge config groups on product/project; amount-split list/form/pivot/search show the new buckets + split type; renewal list shows frozen in-charge rate; split PDF/xlsx gained Type/In-charge/Note columns.
- Version `19.0.2.0.15 → 19.0.2.0.16`; `migrations/19.0.2.0.16/post-migrate.py`; ACLs for 3 new models + wizard.
- **Verified** (functional shell tests, all passed): equation guard blocks 82+7+10+5=104; share-100 guard blocks 50+25; year-1 pool 10000 → 5000/2500/2500 with 12.5% service charge (rahim net 4375); designation sale commission unchanged (100000); frozen declining renewal rates [0.5, 0.25, 0] survive deleting the live year table; initial split 820000/70000/100000/10000 sums exactly; year-2 renewal pays designation 20000 + in-charge 5000 and records **85000 company saving with note**; year-4 (no rates) records the full 110000 to company; above_base pays 1% of the 100000 premium = 1000; plan freezes 1% at confirm and a 50000 payment yields 300/200 with deduction; in-charge withdrawal invoice splits Dr 5000 / Cr retention 625 / Cr payable 4375; withdrawal slip + in-charge PDF + xlsx + split PDF all render. Full regression suite after everything: **0 failed, 0 errors**.

## 2026-07-09 — Commission Withdrawal Slip PDF [v19.0.2.0.15]

Owner asked whether the deduction shows on a PDF. It showed on the accounting invoice
(2-line split) but there was no standalone printable slip for the withdrawal itself.
Added one: a QWeb report bound to `commission.withdrawal` (shows up under Print on the
withdrawal form/list automatically via `binding_model_id`), listing every linked
commission record (date, reference, stream, base amount, rate, gross, deduction, net)
plus a summary block (Total Earned / Company Retention / Net Withdrawal Amount) and
payee + payment-method details.

- `report/commission_withdrawal_report.xml` (NEW): `ir.actions.report` action, `binding_model_id` = `commission.withdrawal`.
- `report/commission_withdrawal_report_template.xml` (NEW): QWeb template, follows the same `web.external_layout` pattern as `report_installment_plan`.
- `__manifest__.py`: registered both files in `data`; version bumped `19.0.2.0.14 → 19.0.2.0.15`.
- **Verified**: module upgrade exit 0; functional shell test built a commission record (gross 100000/deduction 12500/net 87500), created+approved a withdrawal, called `report_action._render_qweb_pdf(...)` directly — got a valid `%PDF` byte stream (28246 bytes).

## 2026-07-09 — Company Commission Deduction [v19.0.2.0.14]

Company retains a configurable % (default 12.5) from every commission — installment AND
investment alike — before payout. System default, with project/product override
(project > product > system). Frozen at earn time (same "paid as sold" rule as
everything else in this module). Fully wired into accounting: a 2-line invoice
(gross expense debit + retention income credit) whenever a deduction applies.

- `models/res_config_settings.py`: `commission_deduction_percent` (default 12.5, `ir.config_parameter`), `commission_retention_income_account_id`.
- `models/project_project.py` + `models/product_template.py`: `commission_deduction_percent` field (0 = inherit), range-validated 0–100.
- `models/commission_record.py`: `deduction_percent`/`deduction_amount`/`net_amount` fields; `_resolve_commission_deduction_percent()` (project > product > system default); rewrote `create()` to resolve project/product from `investment_record_id`/`installment_plan_id` in vals and freeze the deduction at earn time.
- `hooks.py`: `_setup_commission_retention_income_account()` auto-provisions a "Commission Retention Income" account (41010–41990 range) on install/upgrade, wired into `_run_setup()`.
- `models/commission_withdrawal.py`: `total_commission_deducted`; `_compute_available_balance`/`_compute_commission_summary` now NET-based (`net_amount`); `action_approve()` split-matching rewritten to match against `net_amount` and proportionally scale `commission_amount`/`base_amount`/`deduction_amount` on split pieces; `action_create_invoice()` prefers configured accounts/journal and builds a 2nd (negative) retention-income line whenever `deduction_amount > 0`, raising `UserError` if the retention account isn't configured; `cron_auto_create_withdrawals()` sums `net_amount`.
- Views: deduction fields on `commission.record` form/list, `total_commission_deducted` on withdrawal, new Settings block, `commission_deduction_percent` on project/product Amount Split group.
- Version bumped `19.0.2.0.13 → 19.0.2.0.14`; `migrations/19.0.2.0.14/post-migrate.py` re-runs `_run_setup`.
- **Verified**: functional shell test — system default (12.5% on 100000 → 12500 deducted, 87500 net), product override (5%), project override beats product (20%), frozen-at-earn (changing project % afterward doesn't touch an already-created commission), available balance is net, withdrawal↔commission matching, and the REAL `account.move` lines after approve+auto-invoice: `Dr Commission Expense 100000.00` / `Cr Commission Retention Income 12500.00` / `Cr Account Payable 87500.00` (net payable balances exactly). Full module regression suite re-run after the change: 0 failed, 0 errors (24 tests).

## 2026-07-09 — Renewal Commission (declining yearly, "paid as sold") [v19.0.2.0.13]

Yearly commission on the FULL investment amount from year 2 until maturity, at
per-year declining rates configured per designation; frozen at confirm.

- `data/installment_payment_types.xml`: payment type `INVEST_TRAIL` ("Renewal Commission (Investment)").
- `models/designation_commission_year_rate.py` (NEW): per-year rate rows (year ≥ 2, unique per line/year).
- `models/designation_commission_line.py`: `is_invest_trail`, `year_rate_ids`, `get_year_rate()`.
- `models/investment_renewal_line.py` (NEW): schedule line (pending/due/cancelled), `cron_process_due_renewals` (savepoint per line), `action_distribute_now`.
- `models/investment_record.py`: `renewal_line_ids`, `_generate_renewal_schedule()` at confirm (years 2..tenure, last due strictly before maturity), `_get_renewal_start_offset()` (project > product > 1 year), terminate cancels pending renewals; snapshot freezes one row per (level × year).
- `models/investment_commission_structure.py`: `year_number` field.
- `models/mlm_commission_engine.py`: `distribute_renewal()` snapshot-first; `INVEST_TRAIL → invest_renewal` stream.
- `models/commission_record.py`: stream `invest_renewal`, `renewal_line_id`.
- `models/project_project.py` + `models/product_template.py`: `renewal_start_value/unit`.
- Views: year-rate table in rule line form (open_form_view on Investment Commissions list), "Renewal Commissions" tab on investment, Year column in Commission Structure tab, offset fields on project/product.
- `data/investment_data.xml`: daily cron `ir_cron_renewal_distribute`.
- Verified: 10L @ SE 2%/1.5%/1%/0.5% ⇒ 20k/15k/10k/5k over years 2–5; promotion + live-rate sabotage did NOT change frozen payouts; missing year rate ⇒ 0 and schedule continues; cron distributes backdated lines.

## 2026-07-09 — 100% balance enforcement (both directions)

Company% + Agency% + Commission% = 100, AND Commission% must equal the sum of
designation INVEST rates for the project. Any edit that breaks it is blocked.

- `models/designation_commission_rule.py`: `_invest_percent_total_for_project()` (project rule wins over global per designation), `_check_affected_projects_still_balanced()` (handles global rules affecting all non-overridden projects), constraint on designation/project/active.
- `models/designation_commission_line.py`: constraint on INVEST line rate/scope edits.
- `models/project_project.py` / `models/product_template.py`: `_check_commission_percent_matches_designations()` hooked into split constraints.
- Escape hatch: `skip_commission_balance_check` context for legitimate multi-step rebalances (final state must still be re-verified by caller).
- Verified: matching config saves; mismatched Commission% blocked; breaking rate edit blocked with clear message; consistent rebalance via bypass works; product mirrors project.

## 2026-07-08/09 — Investment Sale commission at CONFIRM + frozen snapshot [v19.0.2.0.12]

- `data/installment_payment_types.xml`: payment type `INVEST` ("Investment Sale").
- `models/investment_commission_structure.py` (NEW): frozen cascade (level, employee, designation-at-sale, per-stream rate) captured at confirm.
- `models/investment_record.py`: `_snapshot_commission_structure()`, `_cascade_investment_sale_commission()` (idempotent, replaces activation-time referral), commission smart button, Commission Structure tab.
- `models/mlm_commission_engine.py`: `cascade_for_investment()` snapshot-first; royalty staff cascade also snapshot-first ("paid as sold").
- `models/commission_record.py`: stream `invest_sale`.
- `migrations/19.0.2.0.12/post-migrate.py`: re-runs accounting setup on upgrade.
- Verified: 10L ⇒ 30k/15k/5k at confirm; no duplicate on activate; promotion keeps old contract at frozen rates; new sale uses new designation.

## 2026-07-08 — Amount Split report (PDF/Excel wizard + record print)

- `report/investment_amount_split_report.{xml,py}` + `_template.xml`: QWeb PDF bound to the record (Print menu) and reused by the wizard; custom report model guarantees `date_from/date_to` in context.
- `wizard/investment_split_report_wizard.{py,_views.xml}`: date range (defaults current month), optional project/investor/employee filters, PDF or styled XLSX (xlsxwriter, totals row, frozen header).
- Menu: Investments ▸ Amount Split Report. Empty range ⇒ clear UserError.
- Gotchas hit: `%%` eaten by XML loader; first-print document-layout dialog.

## 2026-07-08 — Amount Split records (Company/Agency/Commission)

- `models/investment_amount_split.py` (NEW): snapshot per funded investment — percents + amounts + `percent_source` (project/product); commission bucket takes the rounding remainder; idempotent `_create_for_investment()` called from `action_register_funding`; manager-only unlink; sequence SPLIT/%Y/.
- Split % fields + 100% validation on `product.template` and `project.project` (project overrides product): `_get_amount_split_percents()` on investment.record.
- Smart buttons: product, project, employee (referred-by), contact, investment record. Dedicated page (list/form/search/pivot) under Investments menu.
- Verified: project 75/10/15 overrides product 81/7/12; fallback works; sums exact; validation blocks ≠100.

## 2026-07-08 — Investment part: full analysis + 10 fixes

Analysis in `Investment_Part_Analysis.docx` (repo root of odoo download dir). Fixes:
1. `expected_amount` = investor payout everywhere; staff royalty share ON TOP via investor:staff ratio (mlm engine).
2. Royalty totals use `paid_amount`.
3. `action_register_funding` state guard + refuses regeneration when paid lines exist.
4. Royalty cron savepoints + exception logging.
5. `action_mark_paid` manager-only.
6. `_check_company_currency` blocks foreign-currency journal entries.
7. Removed random chart-of-accounts fallbacks (clear config errors instead; hooks auto-provision).
8. Portal: commercial-partner scoping; removed no-op `check_access` on sudo recordset.
9. `action_mature` guard (active + past end_date).
10. Royalty `year_number` derived from dates, not running sequence.

## Earlier (pre-existing, by prior sessions)

Installment plans/schedules/payments, MLM designation commission engine with plan
snapshots, commission withdrawals → vendor invoices, royalty schedules, transfers,
dashboards, portals, SMS, reports. See `CHANGELOG.md` and git-less file history.

## 2026-07-19 — Static Year-2-Onward Renewal Structure [v19.0.2.0.22]

Owner clarified that Year 2 introduces a second commission structure, and the
same structure repeats in Year 3, Year 4, Year 5 and every later year until the
investment finishes. The in-charge pool may also be lower from Year 2 onward.

- `designation.commission.line`: INVEST_TRAIL now uses the normal Rate/Flat Amount as one repeating renewal structure; legacy `year_rate_ids` remains hidden only for upgrade compatibility.
- `investment.commission.structure`: added `repeat_from_year`; new renewal snapshots freeze one row per upline level starting at Year 2. Legacy exact-year snapshot rows remain valid and win for old contracts.
- `project.project` / `product.template`: added `renewal_incharge_percent`; must be 0..Year-1 in-charge %. Legacy declining/table fields remain hidden for migration.
- `investment.record`: confirmation validates designation renewal payout <= Year-1 Commission Amount pool and renewal in-charge <= Year-1 in-charge pool; every renewal line freezes the same renewal in-charge rate.
- `mlm.commission.engine`: Year 2 onward reuses the frozen repeating snapshot. Company-retained difference is split into designation-paid/saved and in-charge-paid/saved values.
- `investment.amount.split`: renewal adjustment records now contain structured paid/retained fields, not only a note. No journal entry is created because the retained amount is avoided commission expense, not new cash.
- `migrations/19.0.2.0.22/post-migrate.py`: copies legacy Year-2 rates into the new repeating fields without modifying already-confirmed frozen contracts.
- UI: removed year-by-year tables from active forms; added clear “Year 2 Onward” fields and explanation.
- Master shell test updated to prove Year 3 repeats Year 2 even after employee promotion and live commission/in-charge rule changes.

## 2026-07-19 — GitHub issues 56–63 batch [v19.0.2.0.23] (external/ChatGPT session, documented after the fact)

Implemented outside this workflow, verified afterwards: First/Next Year Rate on
the INVEST commission line (#63, INVEST_TRAIL now legacy-hidden), royalty
payment posting with real journal entries + reversal workflow + archive-only
deletion (#58/#62), royalty cron `cron_process_due_royalties` (#60), approval
gate `_check_related_royalty_payment_confirmed` (#61 — incomplete, see .24),
unique active royalty period index + cancelled-line dedup (#59), funding
auto-activates (#57), Unallocated In-charge Pool `investment.incharge.pool`
(#56).

## 2026-07-19 — Royalty-driven commission approval + in-charge realtime [v19.0.2.0.24]

Owner: "when click royalty done payment in royalty schedule, it is not auto
approve employee commission and incharge commission — commission should be
linked in royalty schedule" (issue #61 not fixed properly), plus in-charge
calculation/display bugs and dashboard renames.

1. **Approval events defined end-to-end.** Year-1 commissions (invest_sale /
   referral / in-charge) auto-approve when FUNDING posts
   (`_approve_year_one_commissions` — the investor's money is in the books).
   Renewal-year employee + in-charge commissions auto-approve when their
   backing ROYALTY payment posts.
2. **Date-based royalty↔renewal pairing.** Renewal year N matures at the same
   date the year-(N-1) royalty pays (funding + N-1 years), so pairing is by
   DATE, not equal year numbers: a renewal is payable once every active
   royalty period due on or before it is paid
   (`investment.renewal.line._approve_if_backed`, called from the renewal
   cron, manual distribute, and `investment.royalty.line
   ._process_renewal_commissions` at payment time).
3. **Linkage.** Approved renewal commissions get `royalty_line_id` of the
   latest backing royalty line; the royalty form has a new "Linked
   Commissions" page. `_ensure_and_approve_employee_commissions` now excludes
   renewal-linked records when deciding whether `distribute_royalty` must run
   (otherwise the investor royalty row would never be created).
4. **Issue #61 completed server-side.** `_check_related_royalty_payment_confirmed`
   also blocks renewal-linked commissions while any backing royalty period is
   unpaid (manual, bulk, import, RPC).
5. **In-charge split consistency.** `_get_amount_split_percents` now overrides
   the in-charge bucket with `_get_incharge_config()` resolution — a project
   that only overrides In-charge % previously showed the product's in-charge
   amount in the split while paying the project rate.
6. **In-charge realtime.** `_onchange_product_id` copies the project's default
   in-charge lines immediately (not only at save), and new non-stored preview
   fields (`incharge_rate_preview`, `incharge_renewal_rate_preview`,
   `incharge_pool_preview`, `incharge_config_source`) render a Live Pool
   Preview box on the In-charge tab.
7. **Dashboard.** "Designation Rules" card → "Commission Rules"; "New Plan"
   (header button + card) → "Installment Plan"; new "Investment Plan"
   button/card (`createNewInvestment`) beside it.
8. **Migration** `19.0.2.0.24/post-migrate.py` backfills: approves stuck
   year-1 commissions of funded investments and renewal commissions already
   backed by paid royalties (savepoint per record).
9. **Tests.** New `tests/shell/test_royalty_approval.py` (10 scenarios).
   `master_test.py` moved to the #63 config style (`next_rate` on the INVEST
   line) and now asserts the auto-approval flow — 27/27. All other suites
   re-run green (13 balance, 15 follow-up, 13 QA, permissions). Live odoo19ce
   upgraded + restarted.


## 2026-07-19 — Context-pollution hotfix [v19.0.2.0.25]

QA hit `ValueError: Wrong value for investment.royalty.line.state: 'draft'` on
Confirm. Root cause: act_window context `default_state='draft'` (dashboard
create buttons) propagates into the confirmation cascade, and Odoo applies
`default_*` keys to EVERY model created inside it — royalty lines, renewal
lines, schedules — whose state selections have no 'draft'. Fix:
`clean_context` at the top of investment `action_confirm` /
`action_register_funding` and plan `action_confirm`; removed `default_state`
from `createNewPlan` / `createNewInvestment`. Regression covered by
test_royalty_approval.py scenario 11 (confirm+fund under a polluted context).


## 2026-07-19 — Per-year approval visibility [v19.0.2.0.26]

Owner confirmed the rule: a royalty year may contain several schedule periods
(2/3/4/6…); employee commission is PER YEAR and approves only when every
royalty payment of that year is posted (manual or cron). Added: confirm dialog
on manual Post Royalty Payment; `investment.renewal.line.unpaid_backing_count`
+ `backing_progress` (computed via `_get_backing_royalty_lines`, the SAME
helper `_approve_if_backed` uses, so display and approval can never disagree);
columns on the Renewal Commissions tab, plus a Waiting/Partial/Year-Paid
status badge (owner: "2 royalty in a year... partial status will be there
before approve" — employee always earns the FULL year commission, never a
per-period fraction). Test suite now 16 scenarios incl. a 6-month-interval
partial-year case.


## 2026-07-19 — Partial commission state [v19.0.2.0.27]

Owner: "not pending — something like partially… first year royalty complete,
then second and consecutive year commission will be generated also… same
process until end." Added `('partial', 'Partial')` to `commission.record.state`
(behaves as Pending everywhere: not withdrawable, approval gated);
`investment.renewal.line._sync_commission_backing_state()` generates the
year's records on its first royalty payment and flags them Partial, called
from royalty payment posting (both branches) and reversal;
`_own_year_started()` restricts Partial to the year's OWN incremental periods
(prior years must be fully paid); renewal cron now processes 'due' lines with
`_approve_if_backed` so early-distributed years still approve. Suites:
royalty 17/17, master 27/27, balance 13/13, follow-up 15/15, QA 13/13.


## 2026-07-19 — Investor Royalty Withdraw [v19.0.2.0.28]

Owner: "when i post royalty, it will add in customer balance account... royalty
withdraw page... whose royalty is ready, can search, withdraw their amount when
[they] come, how many royalty remain to pay... reflect in journal."

- `investment.royalty.line._create_withdrawal_payment` now credits
  `investor_royalty_payable_account_id` (partner-tagged) instead of the bank —
  the accrual IS the investor's balance; ledger is the source of truth.
- NEW `investment.royalty.withdrawal` (ROYW seq, mail.thread): draft → Pay
  (manager-only, row-locked, over-balance blocked, Dr Payable / Cr bank-cash
  via the configured royalty journal), cancel/reset for draft only, paid
  records undeletable.
- `res.partner`: `investment_ids`, `royalty_accrued/withdrawn/ready`
  (read_group over the payable account, posted lines only),
  `royalty_periods_remaining`, withdrawal smart button, `action_withdraw_royalty`
  (prefilled full balance).
- Views/menus: Investments → Royalty Withdraw → Investor Balances (+ Withdraw
  row button) / Withdrawals; Settings field; hooks `_setup_investor_royalty_payable`
  (account 23210+); migration 19.0.2.0.28 re-runs setup, historical cash-paid
  royalties untouched.
- test_royalty_approval.py now 21 scenarios (accrual line, balance page counts,
  over-withdraw guard, payout closes balance to 0). All suites green.


## 2026-07-19 — Royalty-only approval + full up-front generation [v19.0.2.0.29]

Owner (with screenshots of INV/2026/00056 showing 13 Approved records after
funding): "before post royalty payment, why commission shows approved... it
should show approved after post royalty payment is done"; "all commission
will be generated until end of royalty, but will [not] be approved until
end"; "same with incharge commission, all generated together, all linked".

- Removed `_approve_year_one_commissions` from `action_register_funding`.
- `_check_related_royalty_payment_confirmed` third loop: year-1 investment
  commissions (no renewal/royalty/pool link) blocked until every year-1
  royalty period is paid.
- `investment.royalty.line._process_year_one_commissions`: partial/pending
  sync + approve-and-link at year-1 completion; called from payment posting
  (both branches) and reversal.
- `investment.record._distribute_all_renewal_commissions` at confirm — every
  renewal year's employee + in-charge records exist Pending from day one;
  renewal company-saving backfilled at funding (needs the initial split).
- Early manual posting allowed for managers only (cron unchanged).
- Migration 19.0.2.0.29: resets wrongly-approved year-1 records (not
  withdrawn/adjusted), distributes remaining years, re-approves fully-paid
  years. Suites: royalty 22/22, master 27/27, balance 13/13, follow-up
  15/15, QA 13/13.


## 2026-07-19 — Year-N ↔ Year-N pairing [v19.0.2.0.30]

Owner (INV/2026/00057 screenshots): "when i give next year royalty schedule
and post royalty payment, i think system generate commission and incharge
according first year not next year, also linked commission in royalty
schedule show according to this". Root cause: date-based pairing released
renewal year N at the year-(N-1) payment (off by one, double release at year
1, nothing at the last year). Changed `_get_backing_royalty_lines` to
year_number-based (own_only param), `_own_year_started` to own-year +
prior-years-complete, `_process_renewal_commissions` and the approval gate to
year_number comparisons; anchor = own year's last royalty line; counters and
Partial track the own year. Migration 19.0.2.0.30 resets early-released
renewal commissions. Suites: royalty 23/23, master 27/27, others green.

## 2026-07-20 — v19.0.2.0.31 (CSV forensics: phantom renewal year)

Owner exported 4 CSVs from Pritom's DB (INV/2026/00059, 100k, 3-year yearly
royalty) asking "why extra 1 year commission comes" and whether ChatGPT's
"first year commission is 200 more" is right. Findings: (1) REAL BUG — 3
renewal blocks (years 2,3,4) for a 3-year royalty tenure; renewal dues were
anchored on funding_date while end_date runs from royalty_start_date, so the
15-day implementation delay let a year-4 due date slip in before maturity —
a year no royalty could ever approve. Fixed by anchoring renewal dues on
royalty_start_date + hard-capping years at the royalty schedule's max
year_number; migration cancels orphan lines/commissions and removes their
renewal-adjustment splits. (2) ChatGPT arithmetic correct (11,200 paid vs
11,000 bucket) but cause is duplicate designations in the referrer chain
(2× Joint Director, 2× Board Director) — the parked pool-overrun warning
(PLAN #16), not a rate bug. Royalty suite now 25/25 (2 new regression
scenarios), master 27/27, live odoo19ce upgraded.

## 2026-07-20 — v19.0.2.0.32 (owner live screenshots: two UI-confusion bugs)

Owner asked "why total investment shows 120,000 when customer invested
40,000" and "why does the commission list show a None group with Direct
Sales and no employee". Both real, both fixed: (1) the Amount Splits list
footer summed `total_amount`, a reference field repeated on every split row
(Initial + each Renewal-Year Company Adjustment), not additive money —
removed the `sum=` aggregator from that column only. (2) the investor's own
royalty payout commission record (no employee, partner-payee) reused
`commission_type='direct'`, the same value as an employee's own direct sale,
so it grouped under "None" when grouped by Employee and inflated the
dashboard's Direct-Sales analytics with investor money — added a distinct
`investor_royalty` type and a migration to relabel existing rows. Royalty
suite 26/26 (new assertion on the type), master 27/27, live odoo19ce
upgraded to 19.0.2.0.32.

## 2026-07-20 — v19.0.2.1.0 Special Bonus (SB) activated [investment]

Owner activated the parked Special Bonus with the full ChatGPT-spec model
(clarified via 3 questions: full nearest-per-designation cascade, investment
first, SB only to skipped same-designation uplines). Built:
- Nearest-per-designation dedup in `_snapshot_commission_structure` (only the
  closest upline per designation is paid normal commission; duplicates skipped).
  Frozen, paid-as-sold — existing contracts untouched.
- `investment.sb.candidate` (frozen skipped-upline eligibility + blocker) and
  `investment.sb.line` (recipients + shares, <=100 total, eligibility + no-dup
  constraints). New `sb_line.py`, security rows, inline views.
- Product/project `split_special_bonus_percent` (now editable) +
  `renewal_special_bonus_percent`; `_get_sb_config/_pool_base/_renewal_rate/
  _eligible_employee_ids`; SB bucket in `_get_amount_split_percents`.
- Engine `distribute_sb_pool` (shares may total <100, remainder to company);
  year-1 `_cascade_sb_commission`; renewal SB in `distribute_renewal`; frozen
  `sb_rate`/`sb_pool_base` on renewal lines; `_backfill_sb_company_remainders`
  at funding creating `sb_adjustment` splits (no journal — no cash moves).
- Approval reuses the existing royalty-driven gate/approval unchanged (SB
  records are stream-agnostic there: year-1 SB has no renewal link, renewal SB
  carries renewal_line_id). 12.5% deduction applies.
- Investment form Special Bonus tab (preview + eligible list + recipients);
  SB rates on product/project forms.
- `tests/shell/test_special_bonus.py` 15/15; master 27/27, royalty 26/26 (no
  regression — dedup is a no-op without duplicate designations). No migration
  (new feature, frozen past). Deferred: installment-side SB.

## 2026-07-20 — v19.0.2.1.1 SB entered per-sale + installment-plan SB

Owner: SB must NOT be configured on product/project (unlike in-charge) — the
admin enters it when selling; then the same on the installment plan. Also the
hard invariant: company+agency+commission+in-charge+SB = 100 exactly (next-year
differences go to company). Done:
- Investment: removed split_special_bonus_percent/renewal_special_bonus_percent
  from product/project; added sb_percent + sb_renewal_percent ON the investment
  (editable in draft). SB carved from company in _get_amount_split_percents
  (company -= sb), so the split totals exactly 100. Confirm guard: SB <= company.
  Rewired _compute_sb_preview / _cascade_sb_commission / _backfill_sb_company_
  remainders / _generate_renewal_schedule to read record fields; dropped
  _get_sb_config.
- Installment plan: sb_percent on the plan; nearest-per-designation dedup in the
  plan _snapshot_commission_structure + installment.plan.sb.candidate freeze;
  installment.plan.sb.line recipients; _cascade_sb_for_payment (per-payment,
  mirrors _cascade_incharge_for_payment) wired after in-charge in the collection
  flow; _validate_sb_lines at confirm; eligibility helper. SB approves with each
  collected payment (no royalty gate on the plan side). Special Bonus tab on the
  plan form. Undistributed SB stays with the company residual.
- test_special_bonus.py 21/21 (16 investment + 5 plan); master 27/27, royalty
  26/26. Deferred earlier "installment SB" item now DONE.

## 2026-07-20 — v19.0.2.1.2 Commission % auto-fill + validation message fix

Bug found via user error screenshot: after v19.0.2.1.1 removed SB from
product/project, the split-total validation message still listed "Special
Bonus" as a bucket, and admins were left short a percent with no field to
absorb it. Fixed the message (dropped `special_bonus` from
`_validate_split_percents`) and added `_onchange_autofill_commission` on both
product and project: Commission % is now computed as the remainder
(100 - Company - Agency - In-charge) and made read-only in the form, so the
split always totals 100 without the admin doing the arithmetic. Owner's
formula from this point: designation commission rates must add up to the
auto-filled Commission %, settable per project/product via the Scope column
on each rate line (pre-existing feature, just clarified/documented).

## 2026-07-20 — v19.0.2.1.3 SB % restored to Project/Product as a default

Owner reversed the v19.0.2.1.1 decision: SB must be part of the 100% equation
at CONFIG time too, placed directly below the In-charge field on product and
project (owner: "you add that field sb where incharge field is there, below
incharge amount field"). Done:
- Re-added `split_special_bonus_percent` / `renewal_special_bonus_percent` on
  `product.template` and `project.project`, placed in the "In-charge
  Commission" group, right after `renewal_incharge_percent`.
- `_onchange_autofill_commission` (both models) now includes SB:
  `Commission = 100 - Company - Agency - In-charge - SB`. Validation restored
  to include Special Bonus in the "must total 100%" check.
- Investment: new `_get_sb_config()` / `_get_config_sb_percent()` resolve the
  project/product default (project overrides product). `_onchange_product_id`
  pre-fills `sb_percent` / `sb_renewal_percent` from the config the moment a
  product is picked (same pattern as in-charge lines). `_get_amount_split_
  percents` now does `company += config_sb - sale_sb` instead of a flat
  `company -= sale_sb` — so leaving SB at the config default doesn't touch
  Company (it's already budgeted in), and only a sale-time OVERRIDE shifts
  Company by the delta. Total for every sale is still exactly 100.
- Installment plan: new `_get_plan_config_sb_percent()` +
  `_onchange_prefill_sb_percent` (fires on project_id/product_line_ids) mirror
  the investment pre-fill.
- Views: SB % fields added to product/project forms right after Renewal
  In-charge %; SB tab wording on investment/plan updated ("pre-fills from the
  project/product default and can be adjusted here").
- `test_special_bonus.py` extended from 21 to 26 scenarios (+5: project
  Commission auto-fill with SB in the formula, investment pre-fill from
  config, plan pre-fill from config, no-override parity assertion,
  override-absorption assertion). Full regression green: master 27/27,
  royalty 26/26, balance 13/13, follow-up 15/15, QA 13/13.
- Gotcha documented in AGENTS.md: the auto-fill onchange only fires from
  UI/`.new()`/onchange calls, not from a raw `write()`/`create()` — direct ORM
  writes (scripts, migrations, tests) must set `split_commission_percent`
  explicitly.

## 2026-07-20 — v19.0.2.1.4 CRITICAL FIX: Commission % is now a real computed field

Owner reported a real bug via screenshot: Project Alpha (Company 82 + Agency 6
+ In-charge 1 + Special Bonus 1) showed "Commission Amount %: 10.00" on the
form (matching designation rules summing to 10), but Save raised "must total
100% (currently 90.0%)". The auto-filled Commission value never persisted.

Root cause: `split_commission_percent` was a PLAIN field updated only via
`@api.onchange`, marked readonly in the view. Onchange-computed values on a
readonly field can render correctly in the browser but are not reliably
included in the save payload — a fragile pattern that was silently dropping
the computed Commission % on save for real users.

Fix: converted `split_commission_percent` on BOTH `product.template` and
`project.project` to a genuine `compute='_compute_split_commission_percent'`,
`store=True` field with `@api.depends` on Company/Agency/In-charge/Special
Bonus. The ORM now recomputes it on every create/write regardless of the
caller (form Save, script, migration, import, XML-RPC) — eliminating the
entire class of "looks right on screen, wrong in the DB" bugs for this field.
Removed the now-dead `_onchange_autofill_commission` methods from both models.
Simplified `_onchange_investment_preset` (no longer needs to explicitly set
Commission % — the compute produces the same 11.0 automatically once Company/
Agency/In-charge are set by the preset).

Side effect (by design, matches the owner's formula): changing Company/Agency/
In-charge/SB now ALWAYS keeps the split at exactly 100 (Commission silently
rebalances to the remainder). The only way to still hit "must total 100%" is
the other four buckets alone exceeding 100 (Commission floors at 0). The
still-genuinely-blocking check is designation rates vs. the (now
always-correct) Commission % — same as before, that's what admins align via
the Scope column on each designation rate line.

Updated `master_test.py`'s split-guard scenarios (PASS 04/05, now 28/28 total)
to reflect the new self-rebalancing behavior and added a genuine
over-committed-buckets guard test. Added a direct regression to
`test_special_bonus.py` reproducing the reported "Project Alpha" bug verbatim
(82+6+in-charge1+SB1 → Commission auto-computes to 10, total exactly 100) —
27/27. Also fixed a test-isolation bug of my own along the way: the
regression's designation rules were accidentally created as GLOBAL
(project_id=False), which leaked into and broke an earlier test project in
the same run — rescoped to the new project specifically. Full regression
clean: master 28/28, SB 27/27, royalty 26/26, followup 15/15, QA 13/13,
balance 13/13 (122 scenarios total).

## 2026-07-20 — v19.0.2.1.5 One-way designation validation + Unsettled Amount Destination

Owner clarified the intended workflow: "project commission set first, then
commission rules check to validate with 100 equal rules" — the two-way
validation (project blocks on rule mismatch AND rule blocks on project
mismatch) was confusing and forced a specific edit order. Also requested: when
pool money is unassigned (blank In-charge, undistributed SB), admin picks
where it goes (Company default, or Agency) — one global setting.

**Part 1 — one-way validation:**
- Removed `_check_commission_percent_matches_designations()` call from BOTH
  `product.template._check_amount_split_percents` and
  `project.project._check_amount_split_percents`. Saving the project/product
  now only enforces its own 5-bucket 100% total — never blocks on designation
  rules being out of sync elsewhere.
- The match enforcement stays exactly where it already lived on the OTHER
  side: `designation_commission_line._check_invest_rate_keeps_balance` (fires
  when a rule LINE's rate/scope changes) — unchanged, still blocking.
- Added `designation_commission_total` + `designation_commission_status`
  (both compute, non-stored) on product/project — a live, informational
  message showing whether the rules total is below/above/matching Commission
  %, displayed as a plain `alert-info` div, never a save-blocker.

**Part 2 — Unsettled Amount Destination:**
- New Settings fields: `unsettled_amount_destination`
  (company/agency, default company) + `default_agency_partner_id` (Agency
  only). Settings > Installment Management, new "Unsettled Amount
  Destination" block right after the existing Agency Payable account setting.
- SB: `_record_sb_company_remainder` reads the setting and puts the
  undistributed remainder into `agency_amount` instead of `company_amount`
  when Agency is chosen.
- In-charge no-recipient pool: refactored `investment.incharge.pool.allocation
  .action_post` into a permission-gated wrapper around a new
  `_post_allocation()` (no permission check — shared core: reclassification
  move + optional commission record). New
  `investment.incharge.pool._auto_route_default()` auto-creates and
  auto-posts (via `_post_allocation`, bypassing the manager-only guard since
  it's a system side-effect) a full allocation to Company or Agency right
  after funding posts (`action_register_funding`). Agency requires the
  Default Agency Partner setting — raises `UserError` naming exactly what's
  missing if not configured, same pattern as every other account-config
  guard in this module. Explicitly scoped: did NOT touch or remove the
  existing manual-allocation/reversal workflow — it's still there for any
  case that still needs it, this only changes what happens by DEFAULT when
  nobody manually allocates.
- New `test_unsettled_amount_destination.py` (9/9). `master_test.py`'s
  split-guard scenarios (PASS 04/06) rewritten for the new one-way design —
  now tests editing a RULE line instead of the project, plus verifies the new
  informational status fields — 28/28 (unchanged count, different scenarios).
  Full regression: SB 27/27, royalty 26/26, followup 15/15, QA 13/13, balance
  13/13 (131 scenarios total, all green).

## 2026-07-22 — v19.0.2.1.6 Installment/Investment permission split + Royalty rate gating

Owner's request (paraphrased from Bengali-English): "normal user can not see
royalty amount an investor gets, only admin can set it; he can change tenure
and interval though, since those are also admin-predefined but adjustable...
there are user level access: normal user installment, normal user investment,
manager installment, manager investment, ... admin installment, admin
investment, admin installment and investment" — i.e. build a full 2-axis
(Installment / Investment) x 3-tier (User/Manager/Admin) permission matrix,
and gate the Royalty Type/Percent/Fixed Amount fields to the new Admin tier.

Clarified via 2 questions before touching security-critical code on a live
system: (1) Investment Manager keeps everything the old shared manager group
could do; Administrator adds ONLY the royalty-rate visibility/edit right.
(2) Auto-migrate existing users so nobody loses access on upgrade (Manager→
Manager+Manager, User→User+User on both axes); Admin tier is never
auto-granted.

Work:
- `security/installment_security.xml`: new `group_installment_admin` (implies
  Manager); new "Investment" `ir.module.category` + `group_investment_user/
  _manager/_admin`. `investment_transfer_user_rule`/`_manager_rule` repointed
  from Installment to Investment groups.
- **Real gotcha**: this Odoo build's `res.groups` has no `category_id` field —
  it's on a new `res.groups.privilege` model instead (`privilege_id` on the
  group, `category_id` on the privilege). Using `category_id` directly on
  `res.groups` broke the upgrade with `ValueError: Invalid field 'category_id'
  in 'res.groups'`, silently (exit 255, zero stdout/stderr — Odoo logs to the
  configured logfile here, not the console; wasted significant time before
  finding `odoo-server.log`). Fixed by creating
  `res_groups_privilege_installment`/`res_groups_privilege_investment` records
  and using `privilege_id` on each group.
- `security/ir.model.access.csv`: 31 rows for the 15 investment-only models
  (investment.record, .royalty.line, .amount.split, .renewal.line,
  .incharge.line/.pool/.pool.allocation, .sb.candidate/.line,
  .royalty.withdrawal, project.incharge.line, investment.tier,
  investment.transfer, royalty.config, investment.split.report.wizard,
  investment.commission.structure) switched from Installment to Investment
  groups. 37 NEW parallel rows added for shared models (commission.record,
  .withdrawal, .dashboard, .target, .config, .rate.product/.category,
  .balance.adjustment, designation.commission.rule/.line/.year.rate,
  hr.employee, hr.employee.hierarchy.level, promotion.rule/.log,
  product.selling.price.history, incharge.year.rate, incharge.report.wizard,
  commission.withdrawal.wizard) so Investment-only users keep access too.
- Python: 11 investment-specific `has_group('group_installment_manager')`
  call sites (investment_amount_split.py, investment_record.py x2,
  investment_royalty_line.py x2, investment_transfer.py x2,
  investment_incharge_pool.py x2, investment_royalty_withdrawal.py,
  investor_portal.py controller) switched to `group_investment_manager`. 7
  shared call sites (commission_dashboard.py x3 bulk actions,
  commission_record.py archive guard, commission_balance_adjustment.py
  confirm, controllers/help.py, controllers/main.py dashboard PDF) now accept
  EITHER Installment or Investment Manager/User.
- Views: investment-specific `groups=` in investment_views.xml (8 spots),
  investment_royalty_withdrawal_views.xml (2), investment_menu.xml (1,
  Unallocated In-charge Pools), project_project_views.xml (First-Period Delay
  Compensation policy group) switched to `group_investment_manager`.
- Royalty rate gating: `_check_royalty_rate_authorized` on
  `investment.record` (create/write), `product.template` (new create/write
  overrides), `project.project` (new create/write overrides) — blocks a
  non-Investment-Admin from setting a non-zero Royalty Percent/Fixed Amount.
  Gating BOTH product/project AND the investment closes the bypass where a
  non-admin edits the underlying preset instead of the investment directly.
  CREATE-only exemption for a bare `royalty_type` default (ORM auto-injects
  Python `default='percent'` into every create() vals dict) — WRITE has no
  such exemption, closing a real gap (flipping type alone could silently
  activate a pre-existing fixed amount without touching a number). Views:
  `groups="group_investment_admin"` on the 3 fields in all three forms (two
  field-tag idiom not needed here — fields fully hidden, not just readonly,
  per "he can not see" being literal); legacy `royalty.config` embedded list
  on the project form also gated for consistency.
- `migrations/19.0.2.1.6/post-migrate.py`: grants Investment Manager to every
  existing Installment Manager, Investment User to every existing plain
  Installment User. Real gotcha: this build's `res.groups.users` field is
  actually named `user_ids` (not `users`) — migration failed with
  `AttributeError: 'res.groups' object has no attribute 'users'` on first run.
- New `test_permission_split.py` (10/10) + updated group grants in
  `master_test.py`, `test_special_bonus.py`, `test_royalty_approval.py`,
  `test_followup_fixes.py`, `test_qa_fixes_maryland2.py`,
  `test_balance_adjustment.py`, `test_unsettled_amount_destination.py` (all
  now also grant `group_investment_admin`, needed since every project/
  investment fixture in these suites sets a real royalty rate). Full
  regression: 141 scenarios across 8 suites, all green.
