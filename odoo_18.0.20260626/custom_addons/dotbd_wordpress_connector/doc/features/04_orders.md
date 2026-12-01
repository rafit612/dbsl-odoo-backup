# 04 · Orders — exact totals, status mapping

Module: `dotbd_wordpress_connector` (depends `sale_management`). Carrier-based
shipping lines are in `dotbd_wordpress_delivery` (07).

**Today:** only `line_items` are imported, so the Odoo total is wrong whenever an
order has shipping, fees, coupons or tax. Variation lines bind to the parent
product. This is Phase 1 and comes before any new feature.

## F-04.1 Order lines that add up

| WooCommerce order field | Odoo 19 `sale.order.line` | Product |
|---|---|---|
| `line_items[]` (`variation_id` if > 0, else `product_id`) | normal line, `price_unit = subtotal / qty` (before coupon) | bound variant (02) |
| `line_items[].total` < `subtotal` | `discount` % = `(1 - total/subtotal) * 100` | same line |
| `shipping_lines[]` | line with `is_delivery=True` (core) or carrier line (07) | backend `shipping_product_id` (service) |
| `fee_lines[]` (positive) | line | backend `fee_product_id` |
| `fee_lines[]` (negative) | line with negative price | backend `discount_product_id` |
| `coupon_lines[].code` | written to `ecommerce_coupon_codes` (Char) on the order; the amount is already in the line discounts | — |
| `customer_note` | `note` | — |
| `payment_method`, `payment_method_title` | `ecommerce_payment_method_id` (mapping, see 06) | — |
| `number`, `id`, `order_key` | `client_order_ref`, binding, `ecommerce_order_key` | — |

Products for shipping/fee/discount are created by `data/product_data.xml`
(`noupdate="1"`, so users can rename them) and preselected on the backend.

## F-04.2 Taxes

WooCommerce sends `prices_include_tax` and per line `taxes[{id, total}]`, and
`tax_lines[{rate_id, label, rate_percent}]` on the order.

Mapping table `dotbd.ecommerce.tax.map` (backend, `woo_rate_id`, `label`,
`rate_percent`, `tax_id` → `account.tax`). **Load Shop Settings** (`GET taxes`) fills it.
Auto-match: sale tax with the same `amount` and `price_include_override` matching
the shop (`account/models/account_tax.py:142`).

- `tax_ids` on each line = mapped taxes of that line's `taxes[].id`, **always
  written explicitly** — an empty set when the line has no taxes or none of its
  rates is mapped. Leaving `tax_ids` out is not "no tax": Odoo recomputes it
  from the product, and `account` gives every new product the company's
  default sales tax, which WooCommerce never charged.
- Shipping line taxes from `shipping_lines[].taxes`; fee lines from `fee_lines[].taxes`.
- No mapping for a rate → the line imports **without** that tax and the order
  imports; the total guard (F-04.3) then flags it (red ribbon + chatter note).
  Decided 2026-11-29 over sending the whole order to a failed queue line: one
  unmapped rate must not hold back an otherwise correct order, and the flag
  is visible on the order itself, where someone fixing it will look.
- Needs `account` for `account.tax`. The tax map lives in `dotbd_wordpress_account`
  (06), and the core imports without taxes when that module is absent. Document this.

## F-04.3 Total guard

After creating the order: `float_compare(order.amount_total, woo total,
precision_rounding=currency.rounding)`. If different:
- keep the order as a quotation (do not confirm),
- set `ecommerce_total_mismatch = True` (stored, filterable),
- post a chatter note with both totals and the difference.

Search filter *Total mismatch* on sale orders.

## F-04.4 Status mapping

Replace `WOO_ORDER_STATE` with `dotbd.ecommerce.order.status.map`
(backend, `woo_status`, `import_order` bool, `odoo_action` selection:
`draft` / `confirm` / `confirm_invoice` / `cancel` / `ignore`).
Default rows (data per backend on create):

| WooCommerce | Import | Action |
|---|---|---|
| pending | no | ignore (unpaid, will change) |
| on-hold | yes | draft |
| processing | yes | confirm |
| completed | yes | confirm (06 may invoice) |
| cancelled / failed | only if already imported | cancel |
| refunded | only if already imported | handled by 06 |
| checkout-draft | no | ignore |
| custom statuses (`GET` from `reports/orders/totals`) | no | ignore, shown as red rows to map |

Rule kept from v1: an imported order is never rewritten. Only the status
action and refunds (06) change it afterwards. Edits on the shop after import → chatter
note *"Changed on the shop after import: …"*.

## Views

- `sale.order` form: *E-commerce* page (shop, WooCommerce number with link to
  `<shop>/wp-admin/post.php?post=<id>&action=edit`, payment method, coupons,
  mismatch ribbon `widget="web_ribbon"` with `invisible="not ecommerce_total_mismatch"`).
- Search: filters *From shop*, *Total mismatch*; group by *Shop*.
  Use a bare `<group>` for group-bys (19 RelaxNG rejects `expand`).

## Tests

Fixtures from the local shop (`./wp-bootstrap.sh`) saved as JSON:
- order with shipping 60 + COD fee 20 + coupon 10% → Odoo total == Woo total.
- tax-inclusive shop, 15% VAT → totals equal; no mapping → imported untaxed, total mismatch flagged.
- variation line → variant, not parent.
- `on-hold` → draft; later `processing` → confirmed once (idempotent).

## Skills used

`odoo-development` (sale.order.line creation in batch `vals_list`, `noupdate` data,
float_compare), `api-and-interface-design` (validate Woo payload shape at the boundary),
`ux-interface-design` (mapping rows shown red until mapped, ribbon instead of text).
