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
