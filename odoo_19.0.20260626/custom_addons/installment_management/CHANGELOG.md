## 19.0.2.1.28 (2026-08-10) — Designation Commission Rules: hard balance block removed, soft warning only

### Changed
- **Removed the hard block that prevented saving a Designation Commission Rule line when it would
  desync a project's Commission %.** Owner's explicit instruction: "remove flag option, it is
  headache... instead of flag you will add a field... don't block them, just softwarning." Deleted
  `designation.commission.line._check_invest_rate_keeps_balance`,
  `designation.commission.rule._check_scope_change_keeps_balance`, and the
  `_check_affected_projects_still_balanced()` / `_check_commission_percent_matches_designations()`
  chain they called (all dead code now — the project/product side already never blocked on this,
  only the rule side did, and now neither does). The informational status badge
  (`designation_commission_status`) is unaffected and still shows the live comparison.
- **New "Universal / Global" total field** alongside the existing per-project effective total, on
  both `project.project` and `product.template`: `designation_commission_universal_total` (new
  `designation.commission.rule._invest_percent_total_global()` helper — sums ONLY rules with no
  project override, ignoring any project-specific rate). Both numbers now show as plain fields next
  to the informational banner ("This Project (effective)" / "Universal / Global (no override)"),
  not just buried in a sentence, so the owner can see at a glance whether a project relies on
  global rates, an override, or a mix. The status message also mentions the universal total inline
  when it differs from the effective one.

## 19.0.2.1.27 (2026-08-10) — Special Bonus redesign: per-designation rules, fully automatic

