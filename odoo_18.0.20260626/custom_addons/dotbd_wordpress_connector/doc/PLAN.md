# Wordpress Connector DBSL — Competitor Analysis & Plan

Updated 2026-09-13. Product name: **Wordpress Connector DBSL**. Scope: **WordPress
(WooCommerce) only** — this product no longer covers Shopify or any other
platform. It is built as an **international** product — no country, currency
or gateway assumption anywhere in the core. There is **no committed
Bangladesh (or any other regional) feature set** in this plan; regional packs
are documented only as an *optional extension pattern* in
[features/09_regional_extensions.md](features/09_regional_extensions.md), to
be built later if and when a specific region is prioritised. Everything below
is scoped to the global WordPress/WooCommerce core product only.

**Module names:** The modules were renamed `dotbd_ecommerce_*` → `dotbd_wordpress_*` on 2026-11-30 and the Shopify code was removed (Shopify gets its own, separate module). Model names (`dotbd.ecommerce.*`) did not change.

Detailed specs: [FEATURES.md](FEATURES.md) (one file per area in `features/`) and
[INTEGRATION_PLAN.md](INTEGRATION_PLAN.md) (module split, Odoo 19 hook points,
build order).

## 1. Where we are today (19.0.1.0.0)

| Area | Status |
|---|---|
| Connection | WooCommerce REST v3 key/secret, Basic over HTTPS, query params over HTTP; Test Connection |
| Products | **Import only.** Published *simple* products → `product.template`. Variable products skipped. No images, categories, attributes, tags |
| Customers | Import → `res.partner`, billing address, country by code |
| Orders | Import → `sale.order`; confirm/cancel follows Woo status. Guest partner matched by email |
| Order totals | **Line items only.** Shipping lines, fee lines, coupons, taxes and payment method are not imported, so the Odoo total can differ from the Woo total |
| Order lines for variations | `variation_id` is ignored — the line binds to the parent product |
| Stock / prices | Not exported |
| Real time | None. 30-min cron, inactive by default, `modified_after` incremental |
| Reliability | Binding table (backend, model, external id) + one log row per run. No queue, no per-record retry |
| Multi-store | Yes (one backend per shop, `company_id`) |

## 2. Top competitors — full feature list (checked 2026-09-13)

Odoo Apps Store, 19.0, WooCommerce search sorted by downloads, plus each
vendor's own product page. Full bullet lists for the three leaders, condensed
for the rest.

### 2.1 Emipro — Odoo WooCommerce Connector ($638.05 + Connector Engine $56.95)

Market leader: 1,813 downloads (engine 5,087), OPL-1, versions 8.0–19.0,
On-Premise + Odoo.sh (not Odoo Online).

- **Catalogue:** bi-directional products + variants; bundles/kits (BoM);
  attribute + term sync; image sync; export as draft for review;
  categories, tags, coupons sync; exclude products from sync;
  publish/unpublish from Odoo; regular + sale price via pricelists, per-store
  pricelist mapping; dynamic metafield ↔ Odoo field mapping.
- **Inventory:** multi-warehouse export; Free Stock / On-Hand / Forecasted
  quantity modes; manual or scheduled (cron) sync; real-time via webhooks;
  fixed or percentage stock export; BoM-based kit stock; multi-company
  inventory (marked "coming soon").
- **Orders:** webhook + scheduler import; filter by financial/fulfilment
  status and store; import after a date or full history; auto-create
  invoices/deliveries/payments; fiscal position + WooCommerce tax sync;
  export shipment status + tracking back to the shop; bi-directional
  cancellation; import specific orders by ID; smart warehouse selection by
  ZIP (coming soon).
- **Refunds:** export Odoo refunds to WooCommerce; import WooCommerce refunds
  as credit notes; accounting-accurate financial tracking.
- **Customers:** import with addresses; auto-match by email/name/phone;
  company vs individual detection; real-time create/update; metafield
  mapping (VAT, personal ID, etc.).
- **Accounting:** net profit per store; tax reports by applied tax.
- **Payment/shipping:** gateway mapping; shipping method sync; fees + coupons.
- **Multi-store:** unlimited stores per Odoo instance; per-store pricelist.
- **Reliability:** HMAC-SHA256 webhook signatures; per-webhook enable/disable;
  batch queue with retry; activity management for failed queue items;
  mismatch logs with root cause; critical-failure notifications.
