# Integration Plan — connecting the features to Odoo 19

**Product: Wordpress Connector DBSL** — WordPress/WooCommerce only; Shopify
and other platforms are out of scope. The code on disk today
(`dotbd_ecommerce_connector`) predates this scoping and still contains
Shopify code under a broader name; that is untouched for now (§8 covers the
rename decision).

How each feature in [FEATURES.md](FEATURES.md) plugs into Odoo 19, which modules
carry it, and in what order to build it. Hook points were checked on
2026-09-13 against the Odoo 19 CE source in
`odoo_19.0.20260626/odoo-19.0.post20260626` (file:line cited).

## 1. Module split

The connector core is **international by design** — no model, view or default
anywhere assumes a country, currency, gateway or courier. A single module that
depends on stock, account, delivery and a specific country's courier modules
would also force every buyer worldwide to install all of them. So there are
two different kinds of extra module, and they must not be confused:

- **Capability bridges** (`auto_install: True`) — install themselves the moment
  their matching Odoo app is present (Stock, Accounting, Delivery, Website).
  They add no country assumption; a shop in any country gets them.
- **Regional packs** (`auto_install: False`, installed deliberately) — a
  specific country's couriers, risk-check service and payment-gateway
  presets. Bangladesh is the first one, built from modules we already sell,
  but the pattern is the same for any future country (see
  [features/09_regional_extensions.md](features/09_regional_extensions.md)).
  Nothing in core changes when a new one is added.

```mermaid
graph TD
  core[dotbd_ecommerce_connector<br/>shops · bindings · queue · webhooks<br/>catalogue · customers · orders · dashboard<br/>— region-agnostic —]
  stock[dotbd_ecommerce_stock<br/>stock & price push]
  mrp[dotbd_ecommerce_mrp<br/>kit quantities]
  acc[dotbd_ecommerce_account<br/>taxes · payments · invoices · refunds]
  dlv[dotbd_ecommerce_delivery<br/>carriers · tracking · cancel]
  web[dotbd_ecommerce_website_sale<br/>public categories · extra images]

  subgraph regional["Regional packs — optional, one per country/market"]
    sf[dotbd_ecommerce_steadfast<br/>Bangladesh: COD · courier booking]
    frbd[dotbd_ecommerce_fraud_bd<br/>Bangladesh: risk score]
    paybd[dotbd_ecommerce_payment_bd<br/>Bangladesh: gateway presets]
    future[dotbd_ecommerce_&lt;country&gt;<br/>same pattern, any future region]
  end

  core --> stock --> mrp
  core --> acc
  core --> dlv
  core --> web
  dlv --> sf
  acc --> sf
  core --> frbd
  core --> paybd

  sale_management & product & contacts & mail & phone_validation --> core
  sale_stock --> stock
  mrp_core[mrp] --> mrp
  account --> acc
  stock_delivery --> dlv
  website_sale --> web
  dbsl_steadfast_courier --> sf
  fraud_check_bd --> frbd
```

| Module | `depends` | auto_install | Features |
|---|---|---|---|
| `dotbd_ecommerce_connector` | `base, mail, product, sale_management, contacts, phone_validation` | no (application) | 01, 02, 04 (no tax), 05, 08, 10 |
| `dotbd_ecommerce_stock` | core, `sale_stock` | yes (capability) | 03.1, 03.3 |
| `dotbd_ecommerce_mrp` | stock bridge, `mrp` | yes (capability) | 03.2 |
| `dotbd_ecommerce_account` | core, `account` | yes (capability) | 04.2, 06 |
| `dotbd_ecommerce_delivery` | core, `stock_delivery` | yes (capability) | 07 |
| `dotbd_ecommerce_website_sale` | core, `website_sale` | yes (capability) | 02.2 public categories, extra images |
| `dotbd_ecommerce_steadfast` (regional: Bangladesh) | delivery + account bridges, `dbsl_steadfast_courier` | **no** (deliberate) | 09 courier/COD |
| `dotbd_ecommerce_fraud_bd` (regional: Bangladesh) | core, `fraud_check_bd` | **no** (deliberate) | 09 risk score |
| `dotbd_ecommerce_payment_bd` (regional: Bangladesh) | core, `account` | **no** (deliberate) | 09 gateway presets |

Regional packs are never `auto_install` — a merchant in another country must
not get Bangladesh couriers just because they installed Accounting.

