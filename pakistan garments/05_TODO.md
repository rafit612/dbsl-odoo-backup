# 05 — TODO

Update checkboxes in the same change that does the work. IDs → [01](01_CLIENT_REQUIREMENT_FLOW.md).
Client references: **Client spec §N p.P** = section and page of the client's file
`Garments Manufactring Planning Module.docx` (map in 01 §0).

## Presales (due before 11:00, 2026-09-15)

- [x] Read client spec, restate as requirement IDs (01)
- [x] Module mapping against Odoo 19 standard source (02)
- [x] Gap audit + client questions (03)
- [x] Plan, architecture, implementation, quotation docs (04, 06, 07, 08)
- [x] Client proposal DOCX with diagrams (`client_delivery/`)
- [x] Recheck: all 1,451 Odoo 19 modules classified (09, `tools/module_inventory.py`)
- [x] ERP integration map L1–L20 (10); one-module and international decisions applied to all docs
- [x] Client edition confirmed Enterprise → depends on project_enterprise, quality_mrp, mrp_account_enterprise
- [x] Install & setup design: one module installs apps, settings, data, user access (11)
- [x] Lean re-quote for offshore partner market: 306 h × USD 12 → Complete USD 3,600 / Essential USD 3,200 (`client_delivery/Partner_Quotation.md`)
- [x] Split deliverables: Solution Document (no prices, white-label) + Partner Quotation (4-week build)
- [x] Sender details in `Partner_Quotation.md` v2.1 (Rafiur Rahman Rafit, solo freelance) + PDF `client_delivery/Garments_Planning_Partner_Quotation.pdf`
- [ ] Partner company name, payment channel, rate and licence term confirmed; `build_proposal.py` docx still v2.0
- [ ] Send both DOCX to Bilal Shaikh, WhatsApp update before 11:00
- [ ] Schedule discovery workshop

## Phase 0 — Discovery & prototype

- [ ] Workshop: answer Q1–Q18 (03)
- [ ] Signed formula sheet: KG/DZN basis, knitting/dyeing/cutting loss, bag sizes, carton sizes
- [ ] Confirm hosting (Odoo.sh or own server) (R2/R3)
- [x] Prototype on clean DB: garment MTO+Manufacture, draft-hold hook, subcontract dyeing PO → resupply → receipt (proven by tests, 2026-09-14)
- [x] Decide AD-4a vs AD-4b → AD-4a
- [ ] Freeze requirement IDs

Module: `addons/dotbd_garment_planning`, version 19.0.3.2.0. Status 2026-09-16: all build items done, including the
84 points of the client's second document (Phase 12); installs on a fresh Odoo 19 Enterprise DB with the full test
suite green (126 tests); hands-on guide Steps 0–12 checked on new data (table at the end). Open items are client-side (workshop, formula sheet, hosting, UAT, go-live). Demo data:
Garments → Configuration → Load Demo Data, or `tools/load_demo_scenario.py`.

## Phase 1 — Master data & configuration

Client spec §38 p.26–27 (master data), §41 p.28–29 (standard documents), §37 p.25–26 (authorisation → roles).

- [x] Module skeleton `dotbd_garment_planning` installs on a fresh Odoo 19 Enterprise DB
- [x] Security: 2 privileges, 5 groups (User, Planner, Planning Manager, Costing, Delivery Override) implying standard app groups; admin via `user_ids`; multi-company rules
- [x] Full `depends` list (11 §2) + `post_init_hook`: settings, MTO route, resupply per warehouse, Rejected location, quality points; idempotent `_garment_apply_setup()` + Settings button
- [x] Settings → Garments section (11 §6), no `default_` field names
- [x] `test_install.py`
- [x] `product.template.garment_item_type` (auto storable; garments get MTO + Manufacture), yarn count/content, bag capacity, grey fabric of dyed fabric, yarn composition
- [x] `res.partner.garment_vendor_role`
- [x] Attributes Colour/Size, fabric types, product categories
- [x] Style attribute (data), UoM "Dozens" activated by setup (orders in dozens convert to pieces)
- [ ] Lot tracking on dyed fabric — product setting, decide in workshop (Q13)
- [x] Work centres Cutting/Sewing/QC/Packing (cost 0, client fills)
- [x] Subcontract resupply routes, Rejected location
- [x] `garment.loss.formula`, `garment.size.consumption`, `garment.accessory.rule`, `garment.lab.dip`
- [x] T&A project template (13 activity tasks) — ~~service product~~ replaced by AD-14 (plan creates the project)
- [ ] Client-country localisation, currencies, landed-cost products, blanket orders, 3-way match (configuration)
- [x] Quality points: yarn receipts, knitter & dye-mill receipts, final garment check; failures to Rejected
- [x] Import templates (8 xlsx, `static/xlsx`, offered in the Import dialog; `tools/build_import_templates.py`), import tested in order

