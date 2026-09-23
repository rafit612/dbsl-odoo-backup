# TASKS.md — Completed Work Log

## 2026-09-10 — Module description redesign

Redesigned `static/description/index.html`, preserving product paragraphs, setup instructions, comparisons and tables. Replaced old price references ($89) with the manifest price ($69), including the banner price badge. The original `oldbanner.png` backup is retained. Browser and static validation performed; database/runtime testing unavailable because the documented Odoo source is absent.

2026-09-09: installed the revised paid-module banner and compact claim section. Kept the original artwork in `static/description/oldbanner.png`; fitted the export to 1600 × 800 with padding. Validation covers the PNG dimensions, original backup integrity, offer links and manifest cover reference. No Odoo runtime behavior changed.

## 2026-09-09 — Odoo 20 Fest Offer

Updated `static/description/index.html` and added `static/description/odoo20_fest_offer.png`. Static checks verified the artwork, offer text, contact links, and exact preservation of previous page content. This marketing-only entry used static validation; no scratch database or runtime suite was run.

Reverse-chronological log of delivered features/fixes with the files they touched.
All items were verified on a scratch DB (module suite 0 failed + functional shell tests).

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

### Description character encoding fix — 2026-09-10

Converted non-ASCII description characters to numeric HTML entities so bullets, check marks, and punctuation survive parsers that default to Windows-1252. Visible text is unchanged. All 30 descriptions passed UTF-8/default and Windows-1252 parsing equivalence checks. Generator serialization now uses ASCII entities. Odoo runtime checks remain unavailable because the documented Odoo installation is missing; this change only affects store description encoding.

### Store theme refinement — 2026-09-10

Completed: native list bullets without duplicate decorative icons, preserved meaningful table check marks, subtle section backgrounds, accent card borders, and equal-height feature cards in responsive grids. Generator retains ASCII entity serialization to prevent garbled characters. All 30 pages passed encoding and source paragraph checks; all 60 desktop/mobile browser checks passed. Reviewed Odoo Apps vendor guidelines (https://apps.odoo.com/apps/vendor-guidelines): Bootstrap 4 and inline styling, no injected JavaScript. Existing requested promotions/external contact links remain documented exceptions. Runtime tests remain unavailable in the missing Odoo environment; only description presentation changed.

### September offer release clarification — 2026-09-10

Added the shared local September offer graphic and clarified: buy the Odoo 19 module now during the offer and receive the same module for Odoo 20 free when Odoo 20 is released, including 15 days of Odoo 20 support. Existing invoice contacts remain. Verified one identical image per paid module, no offer on free modules, and ASCII-safe HTML. Product banners and backups are unchanged. Odoo runtime tests remain unavailable in the documented environment; this is description-only work.
