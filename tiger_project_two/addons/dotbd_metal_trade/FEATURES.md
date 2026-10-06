# Features — Metal Trade (`dotbd_metal_trade`)

Everything the module adds, grouped by area. See `HOW_TO_USE.md` for the step-by-step guide with real
numbers, and `03_ARCHITECTURE.md` for the technical decisions behind each item.

## 1. Coils, pieces and kg

- **Forms** (`metal.product.form`): one product can exist as a Mother Coil, a Coil and a Piece at the same
  time, each with its own nominal (typical) weight. kg stays the only stock unit; the form + count sit next
  to it on every line.
- Coil/Piece and the count on quotations, purchase orders, receipts, deliveries, invoices and their PDFs.
  A coil line and a piece line of the same product never merge.
- Stock report **per form**: on hand, free to use, incoming, outgoing and forecasted — by product,
  warehouse, lot and location (*Coil & Piece Stock*, *Stock by Lot and Form*, plus columns added to the
  standard Stock / Locations / Moves History / Moves Analysis reports).
- **Piece weight range**: a min and max weight per piece on the form. The sale line shows the allowed total
  weight, warns while typing, and refuses to save outside it; delivery and internal transfer validation
  check it again with the real typed weight.
- **Short code**: the product's own Internal Reference, made unique per company, with a **Generate** button
  and a per-category prefix (e.g. SS0001), plus a mass action on the product list.

## 2. Cutting (Processing Orders)

- **Processing Order**: cut a mother coil into smaller coils and pieces in one screen — outputs, wastage,
  and what is left on the coil, without the Manufacturing app.
- Cost moves with the weight; the lot and its Letter of Credit stay on every output.
- **Wastage**, chosen per cutting: written off as standard Odoo Scrap, kept as a sellable scrap product in
  stock, or folded into the cost of the good output. A company default is set once in Settings. Scrapped wastage is
  marked normal (a direct cost) or abnormal (an operating loss) and booked on its own scrap location's account.
- **Leftover coil**: the remainder of a partly cut mother coil moves to its own form, so mother / cut /
  leftover coils are counted separately.
- A dedicated, simple **Factory app** (Cutting + Coil & Piece Stock) for the cutting floor.

## 3. Letters of Credit and purchasing

- LC as its own document: bank, beneficiary, amount, margin, dates, states draft → opened → received →
  closed. Purchase orders link to it; received goods get a lot named after the LC automatically.
- **Shipments** (`metal.lc.shipment`): one LC can arrive in several shipments, each with its own B/L,
  ETD/ETA, receipts, lots and costs — so one shipment's duty never lands on another shipment's goods.
- **Import cost types** are your own records (duty, clearing agent, bank charges…), not fixed fields.
  Each says whether it adds to the goods, is a security deposit, and how it is split.
- **Costing**: one click ("Put Costs in the Goods") turns confirmed charges into a standard landed cost,
  split **by LC invoice value** — the same math as a manual costing sheet — even when the receipt was
  valued differently. Recoverable charges and the margin never enter stock value.
- **Margin as a deposit**: followed separately from the goods cost, with Settlement and Refund tracking and
  a "refund verified" check (never silently assumed correct).
- **Packing list** received coil by coil: enter the supplier's list (size, weight, label, container…);
  receiving a coil turns its label into its own stock lot with its real weight; the last coil validates the
  receipt automatically. A label can never be reused.
- **Profit per LC / per shipment**: purchased, received, cut, wasted, sold and returned weight; revenue,
  cost of goods sold, gross profit, margin %; what is still in stock and its value — live while the LC is
  still open.
- **Amendments**: amount, expiry and last shipment date changed through an amendment record that keeps the old values,
  lists what changed, and books the bank's charge as an LC cost.
- **Paid outside the LC**: the part of the goods paid to the supplier in cash or TT, with 1st, 2nd, 3rd... payments,
  adjust/short and the amount still due.
- **Incoterms** on each shipment: a charge the Incoterm already covers (sea freight or insurance on CIF) cannot be
  added twice by mistake.
