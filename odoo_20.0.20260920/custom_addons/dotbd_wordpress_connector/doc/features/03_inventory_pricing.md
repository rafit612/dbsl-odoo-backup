# 03 · Stock & prices to WooCommerce

Module: `dotbd_wordpress_stock` (depends `dotbd_wordpress_connector`, `stock`,
`sale_stock`; `auto_install: True`). Kit support goes in
`dotbd_wordpress_mrp` (depends `mrp`, auto-install).

## F-03.1 Stock push

**User sees:** on the shop form, a *Stock* tab. It has one choice (Free to use /
On hand / Forecast, default **Free to use**), a warehouse list (default: the
company's warehouse), a buffer (e.g. keep 2 back) and a **Push stock now** button.
Each product binding shows *Last pushed qty*.

**Odoo 19 connection:**

| Need | Odoo 19 source |
|---|---|
| quantity | `product.product.free_qty` / `qty_available` / `virtual_available` read with `with_context(warehouse_id=[...])` (`stock/models/product.py:77`) |
| what changed | override `stock.move._action_done` (`stock/models/stock_move.py:2237`), plus `_action_assign` / `_do_unreserve` for free qty. Only **mark** products dirty (`ecommerce.stock.dirty` table or a `stock_dirty` boolean on the binding), no API call inside the transaction |
| inventory adjustments | applied through moves in 19, so the `_action_done` hook covers them |
| push | queue job `export_stock` created per backend by a 5-min cron; compares with `binding.last_pushed_qty` and sends only differences |

Payload: `POST products/batch {"update": [{"id": 12, "manage_stock": true, "stock_quantity": 7}]}`.
Variations: `POST products/<parent>/variations/batch`. Chunk to **100** items
(`woocommerce_rest_batch_items_limit`).

Rules:
- Never send negative stock: `max(0, qty - buffer)`.
- A product without a binding is not created on the shop by a stock push.
- Wrap in the queue (01): network failure retries without blocking a picking validation.

## F-03.2 Kits (BoM)

In `dotbd_wordpress_mrp`: a product whose `bom_ids` has `type='phantom'`. Its
quantity is the number of kits the components allow. Use
`bom._explode()` / `mrp` kit qty compute (`qty_available` already returns
kit qty for phantom BoMs in 19; verify in `mrp/models/product.py` before coding).

## F-03.3 Price push

**User sees:** *Prices* tab: a pricelist (default: none = list price) and a
*Sale price pricelist* (optional). **Push prices now**.

- Regular price: `pricelist._get_product_price(product, 1.0)`.
- Sale price: second pricelist, sent only when it is lower than the regular price.
- Currency: the pricelist currency must equal the shop currency
  (`GET data/currencies/current`); otherwise block the push with an inline error.
- Trigger: the same dirty mechanism on `product.product` write of `lst_price` /
  pricelist item write. Recompute for the pricelist's products.

## Views

- Shop form tabs *Stock* and *Prices* via `<xpath expr="//notebook" position="inside">`
  from the bridge module. The core form keeps a `<notebook>` for that.
- Binding list: columns `last_pushed_qty`, `last_pushed_price`, `stock_dirty`.

## Tests

- Validate a receipt of 5 → binding dirty → cron → one batch request with 5.
- Reserve 3 on a sale order (free qty) → push 2.
- 250 dirty products → 3 batch calls (100/100/50).
- Pricelist currency ≠ shop currency → `UserError`, no call.

## Skills used

`odoo-development` (override `_action_done` with `super()` first, batch/chunk rules,
no network I/O inside the ORM transaction), `api-and-interface-design` (batch contract,
idempotent PUT of absolute quantities, never deltas), `ux-interface-design` (defaults
preselected: Free to use + company warehouse).
