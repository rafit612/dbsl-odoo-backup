# PLANNING — Tiger Project Two (`dotbd_metal_trade`)

Goal: one international Odoo 19 module that lets a metal importer/trader keep **pieces/coils and kg together**,
**cut big coils**, **track every kilo by LC**, and run **sales and store work from kiosks** — installable on
Tiger Stainless Steel's Odoo 19 Enterprise (Odoo.sh) and publishable on the Odoo Apps Store.

Read with: [01 requirements](01_REQUIREMENTS_AND_FIT_GAP.md) · [02 module inventory](02_ODOO_MODULE_INVENTORY.md) ·
[03 architecture](03_ARCHITECTURE.md) · [TODO](TODO.md) · [guide](addons/dotbd_metal_trade/HOW_TO_USE.md).

## Phases

| # | Phase | Requirement IDs | Exit check |
|---|---|---|---|
| 0 | Analysis: module list, fit-gap, decisions, docs | all | 01/02/03 written |
| 1 | Pieces/coils + kg on product, SO, PO, moves, invoice; count ledger report | QTY-01..06 | tests: count flows SO→delivery→invoice; ledger totals |
| 2 | Processing Order (cutting) with cost and LC carry-over | PRC-01..04 | tests: kg, count, value conservation |
| 3 | LC document, LC lots on receipt, landed costs, LC P&L | LC-01..06 | tests: lot naming, P&L numbers |
| 4 | Sales screens: stock hint, previous due, invoices button, list filters, match to delivered | SAL-01..06, DUE-01..03 | tests: due excludes own invoices; filters |
| 5 | Delivery sourcing wizard (transfer / direct) | DLV-02..05 | tests: chaining, qty_delivered |
| 6 | Return adjustment (exchange / credit / no change) | RET-01..03 | tests: new delivery, credit note |
| 7 | Sales and inventory kiosks | KSK-01..02 | browser test loads both kiosks without JS errors |
| 8 | Demo data wizard, HOW_TO_USE guide verified by script, Apps Store page | — | guide walkthrough script green |

## Risks and challenges

| Risk | Mitigation |
|---|---|
| Count on quants would touch reservation engine | Ledger view over done move lines (AD-2) |
| Odoo 19 stock valuation was rewritten (no valuation layers) | Hook `_get_value_from_production`, test values on a perpetual-valuation category |
| Users not technical | Buttons with plain words, banners, notifications after every action, kiosks |
| Real data: LC names typed inconsistently ("Lc 06 April 25", "Lc 16 Juyl 25") | LC number is a document; import maps the text once |
| Existing Tiger lots named `<LC> / <Store|Field> / n` (opening data module) | LC link can be set on existing lots in bulk (list edit `mt_lc_id`) |
| Apps Store review | Community deps only, no external links/emoji in index.html (see ODOO_APP_STORE_HTML_GUIDE.md) |
| **Found in walkthrough:** exchange after "ship directly from other warehouse" re-delivered the whole line | Fixed: `mt_sourced_delivery` flag counted in `_get_outgoing_incoming_moves` (03 AD-8), regression test |
| **Found in walkthrough:** Enterprise/SMS shows a popup on the first customer delivery | Standard Odoo; guide Step 8.5 explains Confirm / Disable SMS |

## Open questions for the client

1. Are Store and Field separate **warehouses** or locations inside one warehouse? (Guide uses two warehouses; both work.)
2. Price per kg the same for coil and piece of the same sheet? (Separate products allow different prices.)
3. Should a delivery with shortage **never** create a backorder, or ask each time?
4. Which LC costs go into product cost (landed cost) versus expense?
5. Previous due printed on every invoice, or only on request?

## KPI dashboard extension — 2026-09-23

Keep the existing form URL and KPI cards. Add automatic filter recomputation, product/code and customer autocomplete, grouped analysis on the dashboard, native graph/pivot/list actions, and a shared QWeb chart/table for PDF export. Confirmed order quantities use standard sales analysis and respect sales access.

Validation: isolated database `tiger2_kpi_20260923`, 8 dashboard regression tests passed; fresh-base guide walkthrough passed all 120 checks. Browser checks passed for order grouping, live code search, native graph/pivot navigation and an actual PDF download, with no JavaScript errors. Existing deployment databases were not upgraded.

## Variant selling price — 2026-10-04

Client finds attribute extra prices hard to maintain. Field `mt_variant_price` on `product.product` (empty = usual pricing). `_compute_product_price_extra` returns `mt_variant_price - list_price` when set, which covers `lst_price`, `_price_compute` (pricelists) and quotation lines because they all read `price_extra`. The Sales Price inverse is redirected to the variant price, otherwise Odoo writes the difference into the template's shared `list_price`.

## Shipping lists — 2026-10-05

T038 is the purchase order number. A shipment is a shipping list: order name + letter (T038A, T038B), joined side by side for two orders (T038BT039A), then -quality after a dash (T038DT043A-7K). Purchase order lines carry only product and kg (each product is one coil or crate of 12 pieces). The LC is chosen on the shipping list when the goods reach the port; N.W / G.W / label are entered then, at validation. Open: a purchase order stays under one LC (relax later if an order must span two LCs).


## Vendor bill, LC + TT payments are the cost — 2026-10-05

The client's side: everything goes through the purchase (vendor) bill. The bill is made from the goods sent on the shipping list; Register Payment asks LC or TT and the dollar rate (LC: the rate of the day; TT: typed). Each payment is booked at its own rate; the company-currency amounts together are the cost of the goods and are shared over the products by invoice value. Open: accounting entries with automated stock valuation not yet checked with the accountant; an estimated rate before the TT is paid; LC covering only some products.
