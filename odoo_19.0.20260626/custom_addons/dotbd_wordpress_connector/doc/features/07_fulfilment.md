# 07 · Delivery, tracking, cancellation

Module: `dotbd_wordpress_delivery` (depends `dotbd_wordpress_connector`,
`stock_delivery`; `auto_install: True`).

## F-07.1 Shipping method → carrier

Table `dotbd.ecommerce.shipping.map` (backend, `woo_method_id` e.g. `flat_rate`,
`woo_instance_id`, title, `carrier_id` → `delivery.carrier`). Filled from
`GET shipping/zones` + `shipping/zones/<id>/methods`.

On order import (replaces the plain shipping line from 04):
- `order.carrier_id = carrier`
- `order._create_delivery_line(carrier, price_unit=woo shipping total)`
  (`delivery/models/sale_order.py:239`). The price always comes from WooCommerce,
  never recomputed by the carrier's rate.

## F-07.2 Delivery done → WooCommerce `completed` + tracking

Hook: `stock.picking._send_confirmation_email` is called at the end of
validation (`stock_delivery/models/stock_picking.py:94`); `carrier_tracking_ref`
is set by then (`:146`). Override `_action_done` of `stock.picking`, call
`super()` first, then for outgoing pickings of shop orders:

- queue `export_status`:
  `PUT orders/<id> {"status": "completed"}` when **all** outgoing pickings of the order are done
  (backorders → wait, but post a note per partial shipment).
- `POST orders/<id>/notes {"note": "Shipped via Steadfast, tracking ABC123", "customer_note": true}`
  (WooCommerce e-mails the customer).
- Optional meta key for tracking plugins (backend field `tracking_meta_key`, e.g.
  `_wc_shipment_tracking_items`), off by default.

The status to send is configurable (`completed` by default). Some BD shops use a
custom *shipped* status and set `completed` on COD collection (09).

## F-07.3 Cancellation both ways

| Direction | Trigger | Action |
|---|---|---|
| Woo → Odoo | status map action `cancel` (04) | `order._action_cancel()` if no done picking; otherwise activity *"Cancelled on shop after shipping"* |
| Odoo → Woo | override `sale.order._action_cancel`, after `super()` | queue `PUT orders/<id> {"status": "cancelled"}` unless the context flag `ecommerce_from_shop` is set (prevents the echo loop) |

## Views

- Shop form page *Shipping* (mapping list).
- Picking form: *Shop status* (sent / pending / failed) with a retry button, visible only
  for shop orders.

## Tests

- Validate delivery with tracking → one PUT completed + one note with the tracking ref.
- Two pickings (backorder) → completed only after the second.
- Cancel in Odoo → PUT cancelled; the resulting `order.updated` webhook does not re-cancel or loop.

## Skills used

`odoo-development` (override order, `super()` first, context flags against loops),
`api-and-interface-design` (status PUT is absolute and idempotent),
`ux-interface-design` (status chip on the picking, not a paragraph).