- **Reporting:** dynamic dashboard (KPIs, graphs); digest emails; per-store reports.
- **Support:** unlimited support for the latest 3 versions; 10 hours of
  implementation included.

### 2.2 VentorTech — WooCommerce Connector PRO (€499/yr or one-time; Core $58.11)

127 downloads, 16.0–19.0 CE/EE, Odoo Online unsupported, EU-based team.

- **Catalogue:** products + variants, images, categories, custom attributes,
  tags — all two-way; SEO fields, custom fields, product status; prices/sale
  prices from Odoo → shop; product bundles/composite products.
- **Inventory:** stock push; multi-warehouse aggregation; manufactured
  products (BoM) with configurable quantity source; real-time or scheduled.
- **Orders:** full order detail import; bidirectional status; fulfilments +
  tracking both ways; payments + coupons + taxes + fees imported; refunds
  listed as **coming soon**; cancellations handled.
- **Customers:** addresses, VAT/personal-ID metakeys, tax classes, shipping
  methods, payment method + fiscal position mapping; WPML multilingual
  support; multiple currencies/countries.
- **Reliability:** intelligent retries, concurrent-update guards; every
  action logged pass/fail with reason; failed queue steps fixed/retried
  individually; per-store webhooks.
- **Support:** priority developer access, same-day typical response; two free
  1-hour setup consultations; module auto-pushed via Git.

### 2.3 Webkul — Multichannel WooCommerce Connector ($220 + Multichannel base)

Requires the "Odoo Multi Channel Sale" base module. 14.0–19.0, WooCommerce
Python library on the server.

- **Catalogue:** import products with categories/attributes/values in one
  operation; export templates individually or bulk; import/export
  categories on demand; image transfer both ways.
- **Inventory:** auto stock push on Odoo inventory changes.
- **Orders:** import with taxes, delivery method, payment method, currency
  attached; order-status mapping table (cancel/shipment/invoice states
  synced back); customers with billing/shipping addresses.
- **Real time:** webhooks push new products/orders instantly; separate cron
  schedulers per entity (customers/categories/products/orders); API filter
  All / By ID / By Date; per-channel record limit.
- **Multi-store:** up to 3 WooCommerce stores per Odoo instance; auto-read
  API credentials; Test Connection button.
- **Duplicate prevention:** "Avoid Duplicity" by product code.
- **Reporting:** dynamic dashboard (donut chart, line graph, KPI cards); sync
  history with an auto-vacuum log scheduler.

### 2.4 The rest, condensed

| Vendor | Price | Notable features not already covered above |
|---|---|---|
| **Pragtech** — Connector Advanced | $350 | Queue architecture built for **shared hosting reliability**; product status toggle from Odoo; coupon → sales-order-line automatic; auto-address creation |
| **Zehntech** | $248.11 | Explicitly supports **Odoo Online**; one-click webhook creation |
| **Vraja** | $173.17 | 15-day free trial with guided onboarding; export refund processing; product publish/unpublish toggle |
| **ADream / TechMarbles / ezway / BizzAppDev** (free) | Free | LGPL; SKU-based dedupe; basic webhooks; no refunds, no queue, no dashboard |
| **OPMC** — Odoo Integration for WooCommerce | $149/yr | Runs as a **WordPress plugin**, not an Odoo module. Notable design: a **per-data-type source of truth** ("either Odoo or WooCommerce should control each value") rather than one fixed direction — a real architectural idea, though it means logic lives on the WordPress side, not portable to another shop platform the way an Odoo-module connector is |
| **roboes/odoo-woocommerce-sync** (GitHub, free) | Free, **AGPL-3.0** | Odoo 18 module; two-way products/stock/customers/orders, optional webhooks, Polylang and `base_multi_image` integration, `queue_job`-based image export. AGPL is materially more restrictive than our LGPL for anyone reselling or hosting a derivative — worth stating plainly on our own listing |

### 2.5 Feature matrix

✅ yes · ◐ partial · ❌ no · — not advertised

