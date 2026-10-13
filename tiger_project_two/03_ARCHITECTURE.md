# 03 — Architecture Decisions (`dotbd_metal_trade`)

Odoo source of truth: `/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons`.
Paths below are relative to it.

## AD-1 One international module, Community dependencies only

- Technical name `dotbd_metal_trade`, title *Metal Trade: Coil & Piece Stock by Weight, Slitting, LC and Delivery Kiosks*.
- `depends`: `sale_management`, `sale_stock`, `purchase_stock`, `stock_landed_costs` (all LGPL-3, checked
  with `ast.literal_eval` of each manifest). It installs on Community and Enterprise, so one Apps Store listing serves both.
  Tiger runs Enterprise; Enterprise-only helpers (follow-up, reports) stay optional (02 §2).
- No country, currency, tax or language in code. kg comes from `uom.product_uom_kgm`.
- Field prefix on inherited models: `mt_`. New models: `metal.*`.

## AD-2 kg is the unit; coils / pieces are forms counted in a ledger

- Product UoM stays **kg** (price, valuation, reservation, invoicing all standard).
- **Forms** (revised 2026-09-16, client: the same product is sold as coils and as pieces): `metal.product.form`
  (product template, form = `uom.uom` record such as Mother Coil / Coil / Piece, nominal weight). A product can have
  several; the first is the default on new lines.
- Every line carries its form and number: `mt_count_uom_id` + `mt_count_qty` on SO line → stock move → move line →
  invoice line, PO line → move, processing input/outputs, count adjustments. `stock.move._prepare_merge_moves_distinct_fields`
  adds the form so a coil line and a piece line of one product stay separate moves; delivery-slip aggregation keys add it too.
- On hand per form is **not** stored on `stock.quant` (quants hold one quantity; physical kg of a lot is fungible).
  The SQL view `metal.stock.count.report` sums done move lines (+ into internal, − out) per product / location / lot / form
  (empty form = loose weight). `metal.stock.form.report` adds open moves entering / leaving a warehouse:
  reserved count = count × reserved share of the move; free = on hand − reserved; forecast = on hand + in − out.
  Both views declare `_depends` so the ORM flushes before reading; their row ids are generated, so code reads them with
  `_read_group` (a second `search()` in the same env would return cached rows).
- Rejected: OCA `product_secondary_unit` / `sale_order_secondary_unit` (18.0) — one fixed conversion factor, no independent
  actual quantity, one secondary unit per product (checked on GitHub OCA/product-attribute and OCA/sale-workflow 2026-09-15).
- Move-line count default: if the store does not type a number, `_action_done` spreads the move's count over its lines by kg.

## AD-3 Coil cutting = Processing Order on stock moves, not MRP

- `metal.process.order`: input product + lot + location + kg consumed + count consumed; output lines
  (product, count, kg); wastage kg; state draft → done.
- **Wastage has three modes** (client, 2026-09-16), `wastage_mode` per order with a company default
  (`res.company.mt_wastage_mode`, `mt_wastage_product_id`):
  - `cost` — no record; the consume move carries `outputs + wastage` kg and the lost weight raises the unit cost
    of the good output (the original behaviour).
  - `scrap` — a standard `stock.scrap` (`mt_process_id` links it back) takes the wastage out of the input lot and
    writes it off; only the good weight is consumed, so the outputs keep the plain cost per kg.
  - `product` — the wastage becomes a storable scrap product that stays in stock and can be sold. The scrap move is
    valued at that product's own cost (`wastage kg × standard_price`, capped at the consumed value) and the good
    output takes the rest, so the input value is still conserved.
- On *Process*: one consume move for `outputs + wastage` kg (`outputs` only in `scrap` mode) (internal → product's production location,
  `property_stock_production`), with one move line per quant it takes from (sub-locations included, largest first,
  free quantity only); then one move per output (production location → internal) with the **same lot name / LC** as
  the input. Consume is validated first, outputs second. There is **no separate scrap move**: wastage is part of the
  consumed weight and is recorded on the order.
- Valuation: `stock_account._action_done` values *out* moves before `super()` and *in* moves after
  (`stock_account/models/stock_move.py:168`). An *in* move is valued by `_get_value_data` (`:355`), which asks
  `_get_value_from_production` first (same hook `mrp_account/models/stock_move.py:11` uses).
  Our override returns `kg × mt_process_unit_cost`, where `unit cost = value of the consume move / kg of good output`,
  stored unrounded (`digits=0`) so the outputs add up to the input value.
  Wastage therefore raises the cost of the good output (yield loss), e.g. 920 kg × 300 = 276,000 over 910 kg = 303.30/kg.