## Phase 2 — SO integration & plan core (SO-01…07, PLN-01…06)

Client spec §3 p.2–3, §4 p.3–4, §5 p.4–5, §35 p.23, §37 p.25–26, §39 p.27–28, §42 p.29–33.

- [x] SO export fields, `garment_qty_dozen`
- [x] Order analytic account `EXPORT/<CUSTOMER>/<SO>` (`_prepare_analytic_account_data`) — no separate analytic plan (AD-11)
- [x] Order project from the T&A template on confirm (AD-14)
- [x] `_garment_link_document` / `_garment_link_records`: project + plan on every generated PO, receipt, subcontract MO, resupply transfer, MO, delivery; tested per document type
- [x] `stock.rule._should_auto_confirm_procurement_mo` override; skeleton BOM; manual confirm blocked until release
- [x] `garment.plan` / `garment.plan.line` created on confirm, MOs linked
- [x] Unique active plan per SO + Re-plan (manager, new revision) + cancel with SO
- [x] Stage status fields + Order Status kanban/list + stage strip
- [x] Smart buttons on plan and SO; plan field on PO, transfer, MO, BOM forms
- [x] Tests: confirm flow, duplicate prevention, MO stays draft, non-garment SO

## Phase 3 — Stage 1 (YRN-01…09)

Client spec §6 p.5, §7 p.5–6, §8 p.6–7, §9 p.7–8, §10 p.8, §11 p.8–9.

- [x] `garment.fabric.plan` + yarn lines + calcs (required KG with yield, bags ceil)
- [x] Stock check (`free_qty`) → procurement qty
- [x] RFQ generation grouped by vendor with refs (on approval, configurable)
- [x] Fabric BOM generation (normal / subcontract, per 100 kg)
- [x] In-house knitting MO / knitting subcontract PO (yarn resupplied)
- [x] Sent/received/balance/dates computed, rejection & wastage stored
- [x] State machine (auto Yarn Received / Fabric Ready from receipts) + locks
- [x] Reports RPT-2, RPT-3, Yarn Procurement
- [x] Tests: calc edge cases, stock covers part, subcontract chain, in-house knitting

## Phase 4 — Stage 2 (TNA-01…05)

Client spec §12 p.9–10, §13 p.10, §14 p.11, §15 p.11.

- [x] Order project from template (tasks copied)
- [x] Task T&A fields + department + quantity source
- [x] Forward date calc via `plan_days` (working days, holidays)
- [x] Backward scheduling from the delivery date (setting; warns when the start would be in the past)
- [x] Gantt drag updates Will Start / Will End
- [x] Actual start/end, delay days, daily delay-activity cron
- [x] RPT-4; task Gantt dates (`planned_date_begin`/`date_deadline`); Gantt views for garment, fabric and dyeing plans
- [x] Tests: holiday inside range, plan/day 0, cron no duplicates

## Phase 5 — Stage 3 (DYE-01…08)

Client spec §16–§17 p.12, §18 p.13, §19 p.13–14, §20 p.14, §21 p.15.

- [x] Dyeing plan + colour/fabric lines, kg calc (Qty DZN × KG/DZN)
- [x] Lab dip selection (approved and same colour, constraint)
- [x] Dyed-fabric subcontract BOM per colour variant
- [x] PO to dye mill, grey fabric resupplied
- [x] Shortage/rejection/wastage computes, dates, delay, auto states
- [x] RPT-5 + dye-mill vendor analysis (SQL view)
- [x] Tests: partial receipt, rejection, wastage, lab-dip rules
- [x] Test: two fabrics per colour (main + secondary) — also fixed Fabric No. numbering
- [x] Dye-mill analysis: KG sent and wastage

## Phase 6 — Stage 4 (CUT-01…05)

