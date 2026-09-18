# 03 — Requirement Gap Audit & Client Questions

Produced with the `requirements-gap-auditor` skill against
[01_CLIENT_REQUIREMENT_FLOW.md](01_CLIENT_REQUIREMENT_FLOW.md). Findings are
labelled **Absent** (not in spec), **Weak** (mentioned, not specified),
**Inconsistent** (spec contradicts itself) or **Deferred** (fine to decide later).

## Summary

The spec is strong on *what documents* and *what fields*; it is thin on
**formulas, process losses, who approves, what happens to leftovers,
change management and non-functional needs**. None of the gaps block a
quotation, but G-01, G-02, G-03, G-04 and G-12 change effort and must be
answered in the discovery workshop (Phase 0). The quotation states its
assumptions for each.

## Findings

| # | Type | Finding | Evidence | Impact | Assumption used in quote |
|---|---|---|---|---|---|
| G-01 | Inconsistent | Yarn KG/DZN = 2.50 (§7, §17) equals 0.21 kg/pc, but size-wise consumption is 0.35–0.46 kg/pc (§24) = 4.2–5.5 kg/dz. Both cannot be the same fabric basis. | §7, §17, §24 | Wrong yarn purchases | KG/DZN is entered by user; loss chain configurable; both methods supported |
| G-02 | Weak | "Yield/wastage formula configurable" but no formula; knitting, dyeing and cutting losses are not chained back to yarn | §7, §9 | Core calculation | Gross-up: need ÷ (1 − loss%) per stage, configurable |
| G-03 | Absent | Plan granularity: one plan per SO? multi-style SO? yarn bought for several SOs together? | §5 | Data model | One plan per SO, many styles/lines inside |
| G-04 | Absent | Sewing, embroidery, printing, washing: in-house or subcontracted (CMT)? Cut-panel stock between cutting and sewing? | §13, §33 | Stock flow | In-house as MO work orders; subcontracted ops = change request |
| G-05 | Absent | Excess pcs, rejected pcs, B-grade, remaining fabric — returned to stock, sold, scrapped? | §25, §26 | Stock/valuation | Excess → FG stock; rejects scrapped; remaining fabric back to stock |
| G-06 | Weak | Labour & overhead cost source: work-centre hourly cost, piece rate, or CM per dozen? | §30, §31 | Cost report | Work-centre hourly cost + fixed "other cost per dozen" |
| G-07 | Absent | Packing: solid vs assorted (ratio) cartons, packing list, carton marks; export documents | §27, §42 | Final BOM, delivery | Solid packing, carton = ⌈qty ÷ pcs per carton⌉; export docs out of scope |
| G-08 | Weak | Approvers per stage; editable fields after approval; buyer amendments (qty/colour change after planning) | §37 | Workflow | 2 roles (Planner, Planning Manager); amendments via "Revise" creating a new revision |
| G-09 | Inconsistent | "Manufactured Quantity ≤ Available Production Quantity" | §34 | Delivery guard | Read as: delivered qty ≤ produced qty per SO line |
| G-10 | Absent | T&A back-scheduling from ex-factory date; buyer-specific templates; delay alerts | §14 | T&A | Forward + backward scheduling; templates; daily delay activity |
| G-11 | Absent | Lab dip approval by buyer, fabric inspection (4-point), AQL final inspection — records or task status only? | §19, §33 | Quality | Lab dip register; standard quality points on receipts and final check; 4-point/AQL worksheets optional |
| G-12 | Absent | Deployment & edition (Odoo Online cannot run custom modules), users, companies/warehouses, sales vs company currency, country localisation, language | — | Feasibility | Odoo 19 Enterprise on Odoo.sh or on-premise; 1 company, 1 warehouse; English |
| G-13 | Absent | Data migration: products, variants, BOMs, open orders, opening stock | — | Effort | Import templates provided; client loads data (migration optional item) |
| G-14 | Absent | Report format: screen, PDF, Excel? Dashboards? | §36 | Effort | Screen (list/pivot/graph) + PDF for 8 reports; Excel via standard export |
| G-15 | Deferred | One analytic account per SO vs multi-dimension plan | §42 | Accounting | One account per export SO under plan "Export Orders"; extra dimensions later |
| G-16 | Absent | Yarn lot, dye lot / shade tracking (shade variation across dye lots affects cutting) | — | Traceability | Lot tracking on dyed fabric enabled (standard) |
| G-17 | Weak | "Unless specifically authorised" — who, and what does re-planning do to POs/MOs already created? | §4 | Controls | Planning Manager only; existing docs kept, new revision linked |
| G-18 | Absent | Knit only, or woven too (fabric in metres, GSM/width)? Yarn UoM kg vs lbs? | §6 | Scope | Knit fabrics in kg; yarn in kg |
| G-19 | Inconsistent | Cutting example: cut 1,020 = good 1,000 + excess 20, yet 5 rejected on top (would need 1,025 cut) | §25 | Cutting maths | good = cut − rejected; excess = good − required |

## Assumptions (stated in the quotation)

A1 Knit garments; fabric in kg. A2 Odoo 19 Enterprise on Odoo.sh or on-premise.
A3 One plan per SO. A4 English UI. A5 One company, one warehouse.
A6 Sewing/finishing in-house as MO work orders. A7 Reports on screen + PDF.
A8 Client prepares master data in our import templates.
A9 Two approval roles. A10 Solid carton packing.
A11 The partner's company coordinates the end client: answers within 2 working days, master data in week 1, UAT.
A12 4-week build: scope frozen at end of week 1. A13 International module; client-country localisation is configuration.

## Constraints

- Odoo Online (SaaS) **cannot** install custom modules → Odoo.sh or on-premise is mandatory.
- Client uses **Odoo 19 Enterprise** (confirmed 2026-09-14): Gantt, Quality, cost analysis and shop floor are available.
- Standard BOM lines scale linearly with quantity; fixed/per-order/rounded quantities need custom handling at MO release.

## Open questions for the client (go into the client document)

1. Edition confirmed: **Odoo 19 Enterprise**. Is it already running? Hosting on Odoo.sh or own server (Odoo Online cannot run custom modules)? How many users?
2. One garment plan per Sales Order — or do you plan by style, or combine several orders for yarn buying?
3. Please share your real yarn calculation: does KG/DZN refer to yarn, grey fabric or dyed fabric? What loss % do you use for knitting, dyeing, cutting?
4. Is knitting in-house, outsourced or both? Is sewing/embroidery/printing/washing in-house or outsourced?
5. Do you need to track cut panels / bundles between cutting and sewing?
6. What happens to excess pieces, rejected pieces, and leftover fabric?
7. How do you cost labour: per hour, piece rate, or CM per dozen? Which overheads?
8. Packing: solid or assorted cartons? Do you need a packing list from the system?
9. Who prepares and who approves each stage? What may change after approval?
10. How are buyer changes (qty, colour, size, date) handled after planning starts?
11. Should T&A be planned backwards from the shipment date?
12. Do you need inspection records (fabric 4-point, AQL) or only task status?
13. Do you track dye lots / shades?
14. Reports: on screen and PDF enough, or formatted Excel?
15. One analytic account per export order enough, or also by customer/country/style?
16. Currencies: which sales currency (e.g. USD) and which company/purchase currency? Which country localisation (chart of accounts, taxes)?
17. Existing data to migrate (products, BOMs, open orders, stock)?
18. Knit only, or woven fabrics (metres) as well?

## Recommended next skill

`requirements-interrogator` in the Phase 0 workshop to close G-01…G-18, then
`requirements-traceability-starter` to lock the ID set before build.
