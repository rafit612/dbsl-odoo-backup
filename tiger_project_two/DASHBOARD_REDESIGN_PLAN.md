# Metal Dashboard redesign — plan (2026-09-27)

Goal: the current Metal Dashboard (module `dotbd_metal_trade`, app "Metal Dashboard") works but is not user friendly.
Redesign the page with the reference photo's calm financial-dashboard layout, rounded cards and coral accents, and use the reference video
(glowing network, drawn lines, count-ups, staggered entrance, drill-down), using **our own data only**.

Status is tracked in the checklist at the bottom. Whoever continues: read this file, then the four dashboard files.

## Files (only these change)

| File | Role |
|---|---|
| `addons/dotbd_metal_trade/models/metal_dashboard.py` | server data (`bootstrap`, `suggest`, `get_data`, `open_records`); add data, never remove keys |
| `addons/dotbd_metal_trade/static/src/dashboard/metal_dashboard.js` | OWL component `MetalDashboard` (+ `MtdChart`, `MtdPicker`) |
| `addons/dotbd_metal_trade/static/src/dashboard/metal_dashboard.xml` | OWL templates |
| `addons/dotbd_metal_trade/static/src/dashboard/metal_dashboard.scss` | styles |
| `addons/dotbd_metal_trade/tests/test_dashboard.py` | keep green; extend the browser test for new parts |

Do not touch other files. No new Python dependency, no CDN, no external JS/CSS library (Chart.js is already available
through `loadBundle("web.chartjs_lib")`, Chart.js 4.4.5). Everything else hand-written.

## Data we have (from `get_data`, keep it)

- `kpis`: revenue, sold_kg, orders, delivered_kg, delivered_count, stock_kg, stock_count, stock_value (managers),
  lc_running, lc_expiring, lc_profit, lc_stock_kg, lc_cost_pending, cuttings, cut_kg, wastage_kg, wastage_pct,
  cuttings_waiting, short_kg, short_events, demand_count, demand_kg, demand_open, alerts_low, lorries_on_site,
  weighed_kg.
- `charts`: sales_month [{label, revenue, kg, delivered}], stock_form [{label, kg, count}], stock_warehouse,
  top_products, lc_profit [{id, label, profit, stock}], cutting_week, short_products, weighbridge_day.
- `lists`: lcs [{id, name, vendor, state, state_label, amount, currency, received, sold, stock, sold_pct, profit,
  margin, cost_pending, expiry, days_left, progress}], shipments, lorries, alerts, cuttings, customers.
- `analysis`: {group_by, rows [{key, label, orders, sold_kg, revenue, delivered_kg, short_kg}]}.
- `can`: which sections the user may see (sales, stock, value, lc, factory, demand, weighbridge). Respect it.

New server data needed (add, do not change existing keys):
- `lc_network(lc_id)`: for the drill-down panel — the LC and its shipments (name, code, state, amount, received kg),
  and per shipment its products (name, kg received, kg in stock) and cost state. Read with `_read_group` / existing
  fields; respect `_check()` and LC rights. Also `previous_period` figures for the "vs last period" chips
  (same KPIs for the period of the same length just before `date_from`), computed with the existing helpers.

## Layout (adapt the photo to metal-trade data)

