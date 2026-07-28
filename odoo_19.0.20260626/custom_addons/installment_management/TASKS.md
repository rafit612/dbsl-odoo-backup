# TASKS.md — Completed Work Log

Reverse-chronological log of delivered features/fixes with the files they touched.
All items were verified on a scratch DB (module suite 0 failed + functional shell tests).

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