The core already has the extension points every bridge and regional pack needs:
- a `<notebook>` on the shop form (extensions add pages by `xpath`);
- a job-type registry: `_get_job_handlers()` returns `{job_type: method}`, extended with `super()`;
- the order-import pipeline as small overridable steps:
  `_woo_order_values` → `_woo_order_lines` → `_woo_order_after_create`;
- region-specific hooks with a no-op base implementation, so behaviour with no
  regional pack installed is identical everywhere:
  `sale.order._get_regional_risk_score()` (returns `None`),
  `stock.picking._get_carrier_booking_service()` (returns `False`),
  `res.company._get_ecommerce_gateway_presets()` (returns `{}`).

## 2. Feature → Odoo 19 connection map

| Feature | Odoo model(s) | Hook / API (verified path) | Direction |
|---|---|---|---|
| 01.2 bindings | `dotbd.ecommerce.binding` | `models.Constraint` (`sale/models/sale_order.py:41`); `_sql_constraints` ignored in 19 | — |
| 01.3 queue ✅ shipped | `dotbd.ecommerce.queue.line`, `ir.cron` | `ir.cron._commit_progress`, only called when `ir_cron_progress_id` is in context (real cron dispatch) — calling it unconditionally breaks under `TransactionCase`, which forbids `cr.commit()` | both |
| 02.1 variants ✅ shipped | `product.attribute`, `product.attribute.value`, `product.template`, `product.product` | variant generation via `attribute_line_ids` | ⇄ |
| 02.2 images ✅ shipped | `product.template.image_1920` | image mixin | ← |
| 03.1 stock ✅ shipped (`dotbd_ecommerce_stock`) | `product.product.free_qty` (`stock/models/product.py:77`), `is_storable` (`stock/models/product.py:821`, defaults False — a real bug: WooCommerce-imported products never set it, so quantities were always 0) | full-snapshot push per cron/button, not a dirty-flag diff yet | → |
| 03.3 prices ✅ shipped (`dotbd_ecommerce_stock`) | `product.pricelist` | `_get_product_price` | → |
| 04.1 orders | `sale.order`, `sale.order.line` | `create(vals_list)`; `action_confirm` | ← |
| 04.2 taxes | `account.tax` | `price_include_override` (`account/models/account_tax.py:142`) | ← |
| 05 customers | `res.partner` | `_phone_format(... force_format='E164')` (`phone_validation/models/models.py:53`), `phone_sanitized` | ← |
| 06.2 invoice/pay | `account.move`, `account.payment.register` | `sale.order._create_invoices` (`sale/models/sale_order.py:1550`), `_create_payments` (`account/wizard/account_payment_register.py:1216`) | ← |
| 06.3 refunds in | `account.move.reversal` | `refund_moves` (`account/wizard/account_move_reversal.py:176`) | ← |
| 06.4 refunds out | `account.move` | override `action_post` for `move_type == 'out_refund'` | → |
| 07.1 carrier | `delivery.carrier`, `sale.order` | `_create_delivery_line(carrier, price_unit)` (`delivery/models/sale_order.py:239`) | ← |
| 07.2 tracking | `stock.picking.carrier_tracking_ref` (`stock_delivery/models/stock_picking.py:26`) | override `stock.picking._action_done`, `super()` first | → |
| 07.3 cancel | `sale.order` | override `_action_cancel` + context flag `ecommerce_from_shop` | ⇄ |
| 08 webhooks ✅ shipped | controller | `@http.route(type='http', auth='public', csrf=False)`; `request.make_json_response`; HMAC via `hmac.compare_digest`; WooCommerce's activation ping confirmed from its own source (`class-wc-webhook.php` `deliver_ping()`) | ← |
| 09 regional hooks (core, no-op) | `sale.order`, `stock.picking`, `res.company` | `_get_regional_risk_score` / `_get_carrier_booking_service` / `_get_ecommerce_gateway_presets`, all return empty by default | — |
| 09 couriers (Bangladesh pack) | `steadfast.consignment`, `pathao.consignment` | `sale.order.create_steadfast_consignment`, `_auto_create_steadfast_consignment` (dbsl_steadfast_courier) | → |
| 09 risk score (Bangladesh pack) | `fraud.check.record` | `fraud.check.service.check_phone` (fraud_check_bd) | ← |
| 10.1 dashboard | client action | `standardActionServiceProps`, `Layout` (`web/static/src/webclient/actions/action_service.js:82`) | — |