| Feature | Emipro | VentorTech | Webkul | Pragtech | Free apps | **Us today** |
|---|---|---|---|---|---|---|
| Variants + attributes (both ways) | ✅ | ✅ | ✅ | ✅ | ◐ | ❌ |
| Bundles / kits (BoM) | ✅ | ✅ | ❌ | — | ❌ | ❌ |
| Images, categories, tags | ✅ | ✅ | ✅ | — | ◐ | ❌ |
| Export products Odoo → Woo (draft, publish/unpublish) | ✅ | ✅ | ✅ | ✅ | ◐ | ❌ |
| Stock push (free/on-hand/forecast, multi-warehouse) | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| Price push from pricelists (regular + sale) | ✅ | ✅ | — | — | ◐ | ❌ |
| Webhooks, HMAC-verified | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| Queue with per-record retry | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| Order auto-workflow (confirm → invoice → payment → delivery) | ✅ | ✅ | ◐ | ◐ | ❌ | ◐ confirm only |
| Payment gateway + shipping method mapping | ✅ | ✅ | ✅ | — | ◐ | ❌ |
| Shipping, fee, coupon lines; tax mapping | ✅ | ✅ | ✅ | ✅ coupons | ◐ | ❌ |
| Fulfilment + tracking number back to Woo | ✅ | ✅ | ✅ | — | ❌ | ❌ |
| Refunds ↔ credit notes | ✅ | ❌ coming soon | ❌ | ✅ | ❌ | ❌ |
| Cancellation both ways | ✅ | ✅ | ✅ | ✅ | ❌ | ◐ import only |
| Customer match email/phone, company vs person | ✅ | ◐ | ✅ | ✅ | ◐ | ◐ email only |
| Meta-field → Odoo field mapping | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| Dashboard / KPIs / per-store reporting | ✅ | ❌ | ✅ | — | ◐ | ❌ |
| Multi-currency / multilingual (WPML) | — | ✅ | — | — | — | ❌ |
| Odoo Online support | ❌ | ❌ | — | — | — | — (undecided, see INTEGRATION_PLAN §8) |
| Multi-store | ✅ unlimited | ✅ unlimited | ✅ 3 | ✅ | ✅ | ✅ |
| License | OPL-1 | proprietary | proprietary | OPL-1 | LGPL | LGPL |

## 3. What we can add — gap analysis (global, not region-specific)

Ranked by how many of the top 3 have it and how much it costs us to build,
independent of any particular country:

| Gap | Who has it | Why it matters | Where it's specified |
|---|---|---|---|
| Correct order totals (shipping/fee/coupon/tax lines) | all paid competitors | Base data correctness — the current numbers can be wrong today | [features/04_orders.md](features/04_orders.md) |
| Variants, categories, images, export | all paid competitors | Table-stakes catalogue parity | [features/02_catalogue.md](features/02_catalogue.md) |
| Stock + price push | all paid + all free apps | The single most universally offered feature; its absence is the biggest visible gap | [features/03_inventory_pricing.md](features/03_inventory_pricing.md) |
| Webhooks + retry queue | all paid + all free apps | Real-time sync is now baseline, not a differentiator | [features/08_webhooks.md](features/08_webhooks.md) |
| Auto-workflow (invoice/payment) + refunds | Emipro, VentorTech(partial), Pragtech, Vraja | Removes manual accounting work — a strong upsell reason | [features/06_accounting.md](features/06_accounting.md) |
| Fulfilment + tracking both ways | Emipro, VentorTech, Webkul | Table-stakes once orders/stock work | [features/07_fulfilment.md](features/07_fulfilment.md) |
| Dashboard / KPIs | Emipro, Webkul | Sells well visually on the Apps Store listing even if functionally secondary | [features/10_dashboard_ux.md](features/10_dashboard_ux.md) |
| Meta-field ↔ Odoo field mapping | Emipro, VentorTech, Pragtech | Lets a merchant map custom WooCommerce plugin data without a code change — genuinely differentiating if done well | not yet specified — candidate for a future feature file |
| Bundles / kits (BoM) | Emipro, VentorTech | Real gap but affects a minority of catalogues; lower priority | [features/03_inventory_pricing.md](features/03_inventory_pricing.md) §F-03.2 |
| Multi-currency / WPML multilingual | VentorTech only | Nobody else bothers; low priority unless a specific deal needs it | not yet specified |
| Odoo Online support | neither Emipro nor VentorTech support it | A real point of difference if we can make it work (both leaders explicitly cannot) — worth checking as a selling point | not yet specified — needs a spike: does the WooCommerce REST client work under Odoo Online's restrictions? |

