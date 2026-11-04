# TODO — `dotbd_metal_trade`

Status legend: [x] done and tested · [ ] open. Update with every change.
Test command and environment: see CLAUDE.md. Current: v19.0.1.9.0, 131 tests, 0 failed (2026-09-22); walkthrough 80 checks OK.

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

## Phase 10 — Client feedback 2026-09-21 (per-coil identity)
- [x] 10.1 One lot per coil: `metal.product.form.mt_track_single`, receipt "Split into coils" (one lot + real weight per coil), cutting outputs one lot per coil
- [x] 10.2 Coil picker on the sale line: choose real coils (weight, location, LC), line qty = sum of their weights, chosen coils noted on the line
- [x] 10.3 Sale order confirmation popup: pick the LC / lot per line (skippable); chosen coils are reserved on the delivery
- [x] 10.4 Delivery validation popup: which lot is going out (skippable); coil/piece count editable before validating
- [x] 10.5 Short or over delivery: "No backorder, update the sales order" on the backorder wizard; over-delivery updates the order too; draft invoice updated, posted invoice gets a credit note (less) or an extra invoice (more)
- [x] 10.6 Stock hints per **location**, not only per warehouse (quotation line, delivery line, kiosk)
- [x] 10.7 LC and purchase order linked both ways (add POs from the LC form)
- [x] 10.8 Processing order: refuse an input form the lot does not hold (caused negative Piece weight on the client's PRC/2026/0004)
- [x] 10.9 Previous due as a note line on the quotation + "Pay with previous dues" on the invoice (one payment settles the old invoices)

## Phase 11 — Client feedback 2026-09-21/22 (demand, LC costing, operations)
### Block A — sales demand (done)
- [x] 11.A1 Product short code on `default_code`: unique per company, editable, **Generate** button + category prefix
- [x] 11.A2 `metal.demand.shortage`: every unserved demand, fed by short deliveries and by the order query
- [x] 11.A3 `metal.order.query` cart: availability and shortage per **location**, four decisions (quote available /
      quote full demand / pre-order / cancel) behind one customer window (search by name or mobile, B2B/B2C, create)
- [x] 11.A4 Demand report: list, pivot, graph, filters and group-by (month, product, short code, category, customer,
      warehouse, form, reason) + Excel export through xlsxwriter
- [x] 11.A5 Leftover coil: the rest of a partly cut mother coil moves to its own form, so mother / child / leftover
      are counted separately
### Block D — market demand intelligence (Khairul, 2026-09-22)
- [x] 11.D1 `metal.demand.request`: requesting party, party type (customer / competitor / trader / agent), end
      customer, product + short code, quantity, salesperson, stock available, confidence, status, notes
- [x] 11.D2 `metal.market.demand`: requests for the same metal join one demand, so the underlying quantity is the
      real one (1,000 kg asked by three parties stays 1,000 kg) while "asked in total" keeps the echoes
- [x] 11.D3 LC planning report: per product Confirmed / Potential demand, stock, goods already coming, short of,
      suggested review (buy / watch / covered) + PDF; the final quantity stays the purchase team's call
- [x] 11.D4 KPI dashboard (*Metal Trade → KPI Dashboard*): period + category/product filter; unique market demand
      and underlying quantity as headline; requests, asked in total, unique end customers, direct vs competitor,
      linked/duplicate, unverified, unfulfilled, sales against demand; plus demand not served, delivered and low
      stock alerts. Every tile opens the records behind it

### Block B — LC & purchase (next)
- [x] 11.B1 `metal.lc.shipment` layer (partial BLs, own costs, own receipts, lot per shipment, sheet grid
      with value-share allocation); lots are settled at validation, when the shipment is known
- [x] 11.B2 Cost types as data (12 starter types, renameable) + cost lines per LC / shipment; "Put Costs in the
      Goods" builds one landed cost; split "By LC Invoice Value" follows the sheet even when the receipt value
      differs; recoverable VAT and margin never enter the goods; unbilled-line warning
- [x] 11.B3 Packing list (supplier's columns) received coil by coil: label -> the coil's own lot, real net
      weight, B/L; the last coil of a purchase order validates the receipt; a label can be used once
- [x] 11.B4 Running profit per shipment while the LC is open (cut coils inherit the shipment); margin
      settled / refund due / refund received with a verified-by check; close wizard (blocks on uncosted shipments
      and pending costs, asks to confirm an unchecked refund) + PDF reconciliation
- [x] 11.B5 (optional, **off by default**) LC charges booked in accounting (AD-23): company switch + LC journal +
      clearing / bank / cash / loan accounts; account per cost type; confirming a charge books Dr clearing (goods) /
      deposit / expense, Cr what paid it; the landed cost credits the clearing account; cancel reverses; margin
      settlement (Dr vendor, Cr deposit) and refund (Dr bank, Cr deposit) buttons on the LC.
      **Still waiting for the accountant** (margin = advance or deposit? vendor bill in Odoo?) before switching it on
### Block C — operations
- [x] 11.C1 Weighbridge ticket (`metal.weighbridge.ticket`, own feature group): gross/tare with times, net,
      charge, handler, remark, optional transfer with scale-vs-transfer difference; PDF prints "For Keeping" and
      "For Submission" side by side; menus in Inventory and Factory
- [x] 11.C2 Low-stock alerts (`metal.stock.alert`, own feature group): product or category, optional form,
      warehouse or one location (factory floor / godown), min kg and/or count, people to tell; free = on hand minus
      reserved; hourly cron warns once on the way down (message + e-mail), again only after a refill
- [x] 11.C3 Piece min/max weight on the form; sale line shows the allowed range, warns while typing and refuses
      to save; delivery / internal transfer validation refuses a weight outside min × count … max × count
- [x] 11.C4 Delivery report (`metal.delivery.report` SQL view): per warehouse, per store (source location) or
      both; kg + coils/pieces; customer returns negative; pivot / graph / list
- [x] 11.G HOW_TO_USE Parts 16-21 (short code, weight range, shipment, packing list, costs, order query, market
      demand, KPIs, LC planning, alerts, weighbridge, delivery report) on a second product + LC; walkthrough 114 checks
- [x] 11.A1 fix: the Generate Short Code button, list action and category prefix were missing from the screens
- [x] 11.R Release 2026-09-23: upgrade migration hands the 3 new feature rights to internal users; duplicate field
      labels fixed + test; client repo tigersteelltd `testeleven` pushed (19.0.1.10.0, upgrade from 19.0.1.4.1
      tested); Apps Store `dotbd_metal_coil_trade` 19.0 and 18.0 (18.0.1.10.0) pushed - 172 tests and 114 guide
      checks green on both Odoo versions

## Later / client questions
- [ ] Store/Field of the old opening data: warehouses or locations? (PLANNING open question 1)
- [ ] Bulk-link existing opening lots (`<LC> / Store / n`) to LC records
- [ ] Landed cost end-to-end check on the client's real accounting setup

- [x] KPI dashboard extension: customer/code search, grouped chart/table, detail lists, native analysis drilldowns, confirmed order KPIs and filtered PDF.
- [x] 11.C2b Low Stock Alert form redesigned (2026-09-23): numbered steps, rule sentence, status banner, field guide with examples, wrapping title; browser test
- [x] 11.E Metal Dashboard app (2026-09-23): one OWL page over the three apps - KPIs, 8 Chart.js charts, lists, grouped
      analysis, filters with autocomplete, drill-down, per-right sections; own group `group_dashboard`
- [x] 11.E2 Kanban for LC / LC Lots / Shipments / Packing Lists / Weighbridge; pivot + graph for LC, Shipments,
      Weighbridge; LC expiry calendar
- [x] 11.C1b Weighbridge in three stages (Weighed In / Weighed Out / Done); weight_in/out entered, gross/tare computed
      from the direction; migration 19.0.1.14.0 converts old tickets (tested from 19.0.1.10.0)
- [x] 11.F Client testing guide / costing workbook gaps (2026-09-23, 19.0.1.15.0): LC amendment log (`metal.lc.amendment`,
      Apply keeps old values, charge = confirmed Amendment cost); part paid outside the LC (`non_lc_value`, cash
      payments 1st..nth, adjust/short, due); Incoterm on shipment + "Covered by Incoterms" on cost types, confirm
      refused on CIF freight etc. unless "Paid on Top"; planned shipments + progress "1 / 3 received" (validated
      receipt counts); expiry banner / list / kanban + daily to-do at 30/15/7/0 days; LC exchange rate + company amount
- [x] 11.F2 Accountant's answers applied (2026-09-26, 19.0.1.16.0) - see 11.H; still open: Importer column
- [x] 11.I Variant selling price (2026-10-04, 19.0.1.18.0): `product.product.mt_variant_price` replaces the variant's Sales Price; `price_extra` is computed from it (base price shown on the variant form and list); lst_price edit on such a variant edits the variant price, never the template's; guide Part 24; 10 tests
- [x] 11.J Shipping lists (2026-10-05, 19.0.1.21.0): `metal.packing.list` is the shipping list (UI name), number = PO name + letter (T038A, T038B-T039A, letters per order), goods sent (`metal.packing.list.goods`) from the PO via `metal.shipping.wizard` (part quantities), LC chosen at the port, coils entered with auto label <list no>.NN, N.W, G.W; Validate Delivery puts the orders under the LC, makes the shipment, receives every coil (lot = label) with backorder for the rest; archive = cancel; guide Part 25; 10 tests
- [x] 11.K Vendor bill + LC / TT payments (2026-10-05): number joined without a dash, `-quality` suffix; `account.move.mt_packing_id`, Create Vendor Bill from the goods sent; `account.payment.mt_payment_kind` / `mt_rate` (booked at the typed rate via force_balance), Register Payment asks LC or TT and the rate (LC = daily rate); list totals (TT balance, due, rates, saving) read from the bill's payments; when the bill is fully paid and the goods received (last payment or the delivery) the cost goes in by itself, adding paid - receipt value as cost type PAY through the shipment's landed cost, credited to the exchange difference account; also fixed shipment.receipt_value / cost_per_kg double counting validated landed costs (Odoo 19 puts them in move.value); LC payment window (`metal.lc.payment`): one LC amount + rate shared over the posted bills of the lists under the LC, one payment per bill (kind lc, same rate, `mt_lc_id`); 15 tests. Automated stock valuation tested (stock account = paid, exchange accounts net 0).
- [x] 11.L Landed charges as vendor bills (2026-10-05): starter types C&F agent / toll / travel / token; `metal.lc.cost.line.bill_id`, Create Vendor Bill (per supplier + currency, account.move.line.mt_cost_line_id), `account.move._post` confirms the charges at the real bill amount (final-bill difference if already landed) and `shipment._mt_try_auto_landed` lands them when the goods are received (valued by lot, else a note); report `metal.landed.cost.report` (per product, LC, shipment, charge type); guide Part 26; 8 tests
- [x] 12.A Cutting on Manufacturing (2026-10-13): bridge module `dotbd_metal_trade_mrp` 19.0.1.0.0 — cutting order = MO without BoM + outputs table, several forms of one product, lot/LC kept, cost by kg incl. work-centre time, leftover, three wastage modes, Send to Machine / Cut Done, Shop Floor close posts it; one-click `metal.mrp.setup`; 03 AD-33, 04 plan, module HOW_TO_USE; 8 tests
- [x] 11.N22 Windows saved without their read-only lines (2026-11-04, 19.0.1.42.0): the browser does not send read-only fields unless force_save — the lot window lost move/product (every lot refused: the client's real cause), the other-warehouse window lost its required move (crash), the coil picker lost the chosen coils. force_save added (lot choice, source, coil picker, LC close / link, order-query customer); tests through odoo.tests.Form, which saves like the browser (fail without the fix)
- [x] 11.N21 Lot asked at delivery, client case (2026-11-04, 19.0.1.41.0): Store/OUT/00003 reserved stock without a lot, the generator then numbered only the free stock, the window was confirmed empty → error. Message now lists the lots in that store (with LC and free kg); lots found by LC number (`stock.lot._rec_names_search`); field 'Or Type the Lot / LC Number'; 2 tests; Bangla video tools/rec/video_lot_04nov.py (edge-tts bn-BD)
- [x] 11.N20 Short codes of variants (2026-11-01, 19.0.1.40.0): `product.template.mt_short_code` on the main page, Auto Generate button (initials of the name), variant `default_code` = BM06-201-4F in attribute-line order, set on new variants (`_create_variant_ids`), renamed with the base, hand-typed codes kept; `product.product.mt_code_key` (no dashes) in `name_search` and `_search_display_name` so sale, purchase and every product box find bm06201 / bm06-201; quotation form JS patch (`mt_code_match`): whole code = the variant, part = configurator preselected; Quick Quotation same; guide Part 40; 8 tests
- [x] 11.N19 PI + TT advance on the mother PO (2026-10-29, 19.0.1.39.0, Khairul's import workflow: Mother PO → PI → TT advance → LC-01/02 → shipments): `purchase.order.mt_pi_number/date/amount`, **Pay TT Advance** (account.payment `mt_purchase_id`, kind TT, own rate), advance paid / used / not used yet; a shipping list's bill takes the order's advances when posted (and an advance posted later pays open bills); shipping list and LC now count only the reconciled part of each payment (advance larger than one bill), valued at the payment's own rate; PI No. on the shipping list; guide Part 39; combined guide PDF (Metal Trade + cutting on Manufacturing / Shop Floor, Parts 27–39 marked NEW) via tools/make_guide_pdf.py; 2 tests
- [x] 11.N18 Bill To Create (2026-10-26, 19.0.1.38.0, Khairul: "Bill To Create Report (which not yet invoiced), separate and with the delivery report"): `metal.delivery.day.report.kind` delivery / to_bill; `_mt_unbilled` per order line, oldest deliveries billed first so the newest carry what is left (returns lower it, drafts count as made); delivery report gets a Bill column (Billed / Bill to create / Partly billed / No sales order / Nothing to bill / Return) and "of which bill to create" per warehouse; Bill To Create PDF = delivered kg, to-bill kg, amount at the order's net price, from the first delivery by default; invoice column shows draft invoices; menus next to the Daily Delivery Report; 2 tests
- [x] 11.N17 Daily Delivery Report (2026-10-26, 19.0.1.37.0, Khairul: "Store > Today Delivery Report - Date > Invoice No. > Product Item > Customer - Total KG"): `metal.delivery.day.report` window (dates default today, warehouses, stores, returns) → PDF with one part per warehouse (Field, Store) and its total + grand total, or the rows on screen; `metal.delivery.report` gains `sale_line_id` and `invoice_names` (posted invoices of the order line) and a Today filter; menus Inventory → Reporting and Metal Trade → Inventory & Operations; 1 test
- [x] 11.N16 Customer-wise price + cost warning (2026-10-16, 19.0.1.36.0): `metal.customer.price` (company × customer × product: last net price, date, order / invoice, the one before; mail.thread with tracking) written on sale confirm and on invoices without an order (older dates never replace newer), rebuilt from history by migration / install hook; quotation lines start at it (`_compute_price_unit`, quotations only, company switch `mt_use_customer_price`); line columns Customer's Last Price, Unit Cost (`group_see_cost`, admin only), Price Check (below cost / product price went up), red banner on the order, onchange warning, chatter note of below-cost lines and of every unit price change; invoice lines show the same; cost = chosen or reserved/delivered coils (lot valuation, else the LC shipment's landed cost per unit) else average; Quick Quotation summary (last price, product price, cost, warnings) + rate defaults to the customer price + server `price_check`; Quick Invoice shows each price with the last one and asks before invoicing below cost; Customer Prices menu (`group_customer_price`); 11 tests
- [x] 11.N15 Charges prompt + discount at payment (2026-10-14, 19.0.1.35.0): Quick Invoice asks for labour / transport / other charges before invoicing an order that has none (written to the sales order with `_mt_add_charges`, then invoiced; "Invoice without charges" skips); "Discount" column in the payment-sharing popup (`group_quick_discount`): `sale.order._mt_give_discount` adds a negative Discount line (product_discount, no tax) to the order, re-posts an unpaid invoice with it or, when part-paid, reconciles a credit note; never more than the residual; chatter on order and invoice; shows on quotation, invoice and their PDFs as a line; 3 tests
- [x] 11.N14 Quick Invoice paid history (2026-10-14): Paid column on open invoices; "Paid invoices" section (last 10 paid / in payment, total, paid, paid on, paid by, status) — invoices paid by in-process money no longer vanish; tests adjusted
- [x] 11.N13 Advance and in-payment (2026-10-14, 19.0.1.34.0): `_mt_receivable_amounts` splits recognised advance from `in_payment` (credit lines of In Process payments + payments without entry); `_mt_advance_lines`, `account.move._mt_apply_advance` (js_assign_outstanding_line, oldest first) + `action_mt_apply_advance`, `action_mt_recognise_payments` / `account.payment._mt_recognise` (accounting administrator, Odoo's Validate); Quick Invoice: advance / in payment on customer rows and figures, in-process list with Recognise, ConfirmationDialog "Use the advance?" after Invoice; advance in Quick Quotation and Quick Delivery card; order / invoice strips + PDF row. Payment methods made by themselves once per company (`res.company._mt_setup_payment_methods`, post_init_hook, migration, chart `_load`), wallets from `WALLETS_BY_COUNTRY`; 5 tests incl. browser
- [x] 11.N12 Payment methods + charges on the invoice (2026-10-14, 19.0.1.33.0): `account.journal.mt_method_kind` (cash / cheque / wallet / bank), cheque (number, date, bank) and wallet (sender mobile, name, transaction ID) details on `account.payment` and the Register Payment wizard (required per kind), Quick Invoice payment form asks them; invoice tab + PDF block "Payments received", payment receipt shows them; `metal.payment.method.setup` one click (Cheques journal + one journal per wallet name typed — no country names in code); Quick Invoice counts order-policy service lines (charges) in full on the delivered basis; charge lines read "Labour Charge — <what for>", no internal code; 5 tests. Note: `mt_payment_kind` already means LC/TT on payments — the new field is `mt_method_kind`
- [x] 11.N11 Quick Inventory Delivery list (2026-10-14): Ready first then waiting, oldest first; filter chips All / Ready / Waiting for stock / Late / Today with counts (`delivery_counts`); 1 test
- [x] 11.N10 Delivery charges, no invoice from the store (2026-10-14, 19.0.1.32.0): labour / transport / other charges typed at validation (Quick Inventory Delivery popup, "Add Charges" on the delivery form) become service lines on the sales order (`sale.order._mt_add_charges`, products CHG-LABOUR/TRANSPORT/OTHER, invoice policy order); the store's automatic invoice removed from the screen; group_delivery_charges; 2 tests + browser test updated
- [x] 11.N9 Lot / Serial Number Generator (2026-10-14, 19.0.1.31.0): `metal.lot.generator` wizard (Inventory → Adjustments): numbers for tracked stock without lot/serial (quant relabel, one lot per product × store, one serial per unit, cap 1000), demo stock for tracked products with none (inventory adjustment, one coil counted per lot), preview → apply, prefixes; group_lot_generator + Inventory Administrator to apply; guide Part 32; 4 tests
- [x] 12.D Where the cut goods go (2026-10-13, bridge 19.0.1.2.0): `mt_output_location_id` (any store of any warehouse, a line can override), `mt_sale_order_id` — outputs filled from the order's open lines; at done `_mt_serve_sale_order` reserves the cut lot on the order's delivery, or ships from the cutting warehouse with `metal.source.wizard._create_direct` when the order belongs to another warehouse; shown on the Shop Floor card; 3 tests
- [x] 12.C The floor's real jobs, ready-made (2026-10-13, bridge 19.0.1.1.0): `metal.cut.kind.step` → one work order per step (weigh on the crane scale, cut, weigh again), work centre Crane & Weighing Scale; `metal.workcenter.cost` lines per hour / per kg (labour, machine, electricity, generator, fuel, water, gas) summed into `costs_hour`, per-kg on the kg consumed, cost breakdown table on the order; `metal.cut.size` standard sizes on outputs; crates of 12 (`pieces_per_output`); coil weight on the scale with the difference to stock; setup rewritten for Mother Coil → Pieces / → Coils, Coil → Pieces, Pieces → Crate; 13 tests
- [x] 12.B Shop Floor add-on (2026-10-13): `dotbd_metal_trade_shop_floor` 19.0.1.0.0 (Enterprise, auto-install) — cutting block on the Shop Floor card (kind, lot, coil, outputs), "What came out" short form, Close Production posts the cut; lot to produce set at Send to Machine; 2 tests incl. browser on the real Shop Floor
- [x] 11.N8 Lot asked instead of Odoo's "supply a Lot/Serial Number" (2026-10-13, 19.0.1.30.0): `stock.move._mt_lines_without_lot / _mt_unlabelled_stock / _mt_supply_lots / _mt_give_lot_to_unlabelled_stock` (quant relabel, no value change, refused for lot_valuated; chatter on transfer and lot); `metal.lot.choice` also opens when reserved stock has no lot, new `lot_name` + `no_lot_qty`, Skip/Apply raise a clear message; Quick Inventory Delivery Lot choice per line (reserved / other lot / typed), required when the stock has none; 4 tests
- [x] 11.N7 Quick Inventory Delivery edits + dashboard (2026-10-13): Size editable per line, form always changeable (product forms + forms in use), changes of kg/form/count/size posted on the delivery and the sales order and written back to the order line; customer due only for administrators or salespeople with Customer Due; order data read with sudo (a seller with own-documents-only opened a colleague's delivery → AccessError); Metal Dashboard shortcuts for Quick Quotation / Quick Inventory Delivery / Quick Invoice; tools/ui_shot.py (phone / desktop screenshots)
- [x] 11.N6 Quick Inventory Delivery (2026-10-13, 19.0.1.29.0): `metal.quick.delivery` + OWL `metal_quick_delivery` (Quick Invoice look); list by customer/mobile/order/delivery number and warehouse; customer & order card; per-line From (stores with free kg incl. what the move holds; other warehouses split via metal.source.wizard `_create_direct`); Give kg + count; Validate popup with backorder / no backorder (answers backorder, SMS and coil questions); invoice via shared `metal.quick.invoice._invoice_order` with sudo (store staff need no accounting rights; PDF handed over as a token-protected attachment); Return tab: received in one step, then the existing return decision; group_quick_delivery + migration; each step needs its right (invoice: group_quick_invoice or account.group_account_invoice; other warehouse: group_source_stock, also enforced server-side); guide Part 31; 7 tests incl. browser
- [x] 11.N5 Phone layout for Quick Quotation and Quick Invoice (2026-10-12, 19.0.1.28.1): under 768px one column, the list sits under the box being typed in (not a bottom sheet: Android's keyboard covers fixed elements), lines/invoices/orders as labelled cards, Save bar fixed at the bottom (hidden while a list is open), current step only, 16px inputs, prompts as bottom sheets; checked with phone screenshots at 390x844. Demo loader: merged context after the lot question (with_context(dict) dropped skip_sms → Enterprise SMS question left the first delivery unvalidated) and answers confirm.stock.sms
- [x] 11.N4 Size + Quick Invoice to-invoice list (2026-10-12, 19.0.1.28.0): `mt_size` Char on sale.order.line → stock.move (procurement values + `_get_custom_move_fields`, own row on the delivery slip) → account.move.line (`_prepare_invoice_line`); columns on order/delivery/invoice forms; printed on quotation, pro-forma, delivery slip (move, aggregated, lot rows), picking list, invoice; Quick Quotation Size box after the location. Quick Invoice: `pending_orders` (delivered value not invoiced) on the first screen, customer rows show To invoice and list customers with delivered-not-invoiced orders; 3 tests
- [x] 11.N3 Quick Quotation variant picker (2026-10-12): one item row per product with several variants, `item_variants` grid (attribute lines, values, variants with free kg), keyboard ↑↓/←→ panel, attribute values searchable (`=ilike`); 2 tests
- [x] 11.N2 Quick Quotation: add a customer who is not in the list (2026-10-12, 19.0.1.27.1): `metal.quick.quote.create_customer` (name, mobile, address; behind group_quick_quote, made with sudo so no Contact Creation right is needed; refuses a mobile whose last ten digits match an existing customer; chatter note); "+ Add new customer" row and form in the Customers panel, keyboard Enter/Esc; guide Part 27 step 1; 2 tests incl. a keyboard browser test
- [x] 11.N Quick Quotation (2026-10-11, 19.0.1.24.0): OWL client action `metal_quick_quote` (UI by Codex), `metal.quick.quote` RPC (customers with due, stock item list with free kg, stock per location, create/confirm), `sale.order.line.mt_source_location_id` sets the line warehouse and the move's source location (stock.rule `_get_stock_move_values`); group_quick_quote; guide Part 27; 4 tests incl. a keyboard-only browser test
- [x] 11.M Shipping documents (2026-10-07, 19.0.1.22.0): QWeb PDFs in the client's own layout - Commercial Invoice and Packing List on the shipping list, Order Tracking Sheet on the LC (`models/metal_shipping_print.py`, `report/metal_shipping_documents.xml`); header buttons + Print menu; LC prints all its lists; Shipment Cost Sheet; payments block with LC/TT amounts and rates; guide Step 25.5. Smart buttons (`metal.trade.links` mixin on LC, shipment, shipping list): products, stock, stock history, valuation, unit cost history, sales, purchases, bills, landed costs, LC/shipment/lists. Shipment stage follows its lists (Arrived / Goods Received); shipment Bill the Costs (one bill per supplier); B/L N.W / G.W columns shown; LC-level charges that add to the goods land over every received coil of the LC (auto at Mark Goods Received / bill post, or Put LC Charges in the Goods); LC Paid Outside the LC shows the TT paid on the bills (bill currency); Coil Labels A4 8-up with QR + Code128 on list/shipment/LC; 4 tests
- [x] 11.G2 Guide PDF (2026-09-24): tools/make_guide_pdf.py (markdown + wkhtmltopdf, A4, contents, page numbers, NEW marks for Parts 16-23 and Steps 5.5 / 15.3 / 19.4, What's new page); guide Step 19.4 Order Workspace, walkthrough 130
- [x] 11.H Accountant's answers (2026-09-24) in 19.0.1.16.0: margin = bank collateral, released to the main bank
      (Book Release = Dr bank / Cr deposit, never the supplier); Release Margin per shipment by invoice value; bank
      charge / amendment / premium starter types = expenses (migration); Estimate → Final Bill (difference landed at
      once, sold share of a late cost to COGS when LC entries are on); coil labels unique for ever across products;
      Normal / Abnormal scrapped wastage to their own scrap locations (5xxx / 6xxx via the location account);
      weighbridge already weighs in and out every trip. 153 test classes green, walkthrough 135