Client spec §22 p.15–16, §23 p.16, §24 p.16–17, §25 p.17, §26 p.17–18.

- [x] Cutting plan lines from plan lines
- [x] Size consumption lookup, consumption calc
- [x] Post: MO raw move consumption (good pieces), scrap for rejects
- [x] Reconciliation
- [x] RPT-6
- [x] Tests: excess, reject, reconciliation, posting

## Phase 7 — Stage 5, MO release, delivery (BOM-01…05, MO-01…03, DEL-01…02)

Client spec §27 p.18, §28 p.18–19, §29 p.19–20, §30 p.20, §31 p.20–21, §32 p.21, §33 p.21–22, §34 p.22.

- [x] Final BOM generation with variant-specific lines (per 100 pieces)
- [x] Accessory rule engine (8 methods) + tests per method
- [x] Approval → release: set BOM, order-level components, confirm MOs
- [x] Routing work orders (4 operations; times 0 until the client sets them)
- [x] Delivery guard + override group + company switch
- [x] Tests: carton ceil, per-size label, release, guard/override

## Phase 8 — Reports (RPT-1…8)

Client spec §36 p.23–25 (8 reports), plus stage reports §11 p.8–9, §15 p.11, §21 p.15, §31 p.20–21.

- [x] RPT-1, RPT-8 as list/pivot/kanban on plan models (AD-10)
- [x] BOM cost structure (material / subcontracting / manufacturing / other)
- [x] PDF "Garment Plan Status"
- [x] PDF layouts for the 8 reports + yarn procurement + dye-mill vendor analysis (landscape A4), visually checked
- [x] Menu "Garments > Reporting"

## Phase 9–11

- [x] Demo data wizard with options (9 stages, styles, knitting mode, export, rejections, delays, demo users) + test
- [x] FEATURES.md and HOW_TO_USE.md (module folder)
- [x] Client document references (§ and page) in 01 §0, FEATURES (section 16 traceability), HOW_TO_USE (every part and step), 02, 04, 05, 07, 08, User Guide; client spec saved as PDF in `client_delivery/`
- [x] Walkthrough of HOW_TO_USE Steps 0–7 on a fresh database with screenshots (`screenshots/`), guide corrected where it differed
- [x] Walkthrough Steps 8–12 with screenshots
- [x] Wastage & rejection explained as one method across stages (HOW_TO_USE section + demo scene 12b);
  client asked "demonstrate waste method on stages" 2026-09-16
- [ ] After-sales **service level agreement** for Bilal (support hours, response/fix times, bug vs change
  request, duration, price) — commercial document, not a module feature

## Phase 12 — Detail Garments Development Project (84 points, client document of 16 September 2026)

Audit: `CLIENT_83_POINTS_STATUS.md` (+ PDF in `client_delivery/`). Status after this phase: **84 of 84 Done**.
Module version 19.0.3.2.0, 126 automated tests green, fresh install verified.

- [x] **Masters** (points 5, 21, 42, 54, 66, 67): seasons, brands, styles, process types, fabric qualities, defects,
  carton types, wastage rules per process/fabric/product/vendor/date, per-item wastage %, accessory lead time —
  `models/garment_masters.py`, tests `test_masters.py`
- [x] **Yarn accountability** (9, 11, 13, 14, 18): yarn packaging master in LBS, bag register with actual weights,
  allocation with expected output, yarn return with a real transfer — `models/garment_yarn.py`,
  tests `test_yarn_accountability.py`
- [x] **Roll and lot tracking** (12, 20, 23, 24, 30, 79): roll register for grey and dyed fabric with GSM, width,
  shrinkage, shade, defects and tolerances; fabric quality on purchase order lines; lot tracking setting —
  `models/garment_roll.py`, tests `test_rolls.py`
- [x] **Cutting detail** (33, 34, 35, 51, 78): marker with size ratio, cut piece bundles in stage locations,
  issued / returned / variance, stage location tree — `models/garment_cutting_extra.py`, tests `test_cutting_detail.py`
- [x] **Embroidery / printing stage** (36–39): optional plan, vendor order, sent/received/rejected, quality, PDF —
  `models/garment_embroidery_plan.py`, tests `test_embroidery.py`
- [x] **Packing & export** (48–50): packing plan, carton numbering, weights and CBM, packing list PDF on the delivery —
  `models/garment_packing_plan.py`, tests `test_packing.py`