**Where we can genuinely lead**, none of it region-specific:
1. **LGPL** — Emipro, VentorTech, Webkul, Pragtech, Zehntech and Vraja are all
   proprietary (OPL-1 or custom). Only the free/low-quality apps are LGPL. A
   full-featured LGPL WordPress connector is a gap nobody serious currently fills.
2. **Odoo Online support**, if the spike above succeeds — both market leaders
   explicitly say they don't support it, which excludes every merchant on
   Odoo's own hosted plans from their two best products.
3. **Pricing** — parity features at ~$150–200 undercuts everyone except the
   functionally weak free tier.
4. **Focus** — a connector built and named for WordPress/WooCommerce only,
   not a generic "e-commerce connector" bolted onto whatever platform, lets the
   listing, the UI copy and the support story all speak WooCommerce fluently
   instead of being the lowest common denominator across two APIs.

Bangladesh-specific commerce (COD, local couriers, local gateways) is **not**
part of this competitive analysis — it stays documented purely as an
extensibility pattern (features/09) and is not a scheduled or priced item
until a region is actually chosen.

## 4. Plan

Each phase leaves the module shippable. Bump `version` whenever a stored field
is added (Odoo.sh `UndefinedColumn` trap). All phases below are global/core —
no regional pack is scheduled.

### Phase 1 — Correct orders (19.0.1.1.0) · must-have

Fixes wrong data before adding features. **Shipped 2026-09-13**, checked with
`--test-enable` on a fresh install and an in-place upgrade (11/11 tests
passing both times), plus a manual dedup-then-constrain check of the
migration script against hand-inserted duplicate rows.

- [x] Binding uniqueness actually enforced: `_sql_constraints` (silently
      ignored by Odoo 19) replaced with `models.Constraint` on both
      `dotbd.ecommerce.binding` and `dotbd.ecommerce.backend`, plus a
      `migrations/19.0.1.1.0/pre-migrate.py` that dedupes any rows a
      pre-fix database may already hold
- [x] Shipping lines → delivery product line (configurable per backend:
      `shipping_product_id`, defaults to a seeded "Shipping" service product)
- [x] Fee lines → fee product line; a negative fee becomes a line with a
      negative amount on the same product (`fee_product_id`)
- [x] Coupons: coupon codes kept on the order (`ecommerce_coupon_codes`)
- [x] **Real bug found while adding the above:** line prices were computed
      from WooCommerce's `subtotal` (pre-discount) instead of `total`
      (post-discount), so a per-line coupon discount was silently dropped
      even before this fix. Now prefers `total`, falling back to `subtotal`
      only when a payload omits it
- [x] Guard: `ecommerce_total_mismatch` (stored, filterable, red ribbon on
      the order) plus a chatter note when the Odoo total doesn't match
      WooCommerce's, instead of a log line nobody reads
- [x] Order lines prefer a `variation_id` binding on `product.product` before
      falling back to the parent `product.template` — wired now so Phase 2's
      variant import needs no further change here
- [x] Customer match by email, then phone (E.164 via `phone_validation`,
      country-agnostic) — a guest checkout with a new/throwaway email but a
      known phone no longer creates a duplicate contact
- [ ] Taxes: map Woo `tax_lines` rate IDs → `account.tax` — needs the
      `account` dependency, so it ships with `dotbd_wordpress_account`
      (Phase 4) rather than the core module; **until then, order totals
      assume tax-exclusive/tax-exempt lines** and a shop with taxes will
      correctly trip the mismatch guard above rather than import a wrong total
- [ ] Payment method mapping (`payment_method` → `account.journal` /
      payment term) — same `account` dependency, same Phase 4 module
- [ ] Status mapping table instead of the hard-coded `WOO_ORDER_STATE` dict —
      deferred; the dict already covers every standard WooCommerce status,
      a configurable table is only needed once a shop uses custom statuses

### Phase 2 — Catalogue & stock (19.0.1.2.0) · paid-listing parity

**Catalogue half shipped 2026-09-13**, checked with `--test-enable` on a fresh
install and an in-place upgrade (24/24 tests passing both times).