- Remaining mother coil = lot quantity left in the location; nothing to post.
- When to use MRP instead: if the client later wants work centres, labour cost or planning of cutting.

## AD-4 LC = own document; the lot carries it

- `metal.lc` (mail thread): number, bank (`res.bank`), vendor, currency, amount, dates, state
  draft → open → shipped → received → closed, `purchase_ids`, `landed_cost_ids`, `lot_ids`.
- `purchase.order.mt_lc_id`. When a receipt of an LC purchase is validated, lot-tracked lines without a lot get
  `lot_name = LC number` (hook `stock.move.line._prepare_new_lot_vals`, `stock/models/stock_move_line.py:744`,
  adds `mt_lc_id`). One lot per LC per product — lot name uniqueness is per product and company.
- Products bought under LC should be lot tracked; the LC "Confirm" button warns when a PO product is not.
- Processing output lots copy `mt_lc_id` (AD-3). Deliveries and returns keep the lot → LC for free.
- `stock.landed.cost.mt_lc_id`; the LC form button creates a landed cost pre-filled with the LC receipts.
- LC P&L (computed on the LC form, not stored):
  - purchased kg/value = PO lines of the LC; received kg = done incoming move lines on LC lots
  - landed cost = done landed costs of the LC
  - sold kg / count = customer-location move lines on LC lots − returns
  - COGS = Σ `stock.move.value` of those outgoing moves × (LC lot kg / move kg) − returns
  - revenue = Σ sale line `price_unit` (after discount, untaxed) × LC-lot kg delivered
  - gross profit = revenue − COGS; remaining kg/count/value from quants and the count ledger.

## AD-5 Order payment state, due and backorder filters are searchable computes

`sale.order.invoice_ids` is not stored, so a stored field cannot depend on invoice payment state reliably.
`mt_payment_state` (not paid / partial / paid / nothing invoiced), `mt_has_backorder`, `mt_return_pending`,
`mt_previous_due` are non-stored with `search=` methods (SQL-free ORM domains), so list filters work.

## AD-6 Previous due definition

`previous due` = Σ `amount_residual` of posted receivable lines of the commercial partner, **excluding** the
lines of invoices created from this order (on an invoice: excluding the invoice itself). Overdue = same with
`date_maturity < today`. Unused advance = Σ of negative residuals (payments/credit notes not yet applied).
Same idea as `res.partner._credit_debit_get` (`account/models/partner.py:366`) but per-document exclusion.

## AD-7 Short delivery and order adjustment

- Backorder behaviour is the standard operation-type setting (`stock.picking.type.create_backorder`,
  `stock/models/stock_picking.py:133`). Install leaves "Ask"; the guide shows how to set "Never".
- "Match Order to Delivered" (visible when confirmed, nothing to deliver, delivered < ordered, and the line is not fully invoiced)
  writes `product_uom_qty = qty_delivered` (and count) on those lines, posts a chatter note with old → new.

## AD-8 Stock from another warehouse (wizard on a delivery)

- Transfer mode: internal picking with the **source warehouse internal operation type**, from its stock
  location to the delivery's source location; its move gets `move_dest_ids = delivery move`, so the delivery
  reserves when the transfer is validated. Same `reference_ids` → shows on the order.
- Direct mode: new outgoing picking with the source warehouse's delivery type, partner and `sale_line_id`
  on each move (so `qty_delivered` counts it, `sale_stock/models/stock.py:186` computes `sale_id`), and the
  original delivery move demand is reduced by the same kg/count (cancelled when it reaches 0 — the line stays greyed).
  The new move is flagged `mt_sourced_delivery`. Reason (found by the guide walkthrough, 2026-09-16): with
  `strict=False`, `sale.order.line._get_outgoing_incoming_moves` (`sale_stock/models/sale_order_line.py:323`) only counts
  moves of the order's own stock rules, so an exchange after a return re-delivered 330 + 82.5 kg. The module adds
  flagged moves to the outgoing set; `copy=True` keeps backorders of that move counted.

## AD-9 Returns

- Returns are created with the standard wizard (`stock/wizard/stock_picking_return.py`).
- `stock.picking.mt_adjust_state`: `none` / `pending` (done incoming return linked to a sale order) / `exchange` / `credit` / `no_change`.
- Exchange: `order_line._action_launch_stock_rule()` — `_get_qty_procurement` already subtracts the returned
  moves (`sale_stock/models/sale_order_line.py:311`), so a new delivery for exactly the returned kg appears.
