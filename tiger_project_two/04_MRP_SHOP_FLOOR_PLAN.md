# 04 — Cutting on Odoo Manufacturing + Shop Floor (proposal, 2026-10-13)

Status: **built 2026-10-13** as `addons/dotbd_metal_trade_mrp` (19.0.1.0.0, 8 tests). The Shop Floor add-on
`addons/dotbd_metal_trade_shop_floor` (Enterprise, auto-install, 19.0.1.0.0, 2 tests incl. a browser run of the real
Shop Floor) is **built**: the card shows kind of cut / lot / outputs and opens a short "What came out" form. Defaults taken for
§4: length-wise pieces are separate products or a form (both work), crating is a real operation, hourly cost is set in
the setup, old processing orders are finished in the old screen.

Original proposal: The client's management asked not to use the module's own *Factory*
(`metal.process.order`, 03 AD-3 / AD-13a) because Odoo already has Manufacturing and Shop Floor.
03 AD-3 foresaw this: "use MRP if the client later wants work centres, labour cost or planning of cutting".

## 1. What was checked (Odoo 19 source + a throwaway database, 2026-10-13)

| Fact | Evidence |
|---|---|
| `mrp`, `mrp_account` are LGPL (Community); Shop Floor = `mrp_workorder` is OEEL (Enterprise) | manifests |
| A BoM cannot make a product out of itself (cycle check) | `mrp/models/mrp_bom.py:133` |
| A Manufacturing Order **without a BoM** may consume product P and produce P | tried: MO, 1900 kg of lot LC-001 consumed, order confirmed, reserved, done |
| By-products of other products work, and keep the lot name | tried: sheet product, lot `LC-001`, 3 pieces counted in the ledger |
| A second line of the **same** product cannot be a by-product | `_compute_move_byproduct_ids` + `_cal_price` `ensure_one()` |
| Standard cost split is a fixed % per by-product (`cost_share`), not by kg | `mrp_account/models/mrp_production.py:57` |
| Work-centre time cost is added to the finished cost | same method, `work_order._cal_cost()` |
| Rewriting the finished move's lines by hand before *Mark Done* is undone by Odoo | tried: finished move ended at 0 kg, no cost on by-products |

So standard MRP cannot do the client's cutting by configuration alone. Missing: several forms of one product
out of one order, coil / piece counts, the LC lot on every output, cost by kg, leftover of the mother coil.

## 2. Proposed design

A bridge module **`dotbd_metal_trade_mrp`** (depends `dotbd_metal_trade`, `mrp`, `mrp_account`; Community, so 03 AD-1
holds) and a small optional **`dotbd_metal_trade_shop_floor`** (depends the bridge + `mrp_workorder`, auto-install)
for the Enterprise Shop Floor screen. The base module stays free of MRP.

- **Cutting = a Manufacturing Order without BoM** of type *Cutting*: input coil (product, lot, kg), an **Outputs**
  table like today's (product, form, count, kg, put-in location), wastage with the same three modes.
- At *Mark Done* the bridge builds the moves from the Outputs table: first output = finished product, other products =
  by-products, extra forms of the same product = extra lines of the finished move; every output gets the input lot
  name / LC; cost is shared **by kg**, work-centre time included.
- **Leftover**: only the kg used is consumed; the rest of the mother coil stays in stock and its count moves to the
  *Leftover Coil* form (today's `_mt_mark_leftover`).
- **Work orders** come from the kind of cut, so the order appears in Shop Floor at the right machine.
- The old Factory menus are hidden when the bridge is installed; done processing orders stay readable.

## 3. One-click setup ("Set up Manufacturing for cutting")

| Sets | Value |
|---|---|
| Settings on | Work Orders, By-Products, Unlock Manufacturing Orders; Shop Floor + Timer when Enterprise |
| Settings left off | Work Order Dependencies, Subcontracting, Quality, Barcode, Allocation Report, MPS (each can be turned on later) |
| Forms (UoM) | Mother Coil, Leftover Coil, Coil, Piece, Length-wise Piece, Crate (missing ones are created) |
| Work centres | Slitting Line, Cut-to-Length Line, Packing / Crating (names and hourly cost editable) |
| Kinds of cut | Mother Coil → Coils (Slitting) · Coil → Pieces (Cut-to-Length) · Coil → Length-wise Pieces (Cut-to-Length) · Pieces → Crate (Packing) |
| Access | Manufacturing User for people who had Coil Processing |

Idempotent: pressing it again only adds what is missing.

## 4. Open questions for the client

1. Are length-wise pieces separate products (variants with a *Length* attribute) or a form of the same product?
2. Is crating a real operation (labour, time) or only a way of counting pieces?
3. Should machine / labour time add to the cost per kg, and at what hourly rate?
4. Are open processing orders to be finished in the old screen, or migrated?