- [x] Variable products → attributes/values + `product.product` variants,
      matched per variation by attribute/value name pairs (WooCommerce's
      variation id has no direct link to Odoo's generated combination).
      A second import only ever ADDS attributes/values to an existing
      template — nothing is removed, so a variant a user has since
      customised (price, stock, barcode) survives every re-sync
- [x] Categories (single-valued `categ_id`, first WooCommerce category,
      found-or-created under the backend's root — a full multi-category
      tree is a `website_sale` bridge concern, not this core mapping) and
      tags (`product_tag_ids`)
- [x] Images — first product image downloaded on first import only (never
      re-downloaded on a later sync); a failed/oversized (>5MB) download
      is logged and skipped rather than failing the whole product import
- [x] **Stock push** Odoo → Woo, shipped as a new auto-installing module
      `dotbd_wordpress_stock` (depends on `sale_stock`, so a shop without
      Inventory installed never gets it): choose free-to-use/on-hand/
      forecasted and which warehouses count, with a safety buffer; sends via
      `products/batch` and `products/<parent>/variations/batch`, chunked at
      WooCommerce's 100-item cap. **Real bug found and fixed while building
      this:** since Odoo 17, `is_storable` (not `type='consu'`) controls
      whether a product is stock-tracked, and it defaults to False — every
      product this connector had ever imported would have had its
      quantities stuck at zero forever, silently pushing zero stock for
      everything. Fixed by having the stock module set `is_storable=True` on
      both create and re-import (write), so even a product created before
      this bridge existed self-heals on its next sync
- [x] Price push from a per-backend pricelist (regular + sale price), same
      module, same batching; a "sale" price is only sent when it computes
      strictly lower than the regular price
- [x] Product export Odoo → Woo — **Phase 2 fully shipped 2026-09-13**
      (19.0.1.3.0), checked with `--test-enable` (43/43 tests, fresh install
      and in-place upgrade both 0 failures). "Export to Shop" appears
      automatically in product.template's own Action menu (list multi-select
      and form, via `binding_model_id` — no custom button needed on the
      product views) and opens a wizard: pick the shop, Draft or Publish,
      products with variants are skipped with a warning (variable-product
      export is not supported yet — see 02_catalogue.md). A re-export
      updates the same binding (`PUT`) rather than creating a duplicate.
      Publish / Unpublish / Re-export live as buttons on the binding record
      itself, since one product can be bound — and independently published —
      to several shops. (Superseded 2026-11-29: categories are now sent by
      id — see "Audit fixes" below.) Category/tag export sent `{"name": ...}` with no id;
      confirmed from WooCommerce's own PHP source that **tags** behave this
      way (creates the term via `wp_insert_term` if missing); categories use
      the same shared taxonomy-saving mechanism but that was not
      independently re-confirmed — verify against the local shop before
      relying on it for a category that must land under one specific parent.
      Image export is not implemented (WooCommerce's product endpoint needs
      an existing media id or a fetchable URL, never inline base64).

### Phase 3 — Real time & reliability (19.0.1.4.0, note the version drift below) · shipped

**Shipped 2026-09-13**, 62/62 tests passing (fresh install and in-place
upgrade), including a real HTTP round trip against the controller
(`HttpCase`), not just mocked calls. Note on numbering: Phase 2's last item
(product export) had already taken `19.0.1.3.0`, one version ahead of this
plan's original mapping — real work doesn't always land exactly on a
hypothetical version number written in advance, so this phase shipped as
`19.0.1.4.0` instead and INTEGRATION_PLAN.md's build order is updated to match.