- [x] **Rejected goods and checkpoints** (52, 53): rework / downgrade / scrap / return with real stock documents,
  nine quality points — `models/garment_rejection.py`, tests `test_rejection.py`
- [x] **Analysis** (58, 59, 61, 62, 63, 60): dashboard, production tracking per stage, wastage analysis
  (allowed against actual), vendor performance, each with a PDF — `report/garment_analysis_reports.py`,
  tests `test_analysis.py`
- [x] **Roles, audit, structure** (2, 6, 7, 56, 57, 69, 71, 84): thirteen roles, approved-by / change reason,
  per-stage menus, embroidered and packed quantities on plan lines, ten stage statuses, task dependencies and the
  client's task status list
- [x] Documentation updated: `CLIENT_83_POINTS_STATUS.md`, `FEATURES.md`, `HOW_TO_USE.md` (new stages and hands-on
  steps 3b, 4b, 9b, 10b), `07_IMPLEMENTATION.md`, this file
- [x] **Demonstration guide** `client_delivery/Demonstration_Guide.md` (+ PDF, docx): business, setup from zero,
  Odoo and module configuration, users and 14 roles, product configuration and every calculation, the stage-by-stage
  demonstration with live numbers, reports, coverage of both client documents, benefits, honest gaps, Q&A and a
  demo-day checklist