- Credit: reduce `product_uom_qty` (and count) by the returned kg, then `_create_invoices(final=True)` makes the
  credit note for the negative quantity to invoice (only when the line was invoiced); if nothing was invoiced only the order is reduced.
- No change: state only + chatter note.

## AD-10 Kiosks

OWL client actions (`static/src/kiosk/*`), data from `metal.kiosk.get_sales_data()` / `get_stock_data()` via
`orm.call`, refresh every 60 s, filter by warehouse, click a card to open the document. No controller, no
public route: users must be logged in. OWL templates use no JS globals (Odoo 19 gotcha).

## AD-11 Install = working setup

`post_init_hook` enables lots (`stock.group_production_lot`), storage locations, multi-warehouse and UoM
(`uom.group_uom`) through `res.config.settings.execute()`, and loads *Coil* / *Piece* units (data, `noupdate`).
Access: new models get ACLs for sales, stock and purchase users/managers; LC create/delete for purchase managers.

## AD-12 One access right per feature, all on by default

- Category *Metal Trade* with a `res.groups.privilege` per feature: Letters of Credit (User / Administrator), Coil
  Processing, Count Adjustments, Sales Kiosk, Inventory Kiosk, Customer Due, Stock from Other Warehouse, Return Adjustment,
  Match Order to Delivered. Shown on the user form.
- Not implied by `base.group_user` (then it could not be removed per user). Instead `post_init_hook` links every internal
  user, and `base.default_user_group` implies the groups for new users (`base/models/res_users.py:203`), switchable in
  settings (`mt_new_users_all_features`) with a "give every feature to all users" button.
- Views hide buttons/menus with `groups=`; every feature entry point also calls `require_feature()` (a hidden button is not
  a security boundary). Models readable by all internal users (LC on lots, count reports); writes need the feature group.

## AD-18 One LC, several shipments (client 2026-09-21)

`metal.lc.shipment` sits between the LC and the goods: own B/L, invoice reference, exchange rate, receipts, lots and
landed costs, with states draft → in transit → arrived → received → costed → closed. `metal.lc.shipment.line` is the
client's costing-sheet row (qty, price, amount, share, allocated cost, landed cost per unit) and
`action_compute_shares()` fills it exactly like their formula: share = product value ÷ shipment value.

`stock.picking`, `stock.lot` and `stock.landed.cost` carry `mt_shipment_id`, so `action_create_landed_cost()` on the
shipment covers **only that shipment's receipts** — the smearing of AD-4 is gone.

Lot naming: `_mt_lot_base()` returns the plain LC number while the LC has one shipment and `<LC>/<S2, S3…>` after
that, so existing single-shipment data keeps its names. The lot is settled in `_mt_fill_lc_lots()` **at validation**,
not at confirmation: the receipt's move lines are prepared before anybody chooses the shipment, and a lot pre-filled
from another shipment is dropped there.

## AD-19 Import costs are data, spread by invoice value (client 2026-09-21)

`metal.lc.cost.type` holds the kinds of charge (12 English starter records, `noupdate`, renameable), never fields:
local words such as the client's own terms stay out of the code, which goes to the Apps Store. Each type says whether
it **adds to the goods** (`capitalize`), whether it is a **security deposit** (margin: followed, never capitalised)
and how it is split. `metal.lc.cost.line` is one real charge on the LC or on one shipment, with its own currency and
rate, states draft → confirmed → capitalised.

`metal.lc.shipment.action_generate_landed_cost()` groups the confirmed capitalising charges into **one standard
`stock.landed.cost`** on that shipment's receipts, creating each type's service product on first use. Validation of
the landed cost marks the charges capitalised and refreshes the sheet grid.

The split method **By LC Invoice Value** (`mt_by_invoice_value`) overrides `stock.landed.cost.compute_landed_cost()`:
after Odoo computes its own split, lines of that method are re-spread by the shipment line value share (the sheet's
M), pro rata inside one product by quantity, with the rounding remainder on the last line like Odoo does. Reason:
Odoo's "By Value" uses the receipt's value, which is not the invoice value while the bill is unposted, after a rate
change, or when the shipment came short. With no sheet lines, Odoo's own split stays.

Packing lists (`metal.packing.list`) keep the supplier's columns. Receiving a line replaces the receipt's single
placeholder line with **one move line per coil**, `lot_name` = the label, quantity = the net weight; the last coil of
a purchase order validates the receipt. A label is refused when it is already a lot or waiting on an unvalidated
receipt line.