Two-column app frame inside the Odoo action (Odoo's own top bar stays):

1. **Left rail (sticky, 220 px)**: section links with icons that scroll to sections — Overview, Sales, Stock,
   Letters of Credit, Factory, Demand, Operations, Analysis — plus the active-filter chips count; collapses to icons
   under 1200 px, becomes a top pill bar on phones.
2. **Top bar**: large search field (product / short code / customer / LC, reusing `suggest`, keyboard `/` to focus),
   period presets, Refresh, Print.
3. **Title row**: "Dashboard" + one-line subtitle, primary button (e.g. "Open Order Workspace") and an outline
   button ("Print").
4. **KPI row (4 big cards)**: first card filled coral (matching the reference's orange action accent), the others white; each card: title,
   big number, arrow button (opens records), and a chip "▲ x vs last period" / "▼". Cards: Sales revenue, Stock on hand
   (kg + coils/pieces), Running LCs (+ expiring), Demand not served. Secondary KPIs move into the sections.
5. **Row 2**: "Sales analytics" (weekly/monthly pill bars like the photo, striped bars for empty/low periods, the
   highest bar dark, a tooltip bubble on hover) — "Reminders" card (next LC expiry / lorries on site / low stock,
   with a big action button) — "Letters of Credit" list card (icon, name, expiry, `+ New` button).
6. **Row 3**: "LC network" (the video-style panel, below) — "Stock by form" as a half-donut gauge with legend
   (Completed/In progress/Pending style → Mother coil / Coil / Piece / Loose) — "Weighbridge / time" dark card with a
   live counter of lorries on site and a gradient background (like "Time Tracker").
7. **Row 4**: Factory (cutting per week + wastage %), Demand (top unserved products), Top customers (avatars with
   initials, status pills), Low stock alerts.
8. **Analysis table** at the bottom (keep: group-by, search, sort, totals).

Colours: light theme like the photo — soft gray outer canvas `#e5e5e5`, near-white cards `#faf9f8`, radius 20 px,
coral `#e1664b` for primary actions and chart emphasis, charcoal `#171717`, muted `#777777`, fine neutral borders,
striped pattern `repeating-linear-gradient(45deg, #d7d7d7 0 3px, transparent 3px 7px)`. Avoid using color alone for status.
Dark mode: same layout, cards
`--bs-tertiary-bg`, text from `--bs-*` variables (Odoo dark theme must still be readable).

## Motion (like the video)

All motion CSS/SVG/JS only, 60 fps (transform/opacity), and disabled under `@media (prefers-reduced-motion: reduce)`.

- Page entrance: cards fade-up with a 60 ms stagger (`animation-delay` via inline style index).
- Numbers count up from 0 on first load and tween from the old value on refresh (requestAnimationFrame, 800 ms,
  ease-out); format with the existing `fmt`/`money`.
- Bars grow from 0 (CSS `transform: scaleY`), gauge arc sweeps (SVG `stroke-dashoffset`).
- **LC network panel** (the video's glowing graph, adapted to light cards): SVG, the selected LC as a glowing hub,
  its shipments as nodes on an arc, products as small nodes behind each shipment. Edges draw in
  (`stroke-dasharray`), small light pulses travel along edges (animated `offset-path` dots or SVG `animateMotion`),
  hub has a soft pulsing halo. Hover a node → it scales 1.08 with glow and shows a tooltip (kg, amount, state).
  Click a shipment → the graph re-centres on it and shows its products (drill-down, smooth transition), with a
  breadcrumb "LC ▸ S1" to go back. A side card slides in from the right with the node's figures and an "Open" button
  (like the video's detail panel). LC picker: the running LCs as pills above the graph.
- Chart.js charts animate in (Chart.js `animation` 700 ms), no animation on data refresh typing.
- Hover on cards: lift 2 px + shadow.

## Order Workspace and application navigation

- Redesign Order Workspace to share the dashboard's coral/neutral visual language, clarify its workflow sections, and
  keep the query builder, monitoring charts, tabs, detail panels, and mobile layout.
- Group the Metal Trade dropdown under Order Desk, Sales, Demand & Planning, and Inventory & Operations. Group LC
  navigation by operations, purchasing/costs, reporting, and configuration; group Factory by production and inventory.
- Add permission-aware dashboard launch tiles using the existing Metal Trade, LC, and Factory app icons. Add direct
  buttons for the Sales Kiosk, Inventory Kiosk, KPI Dashboard, Demand Requests, and Market Demand.

## Rules (from the project)

- Odoo 19 OWL: templates have **no JS globals** (`Math`, `Date`… not allowed in templates — compute in JS).
- `ready=` in browser tests must return a boolean (`!!(...)`).
- Keep every existing feature: filters with autocomplete, chips, drill-down `open(target)`, `openRecord`, analysis
  table, access per section, print.
- International module: English UI text, no country/currency in code.
- Icons: FontAwesome 4 classes (`fa fa-…`) exist in Odoo 19.

## Verification

```bash
cd /home/odoo-dbsl/Downloads/odoo/tiger_project_two
tools/run_tests.sh tests TestDashboard,TestDashboardUi      # dashboard tests
tools/run_tests.sh tests                                     # whole suite must stay green, no WARNING/ERROR in /tmp/t19.log
tools/run_walkthrough.sh                                     # must end WALKTHROUGH OK
```
Demo server: `http://127.0.0.1:8182`, db `tiger2_walk`, admin/admin → home screen → Metal Dashboard.

## Checklist

- [x] 1. Server: prior-period sales KPIs + permission-checked `lc_network(lc_id)`
- [x] 2. Core layout: rail, search, period controls, collapsible filters, primary KPI hierarchy, responsive styles
- [x] 3. Sales bars with hover details, reminders card, compact LC summary
- [x] 4. LC network, shipment/product drill-down, stock-by-form donut and dark live weighbridge card
- [x] 5. Existing operational sections and analysis table restyled
- [x] 6. Entrance motion, KPI count-up, chart animation, network pulse/halo, reduced-motion handling
- [ ] 7. Visual check of dark mode and print output
- [ ] 8. Run dashboard/full tests and walkthrough (not run yet)
