# Wordpress Connector DBSL — Features (WooCommerce ⇄ Odoo 19)

Feature catalogue for **Wordpress Connector DBSL** — WordPress/WooCommerce
only; Shopify and other platforms are out of scope for this product.
Each area has its own file with the user story, the Odoo 19 hook points,
views, WooCommerce endpoints and tests. The module split and build order are in
[INTEGRATION_PLAN.md](INTEGRATION_PLAN.md); the competitor analysis is in
[PLAN.md](PLAN.md).

Status: ✅ shipped · 🟡 partial · ⬜ planned. Phase = release in PLAN.md §4.
**Scope note:** this is an international product. No feature below assumes any
one country, currency or gateway. 09 is documented as an optional extension
*pattern*, not a scheduled deliverable — see its own status note.

**On the module name in the table below:** the code on disk today is still
`dotbd_ecommerce_connector` (its earlier, broader-scoped name, which also
still contains Shopify code). That technical name and the code are untouched
for now — see PLAN.md's note and INTEGRATION_PLAN.md §8 for the rename decision.

| # | Area | File | Odoo 19 module | Status | Phase |
|---|---|---|---|---|---|
| 01 | Foundation: shops, bindings, queue, logs, security | [features/01_foundation.md](features/01_foundation.md) | `dotbd_ecommerce_connector` | 🟡 | 1–3 |
| 02 | Catalogue: products, variants, categories, images, export | [features/02_catalogue.md](features/02_catalogue.md) | `dotbd_ecommerce_connector` | 🟡 | 2 |
| 03 | Stock & prices to WooCommerce | [features/03_inventory_pricing.md](features/03_inventory_pricing.md) | `dotbd_ecommerce_stock` | ✅ | 2 |
| 04 | Orders: lines, shipping, fees, coupons, taxes, status | [features/04_orders.md](features/04_orders.md) | `dotbd_ecommerce_connector` + `dotbd_ecommerce_account` (taxes) | 🟡 | 1/4 |
| 05 | Customers | [features/05_customers.md](features/05_customers.md) | `dotbd_ecommerce_connector` | 🟡 | 1 |
| 06 | Invoices, payments, refunds | [features/06_accounting.md](features/06_accounting.md) | `dotbd_ecommerce_account` | ✅ | 4 |
| 07 | Delivery, tracking, cancellation | [features/07_fulfilment.md](features/07_fulfilment.md) | `dotbd_ecommerce_delivery` | ⬜ | 4 |
| 08 | Real time: webhooks + queue | [features/08_webhooks.md](features/08_webhooks.md) | `dotbd_ecommerce_connector` | ✅ | 3 |
| 09 | Regional extensions — **extension pattern only, not scheduled** | [features/09_regional_extensions.md](features/09_regional_extensions.md) | none built; pattern shows how a future `dotbd_ecommerce_<region>` pack would plug in | 📐 pattern | not scheduled |
| 10 | Dashboard, meta-field mapping & listing | [features/10_dashboard_ux.md](features/10_dashboard_ux.md) | `dotbd_ecommerce_connector` | ⬜ | 5 |

## Feature list

### 01 Foundation
- ✅ One shop = one backend record (WooCommerce), multi-company
- ✅ Test Connection
- ✅ External-ID bindings (`backend, model, external id`)
- ✅ Sync log per run
- ✅ Binding uniqueness actually enforced (`models.Constraint`, with a migration
  that dedupes any rows a pre-fix database may hold) — shipped 19.0.1.1.0
- ⬜ Setup checklist on the shop form: connect → map → first import → go live
- ✅ Queue lines with per-record retry/skip — shipped 19.0.1.4.0
- ✅ Credentials readable only by managers — real gap found while wiring up
  webhooks (only `webhook_secret` was field-gated; `woo_consumer_key/secret`
  and `shopify_access_token` were not, so a "user"-role member could read
  them in plaintext via RPC despite the form masking them visually). Fixed
  by field-gating all four; consistent with the groups' own stated intent
  ("user" is documented as view-only, so this changes no legitimate workflow)
- ✅ Multi-company record rules on bindings, logs, queue and webhooks —
  shipped 19.0.1.4.0 (binding/log rules were the one item here still open;
  closed while adding the same rule for the two new models)

### 02 Catalogue
- ✅ Import simple products (name, SKU, price, description, archive state)
- ✅ Variable products → attributes, values, variants (matched to WooCommerce
  variations by attribute/value name; a re-import only adds, never removes,
  so a customised variant survives every sync)
- ✅ Category (single-valued, first WooCommerce category) and tags
- ✅ Images (first product image, downloaded once on first import)
- ✅ Export Odoo products → WooCommerce as draft or published, from a wizard
  reachable via product.template's own Action menu; re-export updates the
  same shop record; Publish/Unpublish/Re-export from the binding record
  (a product can be exported to more than one shop independently). Variable
  products are not exportable yet (refused with a clear error); neither is
  image export (WooCommerce needs a media id or URL, not inline data)
- ✅ Exported category sent by WooCommerce id (matched by name or created on
  the shop, then bound) — fixed 2026-11-29; WooCommerce drops a name-only category