## AD-21 Running profit per shipment and a checked close (client testing guide, steps 3 and 6)

`metal.lc.shipment._compute_profit()` applies the LC's own price and value helpers (`_mt_unit_price`,
`_mt_line_value`) to the shipment's lots, so each arrival shows revenue, cost of goods sold, gross profit and stock
left while the LC is still open. Outputs of a cutting inherit `mt_shipment_id` from the input lot
(`metal.process.order._mt_output_lot`), otherwise coils cut from a shipment's mother coil would drop out of its profit.

The margin is a deposit: `refund_amount = margin paid − margin settled`, `refund_received` from the bank, and a
`refund_state` (not checked → verified / disputed / written off) with who checked it and when — the client's sheet
has every row "NOT CHECKED". `metal.lc.close` refuses to close while a shipment is not costed or costs are still
outside the goods, asks for explicit confirmation when the refund is unchecked (the name goes into the history), and
prints `report_metal_lc_reconciliation`: value of the credit, shipments, costs by type, margin, stock and profit.

## AD-23 LC charges in accounting are optional and go through a clearing account (2026-09-23)

The client's sheet has five posting stages, but the accountant has not yet said whether the LC margin is an advance
for the goods or a refundable deposit, nor whether the supplier's bill is booked in Odoo. So the postings ship
behind `res.company.mt_lc_post_entries`, **off by default**, and use the least risky shape:

- confirming a `metal.lc.cost.line` books one entry in the LC journal: debit the company clearing account for a
  charge that goes into the goods (or the cost type's own account), the cost type's account for a deposit or an
  expense; credit the bank / cash / loan account of the company, or the payee's payable when paid on credit;
- the landed cost line gets `account_id` = that same debit account, so Odoo's own landed-cost posting
  (`stock_landed_costs/models/stock_landed_cost.py:352-358`) credits the clearing account and debits stock
  valuation — stage 5 of the sheet without our own valuation code;
- the margin is treated as a **deposit that becomes an advance**: "Book Settlement" = Dr vendor payable / Cr
  deposit, "Book Refund" = Dr bank / Cr deposit. It is never capitalised, so a vendor bill for the goods is not
  double counted;
- cancelling or resetting a booked charge reverses its entry.

No "goods in transit" stage: it double-counts the goods unless that account is the stock input account, and the
standard receipt already books it.

## AD-27 The accountant's rules (2026-09-24 answers, 19.0.1.16.0)

- **The LC margin is bank collateral, an asset.** It is released back to the main bank account pro rata by each
  shipment's invoice value (`metal.lc.shipment.action_mt_release_margin`), the rest refunded at the end. Every release
  books Dr Bank / Cr Margin Deposit; the supplier is paid by its own vendor bill. This replaces AD-23's settlement
  entry against the supplier. `margin_settled` keeps its column, now labelled *Margin Released*.
- **Bank fees are expenses** (bank charge, amendment fee, LC premium); duty, clearing, port, freight, carriage,
  insurance and labour go into the goods; recoverable import VAT stays a receivable.
- **Estimate, then final bill.** A provisional charge already landed is corrected by a separate *final bill
  difference* charge, landed at once on the same receipts (negative when the bill is lower). Odoo moves only the
  in-stock share of a landed cost (stock_landed_cost.py:367-384); with LC entries on, the sold share is booked to the
  product's expense (COGS) account in the same entry (`stock.valuation.adjustment.lines._create_account_move_line`).
- **Coil labels are unique for ever**, across products and LCs (packing-list constraint + lot check at receipt).
  LC-named lots (AD-4) are not labels and keep sharing a name across products.
- **Normal / abnormal wastage** go to two scrap locations; Odoo books scrap on the destination location's account
  (stock_account/models/stock_move.py:221-226), so the accountant maps 5xxx and 6xxx there.

## AD-26 LC amendments, cash part, Incoterms, progress, expiry (2026-09-23)

- An amendment is its own record (`metal.lc.amendment`) rather than chatter tracking alone: the testing guide asks
  for the history, and posting stage 2 of the client's sheet is triggered "when an amendment is created". Apply
  copies the old values onto the amendment, writes the new ones on the LC and records the bank charge as a
  confirmed cost line of the *Amendment Charge* type, so AD-23's optional postings book it like any other charge.
- The part of the goods paid outside the LC is tracked, not booked: `non_lc_value` defaults to PO value minus LC
  amount (stored compute, editable), payments are plain lines with their own rate. Supplier payments themselves
  stay standard Odoo payments.
- Incoterms: the shipment carries `account.incoterms`; cost types say which part of the price they are
  (freight / insurance / duty). Confirming a charge the Incoterm already covers (ICC 2020: freight on C and D
  terms, insurance on CIF/CIP and D terms, duty on DDP) is refused unless the line is ticked "Paid on Top".
- Shipment progress counts a shipment as arrived when a receipt of it is validated, not only by its state,
  because nobody is forced to move the state.
- Expiry warnings are activities for the LC's Responsible, once per step (30/15/7/0 days), remembered in
  `expiry_warned_days` and reset when the expiry date changes.

## AD-25 Metal Dashboard and the weighbridge stages (2026-09-23)

- `metal.dashboard` is an AbstractModel behind one OWL client action; it only reads, with `_read_group` over
  `sale.report`, `metal.delivery.report`, `metal.stock.count.report`, shortages, market demand, processing orders and
  weighbridge tickets. LC figures are non-stored computes, so the LC list is capped at 40 running LCs. `sale.report`
  has no `_depends`, so `get_data` calls `flush_all()` first. Each section is sent only when the user has its right.
- Weighbridge: the clerk types what the scale shows at arrival (`weight_in`) and at departure (`weight_out`);
  `gross_*`/`tare_*` are stored computes from the direction, so the printed slip and reports keep their fields.

## AD-24 Operations: weighbridge, low-stock alerts, delivery report (2026-09-23)

- `metal.weighbridge.ticket` is a document of its own, optionally linked to a transfer; it never changes stock.
  The weight on the transfer stays what the store validated; the ticket shows the difference.
- `metal.stock.alert` computes free stock from the count ledger (`metal.stock.count.report`) minus reserved
  quantities of open outgoing moves, per warehouse or location subtree, optionally per form. It warns on the
  transition ok → low only (state kept on the rule), so an hourly cron does not flood inboxes. Standard reorder
  rules are not used: they buy or produce, and they know kg, not mother coils on the factory floor.
- `metal.delivery.report` is a SQL view over done move lines between internal and customer locations; returns are
  negative, the "store" is the internal location the goods left from.
- The piece weight range lives on `metal.product.form` (`min_weight`/`max_weight` per item); the sale line refuses
  to save outside `min × count … max × count`, and `button_validate` refuses it again for outgoing and internal
  transfers, where the real weight is typed.

## AD-22 Market demand is de-duplicated (Khairul, 2026-09-22)

A request is what one party asks (`metal.demand.request`: requesting party, party type, end customer, product,
quantity, confidence, stock available now). The **demand** behind it is `metal.market.demand`: when a request names
an end customer and an open demand already exists for the same product and end customer within 30 days, it joins
that demand instead of creating one. The demand keeps `quantity` = the biggest ask (what the market really needs)
and `asked_total` = the sum of the requests (the echo), so the KPI is honest: three traders asking 1,000 kg for one
project is 1,000 kg of market demand, not 3,000.

`metal.demand.planning` turns open demands into the client's LC planning table: per product, confirmed demand
(confidence high) against potential demand, current free stock, goods already on a confirmed purchase order, the
shortfall, and a suggested review (buy / watch / covered). The suggestion is deliberately advisory — lead time, MOQ,
price and working capital stay with the purchase team.

`coverage` on a request is computed (stock moves constantly) with a `search=` method, because a stored value would
be stale; the method handles Odoo 19's `in` + OrderedSet normalisation.

## AD-20 Demand we could not serve is data, not a calculation (client 2026-09-21)

Odoo forgets a sale that never happened, so lost demand is captured as records in `metal.demand.shortage`
(product, short code snapshot, form, asked / served / short, customer, salesperson, warehouse, reason, links).
Two producers write it: `sale.order._mt_sync_to_delivered()` (the single place where ordered becomes delivered) and
the four decisions of `metal.order.query`. The report is then plain Odoo list / pivot / graph with group-by, plus an
Excel export through the bundled `xlsxwriter`; no SQL view is needed because the rows are already one per event.

The short code is Odoo's own `default_code` (unique per company, still editable) with a **Generate** button that
continues the numbering of the category prefix — no second code field to keep in sync.

The rest of a partly cut mother coil is moved to a **leftover form** by two count adjustments (input form −1,
leftover form +1), so one physical coil is never counted twice and the report can separate mother / child / leftover.

## AD-15 One lot per coil (client 2026-09-21)

Coils never weigh the same, so a form can be marked `metal.product.form.mt_track_single` ("Own Lot per Item").
For such forms every physical item gets **its own lot** with its own weight:

- receipt: the button *Split into Coils* turns one move into one line per coil, named `<LC>-01, -02...`
  (`stock.lot._mt_next_lot_names`), each weighed by the store before validating;
- sale: *Choose Coils* (`metal.coil.picker`) lists the free coils with lot, location, LC and weight; the ticked ones
  set the line weight to their real total and are kept in `sale.order.line.mt_lot_ids`;
- confirmation: `sale.order.action_confirm` reserves exactly those lots (`_mt_reserve_chosen_coils`, move lines are
  created per lot, which reserves the quant) and asks once (`metal.lot.choice`) when no coil was chosen — skippable;
- delivery: `button_validate` asks the same question when the order stayed silent, then validates with
  `mt_lot_asked` in the context. Programmatic callers (tests, demo loader, walkthrough) answer it like the SMS popup.
- Pieces keep one shared lot: only forms ticked as single-tracked are split.

## AD-16 The order follows what really left (client 2026-09-21)

`sale.order._mt_sync_to_delivered()` sets ordered = delivered both ways, keeps the agreed price (AD-13), moves the
coil count and updates **draft** invoices; posted invoices are left alone and the chatter says to create the invoice
or credit note from the order. It is reached from three places: the *Match Order to Delivered* button, the new
*No Backorder + Update Sales Order* button on the backorder popup, and automatically at `_action_done` when more
was delivered than ordered.

## AD-17 Previous due is never a priced line

A priced line would book the same money as new revenue and leave the old invoice open. The order gets a **note line**
(`display_type='line_note'`, `mt_is_due_note`) listing the unpaid invoices, and the invoice gets
*Pay with Previous Dues*, which opens the standard payment register over this invoice plus the customer's open ones
(`group_payment`), so one payment settles them all.

## AD-14 Multi-company and branches

Two Odoo patterns, each used where it belongs (checked against core: `stock` keeps strict company equality,
`account.journal` / `account.account` use `models.check_company_domain_parent_of`).

- **Stock is strictly per company**: warehouses, locations, quants, processing orders, count adjustments and both
  ledger views. A branch keeps its own warehouses, its own coil/piece counts and its own reports. The form report
  takes the company from the warehouse's location (not from the move), so one warehouse is never split in two rows.
- **The LC is a financial master document and is branch-aware**: `metal.lc._check_company_domain =
  models.check_company_domain_parent_of`, record rule `[('company_id', 'parent_of', company_ids)]`, `parent_of` in the
  PO and landed-cost domains. A head-office LC can be used by its branches; a sister company never sees it.
- **Company follows the document**: `metal.process.order.company_id` is computed from `warehouse_id`
  (no `default=`, which would win over the compute), so a branch warehouse puts the order in the branch.
- Every model with `check_company=True` fields sets `_check_company_auto = True` — without it Odoo never runs
  `_check_company` (`odoo/orm/models.py:4517`, `:4744`) and mismatches pass silently.
- Customer due already sums the receivable over the company tree (`company_id child_of company.root_id`, AD-6).
- `metal.process.output` has its own multi-company rule; the sourcing wizard only offers warehouses of the move's company;
  the processing sequence is read `with_company()` so a per-company sequence is honoured.

## AD-13a Factory app = the same processing orders, its own door

The cutting floor gets a home-screen app *Factory* (`menu_factory_root`, `groups=group_process_user`) with
*Cutting* (`action_metal_factory_cutting`: kanban grouped by state, then list and the existing form) and
*Coil & Piece Stock*. No new model, no second form — a worker with Inventory user + Coil Processing sees only
these two screens, and nothing about prices, LC profit or customer due.

## AD-13 Quantity changes keep the agreed price

Writing `product_uom_qty` on a confirmed sale line makes Odoo recompute `price_unit` from the pricelist. Match Order to
Delivered and the credit decision of Adjust Returns write `price_unit` and `discount` back in the same write (found by the
guide walkthrough, 2026-09-16: 340 fell back to the 330 list price).

## KPI analysis and PDF — 2026-09-23

`metal.kpi.dashboard` remains a transient form, including existing record URLs. Filter-dependent computed fields render a shared escaped QWeb chart and grouped table; details use read-only computed relations. `_read_group` aggregates request/demand and standard `sale.report` rows. No copied persistent reporting data or Enterprise dependency. Native graph/pivot/list actions carry the same domains and selected grouping. PDF uses the same QWeb analysis template.

Source checks: Odoo `sale/report/sale_report.py:51` exposes `order_reference` with `count_distinct`; `:100` normalizes quantity to product UoM. `product/models/product_product.py:875` provides name/code autocomplete. `base/models/ir_actions_report.py:1153` provides the report action. Low stock has no customer dimension; sales report access is never elevated.

## AD-28 Variant selling price overrides the attribute extra price (2026-10-04)

**Decision:** a stored `mt_variant_price` on `product.product`; when set, `price_extra` (computed) becomes `mt_variant_price - list_price`.
**Why there:** Odoo prices a variant as `list_price + price_extra` everywhere (`lst_price`, `_price_compute` for pricelists, `_get_attributes_extra_price` for sale lines), so one overridden value covers every use without touching sale or pricelist code.
**Trap avoided:** core `_set_product_lst_price` writes `lst_price - price_extra` into the *template's* `list_price`, repricing every variant. For a variant with its own price the inverse now edits `mt_variant_price`.
**Not a feature group (AD-12):** a field on the product form is not an entry point; product edit rights already decide who can type a price. 0 means "not set".

## AD-29 Shipping lists: part shipments, the LC at the port (2026-10-05)

**Decision:** `metal.packing.list` (UI "Shipping List") is created from the purchase order with the goods and kg sent (`metal.packing.list.goods`); name = order name + letter, joined side by side for several orders, then `-quality` when a quality is set; the letter of an order is the first unused A, B, C... among its active lists. The coil rows (label, N.W, G.W) are entered when the goods reach the port; *Validate Delivery* needs the LC, (an order's `mt_lc_id` only keeps its FIRST LC, informationally), creates a shipment (so landed costs stay per shipment) and receives every row through the existing per-coil engine (`action_receive`: lot = label, backorder for the unsent rest).
**Why the order carries the LC:** every LC figure (purchased value, receipts, costing, lots) already hangs on `purchase.order.mt_lc_id`; setting it at validation keeps them correct without a second linking model. The limit is one LC per order.
**Port / factory:** standard two-step reception (Input = Port); nothing custom.


## AD-30 The vendor bill carries the LC and TT payments; they are the cost of the goods (2026-10-05)

**Decision:** the supplier invoice of a shipping list is a real vendor bill (`account.move.mt_packing_id`), created from the goods sent, not from receipts. `account.payment` gets `mt_payment_kind` (LC / TT) and `mt_rate`; the register-payment wizard asks both (LC brings the rate of the payment date, TT is asked) and `_prepare_move_lines_per_type` books the payment at that rate (Odoo's `force_balance`). The list reads its totals from the bill's reconciled payments.
**LC payment:** the bank pays the LC once for several deliveries; `metal.lc.payment` (wizard on the LC) shares the amount over the posted bills of the lists under it (pro rata by amount due, editable, must add up) and registers one payment per bill through the same register-payment wizard (kind lc, same rate and date, `mt_lc_id` set).
**Why not Odoo's rates:** Odoo keeps one rate per currency per day, so an LC rate and a TT rate on the same day cannot both be stored there.
**Cost:** by itself, when the bill is fully paid and the goods received (`account.partial.reconcile.create` and the end of `action_validate_delivery` call `_mt_try_auto_cost`, which never stops a payment or a delivery: a failure is written on the list), `_mt_payments_in_goods` adds `paid - receipt value` (company currency) as one capitalised cost line (type PAY, shared by invoice value) on the shipment's landed cost; stock then carries what was paid (checked against `standard_price`). Its credit account is the exchange difference account Odoo debited on reconciliation (`_mt_exchange_account`), so profit is untouched with automated valuation (tested: the stock account carries exactly what was paid, the exchange accounts net to zero).
**Receipt value:** Odoo 19 adds a validated landed cost into `stock.move.value`, so the receipt value subtracts done landed adjustments (`cost_per_kg` used to count them twice).
**Open:** estimate before the TT is paid.

## AD-31 Landed charges are vendor bills that land themselves (2026-10-05)

**Decision:** a charge (`metal.lc.cost.line`) can get a real vendor bill (`bill_id`; one bill per supplier and currency, lines linked by `account.move.line.mt_cost_line_id`). `account.move._post` confirms the charges at the real bill amount (rate from the bill's company-currency balance; a charge already in the goods gets the difference through the existing final-bill path) and `metal.lc.shipment._mt_try_auto_landed` puts confirmed, billed, capitalised charges into the received coils through the shipment's landed cost, shared by invoice value; it also runs at the end of `action_validate_delivery`. A charge with a bill is not booked a second time by the optional journal entries (AD-23).
**Valued by lot:** like the payments, the automatic landing needs "Valuation by Lot/Serial" with average cost, otherwise one delivery's charges would change the whole product; it leaves a note instead and the manual button stays.
**Accounting:** the bill debits the charge product's expense account and the landed cost credits the same account, so the bill nets out of profit and the stock carries the charge (Odoo's own landed cost design).
**Report:** `metal.landed.cost.report`, SQL view over validated landed costs, one row per product line.

## AD-32 The LC belongs to the shipment, not to the order (2026-10-06)

**Decision:** the client's later shipments of one order come under a NEW LC (or the old one). So the LC of a coil is the LC of its shipping list: `_prepare_new_lot_vals` takes it from `mt_packing_line_id.packing_id.lc_id`; `metal.lc.all_purchase_ids` (computed) = orders put on the LC by hand + orders with goods sent under it; `_mt_purchase_parts()` counts, per LC, only the goods sent under it (legacy hand-linked orders without any shipping list still count whole); receipts are those of the LC's shipments (+ legacy orders'). `purchase.order.mt_lc_ids` shows every LC of an order; `mt_lc_id` keeps the first. The old rule "one order, one LC" is gone.

## AD-33 Cutting on Manufacturing: a bridge module, MO without BoM (2026-10-13)

The client's management wants Odoo Manufacturing + Shop Floor instead of the module's Factory (AD-3 foresaw it).
`dotbd_metal_trade_mrp` (depends `dotbd_metal_trade`, `mrp`, `mrp_account` — all LGPL, so AD-1 holds; the base
module stays free of MRP). Details and evidence: `04_MRP_SHOP_FLOOR_PLAN.md`.

- A cutting order is an `mrp.production` with `mt_is_cutting`, **no BoM** (a BoM cannot make a product out of itself,
  `mrp/models/mrp_bom.py:133`; a BoM-less MO can — tried), an input coil and `metal.cut.output` rows.
- Odoo's moves are built from the rows at *Send to Machine* (`_mt_cut_build`, draft only: `_compute_move_finished_ids`
  rebuilds finished moves on every change while draft, `mrp_production.py:846`) and synced again at done
  (`_mt_cut_prepare_done`), because real weights come after the cut.
- Main product = the input product when it is among the outputs, else the first output; other products are
  by-product moves. Several forms of the main product cannot be by-products (`_compute_move_byproduct_ids`), so
  `stock.move._action_done` rewrites every output move's lines from the rows at the last moment — after
  `_post_inventory` set its single line (`mrp_production.py:1919`).
- Cost: `_cal_price` override — (consumed value + `workorder._cal_cost()`) / good kg, a scrap product keeps its own
  cost; stored unrounded in `mt_process_unit_cost` and read by `_get_value_from_production`.
- `button_mark_done` is overridden, so Shop Floor's *Close Production* posts a cutting order the same way.
- Leftover, wastage modes and the output lot (name + LC + shipment of the input) are the Factory's rules, ported.
- `metal.mrp.setup` (one click, idempotent): implied groups for Work Orders / By-Products / Unlock, forms, three work
  centres, four `metal.cut.kind`, Manufacturing user for processors, Factory menus hidden, Shop Floor installed if present.
- **Shop Floor (Enterprise) is its own add-on**, `dotbd_metal_trade_shop_floor` (depends the bridge + `mrp_workorder`,
  `auto_install`), so the bridge stays Community. It patches `MrpDisplayAction.fieldsStructure`
  (`mrp_workorder/static/src/mrp_display/mrp_display_action.js:18`) to load the cutting fields and extends the
  `mrp_workorder.MrpDisplayRecord` template with a block + a button that opens a short form
  (`action_mt_shop_floor_outputs`). *Close Production* calls `button_mark_done` with no helping context
  (`mrp_display_record.js:351`) — covered by a test; the lot to produce is set at *Send to Machine* so the card
  never asks for one.
- **Steps and running costs (2026-10-13).** A kind of cut has `step_ids`; each becomes an `mrp.workorder`
  (weighing is a work centre, so the crane scale shows in Shop Floor). Running costs are `metal.workcenter.cost`
  lines; per-hour lines are summed into the standard `costs_hour` (so `workorder._cal_cost()` and Odoo's reports
  agree), per-kg lines are added in `_cal_price` over the kg consumed. The breakdown is stored as HTML on the order.