### Added
- **New `designation.sb.rule` model** (designation × project, global fallback via `find_rule`, mirroring
  `designation.commission.rule`'s pattern) — Special Bonus is now configured per designation instead of
  as one flat pool. Owner's request: "SB will be set according to designation... total SB bonus... but
  people on that designation will get equal split amount." New menu: MLM Configuration → Special Bonus
  Rules (`views/designation_sb_rule_views.xml`), plus a button on Settings next to Designation Rules.
- **Fully automatic distribution.** At confirmation, `mlm.commission.engine.generate_sb_lines()` groups
  the frozen `sb_candidate_ids` (eligibility logic — `resolve_designation_winners` — is UNCHANGED) by
  designation, resolves each designation's rate, and splits it EQUALLY among the eligible employees of
  that designation on THIS chain (last member absorbs the rounding remainder so a group's rates always
  sum exactly back to the configured rate). Manual recipient-picking is gone — `investment.sb.line` /
  `installment.plan.sb.line` are now read-only, system-computed result rows (`sb_rate`, `designation_id`,
  `sb_rule_id` frozen per line). New `investment.renewal.sb.line` model handles Year-2-onward using each
  designation's separate `sb_renewal_rate`, generated once when the renewal schedule is created.
- **Non-blocking soft-warning balance check.** The existing "Total SB Bonus %" ceiling
  (`sb_percent`/`sb_renewal_percent`, still configured on project/product, still part of the six-bucket
  100% split) is compared against the sum of configured per-designation rates via new
  `sb_designation_total`/`sb_designation_status` fields on `project.project`/`product.template` — an
  always-visible info banner exactly mirroring the existing (also non-blocking) Commission %
  vs. designation-rules banner. Owner was explicit this must never block saving, unlike Commission %'s
  hard balance constraint — Special Bonus is deliberately softer throughout.
- **Silent-zero + chatter note for unresolved designations**: an SB-eligible designation with no
  configured `designation.sb.rule` anywhere gets 0% (never blocks confirmation, even in a total-zero
  case — this asymmetry with Commission %'s hard block is intentional), and one non-blocking chatter
  note per generation pass names every such designation.

### Removed
- **`auto_special_bonus` field and mechanism**, entirely (System Settings, every project, every
  product, `_get_auto_special_bonus_enabled()`, `_auto_fill_sb_lines()` on both investment and
  installment-plan sides). Its only meaning was "auto-fill vs. leave for manual picking" — once manual
  picking no longer exists, there is no "disabled" state left to mean anything; keeping the field would
  be a dead, confusing setting. `tests/shell/test_auto_special_bonus.py` retired (renamed `.superseded`,
  every scenario asserted the removed toggle behavior).

### Notes on backward compatibility — deliberately ADDITIVE, zero migration
- **No schema rename, no migration script.** `investment.sb.line`/`installment.plan.sb.line` keep their
  old `share_percent` field exactly as-is (now optional instead of required) alongside the three new
  fields. Already-confirmed investments and in-flight installment plans (payments still due after this
  ships) are never touched — their existing rows only ever have `share_percent` set, never `sb_rate`,
  and `mlm.commission.engine.distribute_sb_pool()` now branches PER LINE: a line with `sb_rate` set pays
  `base_amount * sb_rate / 100` directly (new mechanism); a line with only `share_percent` set pays via
  the untouched OLD formula (`base_amount * legacy_pool_percent / 100 * share_percent / 100`). This was
  a deliberate choice over a column-rename-plus-data-conversion migration (which was fully designed and
  rejected) — given how much real production risk this module has already surfaced from routine deploys
  this session, an approach that cannot alter any already-confirmed payout, ever, was worth the small
  cost of two coexisting field-shapes on the same model.
- New regression test `tests/shell/test_sb_designation_rules.py` (17 scenarios) covers: `find_rule`
  fallback/override, the uniqueness constraint, uneven-split rounding, cross-designation independence,
  the unresolved-designation note, Year-1 vs. renewal rates, the installment-plan "frozen once, applied
  every payment" guarantee (proven by editing the rule between two payments), the legacy `share_percent`
  formula still producing byte-identical amounts, and all three soft-warning states.

## 19.0.2.1.26 (2026-08-09) — URGENT FIX: module upgrades silently reset default hierarchy levels

### Fixed
- **`data/investment_data.xml`'s 6 default `hr.job` records (Chairman, Managing Director, Executive
  Director, Deputy Director, Assistant Director, Marketing Manager) were re-synced with their
  hardcoded `hierarchy_level` 1-6 on EVERY module upgrade**, because the whole file was
  `noupdate="0"`. Real production incident (2026-08-09): the admin had already used "Renumber
  Hierarchy Levels" to fix duplicate levels between these 6 defaults and production's own custom
  designations (Company, Board Director, Director, Joint Director) — a routine, unrelated upgrade
  (deploying the v19.0.2.1.25 SB dropdown fix) silently reset the 6 defaults straight back to 1-6,
  recreating the exact collisions the renumbering had just fixed. No error, no warning, nothing on
  screen — just designation commission and Special Bonus splitting differently than expected on the
  next sale. Fixed two ways: (1) the 6 records moved into their own `noupdate="1"` data block so
  fresh installs never touch them again after creation; (2) since that alone doesn't protect
  databases where the module was already installed (the XML attribute only sets the INITIAL
  `ir_model_data.noupdate` flag), a new `migrations/19.0.2.1.26/post-migrate.py` explicitly flips
  the stored flag for all 6 records, once, on every database upgrading through this version.
- New regression test `tests/shell/test_default_jobs_survive_upgrade.py` (4 scenarios): confirms the
  6 defaults are frozen after migration, and that renumbering — with additional custom designations
  present, exactly like production's real shape — survives cleanly.

### Notes
- Re-deployed to the real `maryland2` production database the same day: backed up first, module
  upgraded (v19.0.2.1.25 → v19.0.2.1.26), hierarchy levels re-renumbered via the safe tool, service
  restarted and confirmed healthy. See TASKS.md for the full incident timeline.

## 19.0.2.1.25 (2026-08-09) — Special Bonus recipient dropdown now filters to eligible employees only

### Fixed
- **The Special Bonus Recipients list let the admin pick ANY employee, not just the eligible skipped
  uplines shown in "Eligible Skipped Uplines" right above it** — the `employee_id` field on
  `sb_line_ids` (both Investment and Installment Plan forms) had no domain, so an ineligible pick
  only failed at save time with a validation error, confusing about why someone "shown" couldn't be
  used. Added `domain="[('id', 'in', parent.sb_eligible_preview_ids)]"` to both forms — the dropdown
  itself now only offers eligible names, matching what the constraint already enforced server-side.

## 19.0.2.1.24 (2026-08-08) — Nearest-claim-only rule for skipped designations

### Fixed
- **`resolve_designation_winners()` let a designation "restart the search" for a winner once its nearest holder was skipped.** Real production example: on Md. Almas Ali's referral chain, Md. Rafiqul Islam (Joint Director) is rank-inverted against Jushna Islam below him and correctly becomes SB-eligible — but the OLD logic then let Md. Abdul Kadir Sikder, a second Joint Director much further up the same chain, win the normal Joint Director commission instead, simply because he wasn't the one who was rank-inverted. Owner's explicit correction: only the NEAREST occurrence of a designation should ever decide its fate. If the nearest occurrence is skipped (duplicate or rank-inversion), the designation's money should bridge straight down to the nearest real winner below it (exactly like a genuinely-missing designation already does), and EVERY occurrence of that designation — near or far — becomes Special-Bonus-eligible. It must never hop past the skip to let a distant, unrelated holder of the same title collect it.
- Verified on the real Hasnat Azam / Md. Almas Ali chain: Md. Babul Hossain (the immediate real winner below the whole skip run) now correctly absorbs his own Deputy Director (L7) **and both** the bridged Joint Director (L8, freed by Rafiqul's skip) **and** Assistant Director (L9, freed by Kasem's skip) — matching the owner's explicit "Babul Hossain will get L8 and L9" instruction. Md. Abdul Kadir Sikder moves from normal winner to Special-Bonus-eligible (now 6-way SB split instead of 5-way; pool total unchanged).
- Duplicate-skip explanation text (`investment.sb.candidate` / `installment.plan.sb.candidate` `_compute_reason`) no longer claims the nearer employee "already received it" — a nearer employee can itself have been skipped (rank-inversion), so the wording now says "already claims this designation slot in this chain", accurate either way.
- All 58 existing regression scenarios across `test_rank_inversion_sb.py`, `test_hierarchy_level_gap_stacking.py`, `test_direct_sale_designation_stacking.py`, `test_master_audit_full_lifecycle.py`, and `test_silent_zero_commission_fixes.py` re-verified with zero regressions; new `test_nearest_claim_only_skip.py` locks in the fixed behavior.

### Notes
- No schema change, no migration — a pure resolver-logic fix in `mlm.commission.engine.resolve_designation_winners()`. `seen_designations` (used by hierarchy-level-gap bridging to detect genuinely-missing designations) is now populated ONLY on an actual win, same as before — the fix is that a designation whose nearest occurrence was skipped can never enter it via a farther occurrence either.

## 19.0.2.1.23 (2026-08-06) — Silent-zero-commission guard + two repair tools

Found by restoring and auditing the **real maryland2 production database**, not by unit testing.

### Fixed
- **Investments could confirm and pay ZERO designation commission, silently, with nothing on screen to indicate it.** In production every `designation.commission.line` was configured with Scope = "Project" pointing at one project, but two investments (INV/2026/00006, INV/2026/00007) were created on a **different** project. The RULE is global so `find_rule()` still matched and the designations "won" their slots — but `get_commission_line()` resolved nothing for that project, so the frozen structure came out empty and ৳4,625 of promised commission per investment was never paid to anyone. Two live investments sat like that unnoticed. **Confirming such an investment is now BLOCKED** with an error naming the exact designations and the Scope trap. A *partial* shortfall (some designations have no rate, which can be legitimate) is not blocked — it posts a non-blocking chatter warning showing the gap in % and money.

### Added
- **"Regenerate Commission" button** on the investment form (Investment Manager only). Rebuilds ONLY the designation commission (Investment Sale + Renewal) from the current rules, for an already-confirmed investment whose structure came out empty/incomplete. Needed because `_snapshot_commission_structure()` never re-runs on a record that already has rows and the 19.0.2.1.17 backfill migration only runs once — after fixing the rates there was previously no way to make those investments pay. In-charge, Special Bonus and royalty are deliberately left untouched (they are driven by their own frozen lines), and the action refuses outright if any designation commission is already paid/withdrawn. Verified on the real data: both broken investments repaired to ৳4,250 year-1 + ৳11,000 renewal each, with in-charge/SB untouched.
- **"Renumber Hierarchy Levels" button** on the Job Positions list. Renumbers every designation serially (1, 2, 3, …) so no two share a level, preserving current rank order; level 0 ("not in the sales hierarchy") is left alone. Production had **four** duplicate pairs (Chairman/Company at 1, Managing Director/Board Director at 2, Executive Director/Director at 3, Deputy Director/Joint Director at 4), which meant levels 2-4 could never be resolved for hierarchy-level-gap bridging — that commission silently stayed unclaimed. Fixing them one at a time through the form is impossible because the uniqueness constraint rejects the level you want (it is still taken), so this does it in one atomic set-based statement. The uniqueness error message now points at this tool.

### Notes
- No schema change, no migration — pure logic + two UI actions.
- Renumbering can change **which specific person** wins a designation in a rank-inverted chain (verified on real data: Joint Director shifted from Md. Rafiqul Islam to Md. Abdul Kadir Sikder, because with correct levels Rafiqul is now himself rank-inverted relative to the Deputy Director below him). The pool total is unchanged; only the recipient moves. This is the rank-inversion rule (v19.0.2.1.21) working on correct data.

## 19.0.2.1.22 (2026-08-04) — Extra Commission

### Added
- **New "Extra Commission %" field on the Employee form** (Commission tab) — a personal, per-employee commission override, completely independent of designation/project rules. When someone sells an investment or installment product, EVERY employee in the referral upline chain is checked (not just the ones who win normal designation commission); anyone with a percentage set here receives that percentage of the sale amount as an ADDITIONAL commission, on top of whatever else they already earn.
- **Confirmed with the owner: this is a genuine additional cost, not carved from the existing 100% split** (Company/Agency/Administration/Commission/In-charge/SB) — total payout on a sale can now exceed 100% of the investment amount when Extra Commission applies. It's a separate `commission.record` (type "Extra Commission", stream "Extra Commission") alongside whatever normal commission the same employee earns.
- **Scope is a per-employee choice**: "Initial Sale Only" (paid once, same time as the normal Investment Sale / Booking-Down-Installment commission — the default) or "Every Renewal/Royalty Year" (repeats every year for the life of the investment, same rate). Installment Plans have no renewal concept, so scope only matters on the Investment side; on plans, Extra Commission applies once per active payment-type stream (Booking/Down/Installment), same as normal designation commission already does.
- Frozen at confirmation exactly like every other commission source in this module ("paid as sold") — a later change to an employee's Extra Commission % never rewrites an already-confirmed investment or plan's payout.
- New `investment.commission.structure.is_extra_commission` / `installment.plan.commission.structure.is_extra_commission` fields distinguish these frozen rows from designation-based ones.

## 19.0.2.1.21 (2026-08-04) — Rank-inversion Special Bonus

### Added
- **New Special Bonus eligibility reason: rank inversion.** Real production example: Kasem Sikder (Assistant Director) is the actual upline/manager of several Deputy Directors — but by hierarchy_level, Assistant Director is numerically MORE JUNIOR than Deputy Director. His title doesn't reflect real seniority over the people he manages here, so he no longer wins his own designation's commission the normal way — he becomes Special-Bonus-eligible instead, exactly like the existing "duplicate designation" skip. His designation is freed up so hierarchy-level-gap bridging (v19.0.2.1.18) can fold it onto whoever the properly-ranked senior winner turns out to be further down the chain (Babul, the nearest Deputy Director in the example) — on top of the Joint Director share he was already bridging. This is safe because Special Bonus is paid from a completely SEPARATE pool (carved from Company) — the Commission % pool's Assistant Director share goes to Babul once, Kasem's compensation for being in the chain comes from the SB pool, so nothing is ever paid twice for the same money.
- `investment.sb.candidate` / `installment.plan.sb.candidate` gained a `reason_type` field (Duplicate Designation / Rank Inversion) so the admin can see exactly why someone is SB-eligible, with a tailored explanation for each.
- New shared `mlm.commission.engine.resolve_designation_winners()` — single source of truth for "who wins their own designation slot in this chain", now used consistently by SB eligibility, the frozen commission snapshot, and the renewal-pool guard on both Investment and Installment Plan sides (previously each had its own separate, slightly-diverging implementation of the nearest-wins dedup).
- Applies uniformly everywhere the existing duplicate-designation skip already applied — Investment Sale, Investment Renewal, and Installment Plan sales.

### Fixed
- `investment.record._validate_renewal_commission_structure()`'s Year-1-pool guard now sums renewal amounts from ACTUAL winners only (via the shared resolver) instead of every upline occurrence regardless of duplicate/inversion status — more precise, never under- or over-estimates the real payout.

## 19.0.2.1.20 (2026-08-04) — URGENT FIX: hierarchy_level constraint blocked module upgrades

### Fixed
- **`hr.job._check_hierarchy_level_unique` (added in v19.0.2.1.18) could permanently block a module upgrade** on any server that already had a job position sharing a hierarchy level with one of this module's own default designations (e.g. a manually-created "Company" job at level 1, colliding with the module's built-in "Chairman" at level 1 — confirmed on the real production server). Root cause: `data/investment_data.xml` re-syncs its default designations on **every** upgrade (`noupdate="0"`), and that resync write was itself tripping the brand-new uniqueness constraint — so the constraint's own module data caused the exact failure it was trying to warn the admin about, with no way to fix it (the upgrade wouldn't even complete far enough to reach the migration that flags duplicates). Fixed by skipping the constraint entirely while `env.registry.ready` is False (module install/upgrade in progress) — it still fully applies to live admin edits via the UI/API afterward, unchanged.
- New regression test `tests/shell/test_hierarchy_level_constraint_upgrade_safe.py` locks in both halves of this: a write during "load" is never blocked, and a live edit right after is still correctly blocked.
- No schema change, no migration needed — pure logic fix.