- [x] Fixes found while verifying the demonstration on live data (17 September 2026):
  - Wastage Analysis compared actuals with the **company formula** instead of the **rule the plan used**; the used
    percentage is now stored on the fabric, dyeing and cutting documents and the report reads it
  - Vendor Performance counted every purchase line as late when the yarn RFQ carried the **order date** as the
    expected date; the RFQ now uses the **deadline** (Odoo's `date_planned` = expected arrival), with a regression
    test, and the report separates *Received Lines* from *Lines* so service orders do not distort on-time %
  - Demo data: yarn lines are regenerated after the knitter is set, so the demo numbers follow that knitter's rule;
    styles and process types are created, and cut piece bundles are generated
- [x] ORM hygiene after the first **Odoo.sh testing** build reported warnings (module 19.0.3.2.0):
  - one compute method may not feed both stored and screen-only fields — split on `garment.embroidery.plan`
    (`_compute_totals` / `_compute_purchase_count` / `_compute_delay_days`), `garment.packing.plan`
    (`_compute_totals` / `_compute_order_quantities`) and `garment.cutting.plan`
    (`_compute_allowance` / `_compute_wastage_variance`)
  - duplicate field labels renamed: `bag_ids` → *Bag Register*, `carton_count` → *Number of Cartons*,
    `date_order` → *Order Date*, `date_received` → *Receipt Date*
  - registry scan script (`scan_registry.py` pattern: mixed store / compute_sudo and duplicate labels across every
    garment model) now reports **0 issues**; a clean install logs no module warning
- [x] **Demo wizard crash on the Odoo.sh testing build** (19.0.3.3.0): loading demo data died with
  `ValueError: Expected singleton: garment.plan()`. Cause: a product already carried a demo reference
  (`GDEMO-STYLE-polo`) but was not a garment, so the confirmed order had no garment line, no plan was created and
  the wizard posted a message on an empty record. Reproduced locally, then fixed three ways:
  `_demo_product` / `_demo_style` repair a reused product (item type, category, attributes, consumption, accessory
  rules, archived flag) instead of trusting it; an unusable product raises a message naming it; and the order step
  refuses with a readable error listing the products that are not garments. Test:
  `test_load_when_a_product_already_uses_the_demo_reference`
- [x] **Store listing, pricing and positioning** (19.0.3.26.0): researched the comparable modules on the Apps
  Store (a free official industry package; small paid add-ons around USD 16-115; full verticals at USD 1,100-2,200)
  and priced this one at **USD 699** — above the add-ons it clearly outclasses, below the established verticals,
  since we have no download history yet. Module renamed for search, description rewritten around real search terms,
  `price` / `currency` / `support` / `images` manifest keys added. Store page gained a flow diagram and a
  positioning section that compares against *categories* of alternative rather than naming anyone.
- [x] **Type-to-find dashboard filters** (19.0.3.25.0): customer, style, season, manager and stage became
  autocomplete fields — a plain `<select>` is unusable once a factory has a few hundred customers. Reuses
  Odoo's `AutoComplete` rather than a hand-rolled combobox, so keyboard navigation and positioning stay
  upstream behaviour; *All* is always the first option so the filter can be cleared. The short fixed-choice
  fields stay dropdowns on purpose.
- [x] **Sidebar hide/show + Odoo menu row hidden** (19.0.3.24.0): the sidebar folds away from a header
  button (remembered per browser), and while it is open the module hides Odoo's own menu row, which is
  what users called complicated. The two are linked deliberately: hiding the sidebar brings the menu row
  back, so no combination leaves a screen without navigation. Two real bugs the browser test caught first:
  the rule needs `!important` (Bootstrap's `d-flex` on the same element is `!important`), and the navbar
  only refits its menus on `resize` (`navbar.js:48`), so unhiding without dispatching one leaves the last
  menu overlapping the systray.
- [x] **Dashboard sidebar + search navigation** (19.0.3.23.0): users found Odoo's menu → submenu tree
  slow to learn, so the dashboard carries its own sidebar — every screen the user may open, grouped by
  the same stage categories as the menus, plus a type-to-find search box (Enter opens the first match).
  Built from the web client's `menu` service (`getMenuAsTree` / `selectMenu`), never a hardcoded list, so
  it shows exactly what that role may open and cannot drift from the menus. Browser test types in the
  search box and clicks through to a screen.
- [x] **Order status board + monochromatic glass redesign** (19.0.3.22.0): the dashboard's stage-strip data
  (already computed for each order's own form) is now also shown as a dedicated **Order status board** panel
  on the dashboard — one row per order, the same 8 status pills the form uses, scroll-capped with a sticky
  header so a factory with two hundred open orders cannot push the charts off the page. Its columns come from
  `current_stage`'s own selection (minus the terminal *Delivered*), so the board cannot drift from the stage
  names used everywhere else and the labels stay translated. Restyled every screen away from the stock Odoo
  look to a monochromatic indigo + glassmorphic design through the `gp-garment-list` / `gp-garment-form` /
  `gp-garment-kanban` classes — a review pass found **Quality Checks, Time & Action and T&A Template** were
  still stock, because they are built on `quality.check` / `project.task` and the earlier restyle only touched
  `garment.*` views; classes added. Both colour schemes verified in a real browser on 9 orders across 8 stages.
- [x] **Resupply always reservable** (19.0.3.18.0): a BOM keeps its component quantities at the unit's two
  decimals and rounds each demand up, so buying the raw plan figure left the transfer to the knitter and to
  the dye mill 0.01 kg short (*Not Available*, seen on a client database). Yarn and grey-fabric orders now
  cover the BOM explosion, and `test_purchases_cover_what_the_boms_ask` holds the invariant.
- [x] **Carton weights estimated** (19.0.3.17.0): the packing plan has *Weight per Garment (kg)* and an
  **Estimate Weights** button — net = pieces × weight for every carton not yet weighed; a carton weighed
  on the real scale is left alone. Found rehearsing the demonstration, where 12 cartons had the whole
  shipment weight typed into each row.
- [x] **Duplicate quality checkpoints healed** (19.0.3.16.0): a client database showed **27 control points** — the
  nine checkpoints three times. The setup searched by company + code **+ picking type**, so points whose operation
  type had been replaced (restored database, recreated warehouse) were never found and a new set was created. It now
  searches by company + code, keeps the oldest, archives the rest and re-points it. Test:
  `test_duplicate_checkpoints_are_healed_by_the_setup`
- [x] **Inspections from the order** (19.0.3.16.0): smart button **Inspections** on the manufacturing order opens its
  checks as a list with ✓ / ✗ and checkboxes. Test: `test_the_inspections_of_one_order_open_as_a_list`
- [x] **Inspections were one dialog at a time** (19.0.3.15.0): validating a dozen quality checks in pop-ups is
  unusable in front of a client. Added **Garments → Quality → Quality Checks**: list grouped by manufacturing order,
  ✓ / ✗ buttons per row and **Pass / Fail selected checks** in the Actions menu. Note for maintainers:
  `quality_mrp_workorder` overrides `do_pass()`/`do_fail()` with `ensure_one()`, so the server actions loop.
  Test: `test_quality_checks_can_be_passed_in_bulk_from_the_list`
- [x] **Production menu had no orders** (19.0.3.12.0): Garments → Production showed only *Final BOMs*, so the
  manufacturing and work orders were reachable only from the plan's smart button. Added **Manufacturing Orders**
  and **Work Orders** menus filtered to garment plans. Test: `test_the_production_menus_open_the_garment_orders`
- [x] **Embroidery / printing usability** (19.0.3.10.0 and .11.0): the Colour x Size table shows its **Order Line**
  so a hand-added row can be completed, an empty table points at *Add Colours & Sizes*, and a **Receive All** button
  fills received = sent − rejected with the date, because users left *Received* at zero and the pieces stayed at the
  vendor. Tests: `test_a_line_added_by_hand_must_name_its_order_line`, `test_receive_all_fills_what_came_back`
- [x] **Reopen a closed plan** (19.0.3.9.0): *Close Plan* is one click and people press it by mistake, with no way
  back. A Planning Manager now has **Reopen Plan** on a closed or cancelled plan; it refuses when the sales order is
  cancelled or the order already has an open plan (use Re-plan then). Tests:
  `test_a_closed_plan_can_be_reopened`, `test_a_cancelled_plan_reopens_only_when_no_other_plan_is_open`
- [x] **Garment Plan could not be chosen on a new stage document** (19.0.3.8.0): `plan_id` is filtered by company
  (`check_company`) while `company_id` was related *to that same plan*, so on a new Embroidery / Printing, Packing,
  Allocation or Return document the list was empty and only "Create…" showed. `company_id` on the stage mixin is now
  a real field defaulting to the user's company and following the plan once one is chosen. Test:
  `test_a_new_plan_can_pick_its_garment_plan`
- [x] **Cutting screen confused the presenter** (19.0.3.6.0): the marker was added in the list row, where the size
  ratio does not exist, so it showed 0 pieces; and the demonstration's fabric figures did not balance (cutting 612
  pieces out of 120 kg left *Remaining* at −2.40). The marker list now opens the marker form, which warns while the
  ratio is missing, and the demo numbers use opening fabric 6.40 → available 126.40, remaining 1.60, issue variance
  0.00. Tests: `test_a_marker_without_a_size_ratio_says_so`,
  `test_the_reconciliation_balances_when_the_numbers_are_right`
- [x] **Two problems found while rehearsing the demonstration** (19.0.3.5.0):
  - *Unit list has no lb*: Odoo ships `uom.product_uom_lb` and `product_uom_oz` archived, so the Yarn Packaging
    screen offered *Create "lb"* and the invented unit converted to nothing. The setup now activates both, and a
    packaging whose unit is not a weight is refused with a message naming the units to use
    (`test_the_pound_unit_is_available_after_install`, `test_a_packaging_unit_must_be_a_weight`)
  - *Rolls stayed "To Inspect"*: measuring a roll is not approving it, so the dye-mill order was blocked and the
    message did not say which button to press. Roll rows now carry **✓ Approve / ✗ Reject** buttons in the plan and
    in the register, and the gate message names the tab and the button
    (`test_rolls_are_approved_with_one_click_from_the_list`, `test_dyeing_is_blocked_until_a_roll_is_approved`)
- [x] **Order with a past delivery date could not be confirmed** (19.0.3.4.0): *The project's start date must be
  before its end date*. The order project was created from today to the customer's delivery date, and project's
  constraint is `date >= date_start`, so a late order (or one entered after the fact) failed at confirmation —
  reported from a live database. The project end date is now never before its start. Test:
  `test_confirm_with_a_delivery_date_already_past`

- [x] **PDF button on every garment document** (plan: Plan PDF + T&A PDF; fabric, dyeing, cutting, final BOM: PDF)
  + test `test_pdf_buttons_on_the_documents`; client asked for document PDF buttons 2026-09-16
- [x] Combined documentation (01, 02, 03, 06, 10, 11, User Guide, HOW_TO_USE) → `client_delivery/Complete_Documentation.md`
  + docx and PDF, rebuilt with `tools/build_combined_doc.py`
- [x] Report PDFs printable from every Reporting menu (v19.0.1.4.0): reports bound to the line models the menus
  list (dyeing colours, cutting colour × size, cost lines, T&A tasks, yarn PO lines) + regression test
  `test_every_reporting_menu_can_print`; raised by the client 2026-09-16 ("PDF options not there")
- [x] Client document converted to markdown for search: `CLIENT_SPEC_FULL.md` (the docx never asks for PDF or
  Excel — report format stays open question G-14)
- [x] Receipt Quality Control option: 1 step (default) or standard 3-step reception with inspections on the Quality Control operation (AD-25, v19.0.1.3.0) + tests
- [x] Full test suite green on fresh `-i` (incl. browser smoke test of 25 screens, profitability dashboard, real PDFs)
- [x] UAT script per role (12 §5) — [ ] run with the client, fix log
- [x] User guide (`client_delivery/User_Guide.md` + `.docx`) — [ ] training session
- [x] Deployment & upgrade guide (12), manifest version bump rule, setup re-applied on upgrade
- [ ] Deploy on the client's Odoo.sh / server
- [ ] Acceptance-test support & fixes, weeks 5–8 (via partner)

## Requirement coverage (as built, 2026-09-14)

| IDs | Client spec | Implemented in | Proven by |
|---|---|---|---|
| SO-01…03 | §3, §3.1 p.2–3 | plan lines per variant, `garment_qty_dozen`, delivery date on plan | `test_so_confirm` (6 lines, dozens, order in Dozens unit) |
| SO-04, SO-05 | §42 p.29–33 | export fields; `_prepare_analytic_account_data` | `test_confirm_creates_plan_project_and_draft_mos` (`EXPORT/ABC-USA/<SO>`), `test_non_export_analytic_name` |
| SO-06, SO-07 | §4 p.3–4 | `action_confirm`, skeleton BOM, configuration warnings, unique index, re-plan | `test_so_confirm` (draft MOs, warning, duplicate, cancel/re-confirm, re-plan) |
| PLN-01…03 | §5 p.4–5, §35 p.23 | `garment.plan`, stage statuses, current stage, kanban, stage strip | `test_so_confirm`, `test_final_bom_delivery` (stage after release / partial delivery), `test_ui` |
| PLN-04, PLN-05 | §37 p.25–26 | stage state machines, manager approval, `_garment_check_unlocked` | `test_security`, `test_locked_after_approval` |
| PLN-06 | §39 p.27–28 | `_garment_link_document` / `_garment_link_records`; hand-made PO with the order project joins the plan | plan + project asserted on RFQ, receipt, knitting PO, subcontract MO, resupply transfer, dye PO, MOs, deliveries (`test_stages`, `test_so_confirm`, `test_manual_purchase_with_order_project_joins_plan`) |
| YRN-01…05 | §6 p.5, §7 p.5–6, §8 p.6–7 | fabric plan + yarn lines, stock check, RFQs (auto-confirm option) | `test_yarn_plan_figures` (423.91 → 437.02, 17 bags), `test_stock_check_and_rfq`, `test_auto_confirm_yarn_po`, `test_yield_changes_required_kg` |
| YRN-06…08 | §9 p.7–8, §10 p.8 | fabric BOM, in-house MO / subcontract PO, tracking | `test_subcontract_knitting_chain`, `test_inhouse_knitting` |
| YRN-09 | §11 p.8–9 | Fabric Planning, Yarn Requirement, Yarn Procurement reports | `test_reports` |
| TNA-01…05 | §12 p.9–10, §13 p.10, §14 p.11, §15 p.11 | order project from template, T&A fields, working days, backward, Gantt, cron | `test_tna_*` (holiday, backward, zero plan/day, Gantt drag, cron), `test_install` (13 activities) |
| DYE-01…08 | §16–§17 p.12, §18 p.13, §19 p.13–14, §20 p.14, §21 p.15 | dyeing plan, lab dips, subcontract BOM + PO, tracking, vendor SQL view | `test_dyeing_*`, `test_two_fabrics` (Fabric 1/2), vendor report asserts (sent, wastage) |
| CUT-01…05 | §22 p.15–16, §23 p.16, §24 p.16–17, §25 p.17, §26 p.17–18 | cutting plan, split, reconciliation, posting + scrap | `test_cutting_split_and_reconciliation`, `test_cutting_post_updates_mo_and_scraps_rejects` |
| BOM-01…05 | §27 p.18, §28 p.18–19, §29 p.19–20, §30 p.20, §31 p.20–21 | final BOM generation, accessory engine, cost structure | `test_accessory_methods`, `test_variant_specific_lines`, `test_order_level_cartons`, `test_cost_structure` (multi-level, no rounding) |
| MO-01…03 | §32 p.21, §33 p.21–22 | release, work orders, quality points, FG per variant | `test_release_confirms_mos_with_final_bom`, `test_yarn_receipt_gets_quality_check`, `test_delivery_guard` (produce) |
| DEL-01, DEL-02 | §34 p.22 | MTO reservation (standard), delivery guard + override | `test_delivery_guard`, `test_delivery_control_off` |
| RPT-1…8 | §36 p.23–25 | list/pivot views, SQL view, 11 PDF layouts | `test_reports` (all render), `test_ui` (screens, real PDFs), visual check on demo DB |
| MST-01 | §38 p.26–27 | product/partner fields, config models, import templates | `test_import_templates` (8 files in order), `test_install` |
| (not in client spec) | — | demo data wizard, import templates, Receipt Quality Control option (AD-25), backward T&A scheduling, delay alerts, button feedback | `test_demo_wizard`, `test_import_templates`, `test_three_step_reception_option`, `test_tna_*`, `test_fabric_buttons_give_feedback` |

Walkthrough on new data (2026-09-15, database `garment_walk`, HOW_TO_USE Part 3 values checked by script, screenshots in
`screenshots/`): see the table at the end of this file.

## Walkthrough on new data — HOW_TO_USE Parts 1–3, Steps 0–7 (2026-09-15)

Fresh database `garment_walk` (copy of `garment_base` + module 19.0.1.3.0), Load Demo Data (9 orders), then the
guide's own order entered and taken to production release. Every "You must see" value was compared by script with
the actual record; screenshots of every step in `screenshots/<Part>_<Step>/` (numbered by guide step).

| Part / Step | Client spec | Values checked | Result | Guide corrections made |
|---|---|---|---|---|
| Part 1 · Demo data | §38 p.26–27 | 9 plans at the 9 stages of the 1.2 table | all match | Order Status board screenshot taken wide (9 columns) |
| Step 1 · Sales order | §3–§4 p.2–4, §42 p.29–33 | 16 | all match (S00010 → GP/2026/0010, EXPORT/ABC-USA/S00010) | — |
| Step 2 · Stage plans | §5 p.4–5, §17 p.12, §24 p.16–17 | 11 | all match (195.00 / 211.96 / 423.91 / 437.02) | — |
| Step 3 · Yarn | §6–§8 p.5–7, §37 p.25–26 | 23 | all match | Inspection window button is **Validate** (no *Pass* for instruction checks); Yarn Lines table scrolls sideways |
| Step 4 · Knitting | §9–§10 p.7–8 | 24 | all match (incl. 0.01 kg backorder window) | — |
| Step 5 · T&A | §13–§15 p.10–11 | 7 | all match | Explained why T&A statuses stay *Not Started* until actual dates are typed |
| Step 6 · Dyeing | §17–§20 p.12–14 | 31 | all match | QC window wording as in Step 3 |
| Step 7 · Final BOM | §27–§32 p.18–21 | 34 + 1 script scope | all match; plan *Production* shows 9 (includes 3 subcontract MOs) — explained | Cost Structure total 1.89 + other 0.40 = 2.29 explained; "Cost computed" message missing full stop fixed |
| Step 8 · Trims | §27 p.18, §42 p.30 | 9 | all match (hand-made PO joins the plan through the project) | — |
| Step 9 · Cutting | §23–§26 p.16–18 | 18 | all match (reconciliation 1.48 kg, scrap 1.52 kg) | *Cutting Started* status and sideways scroll for *Fabric Consumed* mentioned |
| Step 10 · Produce | §32–§33 p.21–22 | 9 | all match (consumed = expected, no negative stock) | Note: *Not Available* means the trims of Step 8 are missing (seen on demo GP/2026/0006) |
| Step 11 · Deliver | §34 p.22 | 7 | all match (210 blocked, override message) | — |
| Step 12 · Profit | §42 p.29–33 | 6 | all match: 6,500.00 − 1,355.56 − 1,676.02 = 3,468.42 | Purchase costs sit in *To Bill* until vendor bills are entered |

Scripted production raised the Consumption Warning on every order because quantities were set without the screen's
onchange; this is a script artefact, not evidence about the *Produce All* button (the guide keeps "if it appears").