## 3. New models and fields

| Model / field | Module | Stored columns (bump version!) |
|---|---|---|
| `dotbd.ecommerce.queue.line` | core | all |
| `dotbd.ecommerce.webhook` | core | all |
| `dotbd.ecommerce.order.status.map` | core | all |
| `dotbd.ecommerce.backend`: `state` values, `webhook_secret`, `webhook_base_url`, `shipping/fee/discount_product_id`, `queue_retention_days` | core | yes |
| `dotbd.ecommerce.binding`: `company_id`, `last_pushed_qty`, `last_pushed_price`, `stock_dirty`, `image_hash` | core / stock | yes |
| `sale.order`: `ecommerce_backend_id`, `ecommerce_payment_method_id`, `ecommerce_coupon_codes`, `ecommerce_total_mismatch`, `ecommerce_order_key`, `ecommerce_refunded_amount` | core / account | yes |
| `product.template`: `ecommerce_exclude_ids`, `ecommerce_binding_count` (stored compute) | core | yes |
| `dotbd.ecommerce.tax.map`, `dotbd.ecommerce.payment.map` | account | all |
| `dotbd.ecommerce.shipping.map` | delivery | all |
| backend: `courier_booking`, `risk_hold_below` | Bangladesh regional packs (steadfast / fraud_bd) — any other region adds its own equivalent fields in its own module | yes |

Every stored-field change ships with a manifest version bump **in the same commit**
(Odoo.sh only syncs the schema on a version increase).

## 4. Layer conventions

### Python / ORM (`odoo-development`)
- `create(self, vals_list)` with `@api.model_create_multi`; `super()` first in overrides.
- No network I/O inside ORM hooks (`_action_done`, `action_post`): mark dirty or enqueue, then the cron calls WooCommerce.
- Batch methods over loops: `action_confirm`, `_create_invoices` take recordsets.
- `sudo()` only in the webhook controller after HMAC. Each use is commented.
- Record rules on every new model with `company_id`.

### XML (Odoo 19)
- `<list>` not `<tree>`; `<chatter/>`; `invisible="expr"` / `readonly="expr"` (no `attrs`).
- Search views: bare `<group>` for group-bys (`expand` fails RelaxNG in 19).
- Groups: `res.groups.privilege` → `category_id` (already done in `security/ecommerce_security.xml`).
- Inherit with `xpath`, never replace a core arch. Seed products/maps with `noupdate="1"`.
- Load order in manifest: security → data → views → menus.

### OWL / JS
- ES modules with `@odoo/owl`, `@web/...` imports. `static props` declared.
  Services via `useService`. Templates in `.xml` with `t-name="module.Component"`.
- Only `oi` icons (19.5 dropped FontAwesome).
- Hoot tests under `static/tests/`.

### External API (`api-and-interface-design`)
- `tools/woocommerce_api.py` stays Odoo-free: auth, pagination (`X-WP-TotalPages`),
  retry/backoff on 429/5xx, typed `WooCommerceError(code, status, message)`.
- Validate every response shape at the boundary (required keys, types) before mapping.
- Idempotency key from intent: `job_type:resource_id:date_modified_gmt`, enforced by a unique constraint.
- Absolute writes (stock quantity, status) instead of deltas, so retries are safe.
- Outgoing refunds: record the queue line **before** the POST; `api_refund: false`.

### UI/UX (`ux-interface-design`)
- Status bar + one primary button per state; red unmapped rows; inline errors on queue lines.
- Defaults preselected (see 10).

## 5. Build order