- **Shipping lists**: the supplier ships an order in parts (some products, a part of a quantity, a whole order). Each
  shipment is a shipping list named after the purchase order and a letter (T038A, T038B; T038BT039A for two orders, -7K after a dash for a quality),
  made from the purchase order (Create Shipping List) with the kg that go. The purchase order carries only the product
  and the kg; every product is one coil or one crate (12 pieces).
- **The LC at the port**: when the goods reach the port the list gets its Letter of Credit, the coils and crates are
  entered (label made from the list number, N.W, G.W) and *Validate Delivery* receives them: every coil or crate is its
  own lot under the LC, a shipment is made, the rest of the order waits on a backorder. No LC, no validation. The LC belongs to the shipping list: the next shipment of the same order may come under a new LC
  (or the old one), each coil keeps the LC of its own shipment, and each LC counts only the goods that came under it.
- **One LC payment shared over the bills**: *Register LC Payment* on the LC takes the amount the bank paid and the rate, shares it over the
  vendor bills of the shipping lists under the LC (by what each has to pay, or as you set), and pays each bill with its share.
- **Vendor bill, LC payment + TT payment = the cost**: the supplier invoice of a shipping list is a vendor bill made from the goods sent
  (not from what was received). Register Payment on the bill asks LC or TT and the rate: an LC brings the rate of the day, a
  TT asks for its own, and each payment is booked at it. TT balance, what is still due and the average rate follow. Once fully
  paid and the goods received, the difference with the receipt value is added to the goods by itself (no button; *Put Payments in the
  Goods Cost* is the retry), shared by invoice value:
  every product's cost per kg is what was really paid, on the coils of that delivery only (products valued by lot with average
  cost: old stock and other deliveries keep their own cost).
- **Landed charges as vendor bills**: C&F agent, inland carriage, labour, toll, travel, token of appreciation (or your own types) are
  entered on the shipment, billed as vendor bills (one per supplier), and when the bill is posted each charge takes the bill's real
  amount and goes into the cost of the received goods by itself, shared by invoice value, valued by lot. *Landed Cost per Product*
  report: LC, shipment, charge type, product, cost before and after.
- **Shipment progress** ("2 / 4 received"), **expiry warnings** (banner, colour in list and kanban, a to-do for the
  responsible person 30, 15 and 7 days before), and the **LC amount in the company currency** at the bank's rate.
- **Margin released shipment by shipment**: each shipment's share of the margin (by invoice value) is released back
  to the bank; what the bank still holds is visible until the final refund is checked.
- **Estimate first, final bill later**: estimated clearing and port costs go into the goods at receipt; the real bill
  adds or takes back the difference at once, and the share of goods already sold goes to the cost of goods sold.
- **Close wizard**: blocks closing while a shipment is uncosted or costs are still pending, and asks you to
  confirm an unverified refund; prints a reconciliation PDF.
- **Optional accounting entries for LC charges** (off by default): once switched on and the accounts are
  mapped, confirming a charge books it, the landed cost clears it into stock value, and the LC gets "Book
  Settlement" / "Book Refund" buttons for the margin.

## 4. Sales, due and stock visibility

- Quotation and delivery lines show **where the stock is**, e.g. *Main: 1,990 kg (8 Coil · 50 Piece)*.
- **Customer due**: previous due, overdue amount and unused advance shown on screen; printed quotations,
  pro-formas and invoices list the customer's unpaid earlier invoices, then previous due, this document and
  total due.
- **Stock from another warehouse**: when a delivery is short, one button brings the missing stock over or
  ships it directly from the other warehouse on the same order.
- **Short delivery without a backorder**, then **Match Order to Delivered** — reduces the order to what
  really left, keeping the agreed price rather than recalculating from the price list.