- [x] Controller `/dotbd_ecommerce/woo/<backend_id>/webhook`: verifies
      `X-WC-Webhook-Signature` = base64(HMAC-SHA256(raw body, secret)) with
      `hmac.compare_digest`, dispatches on `X-WC-Webhook-Topic`, dedupes via
      the queue line's own unique constraint on `(backend_id,
      idempotency_key)` rather than a separate delivery-id table
- [x] "Register Webhooks" button: creates `order.created/updated`,
      `product.created/updated`, `customer.created/updated` through the REST
      API (idempotent — PUT on an existing topic) and generates the shared
      secret on first use
- [x] Replies 200 in one DB round trip and processes from a queue — never
      inline. WooCommerce's activation ping (confirmed from its own source,
      `class-wc-webhook.php` `deliver_ping()`: form-encoded `webhook_id=<id>`,
      no signature) is recognised and answered without enqueueing anything
- [x] Queue model `dotbd.ecommerce.queue.line` (payload, state, attempts,
      error) + a cron worker in bounded batches; per-line Retry / Skip
      buttons. No `queue_job` dependency — installs anywhere this module does
- [x] Webhook health: hourly cron re-reads each webhook's status from the
      shop; a newly-disabled one raises an activity (WooCommerce disables
      after 5 failed deliveries, per its own `woocommerce_max_webhook_delivery_failures`)
- [x] Polling cron (`_cron_sync_all`, already existed) stays as the fallback;
      both paths funnel through the single-record import methods
      (`_woo_import_one_order/product/customer`), refactored out of the bulk
      import loops so the two paths can never drift apart
- [x] Company-scoped record rules extended to bindings and logs too (a
      pre-existing gap flagged in FEATURES.md — closed while adding the same
      rule for the two new models)

**Two real bugs found and fixed while building this**, both would have only
surfaced in production or under a real test, never by inspection:
1. `enqueue()`'s duplicate-key handling caught the exception *inside* the
   `with cr.savepoint():` block instead of around it — Postgres marks a
   sub-transaction aborted after a failed statement, so the savepoint's own
   `RELEASE` (not `ROLLBACK TO`) then failed too, corrupting the whole
   transaction. Moving the `try/except` to wrap the `with` block (letting the
   exception propagate so the savepoint context manager does the correct
   `ROLLBACK TO SAVEPOINT`) fixed it.
2. The cron worker unconditionally called `ir.cron._commit_progress()`,
   which calls a real `cr.commit()` — forbidden inside any Odoo test
   transaction. Fixed by only committing when genuinely invoked through the
   real cron dispatcher (`ir_cron_progress_id` present in context, which
   Odoo's own `_add_progress()` stamps there before running cron code); a
   direct call still fully processes and persists via each line's own
   per-record savepoint, just without the extra mid-run commit that only
   matters for a very large backlog.

Also hit, and worth remembering: this dev machine has several Odoo databases
on one Postgres instance with no `db_filter` configured, so `HttpCase` tests
resolved to the wrong database (a leftover session pointed at an unrelated
db) until the test run passed an explicit `--db-filter='^<dbname>$'`.

### Phase 4 — Order lifecycle · accounting half shipped

**`dotbd_wordpress_account` fully shipped 2026-09-13** (`19.0.1.1.0`,
auto-installs with `account`), 76/76 tests across all three modules, fresh
install and in-place upgrade both green.

- [x] Tax mapping (`dotbd.ecommerce.tax.map`): each order/shipping/fee line's
      WooCommerce tax rate(s) mapped to an `account.tax`. Achieved by
      splitting the core module's line-builders into per-line value methods
      (`_woo_product_order_line_values` etc.) so this bridge overrides just
      the value dict, not the whole loop — no risk of the tax path and the
      plain path drifting apart. An unmapped rate imports the line without
      tax rather than aborting the order; the existing total-mismatch guard
      then flags it, same as a missing shipping/fee product
- [x] Payment-method mapping (`dotbd.ecommerce.payment.map`): gateway →
      journal + policy (`confirm` / `confirm_invoice` / `confirm_invoice_paid`,
      default the latter)
- [x] Auto-workflow per payment method: confirm → invoice → register
      payment, gated on WooCommerce's own status meaning "paid"
      (`processing`/`completed`). Every step idempotent — re-processing an
      already-invoiced/paid order (webhook replay, or the polling cron
      overlapping a webhook) creates nothing extra
- [x] Refunds: WooCommerce refund → credit note. A "full" refund (amount ≈
      invoice total) mirrors the invoice via the standard reversal wizard; a
      partial one becomes a single line on a configurable `refund_product_id`,
      with its `sale_line_ids` carried over from the mirrored lines so the
      credit note still shows up on the order's own invoice list (a real bug
      found by the test that checked exactly that — `sale.order.invoice_ids`
      is computed through `order_line.invoice_lines`, which needs that link).
      An Odoo credit note posted for a shop order is sent to WooCommerce as
      `orders/<id>/refunds` with `api_refund: false` (never re-triggers the
      gateway); bound immediately so a webhook replay of that same refund is
      recognised and skipped, not re-created
- [x] Refund without a posted invoice (e.g. a COD order cancelled before
      ever being invoiced): tracked as an amount on the order
      (`ecommerce_refunded_amount`) with its own dedup list
      (`ecommerce_processed_refund_ids`), since there's no `account.move` to
      bind the refund id to
- [ ] Delivery done in Odoo → Woo status `completed` + tracking number note
      — moves to `dotbd_wordpress_delivery`, not started yet
- [ ] Cancel in Odoo → Woo `cancelled` — moves to `dotbd_wordpress_delivery`

**A real ordering bug found and fixed while building refunds**: the export
hook (Odoo → WooCommerce, on `account.move.action_post`) and the import
path's own binding call both tried to bind the same credit note — the
export hook checked "is this bound yet?" *during* `action_post()`, but the
import path only bound the credit note *after* `action_post()` returned,
so the hook always found no binding and (once real credentials existed)
would have exported every Woo-originated refund straight back to Woo,
looping — and even without credentials, both attempts raced for the same
binding row and hit its own uniqueness constraint. Fixed by binding the
credit note to its refund id *before* calling `action_post()`, not after.
- [ ] Spike: does the WooCommerce REST client work from Odoo Online, given its network restrictions? (§3, "where we can lead")

### Audit fixes (core 19.0.1.5.0, accounting 19.0.1.2.0) · shipped 2026-11-29

Found by a full audit (code, docs, WooCommerce trunk source, Odoo core),
fresh install and in-place upgrade both green on Odoo 19 (90/90) and 20 (92/92
fresh, 90/90 upgrade; two at-install tests only run on a fresh install).

- [x] **Taxes always explicit** — `account` puts the company's default sales
      tax on every new product and Odoo recomputes `tax_ids` from the product
      when it is left out, so untaxed / unmapped-rate shop lines were imported
      *with* the default tax, and partial-refund credit notes credited
      amount + tax. The old tests hid it by clearing `taxes_id`; a new test
      file (`test_woo_default_tax.py`) keeps the default tax on purpose
- [x] **Category export by id** — WooCommerce trunk `save_taxonomy_terms()`
      reads only `id`, so `{"name": ...}` was silently dropped (tags by name
      are fine). Now matched by name or created via `products/categories`,
      and bound
- [x] **Refund export through the queue** — no HTTP call inside
      `account.move.action_post` any more; a shop outage is retried, never lost
- [x] Daily cleanup of finished queue lines (`queue_retention_days`, F-01.4)
- [x] Incremental sync window stamped from the start of a run
- [x] Unmapped tax rate rule settled in F-04.2: import untaxed + mismatch flag
- [x] Odoo 20 only: FontAwesome icons → Odoo 20 icon names

### Live end-to-end test · 2026-11-29

Real WordPress 7.1 + WooCommerce 11.3.1 shop, real browser checkouts, Odoo
on :8080 receiving real webhooks; recorded as three captioned videos
(`~/Downloads/WooCommerce_Odoo_Live_Test/`). Passed: guest + registered
orders, COD (confirm only) and online payment (invoice + payment in the bank
journal), several products / quantities / variants, stock-out and quantity
limits on the shop, delivery validation, new product + new category Odoo →
shop, inventory change Odoo → shop, new colour + variant shop → Odoo, Odoo
stopped for real with two orders placed meanwhile (both arrived ~1 min after
restart via the polling sync, none lost). Fixed during the test:
- [x] queue worker woken on enqueue (`ir.cron._trigger`)
- [x] variation webhooks import the parent (no stray templates)
- [x] export wizard pre-selects the only connected shop
- [x] scheduled stock push (`dotbd_wordpress_stock` 19.0.1.1.0, cron, off by default)
Still open, shown in the video: delivery → WooCommerce "completed"
(`dotbd_wordpress_delivery`), variable-product export from Odoo; WooCommerce
does not retry a failed webhook (the polling sync is the safety net).

### Catalogue both ways + WordPress plugin · shipped 2026-11-29 (core 19.0.1.6.0)

- [x] Odoo → shop automatically on create / edit (queue, offline-safe), manual buttons kept
- [x] Variable products, attributes and terms Odoo → shop; images both ways
- [x] Publish status both ways; deletions both ways (trash / archive)
- [x] Coupons both ways — new bridge `dotbd_wordpress_loyalty` (19.0.1.0.0, auto_install on `sale_loyalty`)
- [x] Fixed / percentage stock export; scheduled stock push only sends changes
- [x] Shop → Odoo product setting (off / update / create and update)
- [x] WordPress plugin **DBSL Odoo Connector** 1.0.0: new-product status setting, odoo-sync log
- [x] Recorded: videos 4–6 in `~/Downloads/WooCommerce_Odoo_Live_Test/`
- [ ] Still open: delivery → shop "completed" status (`dotbd_wordpress_delivery`); variation images; Woo → Odoo stock (by design Odoo is the stock master)

### Phase 5 — Dashboard, mapping & listing (19.0.1.5.0)

- [ ] Backend dashboard: orders/revenue per store, queue failures, last webhook
- [ ] Meta-field → Odoo field mapping (generic key/value, not tied to any one plugin or country)
- [ ] Apps Store page following `ODOO_APP_STORE_HTML_GUIDE.md`, with the feature matrix above
- [ ] Tests: `requests` mocked with recorded Woo payloads; one live test against the local shop (`./wp-bootstrap.sh`, still pending)

### Not scheduled — regional packs (optional, future)

No region is currently committed. If/when one is prioritised, it follows the
extension pattern in [features/09_regional_extensions.md](features/09_regional_extensions.md)
(a separate `auto_install: False` module, core untouched). Bangladesh is the
only region with existing building blocks (`dbsl_steadfast_courier`,
`fraud_check_bd`, local payment modules), but building it is **not** part of
this plan.

## 5. Pricing position

| Option | Price | Rationale |
|---|---|---|
| Core (Phases 1–5) | ~$150–$200 | Below Zehntech/Vraja with the same parity features, well under Emipro; LGPL where every serious competitor is proprietary |
| Any future regional pack | priced separately, if and when built | Not included in core pricing; not currently planned |

## 6. Blocker

The WooCommerce path is still untested against a real shop: `./wp-bootstrap.sh`
needs a one-time interactive `sudo apt install`. Run it before Phase 1, so each
fix is checked against real payloads (shipping/fee/tax lines).

## Sources

- Odoo Apps Store search, 19.0, by downloads — https://apps.odoo.com/apps/modules/browse?search=woocommerce&order=Downloads
- Emipro — https://apps.odoo.com/apps/modules/19.0/woo_commerce_ept
- VentorTech PRO — https://ecosystem.ventor.tech/product/odoo-woocommerce-connector-pro/
- Webkul — https://store.webkul.com/Woocommerce-Odoo-Connector.html
- Pragtech — https://apps.odoo.com/apps/modules/19.0/pragtech_woo_commerce_advanced
- Zehntech — https://apps.odoo.com/apps/modules/19.0/zehntech_odoo_woocommerce_connector
- Vraja — https://apps.odoo.com/apps/modules/19.0/vraja_woocommerce_odoo_integration
- ADream (free) — https://apps.odoo.com/apps/modules/19.0/ad_woocomerce_connector
- OPMC (WordPress side) — https://woocommerce.com/products/odoo-for-woocommerce/
- OPMC configuration doc (per-data-type source of truth) — https://woocommerce.com/document/odoo-for-woocommerce-configuration/
- roboes/odoo-woocommerce-sync (GitHub, AGPL-3.0) — https://github.com/roboes/odoo-woocommerce-sync
- Webhook headers/signature/failure limit — woocommerce/woocommerce `plugins/woocommerce/includes/class-wc-webhook.php` (trunk)
- Batch limit 100 — WooCommerce code reference, `WC_REST_Controller::check_batch_limit()`

## 2026-12-01: one module

The add-on modules (stock, account, delivery, loyalty, mrp) were folded into this module by
`shopify_connector_map/merge_addons.py`: their code sits in models/tests under the same or a
`<part>_` file name, their XML as `<part>_<file>.xml`, their access CSV in `security/<part>/`. A
database that had the add-ons is moved over by `migrations/<version>/pre-migrate.py`. Mentions of
the add-on module names in the older notes above now mean the matching part of this module.
