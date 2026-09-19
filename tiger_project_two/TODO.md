# TODO — `dotbd_metal_trade`

Status legend: [x] done and tested · [ ] open. Update with every change.
Test command and environment: see CLAUDE.md. Current: v19.0.1.3.1, 72 tests, 0 failed (2026-09-16); walkthrough 80 checks OK.

## Phase 0 — Analysis
- [x] Odoo 19 EE module list classified (`tools/module_inventory.py` → 02)
- [x] Requirements with IDs and fit-gap (01)
- [x] Architecture decisions AD-1…AD-11 (03)
- [x] CLAUDE.md, PLANNING.md, skill

## Phase 1 — Pieces/coils + kg (QTY)
- [x] Product count unit + nominal kg; Coil/Piece UoM data
- [x] SO line / PO line count, kg pre-fill (onchange)
- [x] Count on stock moves and move lines, default spread at validation, backorder split
- [x] Count on invoice lines and invoice PDF
- [x] Stock in Weight and Count report (SQL view, `_depends` flush) + count on quants and lots
- [x] Count adjustments (count without weight)

## Phase 2 — Processing order (PRC)
- [x] Model, views, sequence
- [x] Consume/output moves, valuation hook `_get_value_from_production`, LC lot carry-over
- [x] Tests: kg, count, value conservation, finish input, not enough stock

## Phase 3 — LC
- [x] LC model, views, states
- [x] PO link, receipt lot named after LC (also on second receipt)
- [x] Landed cost link + "Add LC Costs" button
- [x] Profit & Stock tab (purchase, received, cut, wastage, sold, returned, revenue, COGS, profit, stock), list, search

## Phase 4 — Sales & invoice screens
- [x] Stock hint per line (warehouse) and LC hint
- [x] Previous due / overdue / advance on SO and invoice; invoice PDF block + company setting
- [x] Customer invoices smart button; *Due Later* invoice filter
- [x] List columns + filters (customer due, delivery, backorder, returns, to invoice, paid / partial / not paid)
- [x] Customer search by phone / email / reference (SO and invoices)
- [x] Match Order to Delivered

## Phase 5 — Delivery sourcing (DLV)
- [x] Wizard transfer mode (delivery re-reserved when the transfer is validated)
- [x] Wizard direct mode (new delivery in other warehouse, same sales order)
- [x] Shortage banner + stock hint on delivery lines

## Phase 6 — Returns (RET)
- [x] Adjust state on return pickings, count on return moves
- [x] Wizard exchange / credit (draft credit note) / no change
- [x] Banner + button + smart button on SO

## Phase 7 — Kiosks (KSK)
- [x] Sales kiosk
- [x] Inventory kiosk
- [x] Browser tests (both kiosks render)

## Phase 8 — Handover
- [x] Demo data wizard (Settings and Metal Trade → Configuration): full showcase — 3 warehouses, 8 products, 4 LCs,
      3 cuttings, dues, 10 sales orders in every state; loaded in DB `tiger2_showcase` (guide Appendix D)
- [x] HOW_TO_USE.md Parts 0–14 + checklist + troubleshooting, verified by `tools/walkthrough.py` (70 checks, last run in `tools/walkthrough_last_run.txt`)
- [x] static/description index.html + icon + banner
- [x] Fresh install + full test run green (39 tests)
- [x] Demo server 127.0.0.1:8182: `tiger2_demo` (clean) and `tiger2_walk` (finished story)
- [ ] User acceptance test by the user following HOW_TO_USE on `tiger2_demo`
- [ ] Apps Store packaging (price, screenshots for the listing if the store requires them, dbsl_store branch 19.0)

## Phase 9 — Client feedback 2026-09-16
- [x] Printed documents: coils / pieces on quotation, pro-forma, invoice, delivery slip, picking operations, RFQ, PO; LC on purchase documents
- [x] Previous unpaid invoice numbers, previous due, total due on quotation / pro-forma / invoice PDF
- [x] Same product as mother coil, coil and piece (forms per product, form per line, no merge of coil/piece moves)
- [x] On hand / free / incoming / outgoing / forecast per form: Stock report, Coil & Piece Stock report, product smart button, Locations, Moves History, Moves Analysis
- [x] Letters of Credit app on the home screen
- [x] Access right per feature, on for all users by default, settings page (new-user access, grant all)
- [x] Keep agreed price when Match Order to Delivered / credit reduce a line
- [x] Demo data with multi-form products; guide rewritten and verified (80 checks)
- [x] Fixed: **Coils & Pieces** smart button crashed on a product *variant* (the variant form inherits the template form, `_inherits` shares fields not methods); regression test scans view buttons
- [x] Cutting wastage: scrap document / sellable scrap product / into the output cost, per order + default in Settings (AD-3)
- [x] Multi-company and branch support (AD-14): strict per-company stock, branch-aware LC, `_check_company_auto`, 6 tests
- [x] Duplicate field labels removed (`metal.lc`, `stock.picking`)
- [x] **Factory** app for the cutting floor: own home-screen menu (Coil Processing right), Cutting kanban grouped by state, Coil & Piece Stock

## Later / client questions
- [ ] Store/Field of the old opening data: warehouses or locations? (PLANNING open question 1)
- [ ] Bulk-link existing opening lots (`<LC> / Store / n`) to LC records
- [ ] Landed cost end-to-end check on the client's real accounting setup
