# DotBD E-commerce Connector — Accounting

Capability bridge for `dotbd_ecommerce_connector`. Auto-installs the moment
both it and Accounting (`account`) are present.

## What it adds

* **Tax mapping** (*E-commerce → Shops → a shop → Taxes*): each WooCommerce
  tax rate id (from an order line's `taxes[].id`) mapped to an `account.tax`.
  A line whose rate has no mapping imports without tax — the core module's
  total-mismatch guard then flags the order, the same way a missing
  shipping/fee product does. It does not fail the whole order: one unmapped
  rate among many orders in a bulk sync must not abort the batch.
* **Payment-method mapping** (*Payment Methods* on the same page): each
  WooCommerce `payment_method` mapped to a journal and a policy —
  **Confirm only** (e.g. Cash on Delivery), **Confirm + invoice**, or
  **Confirm + invoice + payment** (default for an unmapped gateway).
* **Automatic workflow**: once an order is confirmed and the shop reports it
  paid (`processing`/`completed`), the invoice is created and posted, and a
  payment is registered on the mapped journal — no manual step. Every stage
  is idempotent: re-processing an already-invoiced/paid order (a webhook
  replay, or the polling cron catching what a webhook already handled) does
  nothing extra.

## How it plugs in

No new import/webhook code — it overrides three extension points the core
module already exposes for exactly this purpose:

* `_woo_product_order_line_values` / `_woo_shipping_order_line_values` /
  `_woo_fee_order_line_values` — adds `tax_ids` to the line built by core.
* `_woo_import_order_record` — after the core create-or-update logic runs
  (`super()`), runs the accounting workflow on the resulting order.

## Refunds

A WooCommerce refund on an order that has a posted invoice becomes a credit
note: a **full** refund (amount within a few cents of the invoice total)
mirrors the invoice's own lines via the standard reversal wizard; anything
else is a single line on a configurable **Refund Product** (*Payment
Methods* page), and its `sale_line_ids` are carried over from the mirrored
lines so it still shows up on the order's own invoice list (`sale.order`
finds its invoices/credit notes through that link). If the gateway has a
journal mapped, the refund payment is registered too. A refund on an order
with no posted invoice (e.g. cancelled before ever being invoiced) is just
tracked as an amount on the order.

The other direction: posting a credit note in Odoo for a shop order queues
it, and the sync-queue worker sends it to WooCommerce as
`orders/<id>/refunds` with `api_refund: false` — it records the refund on
the shop, it never asks the payment gateway to move money a second time.
Posting never calls the shop itself: if the shop is down the credit note
still posts, and the queue retries the export (3 attempts, then an activity
on the shop). The sync-queue worker cron must be active for this. A credit note this module created FROM a WooCommerce
refund is bound to that refund the moment it's created (before it's even
posted), specifically so this export never fires for it and loops.

## Taxes are always explicit

Every imported line gets its taxes written explicitly: the mapped ones, or
none. Accounting gives each new product the company's default sales tax, and
Odoo would otherwise put that tax on a shop line WooCommerce reported as
untaxed. The same goes for the single line of a partial-refund credit note,
which credits exactly the refunded amount.

## Not yet built

* Delivery/tracking and order cancellation sync — `dotbd_ecommerce_delivery`.
* Exact per-product partial refunds (which specific lines/quantities were
  refunded) — today every partial refund is a single amount-only line.

## Version history

* **20.0.1.2.0** — Audit fixes (2026-11-29). Order, shipping, fee and
  partial-refund lines no longer pick up the product's default sales tax
  when WooCommerce reported none (or an unmapped rate) — the invoice used to
  come out higher than the shop total. Refunds created in Odoo go through the
  sync queue instead of a direct call during posting, so a shop outage can no
  longer lose one.
* **19.0.1.1.0** — Refunds, both directions (see above). Real bug found and
  fixed while building this: the export hook and the import path's own
  binding call raced for the same credit note because the binding happened
  after `action_post()` instead of before — fixed by binding first.
* **19.0.1.0.0** — first release: tax mapping, payment-method mapping,
  automatic invoice + payment workflow.
