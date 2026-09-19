# 01 — Requirements and Fit-Gap (Tiger Stainless Steel Limited)

Client: **Tiger Stainless Steel Limited**, Bangladesh. Imports stainless steel and aluminium sheet
in large coils under Letters of Credit, cuts them into smaller coils and pieces, sells by kg.
Runs **Odoo 19 Enterprise** (Odoo.sh — test DB `*.dev.odoo.com`, so custom modules are allowed).
Source: client brief from the user, 2026-09-15 (Bangla, summarised below). Real product shape:
`custom_addons/dotbd_tigerss_opening_data/3. Tiger SS_Product list & Stock_31th July 26.xlsx`
(products like `Mirror 1.20-4F-304-SS Sheet`, unit kg, stock split by LC batch and by Store/Field).

The module is **international** (Apps Store): nothing Bangladesh-specific in code.

## 1. How the business works today

1. Purchase quotation to a foreign vendor → vendor accepts → both sides open an **LC**. One LC covers many products.
2. Material arrives as **big coils**. Stock and price are in **kg**.
3. The store cuts a big coil into **small coils** and **pieces** (e.g. Aluminium Sheet 1.2: 20 coils + 50 pieces; the rest of the mother coil stays as kg).
4. Customers order in **pieces or coils** ("20 pieces", "4 coils") but are billed by **kg** ("4 coils = 330 kg"). Every coil and piece weighs differently.
5. After confirmation the store checks stock and delivers. If short, it delivers less; usually **no backorder**. The order is adjusted before invoicing.
6. Customers often carry a **previous due** or advance; the invoice must show it and allow applying it.
7. Stock sits in several places (e.g. **MH store 50 kg**, **main warehouse 100 kg** of the same product); a 100 kg order needs stock from both.

## 2. Requirements with IDs and fit-gap

Legend: **STD** = standard Odoo 19 (configure only) · **EXT** = small extension of a standard document · **NEW** = new model/screen in `dotbd_metal_trade`.

### QTY — pieces/coils and kg together

| ID | Requirement | Fit | How |
|---|---|---|---|
| QTY-01 | Stock, price, valuation in kg | STD | Product UoM = kg |
| QTY-02 | Product says what it is counted in (Coil / Piece) and a **nominal kg per coil/piece**; actual kg is typed per transaction, never per individual coil | EXT | `product.template.mt_count_uom_id`, `mt_weight_per_count` |
| QTY-03 | Quotation / purchase line takes count **and** kg; typing the count pre-fills kg (count × nominal), user corrects kg | EXT | `sale.order.line.mt_count_qty`, `purchase.order.line.mt_count_qty` |
| QTY-04 | Delivery/receipt carries the count; the store confirms actual count and kg at validation | EXT | `stock.move.mt_count_qty`, `stock.move.line.mt_count_qty` |
| QTY-05 | See per warehouse / location / LC lot: how many coils, how many pieces, how many kg | NEW | Count Stock report (SQL view over done move lines) + count column on stock quants |
| QTY-06 | Invoice lines and PDFs show the count next to kg | EXT | `account.move.line.mt_count_qty` |
| QTY-07 | **One product in several forms at once** (mother coil, coils, pieces, loose kg); a line chooses its form; coils and pieces of the same product on one order (client, 2026-09-16) | NEW | `metal.product.form` per product; `mt_count_uom_id` on every line; moves never merge across forms |
| QTY-08 | On hand / free to use / incoming / outgoing / forecast **per form**, like kg, in Stock report, Locations, Moves History / Analysis and a product smart button | NEW | `metal.stock.form.report` (SQL view) + text columns on `product.product` and `stock.quant` |

Standard Odoo holds only one quantity per quant; a secondary-unit module with a fixed factor (OCA `product_secondary_unit`, checked 2026-09-15) cannot hold "4 coils = 330 kg" when coils vary. See 03 AD-2.

### PRC — cutting big coils into coils / pieces

| ID | Requirement | Fit | How |
|---|---|---|---|
| PRC-01 | Record cutting of one mother coil (lot) into several outputs | NEW | `metal.process.order` |
| PRC-02 | Outputs = product + count + kg (coils, pieces); wastage kg; the remaining mother coil stays in stock as kg | NEW | output lines, scrap line, remaining computed |
| PRC-03 | Output stock keeps the **LC** of the mother coil | NEW | output lot name/LC copied from input lot |
| PRC-04 | Cost flows from mother coil to outputs by kg | EXT | valuation hook on stock moves |

**Question from the brief — "can Manufacturing do this?"** Yes technically (BOM + by-products, one MO per cut), but each different output mix needs a BOM, MRP has no piece/coil count and no LC, and the store users would have to learn MOs. A light Processing Order built on plain stock moves is simpler and keeps count + LC + cost. Decision 03 AD-3.

### LC — Letter of Credit tracking

| ID | Requirement | Fit | How |
|---|---|---|---|
| LC-01 | LC document: number, bank, vendor, currency, amount, open/expiry/shipment dates, status | NEW | `metal.lc` |
| LC-02 | One LC covers many purchase orders / products | EXT | `purchase.order.mt_lc_id` |
| LC-03 | Receipt stock is identified by LC | EXT | lot created as `<LC number>`, `stock.lot.mt_lc_id` |
| LC-04 | LC charges (bank margin, duty, C&F, freight) go into the LC product cost | STD+EXT | Landed costs linked to the LC |
| LC-05 | At sale time see which LCs have stock; one quotation can use several LCs | EXT | line stock hint per LC; delivered LCs on the order |
| LC-06 | LC report: purchased, received, processed, sold, returned, remaining (kg + count); cost, revenue, COGS, gross profit | NEW | LC form "Profit & Stock" tab + list/pivot |
| LC-07 | Letters of Credit is its own app on the home screen (client, 2026-09-16) | NEW | root menu with LCs, LC purchase orders, LC costs, LC lots, stock by LC, banks |

