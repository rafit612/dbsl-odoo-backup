# 06 · Invoices, payments, refunds

Module: `dotbd_ecommerce_account` (depends `dotbd_ecommerce_connector`,
`account`, `sale`; `auto_install: True`). Also owns the tax map from 04.

## F-06.1 Payment-method mapping + workflow policy

Table `dotbd.ecommerce.payment.map`, filled by **Load Shop Settings**
(`GET payment_gateways`):

| Field | Example |
|---|---|
| `woo_gateway_id` / title | `bkash` / bKash, `cod` / Cash on delivery |
| `journal_id` | Bank: bKash merchant, or none for COD |
| `policy` | `confirm` · `confirm_invoice` · `confirm_invoice_paid` |
| `paid_statuses` | statuses that mean paid (default processing, completed) |
| `payment_term_id` | optional |

Defaults: `cod` → `confirm`; every other gateway → `confirm_invoice_paid`.

## F-06.2 Automatic workflow

Runs from the queue after an order is created and its status action is `confirm`:

| Step | Odoo 19 call (verified) |
|---|---|
| confirm | `order.action_confirm()` |
| invoice | `order._create_invoices()` (`sale/models/sale_order.py:1550`) then `move.action_post()` |
| payment | `self.env['account.payment.register'].with_context(active_model='account.move', active_ids=move.ids).create({'journal_id': ..., 'payment_date': woo date_paid_gmt, 'amount': woo total})._create_payments()` (`account/wizard/account_payment_register.py:1216`) |
| reference | payment `memo` = WooCommerce `transaction_id` |

- Each step is idempotent: skip invoice if `order.invoice_ids` has a posted
  customer invoice; skip payment if `move.payment_state in ('paid', 'in_payment')`.
- Batch: orders from one cron run are processed in chunks with a savepoint per
  order. `action_confirm` / `_create_invoices` accept recordsets (no `ensure_one`),
  so group orders with the same policy.
- A failure (e.g. locked period) → queue line failed with the Odoo error; the order stays confirmed.

## F-06.3 Refunds: WooCommerce → Odoo

Webhook `order.updated` with `refunds[]` or status `refunded` →
`GET orders/<id>/refunds` → for each refund not bound (`account.move` ↔ refund id):

- Full refund → `account.move.reversal` wizard
  `.create({'move_ids': inv.ids, 'journal_id': inv.journal_id.id, 'reason': ...}).refund_moves()`
  (`account/wizard/account_move_reversal.py:176`).
- Partial refund with `line_items` → credit note with only those lines/qty.
  Amount-only refund → credit note with one line on `refund_product_id` (service).
- Post it; register the outgoing payment on the mapped journal if the gateway refunded.
- Order without an invoice → only a chatter note plus `ecommerce_refunded_amount`.

## F-06.4 Refunds: Odoo → WooCommerce

On `account.move.action_post()` of a credit note whose origin invoice belongs to a shop order:
queue `export_refund` → `POST orders/<id>/refunds`
`{"amount": "150.00", "reason": "...", "api_refund": false, "line_items": [...]}`.

- **`api_refund: false` always.** With `true`, WooCommerce asks the payment gateway to
  move money; money is refunded in Odoo/bKash, not from the connector. Re-check
  the `api_refund` default in the WooCommerce REST docs at build time.
- Bind the credit note ↔ refund id, so the webhook from 06.3 does not create a second credit note.

## Views

- Shop form page *Payments* (mapping list, inline editable, `journal_id` domain
  `[('type', 'in', ('bank', 'cash'))]`).
- Sale order *E-commerce* page: payment method, paid on shop (date), refunded amount.

## Tests

- bKash order `processing` → invoice posted + paid, amount == Woo total.
- COD order `processing` → confirmed, no invoice.
- Replay the same webhook twice → one invoice, one payment.
- Woo partial refund 100 of 500 → credit note 100; Odoo credit note → one POST with `api_refund false`, no loop back.

## Skills used

`odoo-development` (wizards from code, batch methods, locked-period errors),
`api-and-interface-design` (idempotency, three outcomes on refund POST: record the
intent before calling out), `ux-interface-design` (policy as one selection with safe defaults).