- **Return adjustment**: after a customer return, choose exchange or credit note in one step.
- **Sales kiosk** (late / today / coming deliveries, with weight, counts, payment state, due) and
  **Inventory kiosk** (today's deliveries with a stock check, transfers, receipts, returns, cuttings).

- **Variant selling price**: for a product with variants (sizes, thicknesses), type the price of one variant instead of
  an extra price on each attribute value. It replaces that variant's Sales Price, the variant's extra price is worked
  out from it (and follows the base price), quotations and pricelists use it, and the other variants keep theirs.

## 5. Demand and forecasting

- **Order query** (`metal.order.query`): a cart of products for one customer, showing free stock and
  shortage **per location**. Four actions, each behind one customer-lookup window (search by name or
  mobile, or create): quote available stock, quote the full demand, make a pre-order, or just record the
  demand and walk away.
- **Demand not served** (`metal.demand.shortage`): every kg you could not give a customer — from a short
  delivery or from the order query — is recorded with product, form, customer, salesperson, warehouse and
  reason, with list/pivot/graph views and an **Excel export**.
- **Demand requests and market demand**: requests from direct customers, competitors, traders and agents
  for the same product and the same end customer are joined into one real demand, so three parties asking
  for 1,000 kg stays 1,000 kg of underlying demand (not 3,000 of noise).
- **LC planning report**: per product, confirmed vs potential demand against current stock and goods
  already on order, with a suggested review (buy / watch / covered) and a PDF.
- **KPI dashboard**: unique market demand, request count, unique end customers, direct vs competitor
  demand, duplicate/linked requests, unverified requests, unfulfilled demand, sales against demand, demand
  not served, delivered weight and active low-stock alerts — every tile opens the records behind it.

## 6. Operations

- **Weighbridge ticket** in three stages, Weighed In → Weighed Out → Done, on a kanban board: the weight when the
  lorry arrives and when it leaves, each with its time; gross and tare follow from the direction; net weight, optional link to a
  receipt/delivery with a scale-vs-transfer difference, vehicle, buyer/seller, charge, handler, remark.
  Prints one PDF with two copies side by side ("For Keeping" / "For Submission").
- **Low-stock alerts**: set a minimum (kg and/or count) per product or category, optionally per form, per
  warehouse or per one location (e.g. the factory floor, or a specific godown). The named people are told
  once when free stock drops below the minimum — not on every check — and again only after it recovers.
- **Delivery report**: kg and coil/piece counts delivered, per warehouse, per store (location) or both,
  with customer returns counted negative; list, pivot and graph views.

## 7. Metal Dashboard

- Its own home-screen app over Metal Trade, Letters of Credit and the Factory: KPI cards, charts (Chart.js), lists and
  a grouped analysis table on one custom page, following Odoo's light and dark theme.
- Filters: period presets or dates, warehouse, product by name or short code, category, customer / vendor, Letter of
  Credit, all with autocomplete; every card and row opens the records behind it.
- Sections follow the user's rights; stock value only for inventory managers.
- Kanban views for Letters of Credit (by state), LC Lots, Shipments (pipeline), Packing Lists (progress) and the
  Weighbridge; pivot and graph views for LCs, Shipments and Weighbridge; an LC expiry calendar.

## 8. Access, multi-company and setup

- **One access right per feature** (Letters of Credit, Coil Processing, Sales/Inventory Kiosk, Customer
  Due, Stock from Other Warehouse, Return Adjustment, Match Order to Delivered, Count Adjustments, Order
  Query & Demand Report, Weighbridge, Low Stock Alerts) — all on by default for every internal user;
  switching one off hides the button/menu **and** the server refuses the action.
- **Multi-company / branch aware**: stock stays strictly per company; a head-office LC can be shared with
  its branches; every own model enforces company rules.
- Settings page: wastage default, previous-due printing, LC accounting switch, new-user defaults, one-click
  "give every feature to all users".
- **Load Demo Data** wizard to see a finished example story in a couple of clicks.

---
Checked by `tools/run_tests.sh tests` (172 tests, 0 failed, 0 errors) and `tools/run_walkthrough.sh`
(114 checks, 0 failed) as of 2026-09-23.