**Question from the brief — "leave LC to lot/serial?"** Partly: the **lot carries the LC** (so cut coils, deliveries and returns keep it automatically), but the LC itself is a real document, because a lot cannot hold bank, amount, dates, costs or a P&L. Decision 03 AD-4.

### SAL — quotation and order screens

| ID | Requirement | Fit | How |
|---|---|---|---|
| SAL-01 | Each quotation line shows where the product is: per warehouse kg and count (e.g. MH Store 50 kg · Main WH 100 kg) | EXT | `sale.order.line.mt_stock_hint` |
| SAL-02 | Quotation form shows the customer's **previous due**, overdue and unused advance | EXT | banner fields on `sale.order` |
| SAL-03 | Smart button: customer's invoices — paid, due, overdue, upcoming | EXT | `action_mt_customer_invoices` |
| SAL-04 | Quotation list columns and filters: previous due, delivery status, backorder, invoiced, paid / not paid / partial, return pending | EXT | searchable computed fields + search view |
| SAL-05 | Find quotations / invoices by customer name, phone, email or reference | EXT | search view field |
| SAL-06 | Short delivery without backorder: adjust the order to what was delivered before invoicing | EXT | button "Match Order to Delivered" |

### DUE — invoices

| ID | Requirement | Fit | How |
|---|---|---|---|
| DUE-01 | Invoice form shows previous due and unused advance | EXT | fields on `account.move` |
| DUE-02 | Apply partial payment / advance to the invoice | STD | "Outstanding credits — Add" on posted invoice |
| DUE-03 | Invoice PDF shows previous due and total due (optional per company) | EXT | report inherit + setting |
| DUE-04 | Customer statement / follow-up | STD (EE) | `account_followup`, `account_reports` |

### DLV — delivery and stock from other warehouses

| ID | Requirement | Fit | How |
|---|---|---|---|
| DLV-01 | Deliver less without backorder | STD | Operation type "Create Backorder = Never/Ask" |
| DLV-02 | Store user sees the sales order from the delivery (smart button) and where the product is elsewhere | STD+EXT | standard SO button + stock hint column |
| DLV-03 | "Bring from another warehouse": internal transfer request that feeds this delivery; validate when it arrives | NEW | wizard `metal.source.wizard`, mode *transfer* |
| DLV-04 | "Send the rest directly from the other warehouse to the customer" | NEW | same wizard, mode *direct* |
| DLV-05 | "Send what we have now, the rest later when the transfer arrives" | STD+NEW | mode *transfer* + standard backorder |

### RET — customer returns

| ID | Requirement | Fit | How |
|---|---|---|---|
| RET-01 | Order shows returned goods waiting for a decision (banner + button) | EXT | return pickings with `mt_adjust_state = pending` |
| RET-02 | Salesperson chooses: **exchange** (send again), **credit** (reduce order + credit note), or **no financial change** | NEW | wizard `metal.return.adjust.wizard` |
| RET-03 | Returns pending also on the kiosk | NEW | kiosk section |

### DOC — printed documents (client, 2026-09-16)

| ID | Requirement | Fit | How |
|---|---|---|---|
| DOC-01 | Quotation, pro-forma, invoice, delivery slip, picking operations, RFQ and purchase order print coils / pieces under the kg | EXT | report inherits |
| DOC-02 | Quotation, pro-forma and invoice print previous unpaid / partly paid invoices (numbers), previous due and total due | EXT | shared block `report_previous_due_block` |
| DOC-03 | Purchase documents print the LC number | EXT | report inherits |

### SEC — users and settings (client, 2026-09-16)

| ID | Requirement | Fit | How |
|---|---|---|---|
| SEC-01 | Admin decides per user which feature they can use; by default every feature is on for everyone | NEW | one `res.groups` per feature under category Metal Trade; granted on install and to new users (`base.default_user_group`); server-side checks |
| SEC-02 | Settings page for the module | NEW | `res.config.settings` app *Metal Trade*: new-user access, grant all, previous due on documents, demo data |

### KSK — kiosk screens

| ID | Requirement | Fit | How |
|---|---|---|---|
| KSK-01 | Sales kiosk: late pending deliveries, today's deliveries, future deliveries, returns to adjust | NEW | client action `metal_sales_kiosk` |
| KSK-02 | Inventory kiosk: today's deliveries with stock check in own and other warehouses, incoming transfer requests, returns to receive, open processing orders | NEW | client action `metal_stock_kiosk` |

## 3. Worked scenario (used in HOW_TO_USE.md and the tests)

- Products: **Aluminium Sheet 1.2 mm** with forms Mother Coil 1,000 kg, Coil 82.5 kg, Piece 5 kg (one product),
  **Mirror 1.20-4F-304-SS Sheet** with forms Piece 5 kg, Coil 100 kg.
- Warehouses: **Main Warehouse (WH)** and **MH Store (MH)**.
- LC **LC-0425-001** (vendor *Shanghai Metals*, USD 12,000): 2 mother coils, 2,000 kg, plus 300 kg SS sheet (60 pieces).
- Landed cost (bank margin + duty) 40,000 on the LC.
- Cutting: one mother coil 1,000 kg → 8 coils 660 kg + 50 pieces 250 kg + 10 kg wastage → 80 kg left on the mother coil.
- Sale: customer wants **4 coils = 330 kg** and **20 pieces** of the same aluminium product plus 20 mirror pieces;
  MH store holds 50 kg of mirror pieces, main warehouse the rest.
- Customer has a previous due; one coil is returned and exchanged.