- ⬜ Exclude a product from sync

### 03 Stock & prices
- ✅ Push stock: free-to-use / on hand / forecasted, chosen warehouses, safety
  buffer, batched at 100 (`dotbd_ecommerce_stock`, auto-installs with
  `sale_stock`)
- ✅ **Real bug fixed:** WooCommerce-imported products weren't marked
  `is_storable`, so every quantity would have computed to zero forever — the
  stock module now sets it on both create and re-import
- ✅ Push regular + sale price from a pricelist; a sale price is only sent
  when it's genuinely lower
- 🟡 Every push sends a full current snapshot of every bound product, not
  just what changed since the last push — correct, but not the cheapest;
  per-product change-tracking is a later optimisation
- ⬜ Kit (BoM) quantity when `mrp` is installed

### 04 Orders
- ✅ Import orders → quotations / sales orders, follow confirm/cancel
- ✅ Shipping and fee lines (configurable products per backend); a negative
  fee becomes a negative-amount line rather than a separate discount product
- ✅ Coupon codes kept on the order; line prices read WooCommerce's
  post-discount `total` instead of the pre-discount `subtotal`
- ✅ Total mismatch guard: stored, filterable, red ribbon + chatter note
- ✅ Order lines prefer a variant-level binding (`variation_id`) before
  falling back to the parent product — ready for Phase 2's variant import
- ✅ Tax mapping — `dotbd_ecommerce_account`: each line's WooCommerce tax
  rate(s) mapped to an `account.tax`; an unmapped rate imports the line
  without tax and trips the total-mismatch guard, rather than failing the
  whole order
- ⬜ Status mapping table (editable) instead of a hard-coded dict — deferred,
  the dict already covers every standard WooCommerce status

### 05 Customers
- ✅ Import customers with billing address
- ✅ Match by email, then phone (E.164 via `phone_validation`) before creating
  a new contact — a guest checkout with a new email but a known phone no
  longer creates a duplicate
- ⬜ Company vs individual

### 06 Accounting
- ✅ Payment-method mapping (WooCommerce gateway → journal + policy:
  confirm-only / +invoice / +invoice+payment)
- ✅ Automatic workflow per gateway: confirm → invoice → post → payment,
  gated on WooCommerce's own "paid" statuses; every step idempotent (a
  webhook replay or the polling cron overlapping never double-invoices or
  double-pays)
- ✅ WooCommerce refund → credit note: full refund mirrors the invoice; a
  partial one is one amount-only line, with its `sale_line_ids` carried over
  so it still shows on the order's own invoice list — a real bug found by
  the test that checked exactly that
- ✅ Credit note in Odoo → refund recorded in WooCommerce (`api_refund:
  false`, never triggers the gateway); bound the moment it's created so the
  same refund is never both imported and exported (found and fixed a real
  ordering bug here: bind before posting, not after — see PLAN.md Phase 4)

### 07 Fulfilment
- ⬜ WooCommerce shipping method → delivery carrier
- ⬜ Delivery validated → order `completed` + tracking note
- ⬜ Cancel in Odoo → `cancelled` in WooCommerce

### 08 Real time
- ✅ Register webhooks from Odoo in one click (idempotent — re-running it
  updates existing topics rather than duplicating them)
- ✅ Signed webhook endpoint (HMAC-SHA256, `hmac.compare_digest`), replies 200
  immediately, processing always goes through the queue — verified with a
  real HTTP round trip (`HttpCase`), not a mocked request
- ✅ Webhook health (hourly check, activity raised when WooCommerce disables
  one after 5 failures) + the existing polling cron as fallback; both paths
  share the same single-record import methods so they can't drift apart
- ✅ Retry queue (`dotbd.ecommerce.queue.line`): per-line attempts/error,
  automatic retry up to 3 times then a human-visible activity, Retry/Skip
  buttons, deduped by a unique `(backend, idempotency_key)` constraint

### 09 Regional extensions — pattern only, no build planned
Core is region-agnostic (no country/currency/gateway assumption anywhere).
This file documents *how* a region-specific pack (COD policy, local courier
booking, local risk-check, local gateway presets) would plug into core
extension points, using Bangladesh purely as a worked example because we
happen to already own the pieces (`dbsl_steadfast_courier`, `fraud_check_bd`,
local payment modules). **There is currently no plan or schedule to build
it** — see PLAN.md §3/§4. If a region is ever prioritised, it ships as its
own `auto_install: False` module and touches zero core code beyond the
already-defined hooks:
- 📐 `_get_regional_risk_score()` / `_get_carrier_booking_service()` /
  `_get_ecommerce_gateway_presets()` — empty base methods, already part of
  core's design even before any regional pack exists
- 📐 worked example (Bangladesh): COD as a payment-map policy, Steadfast/Pathao/RedX
  booking, phone-based risk score, local gateway keyword presets
- ✅ core regression requirement: with no regional module installed, behaviour
  must be identical to a plain WooCommerce shop in any country

### 10 Dashboard & UX
- ⬜ OWL dashboard: orders & revenue per shop, queue failures, webhook health
- ⬜ Inline problems on queue lines with Retry
- ⬜ Apps Store page and screenshots