| Release | Content | Modules touched | Exit check | Status |
|---|---|---|---|---|
| **0 — unblock** | run `./wp-bootstrap.sh`; record JSON fixtures from the local shop (simple, variable, coupon, shipping, fee, tax, refund, guest) | — | fixtures committed under `tests/fixtures/woo/` | ⬜ still pending — see PLAN.md §6 |
| **19.0.1.1.0** | 01.2 constraints + pre-migrate dedupe; 04 order lines, total guard; 05 matching; tests | core | Woo total == Odoo total on all fixtures | ✅ shipped |
| **19.0.1.2.0** | 02 variants/categories/images; `dotbd_ecommerce_stock` (03, its own 19.0.1.0.0) | core, stock | tests green, fresh install + upgrade | ✅ shipped |
| **19.0.1.3.0** | 02 product export (the rest of Phase 2) | core | tests green, fresh install + upgrade | ✅ shipped |
| **19.0.1.4.0** | 01.3 queue; 08 webhooks + health + fallback (Phase 3) — landed here, not at the version originally sketched above, because 19.0.1.3.0 had already been used for product export | core | webhook replay → 1 queue line; `HttpCase` green; 62/62 tests | ✅ shipped |
| **19.0.1.5.0** | `dotbd_ecommerce_account`, complete (04.2 taxes, 06 invoice+payment+refunds) | account | order with any gateway paid; full + partial refund round trip; 76/76 tests, fresh install + upgrade | ✅ shipped |
| **19.0.1.6.0** | `dotbd_ecommerce_delivery` (07 carrier mapping, tracking, cancel sync); regional hooks added to core as no-ops (defined now, unused until a regional pack exists) | delivery, core | delivery → completed + note; no cancel loop | ⬜ next |
| **19.0.1.7.0** | 10 dashboard, meta-field mapping, Apps Store page, screenshots; setup checklist (01.1) — this closes the core, sellable product | core | Hoot + tour green | ⬜ |

Version numbers drift from what an early plan sketches — that's expected;
what matters is the **order** (each release depends on the ones before it)
and that every release is fully tested before the next starts, which every
shipped row above was (fresh install + in-place upgrade, `--test-enable`,
0 failures). This is the full committed roadmap. **No regional pack is
scheduled after 19.0.1.7.0.** If one is prioritised later (see PLAN.md §3/§4
and [features/09_regional_extensions.md](features/09_regional_extensions.md)),
it is planned and versioned separately (e.g. `19.0.2.0.0`) and must not delay
or alter any release above — the core regression test in 09 exists precisely
to guarantee that.

Each release: `python -m odoo -d <db> -i <modules> --test-enable --test-tags /dotbd_ecommerce_connector`
on a fresh DB, then an upgrade (`-u`) on a DB holding the previous version.

## 6. Test strategy

| Level | Tool | What |
|---|---|---|
| Unit | `TransactionCase`, `WooCommerceAPI._request` patched to replay fixtures | mapping, totals, idempotency, company rules |
| Controller | `HttpCase` (`post_install`) | webhook signature, dedupe, errors |
| JS | Hoot | dashboard rendering + actions |
| Live | local WooCommerce (`./wp-start.sh`), tagged `-standard` so CI skips it | real API round trip |

Every `tests/test_*.py` must be imported in `tests/__init__.py`, or it silently never runs.

## 7. Skills per layer

| Layer | Skill |
|---|---|
| Models, security, cron, migrations, tests | `odoo-development`, `python-testing-patterns` |
| WooCommerce client, webhook contract, dashboard JSON | `api-and-interface-design` |
| Webhook hardening | `security-and-hardening` |
| Shop form, mappings, dashboard layout | `ux-interface-design` |
| OWL components | `javascript-pro`, `modern-javascript-patterns` (no OWL/Odoo-XML skill installed, so patterns are verified against 19 core source) |
| Apps Store page | `ODOO_APP_STORE_HTML_GUIDE.md` |

## 8. Open questions

1. `dbsl_steadfast_courier` auto-books consignments on `action_confirm`. OK to add a context flag there (09, Bangladesh pack)?
2. **Rename decision:** the code is still `dotbd_ecommerce_connector` and still
   contains Shopify code, both left over from before the product was scoped to
   WordPress-only as "Wordpress Connector DBSL". Two things to decide together:
   (a) when to rename the technical folder/manifest (e.g. to
   `dotbd_wordpress_connector`) — do it before any real install exists, since a
   technical name is permanent afterwards; (b) whether to delete the Shopify
   models/tools outright or split them into a separate, unrelated product. Until
   decided, all new Phase 1+ work should be written so it does not depend on the
   Shopify code paths, so removal later is a deletion, not a refactor.
3. Minimum WooCommerce version to support (affects `global_unique_id`, HPOS order endpoints)?
4. Which region is the second regional pack after Bangladesh (India, Pakistan, Indonesia, Middle East)? Decides how soon the three region hooks in core need a second real implementation to prove they generalise, not just describe intent.
