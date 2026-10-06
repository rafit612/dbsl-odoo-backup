# 12 — Deployment, Upgrade & Handover

Client requirement references (section and page of the client's file `Garments Manufactring Planning Module.docx`) are mapped in `01_CLIENT_REQUIREMENT_FLOW.md` §0 and per feature in `addons/dotbd_garment_planning/FEATURES.md` §16.

Module `dotbd_garment_planning` 19.0.1.2.0 · Odoo 19 **Enterprise** · source [addons/dotbd_garment_planning](addons/dotbd_garment_planning)
User guide for the client and partner team: [client_delivery/User_Guide.md](client_delivery/User_Guide.md)
(+ `Garments_Planning_User_Guide.docx`).

## 1. Requirements

| Item | Requirement |
|---|---|
| Odoo | 19.0 Enterprise, **Odoo.sh or own server**. Odoo Online (SaaS) cannot install custom modules. |
| Apps | Nothing to pre-install: the module's `depends` installs Sales, Purchase, Inventory, MRP, Subcontracting, Project (Enterprise), Quality, Accounting and the rest (11 §2). Install the client's **country localisation** first (chart of accounts, taxes). |
| Python | No extra library. |
| PDF | `wkhtmltopdf` 0.12.6 (patched Qt), standard for Odoo; present on Odoo.sh. |
| Users | Enterprise licence per internal user. |

## 2. Odoo.sh

1. Add the folder `dotbd_garment_planning` to the project repository root (or a sub-folder in the addons path) on a
   **staging** branch and push. Odoo.sh builds the branch and runs the module's tests.
2. Staging database: Apps → *Garments Planning & Production* → Install.
   Settings, routes, locations, quality points, attributes, work centres, T&A template and roles are created by the install.
3. Settings → Garments: loss %, bag size, T&A scheduling mode, delivery control (User Guide §2.1).
4. Import master data with the 8 templates in order (User Guide §2.2). Enter vendor prices and work-centre hourly costs.
5. Acceptance test with a real order (script: §5). Fix, push, rebuild staging.
6. Merge to **production** branch; install the module on production (or duplicate the accepted staging database if
   the client wants the test data kept).

## 3. Own server (on-premise)

```bash
# 1. copy the module into an addons directory listed in odoo.conf (addons_path)
# 2. stop the service before a one-off install / upgrade from the command line
sudo systemctl stop odoo
sudo -u odoo /opt/odoo/odoo-bin -c /etc/odoo/odoo.conf -d <database> -i dotbd_garment_planning --stop-after-init
sudo systemctl start odoo
```

Install from Apps (Update Apps List first) works as well; no command line needed.

## 2b. Read the log after every install and upgrade

An Odoo.sh build can finish "green" and still log problems. After each install or upgrade, open the build log
(Odoo.sh → the build → *Logs* → `odoo.log`, or `tail -f ~/logs/odoo.log` in the Odoo.sh shell) and check these:

```bash
# in the Odoo.sh shell, on the branch's database
grep -E "CRITICAL|ERROR" ~/logs/odoo.log | tail -50
grep -E "UserWarning: garment\.|have the same label" ~/logs/odoo.log | tail -20
grep -E "ir_cron: Skipping database" ~/logs/odoo.log | tail -5
```

| What you may see | What it means | What to do |
|---|---|---|
| `UserWarning: garment.<model>: inconsistent 'store' / 'compute_sudo'` | one compute method feeds both stored and screen-only fields | fixed in **19.0.3.2.0**; if it comes back, run the registry scan below |
| `Two fields (a, b) of garment.<model>() have the same label` | two fields share a label on one model | fixed in 19.0.3.2.0; rename one label |
| `ir_cron: Skipping database … because of modules to install/upgrade/remove` | a module is stuck in state *to install / to upgrade / to remove*, so **no scheduled action runs** — including *Garments: T&A delay activities* | see below |
| `web_export_xlsx … called ignoring args {'token'}` | standard Odoo web export, every database logs it | ignore |
| `option db_password reads 'False' …` | local `odoo.conf` only | ignore |

**Clearing a database that is stuck "to upgrade"** (this is what the cron message means):

```bash
# 1. see what is pending
psql -c "select name, state from ir_module_module where state like 'to %';"
# 2. normal fix: let the platform finish the update — push a commit that bumps the module version,
#    or use the Odoo.sh build's "Update" action, so the module is really upgraded
# 3. last resort, only when the code on the branch is already the installed code:
psql -c "update ir_module_module set state='installed' where state='to upgrade';"
```

After the state is `installed`, the cron runs again on the next cycle. On this project only one scheduled action
belongs to the module (daily T&A delay activities), so nothing else is affected.

**Before pushing a release**, run the registry scan on a local database — it catches both warning families above
before Odoo.sh does:

```bash
../venv/bin/python -m odoo shell -c ../odoo.conf -d <db> --addons-path=… < "pakistan garments/tools/scan_registry.py"
# expected output: SCAN RESULT: 0 issue(s)
```

Verified on 17 September 2026 for 19.0.3.2.0: clean install and upgrade logs contain **no** module warning, and the
scan reports 0 issues.

## 4. Upgrades

- **Bump `version` in `__manifest__.py` in every release that adds or changes stored fields** — Odoo.sh only runs the
  update when the version changes; a missing column gives `UndefinedColumn` errors.
- Upgrade: Odoo.sh updates on push; own server: stop service → `-u dotbd_garment_planning --stop-after-init` → start.
- Every upgrade re-runs the idempotent setup (`_garment_apply_setup_all`) so new setup steps reach existing databases
  without duplicates. Client-changed data (T&A template, work centres, attributes, sequences) is `noupdate` and kept.
- Back up the database before upgrading production (Odoo.sh: automatic daily backups + manual backup button).

| Version | Date | Changes |
|---|---|---|
| 19.0.1.0.0 | 2026-09-14 | First build: plan, 5 stages, hub links, security, settings, reports on screen, Garment Plan Status PDF |
| 19.0.1.1.0 | 2026-09-14 | PDF layouts for all reports, dye-mill sent/wastage, backward T&A, Gantt drag sync, import templates, Style attribute, Dozens unit, yarn PO auto-confirm, configuration warnings, profitability button |
| 19.0.1.2.0 | 2026-09-14 | Demo data wizard (orders at every stage, options, demo users), FEATURES.md, HOW_TO_USE.md; stage fixes: draft final BOM not progress, released-not-started production, Final BOM before Cutting in current stage, garment-only production status, dyeing Complete from Processing |
| 19.0.2.0.0 | 2026-09-16 | Masters of the client's second document: wastage rules per process/vendor/date, fabric qualities, defects, carton types, styles, seasons, brands, process types, per-item wastage % |
| 19.0.3.0.0 | 2026-09-16 | All 84 points of *Detail Garmnets Development Project.docx*: yarn packaging/bag register/allocation/return, fabric roll register, cutting marker and cut pieces, embroidery & printing stage, packing & export documents, rejected-goods decisions, tracking / wastage / vendor-performance analysis, 13 roles, audit trail, per-stage menus and locations |
| 19.0.3.1.0 | 2026-09-17 | Wastage Analysis reads the rule the plan really used (stored per document); yarn RFQ expects the yarn on the **deadline**, not the order date, so Vendor Performance is right; demonstration guide |
| 19.0.3.2.0 | 2026-09-17 | ORM hygiene after the first Odoo.sh testing build: compute methods split so none feeds both stored and screen-only fields (embroidery, packing, cutting plans); duplicate field labels renamed; `tools/scan_registry.py` added to check both before a release |
| 19.0.3.3.0 | 2026-09-17 | Demo data wizard: a product that already uses a demo reference is repaired instead of trusted (this crashed the load on the Odoo.sh testing build with *Expected singleton: garment.plan()*), an unusable one is named in a clear message, and a demo order without a plan now says which products are not garments |
| 19.0.3.4.0 | 2026-09-17 | An order whose delivery date has already passed can be confirmed: the order project's end date is never set before its start date (project's own constraint `date >= date_start` refused the confirmation with *The project's start date must be before its end date*) |
| 19.0.3.27.0 | 2026-10-06 | Answers to the client's 17-point process questionnaire. Three were real gaps, each reproduced on a demo database first: **a yarn return could carry any yarn at all** (points 5 and 17) — choosing the allocation now fills in the yarn it issued with the balance still out, the field is restricted to that list, and anything else is refused by name on confirm and again on the transfer, as is more than is still out at the knitter; only confirmed and received returns count against that balance, so an abandoned draft cannot block a real return. **A receipt whose garment inspection failed could be validated straight into stock** (points 2 and 4) — now blocked, with a Quality Manager override. **Generate Bag Register ran for yarn sitting on a failed inspection** (point 3) — blocked the same way. `tools/build_questionnaire_answers.py` writes the answered document, every point with steps and a worked example, labelled NEW / IN PLACE / NEEDS YOUR RULE. Points 10, 11, 12 and 14 are deliberately left open: they are one decision (top up the existing plan, or open a new one) that changes costing and traceability and is the factory's to make |
| 19.0.3.26.0 | 2026-09-19 | Apps Store listing: module renamed to **Garment Manufacturing ERP: Yarn, Knitting, Dyeing, Cutting & Export Planning** (the technical name `dotbd_garment_planning` is unchanged), summary and description rewritten around the terms buyers actually search, `price` 699.00 USD / `currency` / `support` / `images` keys added so the store shows the price and the banner. Store page gains a plain-language flow diagram of the eight stages, a market-positioning section comparing the module against the categories of alternative (no vendor is named), the price and the publisher. Odoo's manifest has **no keywords field** — `_DEFAULT_MANIFEST` in `odoo/modules/module.py` has none and the store indexes name, summary and description, so the search terms live there |
| 19.0.3.25.0 | 2026-09-19 | Dashboard filters for customer, style, season, manager and stage are **type-to-find** fields instead of plain dropdowns, so a long customer list no longer has to be scrolled; *All* stays at the top of every list to clear the filter. Reuses Odoo's own `AutoComplete` (`@web/core/autocomplete/autocomplete`, the component behind many2one fields), so keyboard navigation, debouncing and dropdown positioning are the upstream ones. The four short fixed-choice fields (date basis, quick range, status, compare by) stay as dropdowns. Browser test types into the customer field and asserts only matching customers are offered |
| 19.0.3.24.0 | 2026-09-18 | The dashboard sidebar now **hides and shows** (button in the header, remembered per browser), and while it is open **Odoo's own menu row is hidden** — the sidebar lists the same screens and the menu → submenu row was what users found hard. Hiding the sidebar restores the menu row, so no state leaves the user without navigation; the app switcher, brand and systray are untouched. Needs `!important` (the element carries Bootstrap's `d-flex`, itself `!important`) and a `resize` dispatch, because the navbar only refits its menus on resize (`navbar.js:48`) and otherwise the last entry overlaps the systray. Both caught by the browser test before release |
| 19.0.3.23.0 | 2026-09-18 | Dashboard **sidebar navigation**: every screen the user may open, grouped by stage category, with a type-to-find search box (Enter opens the first match). Built from the web client's own menu tree (`menu` service → `getMenuAsTree`, `selectMenu`), so it lists exactly what that role is allowed to see (`ir_ui_menu.py` `_filter_visible_menus`) and can never drift from the menus. Answers the complaint that Odoo's menu → submenu structure is slow to learn. Browser test `TestUi.test_dashboard_sidebar_navigation` types in the search and clicks through to a screen |
| 19.0.3.22.0 | 2026-09-18 | Dashboard **Order status board**: every order with the same 8-stage status pills as its own stage strip, one row each, in a dedicated section under the KPI cards (scroll-capped, sticky header). Its columns are `current_stage`'s own selection minus the terminal *Delivered*, so a stage can never be named differently here than elsewhere, and the labels stay translated. Visual redesign across every screen (dashboard, lists, forms, kanban) to a monochromatic indigo + glassmorphic (frosted-glass) design instead of the stock Odoo look, through the `gp-garment-list`/`gp-garment-form`/`gp-garment-kanban` classes — **also added to Quality Checks, Time & Action and T&A Template**, the three standalone screens built on `quality.check`/`project.task` that the earlier restyle pass had missed. Both colour schemes checked in a real browser on 9 orders across 8 stages |
| 19.0.3.21.0 | 2026-09-18 | Dark and light colour schemes: every dashboard colour is a token, `dashboard.dark.scss` in `web.assets_web_dark` redefines them with the Enterprise dark palette, and the charts take their label, tick and grid colours from those tokens. Checked in a real browser in both schemes |
| 19.0.3.20.0 | 2026-09-18 | Finished the management dashboard work: the estimated margin now says when the products carry no cost (it was repeating the order value as profit), demonstration guide Step 28 walks the dashboard click by click, evidence and limitations recorded in CHATGPT_TODO.md |
| 19.0.3.19.0 | 2026-09-18 | Management dashboard (OWL client action with KPI cards, bar / line / doughnut / histogram / scatter charts, filters and grouping, drill-downs), management summary PDF, graph and pivot views plus date filters on the analysis reports, restyled garment screens |
| 19.0.3.18.0 | 2026-09-18 | Purchases now cover what the BOMs ask: the yarn order takes the knitting BOM's own rounding into account, and the knitting order is the sum of each dyeing lot's demand. Resupply transfers to a subcontractor were short by 0.01 kg and could never be fully reserved |
| 19.0.3.17.0 | 2026-09-18 | **Estimate Weights** on the packing plan: type *Weight per Garment (kg)* once and every unweighed carton is filled (pieces × weight); cartons already weighed on the scale are never overwritten. Net KG per carton was being misread as the shipment weight during a rehearsal |
| 19.0.3.16.0 | 2026-09-17 | **Inspections** smart button on the manufacturing order (its checks as a list with ✓ / ✗, not a dialog chain); *Garment Orders* filter and group by order / transfer added to the Quality app's own list; the setup now **archives duplicate checkpoints** — a client database had the nine control points three times, from an install whose operation types had been replaced |
| 19.0.3.15.0 | 2026-09-17 | **Quality Checks** screen for the garment orders (Garments → Quality): one list with ✓ / ✗ on every row and **Actions → Pass selected checks** for a whole order at once, instead of one dialog per inspection. The bulk action passes them one by one because `quality_mrp_workorder` makes `do_pass()` singleton-only |
| 19.0.3.14.0 | 2026-09-17 | Work Orders menu **grouped by manufacturing order**, so the four steps (Cutting, Sewing, Quality Check, Packing) of one garment are read together; the Garment Plan column is shown on the manufacturing order list |
| 19.0.3.13.0 | 2026-09-17 | Manufacturing orders are **grouped by Garment Plan** in the Garments menu, with a *Garment Plan* column and search filter, so one order's six MOs are findable among all of them |
| 19.0.3.12.0 | 2026-09-17 | **Garments → Production** now lists **Manufacturing Orders** and **Work Orders** of garment plans, not only Final BOMs (they were reachable only from the plan's smart button) |
| 19.0.3.11.0 | 2026-09-17 | Embroidery / printing: **Receive All** button (received = sent − rejected, with the date) and an on-screen hint that *Received + Rejected must equal Sent*, because users typed Sent and Rejected and left Received at zero |
| 19.0.3.10.0 | 2026-09-17 | Embroidery / printing lines show their **Order Line**, so a line added by hand can be completed (the colour and size are read from it); an empty table tells the user to press *Add Colours & Sizes* |
| 19.0.3.9.0 | 2026-09-17 | **Reopen Plan** on a closed or cancelled garment plan (managers only), refused when the sales order is cancelled or the order already has an open plan |
| 19.0.3.8.0 | 2026-09-17 | The **Garment Plan list was empty** on a new Embroidery / Printing, Packing, Yarn Allocation or Yarn Return document: the field filters by company while the company was taken from that same field. The company is now a real field defaulting to the user's company and following the plan once chosen |
| 19.0.3.7.0 | 2026-09-17 | Cutting marker: **Size Ratio** column in the list ("no size ratio yet" when empty), the ratio line is labelled *Pieces of this Size*, and the ratio table is *Size Ratio of One Layer* |
| 19.0.3.6.0 | 2026-09-17 | Cutting markers open their **own form** (the size ratio cannot be typed in a list row, so markers were saved cutting 0 pieces) and warn in orange while the ratio is missing; the demonstration's cutting figures corrected so the reconciliation balances (opening fabric 6.40 → remaining 1.60, issue variance 0.00) |
| 19.0.3.5.0 | 2026-09-17 | Install activates the **lb** and **oz** units (Odoo ships them archived, so users created an unrelated unit called "lb" that converted to nothing); a yarn packaging unit that is not a weight is now refused with a clear message; **✓ / ✗ buttons on every roll row** so inspection is one click, and the dyeing gate message says exactly which tab and button to use |

## 5. Acceptance test script (by role)

| # | Role | Action | Expected |
|---|---|---|---|
| 1 | Salesperson | Confirm a sales order for a garment in 2 colours × 3 sizes | Garment Plan, 6 draft production orders, order project with 13 dated activities, analytic account |
| 2 | Planner | Plan → Generate Stage Plans | Dyeing, yarn & fabric, cutting plans and final BOM with the expected kg |
| 3 | Planner / Manager | Yarn plan: Check Stock → Submit → Approve | RFQ per vendor, referencing plan and order; project on the RFQ |
| 4 | Purchase | Confirm and receive the yarn | Yarn plan *Yarn Received*; stage strip Yarn = Completed |
| 5 | Planner | Subcontract knitting: Start Knitting → confirm PO → validate yarn transfer → receive grey | Sent/received/balance correct; subcontract order and transfers carry the plan and project |
| 6 | Manager | Dyeing: dye mill, lab dips, Approve, Create Dye-Mill Order → confirm → send → receive part, enter rejection | Shortage, wastage, delay; Dye-Mill Vendors report |
| 7 | User | T&A: enter actual dates late on one activity | Delay days; next day a T&A Delay activity |
| 8 | Manager | Final BOM: Generate → Compute Cost → Submit → Approve → Release | Production orders confirmed with components and cartons; cost structure |
| 9 | User / Planner | Cutting: Approve, record cut and rejects, Complete, Post, Reconcile | Consumption on production orders, scrap for rejects, remaining fabric |
| 10 | Production | Produce one colour/size partly | Finished goods stock; plan Production = In Progress |
| 11 | Stock user | Deliver more than produced | Blocked; Delivery Override user can validate |
| 12 | Costing | Plan → Profitability; print BOM Cost and Order Status PDFs | Revenue and costs of the order; PDFs correct |
| 13 | Manager | Re-plan the order | Revision 1, documents moved, old plan Superseded |

## 6. Handover checklist

- [ ] Source code delivered (repository / zip) with `tests/`, `tools/build_import_templates.py`
- [ ] Module installed on staging and production; tests green on Odoo.sh build
- [ ] Settings filled; master data imported; vendor prices and work-centre costs entered
- [ ] Users created with roles (User Guide §1)
- [ ] Acceptance script §5 run and signed by the partner
- [ ] Training session for the partner team (User Guide as agenda)
- [ ] Open client questions from 03 answered or recorded as change requests

## 7. Known limits (by design, see 06)

- Knit fabrics in kg; woven fabrics in metres are not planned (03 G-18).
- Sewing, embroidery, printing are in-house work orders; subcontracted CMT and bundle tracking are change requests (G-04).
- One analytic account per export order; extra analytic dimensions (country, style) are configuration later (G-15).
- Loss percentages and T&A offsets start at 0 / sample values until the client's formula sheet is signed (G-01, G-02).
- Lot tracking of dyed fabric is a product setting the client can switch on; the planning flow does not require it.