## 19.0.2.1.19 (2026-08-04) — Skipped Designation Destination setting

### Added
- **New "Skipped Designation Destination" setting** (Settings > Installment Management, project/product override — same pattern as every other split setting): controls where a stacked (v19.0.2.1.17) or hierarchy-level-gap-bridged (v19.0.2.1.18) designation's commission goes when nobody occupies that rank in a sale's actual referral chain. Default **"The Employee Who Bridges The Gap"** keeps the exact prior behavior (no change for anyone who doesn't touch this setting). The admin can instead route it to **Company**, **Administration**, or **Agency** — the bridging employee then earns only their own designation's rate, and the skipped/bridged amount is recorded on the Amount Splits page instead (no journal entry — no cash moves; the chosen bucket simply keeps commission that would otherwise have been paid out, same rationale as the existing renewal-year company savings and Special Bonus unsettled adjustments).
- Applies to both Year 1 and every renewal year (recorded at the same funding/renewal-distribution timing as the existing SB/company-saving adjustments) for Investments. Installment Plans have no upfront Company/Agency/Administration split to route into, so there "not Employee" simply means that commission is never created — it stays as ordinary company revenue, exactly as it already implicitly does today.
- New `investment.commission.structure.destination` field (Employee/Company/Administration/Agency); `employee_id` is now empty on a row when destination isn't Employee, with a constraint keeping it required whenever destination IS Employee.
- New `investment.amount.split` split type **"Skipped Designation Adjustment"**, reusing the existing company_amount/administration_amount/agency_amount fields — visible right alongside the existing Renewal-Year and SB Unsettled adjustments.
- New `mlm.commission.engine._get_renewal_diverted_amounts()` helper recomputes a renewal year's diverted amount from the frozen structure (diverted rows create no commission.record to recover it from later, unlike the company-savings calculation which reads actual paid commissions).

## 19.0.2.1.18 (2026-08-03) — Hierarchy-level-gap commission stacking

### Added
- **New `hr.job.hierarchy_level` uniqueness rule**: each level (1 = most senior) must now map to exactly one designation per company (0, "not in the sales hierarchy", stays exempt — many jobs can share it). Enforced going forward on create/write only — never retroactively blocks existing data, so an upgrade with duplicate levels already configured cannot fail.
- **Hierarchy-level-gap commission stacking**: when two employees directly linked by an immediate-manager relationship (`parent_id`) in a sale's actual referral chain have a hierarchy-level gap bigger than 1, the rank(s) numerically between them have nobody occupying that exact link. That commission is now folded onto the senior party who directly bridges the gap, on top of their own normal commission. Example (the owner's, from a real production org chart): a Deputy Director (level 4) reports straight to the Chairman (level 1) — Managing Director (level 2) and Executive Director (level 3) are skipped entirely. The Chairman now earns his own rate **plus** both skipped ranks' rates, since nobody at those ranks took part in this particular sale.
- A skipped rank only stacks when it resolves to **exactly one** designation at that level — an unconfigured level (0 designations) or an ambiguous one (still-duplicate levels, not yet fixed) is silently left unresolved rather than guessed. Bounded the same way as v19.0.2.1.17's stacking: the pool total never exceeds the project's configured Commission % (sum of every designation's rate for that project) — this only re-routes unclaimed money.
- Applies to Investment Sale, Investment Renewal (Year 2+, validated against the Year-1 pool), and Installment Plan direct sales — same scope as v19.0.2.1.17.
- New chatter message on confirmation names exactly which rank(s) were bridged and by whom.
- New shared helper `mlm.commission.engine._resolve_missing_designation_lines()` (refactored out of the v19.0.2.1.17 stacking code) plus `_get_level_gap_bridges()` / `get_level_gap_stacked_lines()`.

### Fixed / Migration
- **`migrations/19.0.2.1.18/post-migrate.py`**: scans for job positions that already share a `hierarchy_level` (real production data has at least 4 such pairs — e.g. "Chairman"/"Company" both at level 1) and creates a To-Do activity on each one, visible in the normal Odoo UI, so the admin knows exactly which levels to renumber before the new stacking feature can resolve them. Informational only — never blocks the upgrade, never changes data, safe to re-run (idempotent per job/level pair).

## 19.0.2.1.17 (2026-08-03) — Direct-sale designation stacking

### Added
- **When a senior employee personally closes a sale that a junior team member under them would normally have made, the junior designation's slice of the Commission % pool is now folded onto the direct seller instead of going unclaimed.** Example: a Deputy Director whose own downline is two Marketing Managers refers/sells an investment herself — nobody at the Marketing Manager rank actually took part in this specific referral chain, so previously that designation's configured rate (e.g. 3%) was never paid to anyone. Now the direct seller's own commission (e.g. Deputy Director's 2%) is stacked with every **unique** designation found anywhere in their org downline that is genuinely absent from that sale's actual referral chain (recursive walk, deduplicated) — she now earns 5% total (2% own + 3% stacked), and the total paid out never exceeds the project's configured Commission % pool (the pool is already defined as the sum of every designation's rate for that project, so this only re-routes money that would otherwise be unclaimed, never inflates it).
- A designation already present anywhere in the actual referral chain (paid normally, or skipped as an SB-eligible duplicate) is **never** stacked a second time — only genuinely missing ranks are folded in.
- Applies to **Investment Sale** commission, **Investment Renewal (Year 2+)** commission (the frozen Year-2-onward rate stacks the same way, validated against the Year-1 pool so it can never overrun it), and **Installment Plan** direct sales (Booking/Down Payment/Installment).
- New chatter message on confirmation explains exactly which downline designation(s) were folded onto the direct seller and why.
- New shared helpers `mlm.commission.engine._get_downline_designations()` / `_get_stackable_designation_lines()`, used by both `investment.record._snapshot_commission_structure()` and `installment.plan._snapshot_commission_structure()`. No new fields or database columns for the stacking feature itself.

### Fixed / Migration
- **`migrations/19.0.2.1.17/post-migrate.py`**: backfills Investment Sale + Renewal designation commission for any already-confirmed investment whose frozen "Commission Structure" came out completely empty because the designation commission rules had no rate configured at confirmation time (the exact bug the owner found in production — an investment referred directly by a Deputy Director never generated her commission at all). Only touches investments with ZERO existing designation commission (never re-processes a normal investment); if the missing rates are still not configured at upgrade time, that investment is left untouched (no crash, no fake data) — **fix the designation commission rates BEFORE upgrading** on a server hitting this symptom, since the migration only runs once. Does not cover Installment Plans (different, per-payment commission lifecycle — flagged as a manual follow-up in TODO.md if the same symptom ever shows up there).

## 19.0.2.1.16 (2026-08-02) — Agency Deduction rename + Special Bonus dedicated records

### Changed
- The 12.5% commission deduction — "Commission Deduction %" / "Commission Retention Income Account" — is now displayed as **"Agency Deduction %"** / **"Agency Retention Income Account"** everywhere in the UI: Settings, project/product Amount Split, commission record fields, withdrawal invoice line text, error messages. **Display labels only** — the underlying field name (`commission_deduction_percent`), `config_parameter` key, and all money/calculation logic are completely unchanged. The existing "Commission Retention Income" account is renamed in place (migration) to "Agency Retention Income" — same account, same balance, same journal entries, new name.

### Added
- **Special Bonus now has the same dedicated records treatment In-charge already had**: new "Special Bonus" menu items (Investments and Commissions menus) listing every SB `commission.record`, split by Investment/Installment source — and a new **Special Bonus Report** wizard (date range, optional employee/project filter) downloadable as **PDF or Excel**, mirroring the existing In-charge Report wizard exactly.
- Confirmed via audit (per the owner's question): In-charge records — already fully implemented (dedicated menus + PDF/Excel wizard, pre-existing). Special Bonus records — **was missing, now built**. Company money — already fully covered by the existing **Amount Splits** page + its own PDF/Excel wizard (shows Company/Agency/Administration/Commission/In-charge/SB per investment); no separate build needed there.

## 19.0.2.1.15 (2026-08-02) — Auto Special Bonus

### Added
- New **Auto Special Bonus** toggle (default **ON**, system-wide, project/product overridable — same override pattern as everywhere else). When on, employees eligible for Special Bonus (skipped same-designation uplines) are **automatically added as SB recipients** with an **equal share each**, splitting 100% of the SB pool evenly — no more requiring the admin to hand-pick every recipient line.
- Auto-fill happens live on the draft form (as soon as the referrer/sales-rep and project are set — same "Referred By" trigger that determines eligibility) so the admin sees and can still edit or remove the auto-filled lines before confirming, AND again as a safety net at confirm time for any path that bypassed the form (API/import/script).
- **Never overwrites lines the admin has already touched** — if even one SB line exists (added or left over after a removal), auto-fill is a complete no-op. Manual curation always wins.
- Settings > Installment Management gained an "Auto Special Bonus" toggle; project/product Amount Split sections gained an "Auto Special Bonus" override (Use System Default / Enabled / Disabled) next to the existing Special Bonus % fields.

## 19.0.2.1.14 (2026-08-02) — Administration Account

### Added
- New **Administration Account** — a 6th bucket in the investment funding split: **Company + Agency + Administration + Commission + In-charge + Special Bonus = 100%**. Configured per project/product (`split_administration_percent`, project overrides product, same pattern as Agency), posted to its own **Administration Payable** account at funding — reclassified out of the main Investment Liability in the SAME funding journal entry, at the same moment as funding (not a separate manual step).
- New uniform **Administration Deduction %** on commission payouts — applies to **installment AND investment** commissions alike, same mechanism as the existing Company Commission Deduction: project overrides product overrides system default, frozen per `commission.record` the moment it's earned, posted to its own **Administration Retention Income** account as a separate invoice line at withdrawal payout (and at balance-adjustment debit recovery).
- Both new percentages **default to 0%** everywhere — no existing funded investment or already-earned commission changes value. Administration only applies where an admin explicitly configures a % going forward.
- Two new accounts auto-provisioned on upgrade (same zero-configuration bootstrap as every other account in this module): **Administration Payable** (liability) and **Administration Retention Income** (income). Settings > Installment Management gained an "Administration Deduction" section and an Administration Payable field next to Agency Payable.

### Changed
- `investment.amount.split` gained `administration_percent`/`administration_amount`; the Amount Split list, form, and pivot views show them.
- `commission.record` gained `administration_deduction_percent`/`administration_deduction_amount`; `net_amount` now subtracts both the Company deduction AND the Administration deduction.
- Commission split/proration logic (partial withdrawal splits, balance-adjustment debit recovery) updated to carry the Administration deduction through consistently, same rounding policy as the existing Company deduction (per-record rounding, a few cents of drift possible on large batches — documented, unchanged policy).

## 19.0.2.1.13 (2026-07-25) — List-view search bar now actually matches mobile/email/Agent ID

### Fixed
- **Root-cause fix**: the v19.0.2.1.11/.12 search widening only worked in the Many2one picker dropdown (e.g. while typing in the "Referred By" field on a form). The **list-view search bar** (Investments list, Installment Plans list) uses a different code path — a plain `ilike` domain on a relational field is optimized by the ORM straight to `display_name`, which never calls the widened `name_search`. So typing a mobile number into the search bar's "Referrer"/"Customer" facet silently matched nothing. Confirmed by direct domain-search reproduction before fixing.

### Added
- New search-only fields — `referrer_contact_search` / `investor_contact_search` on `investment.record`, `referrer_contact_search` / `customer_contact_search` on `installment.plan` — each backed by a custom `search()` method that reuses the already-widened `hr.employee.name_search` / `res.partner.name_search` to build a real domain. These appear as extra facets in the search bar ("Referrer Mobile/Email/Agent ID", "Investor Mobile/Email/Agent ID", etc.) alongside the existing name-only fields.
- **Investments list previously had no dedicated search view at all** (relied on Odoo's bare auto-generated one, name-only). Added `view_investment_record_search` with Investor/Referrer/Product/Project fields, the new contact-search facets, state filters, and group-bys — wired onto `action_investment_record` via `search_view_id`.
- Installment Plan search view gained the two new contact-search facets alongside its existing `partner_id`/`employee_id` fields.

### Notes
- This is the fix that actually delivers "search by mobile/email/agent ID everywhere" for list browsing, not just record creation. The Many2one-picker-only search from v19.0.2.1.11/.12 is now a special case of this — both paths work.

## 19.0.2.1.12 (2026-07-25) — Customer search by agent + referral upline display

### Added
- Customer picker (anywhere `res.partner` is selected) now also matches a customer via their **referring agent's** mobile phone, work phone, or Agent ID — e.g. typing an agent's mobile finds every investor/customer that agent brought in. Additive only; never narrows the normal name/phone/email match; respects the Agent ID field's existing HR-group restriction (no `AccessError` for ordinary sales users).
- New **Referral Upline** display on both Investment and Installment Plan forms: an inline arrow chain (`Employee → Manager → Director...`) shown right under "Referred By"/"Sales Representative" as soon as one is picked, plus a full **Referral Hierarchy** tab (name, designation, mobile, email) listing the same chain as a table. Computed live from the current org chart — informational only, not frozen/stored.

### Notes
- The employee-search widening shipped in v19.0.2.1.11 is a model-level `hr.employee.name_search` override, so it already applies everywhere an employee is picked (org chart, HR search, any module) — no further change needed for that part of this request.

## 19.0.2.1.11 (2026-07-25) — Referral search + PDF agreements

### Added
- "Referred By" (investment) and "Sales Representative" (installment plan) employee pickers now also match on mobile phone, work phone, work/private email, and — when `employee_information_a2z` is installed — the legacy **Agent ID**. Falls back to name-only search when that module isn't installed; never narrows existing results.
- New **Investment Plan** PDF report (Print button on the investment form): investor details, investment/royalty summary, full royalty schedule, notes, and investor + authorized-representative signature blocks — mirrors the existing Installment Plan report.

### Notes
- Agent ID search respects the field's existing `hr.group_hr_user` restriction — a non-HR user searching still finds employees by name/phone/email, just not by Agent ID (no `AccessError`).

## 19.0.2.1.10 (2026-07-23) — Precision-safe rates and project unsettled routing

### Added
- Added project-level **Unsettled Amount Destination** and **Unsettled Agency Partner** fields for real-estate/investment projects.
- Global Settings now act only as defaults for newly created projects; each project can independently route undistributed Special Bonus and unassigned In-charge pools to Company or Agency.
- The selected project routing is copied and frozen on every investment at confirmation, so later global or project edits do not change existing contracts.
- Special Bonus unsettled adjustment rows now record the frozen destination and agency partner for audit.

### Changed
- In-charge pool auto-routing and Special Bonus remainder routing now use the frozen investment snapshot instead of reading live global settings at funding time.
- Commission, royalty, in-charge, Special Bonus, and related percentage comparisons/rounding now use the administrator-configured **Commission Rate** Decimal Accuracy instead of hard-coded two-decimal tolerances.
- Monetary share distribution uses the investment/payment currency's rounding, keeping rate precision independent from accounting amount precision.

### Migration
- Existing projects and investments are backfilled from the current global unsettled destination during upgrade.
- An invalid legacy configuration of Agency without a valid partner is safely repaired to Company.

## 19.0.2.1.9 (2026-07-23) — Reusable Royalty Rate presets

### Added
- New **Investments → Royalty Rates** master list, managed only by Investment Administrators.
- Each preset stores royalty interval, interval unit, tenure, tenure unit, royalty type, annual percentage or fixed amount per interval, company, and expected payment count.
- New **Royalty Rate** selector on draft investments. Selecting a preset copies its values immediately.

### Changed
- Investment Users and Managers may adjust the copied royalty interval, tenure, percentage, or fixed amount on their own draft investment.
- Per-investment changes do not modify the administrator's master preset.
- Confirmation preserves and freezes the final draft royalty rule before generating the schedule.
- Percentage royalties remain annual rates and are automatically prorated by interval; fixed royalties apply once per interval.

## 19.0.2.1.8 (2026-07-23) — Zero-configuration accounting bootstrap

### Added / Changed
- Installation and every versioned upgrade now create or repair all required accounting journals, accounts, and Settings values automatically.
- Added dedicated **Commission Withdrawals** (purchase), **Investment Receipts** (cash), **Royalty Payments** (cash), and **Employee Balance Adjustments** (general) journals when missing.
- Automatically configures Commission Expense, Commission Purchase Journal, investment/royalty accounts and journals, commission-retention income, investor royalty payable, in-charge/employee/agency payable accounts, and employee balance-adjustment accounts.
- The setup is idempotent: valid administrator-selected values are preserved; only empty, deleted, or missing defaults are repaired.
- Replaced the single-account repair button with **Create / Repair Accounting Defaults**, which repairs the full accounting configuration for the current company.

### Fixed
- Commission Expense could be created while the related Settings field remained blank.
- Commission Purchase Journal had no automatic default.
- Existing account detection incorrectly searched the numeric account code for the word “commission”; it now matches the account name correctly.

## 19.0.2.1.7 (2026-07-22) — CRITICAL FIX: Settings page RPC_ERROR

### Fixed — every Settings > Installment Management page load crashed
Reported by Pritom in production: opening Settings raised
`RPC_ERROR: Exception: Field res.config.settings.default_agency_partner_id
without attribute 'default_model'`, breaking the ENTIRE settings screen (not
just the new Unsettled Amount Destination section).

Root cause: `res.config.settings` treats any field whose name starts with
`default_` as a special, unrelated built-in feature — "set a per-model
default value" (see `res/addons/base/models/res_config.py
_get_classified_fields`) — which requires a `default_model` attribute that
has nothing to do with `config_parameter=`. `default_agency_partner_id`
(added in v19.0.2.1.5 for the Unsettled Amount Destination feature)
collided with that reserved prefix and crashed the classification pass for
the WHOLE settings model, not just that one field.

Fix: renamed the field (and its `config_parameter` key) to
`unsettled_agency_partner_id` on `res.config.settings`, the view, and the
one place in code that reads it (`investment.incharge.pool
._auto_route_default`). Migration carries forward any value already saved
under the old config_parameter key. Verified directly: reproduced the exact
`default_get`/`onchange` call chain from the production traceback against a
scratch DB and confirmed it now succeeds — not just "upgrade ran clean."
Full regression: 141 scenarios across 8 suites, all green (checked for any
OTHER field on this model starting with `default_` — none found).

## 19.0.2.1.6 (2026-07-22) — Installment/Investment permission split + Royalty rate gating

### New — Independent Installment and Investment access levels
Owner: an employee's Installment access level and Investment access level
should be settable independently (e.g. Installment Manager but only
Investment User) — previously ONE group (`group_installment_manager`, and its
parent `group_installment_user`) gated every manager/user action on BOTH
sides. Two independent axes now exist, each with a User → Manager →
Administrator hierarchy, shown as separate per-app selectors on the Users form
(Settings > Users):

- **Installment**: `group_installment_user` / `_manager` / `_admin` (new
  Admin tier — implies Manager, no additional restricted capability yet;
  present for structural symmetry).
- **Investment**: `group_investment_user` / `_manager` / `_admin` (all new).
  Manager keeps every action that used to require the old shared manager
  group (post royalty early, terminate/reset investments, in-charge pool
  allocation, funding, transfer approve/reject, royalty withdrawal pay,
  First-Period Extra % approval) — nothing an existing manager could do
  yesterday stops working. Administrator adds exactly one new thing: see and
  set the Royalty Type / Royalty Percent / Fixed Royalty Amount.
- Every investment-specific `has_group()` check (11 call sites), every
  investment-only ACL row (`ir.model.access.csv`), the `investment.transfer`
  record rules, and every investment-specific view `groups=` attribute now
  check the new Investment groups instead of the old Installment ones. Seven
  genuinely shared call sites (commission.record/withdrawal/balance
  adjustment, commission.dashboard bulk actions, the combined Help page, the
  dashboard PDF download) now accept EITHER Installment Manager/User OR
  Investment Manager/User.
- **Migration** (owner's explicit choice): every user currently in
  Installment Manager also gets Investment Manager; every plain Installment
  User also gets Investment User. Nobody's access changes on upgrade — narrow
  specific people down afterward via Settings > Users. Nobody is auto-granted
  Investment Administrator (the new royalty-rate tier); assign it explicitly
  to whoever should see/set those rates.
- Gotcha hit during implementation: this Odoo build's `res.groups` does not
  have a `category_id` field directly — groups link to a `res.groups.privilege`
  (which itself carries `category_id`). Using `category_id` straight on a
  `res.groups` record raises `ValueError: Invalid field 'category_id' in
  'res.groups'` at upgrade with a misleadingly silent exit code 255 and zero
  stdout/stderr (all output goes to the configured logfile, not the console).

### New — Royalty Type / Royalty Percent / Fixed Royalty Amount: Investment Administrator only
Owner: "normal user can not see royalty amount that a investor gets... only
admin can [set it]... he can change royalty tenure and interval" (which stay
open to Investment User/Manager, unrestricted).

- The three rate fields are now hidden from the investment form, and from the
  product/project preset forms, for anyone below Investment Administrator
  (`groups="installment_management.group_investment_admin"` — a normal
  user/manager literally cannot see the field, not just readonly).
- Server-side defense in depth (`_check_royalty_rate_authorized` on
  `investment.record`, `product.template`, and `project.project` — gating the
  product/project preset too closes the bypass where a non-admin edits the
  underlying product/project instead of the investment directly): blocks a
  non-admin `write()`/`create()` from setting a non-zero Royalty Percent or
  Fixed Royalty Amount. On CREATE only, a bare `royalty_type` with no rate is
  exempt (the field's own Python `default='percent'` is silently injected
  into every create() call by the ORM regardless of the caller's intent — a
  real gotcha, not a security decision); on WRITE this exemption does NOT
  apply, so a non-admin flipping `royalty_type` alone (which would silently
  activate a pre-existing `fixed_royalty_amount` without ever touching a
  number) is still blocked.
- Royalty Tenure/Interval and the legacy `royalty.config` embedded list on
  the project form are unaffected by this change (Tenure/Interval stay open
  per the owner's explicit instruction; the legacy list was additionally
  gated to Admin for consistency since it shows the same kind of rate data).
- New `test_permission_split.py` (10/10): axes are independent; a
  Manager-only user cannot set a real rate but an ordinary product create
  with no rate at all is never blocked; Admin can set it; a Manager cannot
  flip `royalty_type` alone via write(); same protections on project and on
  the investment record directly; tenure/interval remain open to Manager.
  Full regression clean: master 28/28, SB 27/27, royalty 26/26, followup
  15/15, QA 13/13, balance 13/13, unsettled-destination 9/9 (141 scenarios
  total).

## 19.0.2.1.5 (2026-07-20) — Non-blocking designation status + Unsettled Amount Destination

### Changed — designation-rule-vs-Commission% mismatch no longer blocks Project/Product save
Owner: setting up a project/product shouldn't be blocked by a different screen's
state (the designation commission rules) — set the project's split first, then
align rules to match. The two-way validation that made BOTH sides block each
other was confusing and forced a specific edit order.

- `product.template._check_amount_split_percents` / `project.project._check_amount_split_percents`
  no longer call `_check_commission_percent_matches_designations()`. Saving a
  project/product now only enforces its OWN 5-bucket total = 100 (Company +
  Agency + Commission + In-charge + SB); it never blocks because designation
  rules elsewhere haven't caught up yet.
- The match is still enforced — moved entirely to the OTHER side: editing a
  **designation commission rule line** that would desync an affected
  project/product's Commission % is still blocked
  (`designation_commission_line._check_invest_rate_keeps_balance`, unchanged).
  So the intended flow now works exactly as described: configure the
  project/product split first (Commission auto-computes), THEN set up
  designation rules to match — and once they match, editing a rule that would
  break that match is still caught immediately.
- New **informational, non-blocking** display on both forms:
  `designation_commission_status` shows the live designation-rules total vs.
  Commission %, and whether it's below, above, or matching — with a
  recommended adjustment — as a plain info alert, never a save-blocker.

### New — Unsettled Amount Destination (Settings > Installment Management)
Client-requested: when pool money is left unassigned (blank In-charge
recipient, undistributed Special Bonus shares), the admin chooses where it
goes — Company (default) or Agency — instead of it always defaulting to
Company silently.

- New setting `unsettled_amount_destination` (Company/Agency, default
  Company) + `default_agency_partner_id` (required only when Agency is
  chosen, used to post a valid partner-tagged accounting entry).
- **Special Bonus**: the undistributed part of the pool (recipients selected
  for less than 100%, or none) now routes to Company or Agency per the
  setting (`_record_sb_company_remainder`, the `sb_adjustment` split's
  `company_amount` or `agency_amount`).
- **In-charge (no recipient selected)**: the reserved pool is no longer left
  sitting "Open" awaiting manual allocation — at funding, it now
  auto-allocates and auto-posts the FULL balance to the configured default
  destination immediately (`investment.incharge.pool._auto_route_default`,
  reusing the existing Unallocated Pool's accounting infrastructure — Company
  needs no partner, Agency requires the Default Agency Partner setting, and
  raises a clear error if that's missing). The Pool + Allocation records still
  exist for audit history; they just don't sit idle waiting for a human
  anymore. Manual allocation (`action_post`, permission-gated) is unchanged
  for any case still needing it.
- New `test_unsettled_amount_destination.py` (9/9): default is Company;
  switching to Agency routes SB leftover correctly; In-charge auto-routing to
  Agency without a configured partner is blocked with a clear message;
  configuring the partner makes it auto-allocate + auto-post; switching back
  to Company auto-allocates with no partner needed; the new informational
  (non-blocking) designation-mismatch status.
- `master_test.py`'s split-guard scenarios rewritten for the new one-way
  design (28/28): editing Company alone on a project never blocks anymore
  (Commission self-rebalances, shown only as an informational mismatch);
  editing a **designation rule line** that would desync the project is still
  blocked. Full regression clean: SB 27/27, royalty 26/26, followup 15/15, QA
  13/13, balance 13/13 (131 scenarios total).

## 19.0.2.1.4 (2026-07-20) — Commission % is now a REAL computed field (critical fix)

### Fixed — Commission % looked right on screen but didn't save (real user bug)
Reported by the owner: a project ("Project Alpha") with Company 82 + Agency 6 +
In-charge 1 + Special Bonus 1 showed "Commission Amount %: 10.00" on the form
(matching the designation rules, which summed to exactly 10) — but clicking
Save raised "must total 100% (currently 90.0%)". The 10% Commission never
actually reached the database.

Root cause: v19.0.2.1.2/.3 made Commission % a **plain field only updated by
an `onchange`**, marked readonly in the view. Onchange-computed values on a
readonly field are not reliably included in the web client's save payload —
they render correctly but can silently fail to persist. This is a fragile
pattern in general, and it was failing for real users.

**Fix**: `split_commission_percent` on both `product.template` and
`project.project` is now a genuine `compute=` field with `store=True`
(`_compute_split_commission_percent`, `@api.depends` on Company/Agency/
In-charge/Special Bonus). The ORM recomputes it automatically on **every**
create/write — through the form, a script, an import, XML-RPC, anywhere —
with no dependency on onchange or view state. The `_onchange_autofill_commission`
methods were removed; they're now dead code the compute replaces entirely.

- One side effect, by design: changing Company/Agency/In-charge/SB now ALWAYS
  keeps the split at exactly 100 (Commission silently rebalances). The only
  way to still get a blocking "must total 100%" error is if the other four
  buckets alone exceed 100 (Commission floors at 0). The **separate**,
  still-blocking check is designation rates vs. the (now always-correct)
  Commission % — that's the one admins actually need to align, exactly as
  before.
- `test_special_bonus.py` gained a direct regression reproducing the reported
  bug (Project Alpha: 82+6+in-charge 1+SB 1 → Commission auto-computes to 10,
  total exactly 100) — 27/27. `master_test.py`'s split-guard scenarios were
  updated to reflect the new self-rebalancing behavior (still catches the
  genuine remaining failure modes) — 28/28. Full regression clean (26/15/13/13
  on the other suites).

## 19.0.2.1.3 (2026-07-20) — Special Bonus % back on Project/Product as a default

### Changed — owner reversed course: SB config lives on Project/Product again
Owner: SB must be part of the 100% equation *at config time* too (not only at
the sale), placed right below the In-charge field. So `split_special_bonus_percent`
and `renewal_special_bonus_percent` are back on `product.template` and
`project.project` (project overrides product), directly under the In-charge group.

- **Commission % auto-fill formula is now the full one**:
  `Commission = 100 − Company − Agency − In-charge − Special Bonus` (still
  read-only, still auto-computed — v19.0.2.1.2's partial formula is superseded).
- **The config SB % is a DEFAULT, not a fixed value.** It pre-fills onto every
  new investment/plan (`_onchange_product_id` / `_onchange_prefill_sb_percent`)
  the moment a product/project is picked, and the admin can still adjust it
  per sale on the Special Bonus tab — matching how In-charge already behaves.
- **Company absorbs the sale-time SB difference.** If the admin leaves SB at
  the config default, Company is unchanged. If they raise or lower SB on a
  specific sale, Company absorbs exactly that difference, so
  `Company + Agency + Commission + In-charge + SB` is still always exactly 100
  for that sale (`_get_amount_split_percents`: `company += config_sb - sale_sb`).
- Validation message restored to include Special Bonus in the 100% total.
- `test_special_bonus.py` extended to 26 scenarios (+5: project auto-fill
  formula, investment/plan pre-fill from config, no-override parity, sale-time
  override absorption). Full regression green (master 27/27, royalty 26/26,
  balance 13/13, follow-up 15/15, QA 13/13).

## 19.0.2.1.2 (2026-07-20) — Commission % auto-fills as the remainder

### Fixed — stale "Special Bonus" in the split validation + Commission % auto-fill
- After SB was moved off product/project, the split-total error message still
  said "Company + Agency + Commission + In-charge + **Special Bonus** must total
  100%", and admins were left 1% short with no SB field to fill it. The message
  now reads "Company + Agency + Commission + In-charge must total 100% (Special
  Bonus is entered on the sale and carved from Company)". The `special_bonus`
  argument was dropped from `_validate_split_percents`.
- **Commission % now auto-fills as the remainder**: on product and project,
  entering Company / Agency / In-charge sets Commission % = 100 − Company −
  Agency − In-charge automatically (read-only in the form). So the split always
  totals 100 and the admin never gets stuck. The designation commission rates
  must then add up to this Commission % (settable per project/product via the
  Scope column on each rate line). Owner's formula, enforced:
  `Commission = 100 − (Company + Agency + In-charge)`; at the sale SB carves
  from Company, keeping the full 5-way total at exactly 100.

## 19.0.2.1.1 (2026-07-20) — SB entered per sale + installment-plan SB

### Changed — Special Bonus is entered on the SALE, not on product/project
Owner: "SB will not be connected in project or product like in-charge — the
admin gives it when selling." So the Special Bonus percentage is no longer
configured on product/project; it is entered directly on the record at sale:

- Investment: `sb_percent` (Year 1) + `sb_renewal_percent` (Year 2 onward) on
  the investment form, editable in draft. The SB pool is **carved from the
  company amount**, so the split still totals EXACTLY 100 —
  `company + agency + commission + in-charge + SB = 100`, never less or more
  (owner's invariant). The undistributed part of the pool and the renewal-year
  differences flow to the company account (the "next year" exceptions).
- The `split_special_bonus_percent` / `renewal_special_bonus_percent` fields
  were removed from product & project; the product/project 100% equation is
  back to `company + agency + commission + in-charge = 100`.
- Confirm-time guard: SB % cannot exceed the company share it is carved from.

### New — Special Bonus on installment plans
The same feature now works on the installment-plan page:

- `sb_percent` entered on the plan; nearest-per-designation dedup on the plan's
  commission snapshot (only the closest upline per designation is paid, the
  farther same-designation upline is skipped) with the skipped uplines frozen
  as `installment.plan.sb.candidate`.
- Per-payment distribution (mirrors plan in-charge): every collected payment
  carves an SB pool of `sb_percent` of the payment and shares it among the
  selected skipped uplines; the undistributed part stays with the company (the
  company residual). SB is generated and approved with each collected payment,
  like in-charge. New `installment.plan.sb.line`, a Special Bonus tab on the
  plan form.
- Shell suite `test_special_bonus.py` extended to 21 scenarios (investment +
  plan). master 27/27, royalty 26/26 (no regression).

## 19.0.2.1.0 (2026-07-20) — Special Bonus (SB) activated [investment side]

### New — nearest-per-designation normal commission + Special Bonus pool
Owner activated the long-parked Special Bonus, with the full-fidelity rule set:

- **Normal commission now pays only the NEAREST employee per designation.**
  When the seller's upline chain holds two people of the same designation, only
  the closest one receives that designation's commission; the farther one is
  SKIPPED. This closes the pool-overrun (duplicate designations were all being
  paid) and is the foundation the SB eligibility rests on. Applied at the frozen
  snapshot, so it is "paid as sold" — existing confirmed investments are
  untouched; only newly confirmed ones use the deduped cascade.
- **Skipped uplines become the SB-eligible pool**, frozen at confirmation as
  `investment.sb.candidate` (who, their designation, and the "blocker" who took
  the slot). Live-previewed in draft from the current hierarchy.
- **SB behaves like In-charge:** a Year-1 rate + a Year-2-onward renewal rate on
  product/project (`split_special_bonus_percent` / `renewal_special_bonus_percent`,
  project overrides product), a per-record recipient list with shares, frozen at
  confirmation. Shares may total UP TO 100% of the SB pool — any undistributed
  remainder is retained by the company (recorded as an `sb_adjustment` amount
  split per year, no journal entry since no cash moves).
- **Eligibility is enforced:** a recipient must be an eligible skipped upline;
  a normal-commission recipient can never receive SB; shares can't exceed 100%.
- **Royalty-driven approval, same as In-charge:** SB commissions are generated at
  confirm (whole tenure), stay Pending, and approve automatically when their
  year's royalty payment posts — year-1 SB with the year-1 royalty, renewal-year
  SB with that year's royalty. The company 12.5% deduction applies to SB too.
- Investment form gains a **Special Bonus tab** (live pool preview, eligible
  skipped-upline list, recipient lines); product & project forms expose the two
  SB rates. New shell suite `tests/shell/test_special_bonus.py` (15/15).
- Scope: **investment side only** for now (owner's choice); installment-plan SB
  is a planned follow-up.

## 19.0.2.0.32 (2026-07-20)

### Fixed — investor royalty commission mislabeled as "Direct Sales"
- Owner spotted it live: Commissions grouped by Employee showed a "None"
  group holding a "Direct Sales" record with no employee. Root cause: the
  investor's own royalty payout (partner-payee, no employee) reused
  `commission_type='direct'` — the same value used for an employee's own
  sale. Added a distinct `investor_royalty` type ("Investor Royalty") and
  switched `distribute_royalty` to use it. Migration relabels existing rows.
  Side effect fixed too: this record was previously counted in the
  dashboard's "Direct Sales" analytics bucket, inflating it with investor
  money that no employee earned.

### Fixed — Amount Splits list footer summed a non-additive column
- Owner spotted a 40,000 investment showing "Investment Amount" total
  120,000 on the Amount Splits page. Cause: every split row (Initial +
  each Renewal-Year Company Adjustment) repeats the SAME investment amount
  for reference — it isn't new money added each row — but the list footer
  summed it anyway. Removed the `sum=` aggregator from that column; the
  Company/Agency/Commission/In-charge columns keep their sums since those
  genuinely accumulate real money across periods.

## 19.0.2.0.31 (2026-07-20)

### Fixed — one extra renewal year beyond the royalty tenure
- Diagnosed from Pritom's CSV exports (INV/2026/00059, 3-year tenure): a
  4th renewal-commission year existed with NO royalty year behind it, so
  its commissions could never be approved. Cause: renewal due dates were
  anchored on the funding date while maturity (end_date) runs from the
  royalty start date — any implementation delay (the Normal preset's 15
  days) squeezed one extra year in before maturity.
- Renewal years are now anchored on royalty_start_date (same anchor as the
  royalty schedule and end_date) AND hard-capped at the royalty schedule's
  last year — a 3-year tenure always gives renewal years [2, 3].
- Migration cancels orphan renewal lines past the last royalty year, cancels
  their commissions (unless withdrawn/recovered), and removes their
  renewal-adjustment splits, with a chatter note per investment.
- Also verified from the same CSVs: year-1 designation payout CAN exceed the
  Commission bucket when the referrer chain holds DUPLICATE designations
  (two Joint Directors + two Board Directors paid 11,200 on an 11,000
  bucket). That is the known parked "commission pool overrun warning"
  (PLAN #16) — data/hierarchy dependent, not a calculation bug.

## 19.0.2.0.30 (2026-07-19)

### Fixed — royalty year N releases YEAR-N commissions (owner mapping)
- The pairing was off by one: renewal year N was released by the year-(N-1)
  royalty payment, so posting a "next year" royalty looked like it generated
  first-year commissions and the Linked Commissions page showed the wrong
  year. Now: royalty year 1 → year-1 commissions; royalty year 2 → the first
  renewal (Next Year rates); royalty year 3 → next; … strictly sequential
  (a year never approves while an earlier year is unpaid).
- The Partial state and the "X of Y paid — N left" counter now track the
  year's OWN periods only; approved commissions link to the year's own last
  royalty payment.
- In-charge renewal years already used the Renewal In-charge % from
  product/project (frozen at confirm) — unchanged, now simply released by
  the right year's payment.
- Migration resets renewal commissions released one year early by the old
  pairing (unless withdrawn/recovered) and re-syncs Partial states.

## 19.0.2.0.29 (2026-07-19)

### Changed — royalty payment is the ONLY approval event (owner rule)
- Funding no longer approves anything. Year-1 commissions (Investment Sale /
  referral / in-charge) now behave exactly like renewal years: Pending →
  Partial (as year-1 royalty periods pay) → Approved when EVERY year-1
  royalty payment is posted, linked to the royalty schedule line. The
  server-side gate blocks manual/bulk/RPC approval before that.
- The WHOLE tenure of commission records (employee + in-charge, year 1
  through maturity) is generated at CONFIRM — everything visible as Pending
  from day one, everything linked (investment ↔ renewal line ↔ royalty
  line), approval strictly year by year.
- An Investment Manager may now post a royalty payment EARLY manually (with
  the confirmation dialog + chatter note); the cron and non-managers still
  wait for the due date.
- Migration resets year-1 commissions wrongly auto-approved by v24–v28 (when
  year-1 royalties are unpaid and nothing was withdrawn), distributes all
  remaining renewal years up front, and re-approves years already fully
  royalty-paid.
- Renewal company-saving records are backfilled at funding (the initial
  split they compare against is created there).

## 19.0.2.0.28 (2026-07-19)

### Added — Investor Royalty Withdraw (new)
- Posting a royalty payment no longer pays cash directly: it CREDITS the new
  **Investor Royalty Payable** account per investor (Dr Royalty Expense /
  Cr Investor Royalty Payable), so the royalty lands on the investor's
  balance and is visible in the journal.
- New **Royalty Withdraw** submenu under Investments:
  - **Investor Balances**: every investor with Royalty Accrued / Withdrawn /
    Ready to Withdraw / Royalties Remaining (unpaid periods), searchable,
    with a Withdraw button per row.
  - **Withdrawals**: ROYW-numbered records; paying one posts
    Dr Investor Royalty Payable / Cr Bank-Cash. Over-balance withdrawals are
    blocked; paid records are delete-protected; manager-only.
- Investor partner form gets a Royalty Withdrawals smart button; the payable
  account is auto-provisioned (23210 range) and changeable in Settings.
- Royalty payments posted before this version paid cash directly and are
  left untouched by the migration.

## 19.0.2.0.27 (2026-07-19)

### Added — Partial commission state + consecutive-year chain
- New commission status **Partial**: the moment the FIRST royalty payment of a
  year is posted, that year's employee + in-charge commission records are
  GENERATED and shown as Partial (orange) instead of invisible/Pending. When
  the LAST royalty payment of the year posts, they approve automatically —
  always the FULL year amount, never a per-period fraction.
- Partial applies only when the year's OWN royalty periods start paying
  (year 3 does not turn Partial just because year 1 paid); a reversal that
  leaves zero periods paid flips Partial back to Pending.
- Renewal cron now also finishes early-distributed years, so the chain runs
  year 1 → 2 → 3 … to the end whether payments are manual or automatic.
- Commission list/form show the Partial badge + a "Partial (Royalty Year
  Running)" filter; approving a Partial record early stays blocked.

## 19.0.2.0.26 (2026-07-19)

### Added — per-year approval visibility + manual-post confirmation
- Post Royalty Payment now asks for confirmation when clicked manually
  ("you are doing this manually — the cron would post it on the due date").
- Renewal Commissions tab shows, per commission year, "Royalty Payments
  (year): X of Y paid — N left", a Waiting Royalty / **Partial** / Year Paid
  status badge, and a red/green "Left to Approve" counter —
  a year can hold 1, 2, 4… royalty periods, and the year's employee +
  in-charge commissions approve only when EVERY period of that year is paid
  (commission is per YEAR, never per individual schedule).

## 19.0.2.0.25 (2026-07-19)

### Fixed — RPC_ERROR on Confirm from the dashboard create button
- Confirming an investment opened from an act_window that passes
  `default_state='draft'` (e.g. the new dashboard "Investment Plan" button)
  crashed with `Wrong value for investment.royalty.line.state: 'draft'` — the
  context default leaked into the royalty/renewal line creates.
  `action_confirm` / `action_register_funding` (investment) and
  `action_confirm` (installment plan) now strip `default_*` context keys
  (`clean_context`), and the dashboard create buttons no longer pass
  `default_state` at all.

## 19.0.2.0.24 (2026-07-19)

### Fixed / Changed — royalty-driven commission approval (completes #61)
- Year-1 commissions (Investment Sale / referral / in-charge) now auto-approve
  when funding posts — previously nothing ever approved them, so every payout
  sat in Pending forever.
- Renewal-year employee + in-charge commissions now auto-approve when their
  backing royalty payment posts (manual button OR cron), are linked to the
  royalty schedule line, and appear on its new "Linked Commissions" page.
  Pairing is by DATE: renewal year N is payable once every active royalty
  period due on or before it is paid.
- The #61 approval gate now also covers renewal-linked commissions (they had
  no royalty link before, so the server-side block never applied to them).
- Amount Split in-charge % now always resolves from the same owner as the
  actual in-charge payout (project overrides product on In-charge % alone).
- Investment form: project default in-charge people appear immediately on
  product selection; new Live Pool Preview (Year-1 %, Year-2+ %, pool amount,
  config source).
- Dashboard: "Designation Rules" → "Commission Rules"; "New Plan" →
  "Installment Plan"; new "Investment Plan" create button/card.
- Migration approves historical stuck year-1 commissions of funded investments
  and renewal commissions already backed by paid royalties.

## 19.0.2.0.23 (2026-07-19)

### Added / Changed — GitHub #56–#63
- **#63:** Investment Commission rules now show **First Year Rate (%)** and
  **Next Year Rate (%)** on the same Investment Sale line. The Next Year value
  repeats from Year 2 through maturity and both values are frozen at confirmation.
- **#62:** Paid royalty schedules, linked commissions and accounting history are
  deletion-protected. Paid schedules may be archived, and corrections require a
  manager reversal with a mandatory reason and offsetting journal entry.
- **#61:** Employee commissions linked to royalty periods cannot be approved or
  marked paid until the source royalty payment has a posted accounting entry.
  The restriction is enforced in ORM create/write/actions, including imports/RPC.
- **#60:** Daily royalty cron now posts eligible due payments through the same
  atomic/idempotent workflow as the manual action, then approves only employee
  commissions linked to that paid royalty period. Failures retain an error reason.
- **#59:** Cancelled royalty history is archived and excluded from default totals.
  A partial unique database index permits only one active investment/year/period.
- **#58:** Financially linked invoices/journal entries cannot be hard-deleted;
  users are directed to cancel, reverse, unreconcile, refund or credit-note them.
- **#57:** **Post Funding** now posts the funding entry and automatically moves the
  investment to Royalty Active in the same transaction. The redundant Activate
  button was removed and concurrent/repeated funding requests are row-locked.
- **#56:** Investments confirmed without in-charge recipients freeze an auditable
  **Unallocated In-charge Pool**. Managers may allocate it partially or fully to
  employees, company or agency; posting reclassifies the frozen liability and
  reversals preserve all accounting and administrator history.

### Upgrade
- Copies the old hidden INVEST_TRAIL Year-2 value into the new visible Next Year
  field without changing already-confirmed frozen contracts.
- Archives legacy cancelled/duplicate royalty rows and creates the active-period
  uniqueness index.
- Provisions configurable Unallocated In-charge, Employee Commission and Agency
  payable accounts when missing.

## 19.0.2.0.22 (2026-07-19)

### Changed
- Replaced separate Year 2 / Year 3 / Year 4 / Year 5 designation renewal tables with one **Renewal Rate (Year 2 Onward)** that repeats unchanged until investment maturity.
- Added **Renewal In-charge % (Year 2 Onward)** on project/product; it may be lower than Year 1 and is frozen on confirmation.
- New frozen renewal snapshots use `repeat_from_year=True`; legacy exact-year snapshots remain supported so old confirmed contracts keep their original paid-as-sold terms.

### Added
- Confirmation-time pool validation: renewal designation payout cannot exceed the original Commission Amount pool, and renewal in-charge cannot exceed the Year-1 in-charge pool.
- Structured renewal adjustment audit fields showing designation paid/retained and in-charge paid/retained; total retained amount continues to increase the company amount record without a journal entry.
- Upgrade migration that converts legacy Year-2 configuration into the repeating structure while leaving existing frozen contracts untouched.


## 19.0.2.0.17

- Added pre-migration that deletes the stale `split_chairman_percent` field
  (`ir_model_fields` row + orphan column, if any) on `product.template`,
  `product.product` and `project.project`. Leftover from an older build, it
  made every product.template fetch crash with
  `UndefinedColumn: product_template.split_chairman_percent does not exist`
  (seen on investment.record list views), and a plain upgrade did not clear it.

## 19.0.2.0.11

- Added migration to create `installment_interest_rate.duration_months_to` for existing databases.
- Keeps existing interest-rate records as exact-duration rows by leaving the new upper-bound column empty.

# Changelog

## 19.0.2.0.8 (2026-06-28)

### Fixed
- **#5 Real-estate price mapping**: the standard Sales Price is now treated as the
  TOTAL property price; the per-unit price is derived as Total ÷ Size (e.g. 20,000
  for a 5-Katha plot → 4,000 / Katha). Plan and quotation lines now produce
  `Size × Price/Unit = Total` instead of double-counting the size. The Sales Price
  field value itself is never overwritten.
- **#4 Product domain on plan lines**: the Product picker on installment plan lines
  (model + view) now only lists products flagged *Installment Product* (or of type
  *installment*), preventing plain inventory goods from being added to a plan.
- **#6 Duplicate "Mark as Paid" button**: removed the redundant button (and its
  dead method) from the installment-schedule form. "Record Payment" stays — it
  already posts a proper invoice + journal entry + reconciliation.

### Changed
- **#2 "Recalculate Schedule" button** is now shown only on Draft plans. Confirmed
  plans generate the schedule automatically on confirm and use "Reschedule Plan".

### Verified (already correct in code; covered by new tests)
- **#1** Reschedule wizard recalculates EMI/interest from live values on duration change.
- **#3** Generated installment/down-payment/structure invoices carry no default tax.
- **#7** Invoices in `in_payment` with zero residual sync the schedule to Paid.
- **#8** Schedule statusbar already presents Pending → Paid; the 4 internal states
  remain because overdue/penalty/SMS crons and analytics depend on them.

## 19.0.2.0.0 (2026-02-16)

### Added
- **Commission Targets** (Phase 6): Target-based tiered commission rates with monthly auto-generation
- **Admin Withdrawal Wizard** (Phase 7): Streamlined admin withdrawal creation with auto-pay
- **Integration Tests** (Phase 11): Comprehensive test suite for plans, commissions, and payments
- **Migration Scripts** (Phase 5): Pre/post migration for data integrity during upgrades
- **Database Indexes** (Phase 10): Performance indexes on plans, schedules, and commission records

### Changed
- Optimized dashboard queries using `read_group()` for aggregations
- Enhanced `hooks.py` with data migration helpers (schedule-to-term linking, receipt-to-payment linking)
- Soft-deprecated `installment.payment.receipt` (kept for backwards compatibility)

### Removed
- 24 obsolete documentation .md files from module root
- Consolidated all documentation into README.md and CHANGELOG.md

## 19.0.1.14.7 (2025-11)

### Added
- Phase 4: Auto portal access for customers and employees
- Phase 4: Automated payment reminders (SMS + email, 6 types)
- Phase 4: Payment terms integration with Odoo accounting

## 19.0.1.12.12 (2025-10)

### Added
- Phase 3: Hybrid payment recording (installments + upfront)
- Phase 3: Real-time payment sync from Accounting module
- Phase 3: Auto-reconciliation with invoices
- Phase 3: Multi-month payment distribution

## 19.0.1.6.0 (2025-10-30)

### Added
- Clickable dashboard cards for quick navigation
- Bulk approve submitted withdrawals
- Auto-creation of commission expense accounts
- Auto-sync commission withdrawals with invoice payment states

### Fixed
- Commission withdrawal state mismatch
- Company mismatch error when approving withdrawals
- PDF download compatibility with Odoo 19

## 19.0.1.0.0 (2025-10-28)

- Initial release with full installment management, commission system, portals, and dashboard
