# Demonstration screenshots

Real captures from the from-scratch order (GP/2026/0001, ABC Company, 600 polo shirts) built by
`tools/demo_from_scratch.py`, taken in a headless browser against `garment_live`. Not mock-ups.
The browser's colour scheme was Enterprise dark mode, so these also double as proof the
dark-theme fix (19.0.3.21.0) reads cleanly everywhere.

**These are used by `../index.html`** — a plain-language, screen-by-screen tour of the whole
module, built from the `_marked` versions and the PDF captures below, with `../banner.png` as its
header image. Open `client_delivery/index.html` in a browser to see them in context.

## 00–11 — the demonstration flow

Follow the Demonstration Guide step by step. Two files each:
- `NN_name.png` — the plain screen
- `NN_name_marked.png` — the same screen with numbered red callouts and a legend strip at the
  bottom, matching what that guide step tells the user to click or read

| # | File | Guide step |
|---|---|---|
| 00 | dashboard | Step 28 — management dashboard |
| 01 | sales_order | Step 15 — buyer's order |
| 02 | garment_plan | Step 16 — plan and stage strip |
| 03 | yarn_fabric_plan | Step 17–19 — yarn, knitting, rolls |
| 04 | dyeing_plan | Step 20 — dyeing |
| 05 | final_bom | Step 21 — cost |
| 06 | cutting_plan | Step 22 — cutting reconciliation |
| 07 | embroidery_plan | Step 23 — embroidery |
| 08 | manufacturing_order | Step 24 — production |
| 09 | packing_plan | Step 25 — packing |
| 10 | delivery | Step 26 — delivery |
| 11 | invoice | Step 26 — invoice |

## 12–50 — every other screen in the module

The rest of the module's menus: reports, masters/configuration, and the sub-registers (yarn
bags, fabric rolls, quality checks, T&A…) that the 12-step guide doesn't visit on its own. Every
one now has a `_marked` version too — two callouts each, in plain language, pointing at the
title and at the part of the screen that matters.

| # | File | What it is |
|---|---|---|
| 12 | tracking_report | Production Tracking (cross-stage status list) |
| 13 | vendor_performance | Vendor Performance report |
| 14 | wastage_report | Wastage report |
| 15 | accessory_rules | Configuration: Accessory Rules |
| 16 | fabric_types | Configuration: Fabric Types |
| 17 | lab_dip | Configuration: Lab Dips |
| 18 | loss_formulas | Configuration: Loss Formulas |
| 19 | size_consumption | Configuration: Size Consumption |
| 20 | yarn_composition | Configuration: Yarn Composition |
| 21 | cutting_report | Cutting report |
| 22 | demo_wizard | Load Demo Data wizard |
| 23 | dyeing_report | Dyeing report |
| 24 | embroidery_report | Embroidery report |
| 25 | yarn_requirement_report | Yarn Requirement report |
| 26 | bom_cost | BOM Cost report |
| 27 | brands | Masters: Brands |
| 28 | carton_types | Masters: Carton Types |
| 29 | defects | Masters: Defects |
| 30 | fabric_quality | Masters: Fabric Quality |
| 31 | process_types | Masters: Process Types |
| 32 | seasons | Masters: Seasons |
| 33 | styles | Masters: Styles |
| 34 | wastage_rules | Masters: Wastage Rules |
| 35 | packing_cartons | Packing Cartons register |
| 36 | order_status_board | Order Status board (kanban) |
| 37 | quality_checks | Quality Checks list |
| 40 | rejections | Rejections register |
| 41 | fabric_rolls | Fabric Rolls register |
| 42 | yarn_allocation | Yarn Allocation |
| 43 | yarn_bags | Yarn Bags register |
| 44 | yarn_packaging | Yarn Packaging |
| 45 | yarn_return | Yarn Return |
| 46 | tna | T&A (Time & Action) tasks |
| 47 | tna_template | T&A Templates |
| 48 | config_settings | Settings → Garments |
| 49 | productions | Manufacturing Orders (garment-linked) |
| 50 | workorders | Work Orders (garment-linked) |

Numbers 38 and 39 are intentionally not used (see below).

Not captured: **Pass selected checks** / **Fail selected checks** — these are bulk actions
bound to a selection on the Quality Checks list (`ir.actions.server`, `binding_view_types=list`
in `garment_quality_views.xml`), not standalone screens. Opened directly with no selected
records they raise `'NoneType' object has no attribute 'filtered'`, which is expected — Odoo
never calls them that way in the UI — and isn't a defect to fix.

## 51–58 — the PDF reports

First page of each report, rendered for real (a running server, logged in as admin, fetched
from `/report/pdf/<report>/<id>`) and converted to PNG with `pdftoppm`. No callouts — these are
dense tables, better read as-is.

| # | File | Report |
|---|---|---|
| 51 | pdf_garment_plan | Garment Plan PDF |
| 52 | pdf_time_and_action | Time & Action PDF |
| 53 | pdf_fabric_planning | Fabric Planning PDF |
| 54 | pdf_dyeing | Dyeing PDF |
| 55 | pdf_cutting | Cutting PDF |
| 56 | pdf_bom_cost | BOM Cost PDF |
| 57 | pdf_packing_list | Export Packing List PDF |
| 58 | pdf_management_overview | Management Overview PDF |

## 59–62 — standard Odoo apps the demonstration also touches

Proof that Manufacturing, Quality and Inventory are the same standard Odoo screens as any other
install — nothing here is a private substitute. Each has a `_marked` version.

| # | File | What it is |
|---|---|---|
| 59 | inventory_overview | Inventory Overview (Receipts, Transfers, Deliveries, Manufacturing) |
| 60 | manufacturing_overview | Manufacturing Overview |
| 61 | quality_overview | Quality Overview |
| 62 | product_polo_shirt | The garment's own product record (Polo Shirt PS-100) |

## Regenerating

**App screens (00–50, 59–62):** a temporary `HttpCase` test (`browser_js` + Odoo's own
pre-failure auto-screenshot, wrapped in `try/except AssertionError: pass` per URL) against
`garment_live`, using `/odoo/action-dotbd_garment_planning.<action_xmlid>` for the module's own
models and `/odoo/<path>` for standard ones (`/odoo/inventory`, `/odoo/product.template/<id>`,
`sale.order`, `stock.picking`, …). Then `python3 tools/annotate_screens.py` redraws every
`_marked` callout from its `MARKS` dict.

**PDF pages (51–58):** start the server standalone (not `--stop-after-init`), log in with a
`csrf_token` + `/web/login` POST via curl to get a session cookie, fetch
`/report/pdf/<module>.<report_xmlid>/<res_id>` with that cookie, then
`pdftoppm -png -r 150 -f 1 -l 1 <file>.pdf <name>` for the first page.

**Banner:** `python3 tools/make_banner.py` writes `../banner.png`.
