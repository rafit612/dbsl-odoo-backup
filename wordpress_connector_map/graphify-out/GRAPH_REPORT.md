# Graph Report - wordpress_connector_map  (2026-11-29)

## Corpus Check
- 140 files · ~78,851 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1279 nodes · 2172 edges · 102 communities (68 shown, 34 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 72 edges (avg confidence: 0.88)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- v20 · core · backend
- v19 · core · docs: integration plan
- v20 · core · docs: integration plan
- Dev stack scripts (1)
- v19 · accounting bridge · backend
- v19 · stock bridge · tests: stock
- v20 · stock bridge · tests: stock
- v19 · core · tests: export
- v20 · core · tests: export
- v19 · core · backend (1)
- v19 · core · queue line
- v19 · accounting bridge · tests: refunds
- v19 · core · main (1)
- v19 · core · woocommerce api
- v20 · accounting bridge · tests: refunds
- v20 · core · woocommerce api
- v19 · core · tests: orders
- v20 · core · tests: orders
- v19 · core · docs: readme
- v19 · accounting bridge · common (1)
- v19 · core · backend (2)
- v19 · core · binding
- v20 · core · webhook
- v20 · core · binding
- v19 · core · backend (3)
- v19 · core · webhook
- v19 · core · tests: queue (1)
- v20 · core · tests: queue
- v19 · core · pre-migrate
- v19 · accounting bridge · account move
- v19 · core · docs: plan
- v19 · core · tests: catalogue
- v20 · core · tests: catalogue
- v19 · accounting bridge · docs: readme
- v19 · core · tests: webhook
- v19 · core · shopify api
- v19 · stock bridge · backend
- v20 · core · tests: webhook
- v20 · core · shopify api
- v20 · stock bridge · backend
- v19 · core · backend (4)
- v19 · core · backend (5)
- v19 · core · test binding (1)
- v19 · core · docs: features
- v19 · accounting bridge · payment map
- v19 · accounting bridge · tests: accounting
- v19 · core · backend (6)
- v20 · accounting bridge · payment map
- v20 · accounting bridge · tests: accounting
- Audit 2026-11-29 (findings A–H) (1)
- v19 · core · docs: 04 orders
- v19 · core · tests: queue (2)
- v19 · core · test binding (2)
- v20 · core · test binding
- v19 · accounting bridge · tests: default tax
- v19 · core · product export wizard
- v19 · core · test views (1)
- v20 · accounting bridge · tests: default tax
- v20 · core · product export wizard
- v19 · core · backend (7)
- v19 · core · log
- v19 · core · test views (2)
- v20 · core · test views
- Dev stack scripts (2)
- v19 · core · backend (8)
- v19 · core · backend (9)
- v19 · core · backend (10)
- v20 · core · log
- v19 · core · product product
- v19 · core · res partner
- v19 · core · tests: queue (3)
- v20 · core · docs: 02 catalogue
- v20 · core · product template
- v20 · core · res partner
- Audit 2026-11-29 (findings A–H) (2)
- v19 · accounting bridge · common (2)
- v19 · core · main (2)
- v19 · core · docs: 05 customers
- v19 · core · sale order
- v19 · stock bridge · log
- v20 · accounting bridge · common
- v20 · core · main
- v20 · stock bridge · log
- v19 · core · tests: queue (4)
- v19 · core · tests: queue (5)
- v19 · core · tests: queue (6)
- v20 · core · docs: 01 foundation (1)
- v20 · core · docs: 05 customers
- v20 · core · docs: 01 foundation (2)
- v20 · core · docs: 01 foundation (3)
- v20 · core · docs: 01 foundation (4)
- v20 · core · docs: 03 inventory pricing (1)
- v20 · core · docs: 03 inventory pricing (2)
- v20 · core · docs: 08 webhooks

## God Nodes (most connected - your core abstractions)
1. `EcommerceBackend` - 78 edges
2. `EcommerceBackend` - 78 edges
3. `Competitor analysis & plan (Odoo 19)` - 25 edges
4. `TestEcommerceQueue` - 20 edges
5. `TestEcommerceQueue` - 20 edges
6. `TestWooProductExport` - 19 edges
7. `TestWooProductExport` - 19 edges
8. `dotbd_ecommerce_connector (core module)` - 18 edges
9. `TestWooStockPush` - 17 edges
10. `TestWooStockPush` - 17 edges

## Surprising Connections (you probably didn't know these)
- `Accounting bridge README (Odoo 20)` --semantically_similar_to--> `Accounting bridge README (Odoo 19)`  [INFERRED] [semantically similar]
  odoo20/dotbd_ecommerce_account/doc/README.md → odoo19/dotbd_ecommerce_account/doc/README.md
- `Features catalogue (Odoo 20)` --semantically_similar_to--> `Features catalogue (Odoo 19)`  [INFERRED] [semantically similar]
  odoo20/dotbd_ecommerce_connector/doc/FEATURES.md → odoo19/dotbd_ecommerce_connector/doc/FEATURES.md
- `Competitor analysis & plan (Odoo 20)` --semantically_similar_to--> `Competitor analysis & plan (Odoo 19)`  [INFERRED] [semantically similar]
  odoo20/dotbd_ecommerce_connector/doc/PLAN.md → odoo19/dotbd_ecommerce_connector/doc/PLAN.md
- `Connector README (Odoo 20)` --semantically_similar_to--> `Connector README (Odoo 19)`  [INFERRED] [semantically similar]
  odoo20/dotbd_ecommerce_connector/doc/README.md → odoo19/dotbd_ecommerce_connector/doc/README.md
- `INTEGRATION_PLAN.md §4 (no network I/O inside ORM hooks)` --references--> `Competitor analysis & plan (Odoo 19)`  [INFERRED]
  AUDIT.md → odoo19/dotbd_ecommerce_connector/doc/PLAN.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Accounting order lifecycle (tax, payment map, workflow, refunds)** — odoo19_dotbd_ecommerce_connector_doc_features_04_orders_f_04_2_taxes, odoo19_dotbd_ecommerce_connector_doc_features_06_accounting_f_06_1_payment_method_mapping, odoo19_dotbd_ecommerce_connector_doc_features_06_accounting_f_06_2_automatic_workflow, odoo19_dotbd_ecommerce_connector_doc_features_06_accounting_f_06_3_refunds_in, odoo19_dotbd_ecommerce_connector_doc_features_06_accounting_f_06_4_refunds_out, odoo19_dotbd_ecommerce_connector_doc_integration_plan_dotbd_ecommerce_account [EXTRACTED 1.00]
- **Real-time sync reliability (webhook + queue + polling dedupe)** — odoo20_dotbd_ecommerce_connector_doc_features_08_webhooks_signed_webhook_endpoint, odoo20_dotbd_ecommerce_connector_doc_features_01_foundation_dotbd_ecommerce_queue_line, odoo20_dotbd_ecommerce_connector_doc_features_01_foundation_idempotency_key, odoo20_dotbd_ecommerce_connector_doc_features_08_webhooks_polling_cron_fallback, odoo20_dotbd_ecommerce_connector_doc_features_08_webhooks_webhook_health_check [EXTRACTED 1.00]
- **Region-agnostic no-op extension hooks** — odoo20_dotbd_ecommerce_connector_doc_features_09_regional_extensions_get_regional_risk_score, odoo20_dotbd_ecommerce_connector_doc_features_09_regional_extensions_get_carrier_booking_service, odoo20_dotbd_ecommerce_connector_doc_features_09_regional_extensions_get_ecommerce_gateway_presets, odoo20_dotbd_ecommerce_connector_doc_features_09_regional_extensions_core_regression_requirement, odoo20_dotbd_ecommerce_connector_doc_integration_plan_regional_pack_pattern [EXTRACTED 1.00]
- **Regional packs implementing core no-op hooks** — odoo19_dotbd_ecommerce_connector_doc_integration_plan_get_regional_risk_score, odoo19_dotbd_ecommerce_connector_doc_integration_plan_get_carrier_booking_service, odoo19_dotbd_ecommerce_connector_doc_integration_plan_get_ecommerce_gateway_presets, odoo19_dotbd_ecommerce_connector_doc_integration_plan_dotbd_ecommerce_steadfast, odoo19_dotbd_ecommerce_connector_doc_integration_plan_dotbd_ecommerce_fraud_bd, odoo19_dotbd_ecommerce_connector_doc_integration_plan_dotbd_ecommerce_payment_bd [EXTRACTED 1.00]
- **Webhook + queue + cron reliability pipeline** — odoo19_dotbd_ecommerce_connector_doc_readme_realtime_webhooks, odoo19_dotbd_ecommerce_connector_doc_features_sync_queue_line, odoo19_dotbd_ecommerce_connector_doc_readme_scheduled_sync, audit_finding_f_queue_cleanup, audit_finding_d_refund_export_in_action_post [INFERRED 0.85]
- **Default sales tax root cause and fix** — audit_finding_a_default_sales_tax, audit_finding_b_partial_refund_tax, odoo19_dotbd_ecommerce_account_doc_readme_taxes_always_explicit, odoo19_dotbd_ecommerce_connector_doc_features_04_orders_f_04_2_taxes, audit_test_woo_default_tax [INFERRED 0.85]
- **Webhook + polling funnel into one idempotent queue** — odoo19_dotbd_ecommerce_connector_doc_features_08_webhooks_f_08_2_endpoint_contract, odoo19_dotbd_ecommerce_connector_doc_features_08_webhooks_f_08_3_health_fallback, odoo19_dotbd_ecommerce_connector_doc_features_01_foundation_f_01_3_queue_line, odoo19_dotbd_ecommerce_connector_doc_integration_plan_idempotency_key_from_intent [INFERRED 0.85]
- **WooCommerce order -> invoice -> payment -> refund flow** — odoo19_dotbd_ecommerce_account_doc_readme_tax_mapping, odoo19_dotbd_ecommerce_account_doc_readme_payment_method_mapping, odoo20_dotbd_ecommerce_connector_doc_features_06_accounting_automatic_invoice_payment_workflow, odoo19_dotbd_ecommerce_account_doc_readme_refunds_credit_notes, odoo19_dotbd_ecommerce_connector_doc_features_total_mismatch_guard [INFERRED 0.85]

## Communities (102 total, 34 thin omitted)

### Community 0 - "v20 · core · backend"
Cohesion: 0.05
Nodes (7): {resource: handler(external_id)} for the queue worker…, Wrap one sync operation in a log record., EcommerceBackend, constrains, depends, model, onchange

### Community 1 - "v19 · core · docs: integration plan"
Cohesion: 0.05
Nodes (70): 01 Foundation spec, F-01.1 Shop setup checklist (Draft -> Connected -> Mapped -> Live), F-01.2 Binding uniqueness via models.Constraint, F-01.3 Queue lines (dotbd.ecommerce.queue.line), F-01.4 Logs + autovacuum of done queue lines, F-01.5 Security (manager-only credentials, company rules, sudo only after HMAC), 02 Catalogue spec, F-02.1 Variable products -> variants (+62 more)

### Community 2 - "v20 · core · docs: integration plan"
Cohesion: 0.06
Nodes (48): dotbd.ecommerce.queue.line (retry queue), Idempotency key (job_type:resource_id:date_modified_gmt), Multi-company record rules, Kit (BoM phantom) quantity, Price push from pricelist (regular + sale), Stock push (free/on-hand/forecast, batched 100), WooCommerce batch limit 100 items, Customer matching: binding → email → E.164 phone (+40 more)

### Community 3 - "Dev stack scripts (1)"
Cohesion: 0.10
Nodes (32): ext_wp_env_sh, cleanup(), detect_running_odoo(), ensure_custom_module_requirements(), ensure_requirements_for_all_instances(), get_custom_addon_paths(), is_core_addons_path(), normalize_path() (+24 more)

### Community 4 - "v19 · accounting bridge · backend"
Cohesion: 0.10
Nodes (8): EcommerceBackend, Confirm → invoice → payment, only as far as the mapped gateway's policy allows,…, The order's posted customer invoice, creating and posting one if there isn't…, WooCommerce refund(s) on this order → Odoo credit note(s). Only amount-only…, A posted credit note for `amount` against `invoice`, bound to `refund_id`. A…, Odoo tax ids for one WooCommerce line's `taxes` array. A rate with no mapping…, Queue handler for 'credit_note' lines (see account_move.py)., EcommerceBackend

### Community 5 - "v19 · stock bridge · tests: stock"
Cohesion: 0.11
Nodes (9): FakeWooClient, tagged, TransactionCase, Records every .post() call instead of making an HTTP request., A variant bound without its parent template being bound has no WooCommerce…, Regression: since Odoo 17, `type='consu'` (set by the core module) no longer…, A product created before this bridge existed (or by any other path that forgot…, Stock and price push: quantity computation (mode, warehouse filter, buffer,… (+1 more)

### Community 6 - "v20 · stock bridge · tests: stock"
Cohesion: 0.11
Nodes (9): FakeWooClient, tagged, TransactionCase, Records every .post() call instead of making an HTTP request., A variant bound without its parent template being bound has no WooCommerce…, Regression: since Odoo 17, `type='consu'` (set by the core module) no longer…, A product created before this bridge existed (or by any other path that forgot…, Stock and price push: quantity computation (mode, warehouse filter, buffer,… (+1 more)

### Community 7 - "v19 · core · tests: export"
Cohesion: 0.15
Nodes (5): FakeWooClient, tagged, TransactionCase, A plain re-export (not an explicit publish/unpublish) must not silently…, TestWooProductExport

### Community 8 - "v20 · core · tests: export"
Cohesion: 0.15
Nodes (5): WooCommerce drops a name-only category, so a payload built without a client (no…, FakeWooClient, tagged, TransactionCase, TestWooProductExport

### Community 9 - "v19 · core · backend (1)"
Cohesion: 0.13
Nodes (5): EcommerceBackend, constrains, depends, onchange, Product lines, plus shipping and fee lines so the Odoo total can actually match…

### Community 10 - "v19 · core · queue line"
Cohesion: 0.11
Nodes (10): EcommerceQueueLine, autovacuum, model, Process pending lines in bounded batches across every backend, so one very…, Process exactly one line inside its own savepoint, so a failure here can never…, Delete done/skipped lines past each backend's retention period (F-01.4). Failed…, Create a pending line, or return the existing one for the same key — the unique…, EcommerceQueueLine (+2 more)

### Community 11 - "v19 · accounting bridge · tests: refunds"
Cohesion: 0.17
Nodes (5): FakeWooClient, tagged, WooAccountingCommon, The exact loop F-06.4 exists to prevent: a credit note this connector itself…, TestWooRefunds

### Community 12 - "v19 · core · main (1)"
Cohesion: 0.19
Nodes (14): base64, hashlib, hmac, json, WooCommerce webhook receiver. Public route: no Odoo session, no CSRF token…, The webhook controller: signature verification, the ping payload, dedup on…, Thin WooCommerce REST API v3 client. Deliberately small: it only knows how to…, WooCommerce webhook receiver. Public route: no Odoo session, no CSRF token… (+6 more)

### Community 13 - "v19 · core · woocommerce api"
Cohesion: 0.15
Nodes (8): Exception, Page through a collection, honouring Woo's X-WP-TotalPages header., Return a short human-readable description of the shop, or raise., Raised for any non-2xx answer or transport failure., The base URL Woo itself will use when it rebuilds the signature. Woo signs…, One-legged OAuth 1.0a parameters, signed the way Woo verifies them. Mirrors…, WooCommerceAPI, WooCommerceError

### Community 14 - "v20 · accounting bridge · tests: refunds"
Cohesion: 0.18
Nodes (4): FakeWooClient, tagged, WooAccountingCommon, TestWooRefunds

### Community 15 - "v20 · core · woocommerce api"
Cohesion: 0.15
Nodes (8): Exception, Page through a collection, honouring Woo's X-WP-TotalPages header., Return a short human-readable description of the shop, or raise., Raised for any non-2xx answer or transport failure., The base URL Woo itself will use when it rebuilds the signature. Woo signs…, One-legged OAuth 1.0a parameters, signed the way Woo verifies them. Mirrors…, WooCommerceAPI, WooCommerceError

### Community 16 - "v19 · core · tests: orders"
Cohesion: 0.14
Nodes (9): tagged, TransactionCase, Losing configuration must not silently under-total the order forever — the line…, A guest checkout with a throwaway/new email but a known phone must not create a…, A bound variant must win over the parent template lookup, so an order line for…, A simple (non-variable) product line has variation_id == 0 and must keep…, Tax mapping is out of scope here (it ships with dotbd_ecommerce_account, a…, The real bug this whole change set exists to fix: using `subtotal` (pre-… (+1 more)

### Community 17 - "v20 · core · tests: orders"
Cohesion: 0.14
Nodes (9): tagged, TransactionCase, Losing configuration must not silently under-total the order forever — the line…, A guest checkout with a throwaway/new email but a known phone must not create a…, A bound variant must win over the parent template lookup, so an order line for…, A simple (non-variable) product line has variation_id == 0 and must keep…, Tax mapping is out of scope here (it ships with dotbd_ecommerce_account, a…, The real bug this whole change set exists to fix: using `subtotal` (pre-… (+1 more)

### Community 18 - "v19 · core · docs: readme"
Cohesion: 0.13
Nodes (18): Finding E: Odoo 20 smart-button icons blank (fa- icons), Verified correct: HMAC compare_digest, models.Constraint, field-gated credentials, OAuth1 over HTTP, Credentials readable only by managers, Customer match by email then phone (E.164), Connector README (Odoo 19), --db-filter required for HttpCase tests, dotbd.ecommerce.log model, OAuth 1.0a signing over HTTP against shop home_url (+10 more)

### Community 19 - "v19 · accounting bridge · common (1)"
Cohesion: 0.24
Nodes (8): odoo, Shared setup for the accounting tests. These tests need a chart of accounts:…, Tax mapping (order lines get the right account.tax, or none rather than failing…, A real company has a default sales tax, and `account` puts it on every new…, Refunds: WooCommerce -> Odoo credit note (full mirrors the invoice, partial is…, Shared setup for the accounting tests. These tests need a chart of accounts:…, Tax mapping (order lines get the right account.tax, or none rather than failing…, odoo_tests_common

### Community 20 - "v19 · core · backend (2)"
Cohesion: 0.14
Nodes (6): Create (or update) one WooCommerce webhook per topic, pointing at this…, Refresh each registered webhook's status/failure count from the shop.…, Create-or-update one product from its WooCommerce payload, and match its…, Fetch and create-or-update a single WooCommerce product by id — the…, Create-or-update one customer from its WooCommerce payload. Shared by the bulk…, Fetch and create-or-update a single WooCommerce customer by id — the…

### Community 21 - "v19 · core · binding"
Cohesion: 0.17
Nodes (8): EcommerceBinding, depends, model, Best-effort status to keep on a plain re-export: read it back from the shop…, Return the Odoo record bound to ``external_id``, or an empty set., Create or refresh the binding for ``record``., Return the bound Odoo record, or an empty recordset if it is gone., Re-send this product's current Odoo values to the shop.

### Community 22 - "v20 · core · webhook"
Cohesion: 0.11
Nodes (8): Mapping between an Odoo record and its counterpart in the shop. Everything the…, One row per sync run, so a failed import is visible instead of silent., EcommerceWebhook, One row per registered WooCommerce webhook (backend, topic). Lets the backend…, ProductProduct, depends, depends, SaleOrder

### Community 23 - "v20 · core · binding"
Cohesion: 0.17
Nodes (8): EcommerceBinding, depends, model, Best-effort status to keep on a plain re-export: read it back from the shop…, Return the Odoo record bound to ``external_id``, or an empty set., Create or refresh the binding for ``record``., Return the bound Odoo record, or an empty recordset if it is gone., Re-send this product's current Odoo values to the shop.

### Community 24 - "v19 · core · backend (3)"
Cohesion: 0.18
Nodes (3): model, Parse the ISO-8601 timestamps both platforms return. Odoo stores naive UTC, so…, Scheduled action: sync every connected backend.

### Community 25 - "v19 · core · webhook"
Cohesion: 0.13
Nodes (7): datetime, Mapping between an Odoo record and its counterpart in the shop. Everything the…, One row per unit of asynchronous work: a webhook delivery or a missed change…, EcommerceWebhook, One row per registered WooCommerce webhook (backend, topic). Lets the backend…, ProductTemplate, depends

### Community 26 - "v19 · core · tests: queue (1)"
Cohesion: 0.17
Nodes (3): tagged, TransactionCase, TestEcommerceQueue

### Community 27 - "v20 · core · tests: queue"
Cohesion: 0.17
Nodes (3): tagged, TransactionCase, TestEcommerceQueue

### Community 28 - "v19 · core · pre-migrate"
Cohesion: 0.17
Nodes (7): logging, Tax mapping and the automatic invoice/payment workflow for WooCommerce orders.…, Deduplicate dotbd.ecommerce.binding before the unique constraints are…, Push Odoo stock levels and prices to WooCommerce. Pull (import) is the core…, Deduplicate dotbd.ecommerce.binding before the unique constraints are…, Push Odoo stock levels and prices to WooCommerce. Pull (import) is the core…, odoo_exceptions

### Community 29 - "v19 · accounting bridge · account move"
Cohesion: 0.19
Nodes (5): AccountMove, Odoo credit note → WooCommerce refund (the other direction of F-06.3/06.4:…, (backend, order) this credit note should be exported to, or (None, None) when…, Send this credit note to WooCommerce as a refund on its origin order. Called by…, AccountMove

### Community 30 - "v19 · core · docs: plan"
Cohesion: 0.20
Nodes (15): Regional extensions pattern (not scheduled), Competitor analysis & plan (Odoo 19), Cron worker _commit_progress in tests bug, Emipro WooCommerce Connector, enqueue() savepoint try/except bug, Competitor feature matrix, Gap analysis & where we can lead (LGPL, Odoo Online, pricing, focus), _sql_constraints -> models.Constraint + dedupe pre-migrate (+7 more)

### Community 31 - "v19 · core · tests: catalogue"
Cohesion: 0.20
Nodes (3): tagged, TransactionCase, TestWooCatalogueImport

### Community 32 - "v20 · core · tests: catalogue"
Cohesion: 0.20
Nodes (3): tagged, TransactionCase, TestWooCatalogueImport

### Community 33 - "v19 · accounting bridge · docs: readme"
Cohesion: 0.21
Nodes (14): Finding A: default sales tax on untaxed shop lines, Finding B: partial-refund credit notes add tax, tests/test_woo_default_tax.py, Accounting bridge README (Odoo 19), _woo_*_order_line_values / _woo_import_order_record extension points, Payment-method mapping (gateway -> journal + policy), Configurable Refund Product, Refunds <-> credit notes (both directions) (+6 more)

### Community 34 - "v19 · core · tests: webhook"
Cohesion: 0.19
Nodes (4): HttpCase, tagged, WooCommerce's own deliver_ping() (class-wc-webhook.php): a form-encoded body…, TestWooWebhookController

### Community 35 - "v19 · core · shopify api"
Cohesion: 0.24
Nodes (6): Exception, Raised for any non-2xx answer or transport failure., Follow Shopify's cursor pagination and return the ``key`` list., Return the shop record, or raise., ShopifyAPI, ShopifyError

### Community 36 - "v19 · stock bridge · backend"
Cohesion: 0.23
Nodes (4): EcommerceBackend, (regular_price, sale_price or None) for one variant, from the configured…, Mark every imported WooCommerce product as storable. Since Odoo 17,…, (template external id by template id, {parent ext id: [(binding, variant)]})…

### Community 37 - "v20 · core · tests: webhook"
Cohesion: 0.19
Nodes (4): HttpCase, tagged, WooCommerce's own deliver_ping() (class-wc-webhook.php): a form-encoded body…, TestWooWebhookController

### Community 38 - "v20 · core · shopify api"
Cohesion: 0.24
Nodes (6): Exception, Raised for any non-2xx answer or transport failure., Follow Shopify's cursor pagination and return the ``key`` list., Return the shop record, or raise., ShopifyAPI, ShopifyError

### Community 39 - "v20 · stock bridge · backend"
Cohesion: 0.23
Nodes (4): EcommerceBackend, (regular_price, sale_price or None) for one variant, from the configured…, Mark every imported WooCommerce product as storable. Since Odoo 17,…, (template external id by template id, {parent ext id: [(binding, variant)]})…

### Community 40 - "v19 · core · backend (4)"
Cohesion: 0.23
Nodes (7): One record per online shop, plus the sync entry points., Thin Shopify Admin REST API client. Uses a custom-app access token…, Thin Shopify Admin REST API client. Uses a custom-app access token…, odoo_tools, re, requests, secrets

### Community 41 - "v19 · core · backend (5)"
Cohesion: 0.17
Nodes (5): Flag orders whose Odoo total drifted from what WooCommerce reports, instead of…, Pricelist to put on an imported order, so it carries the shop currency.…, Flag an order that did not end up in the shop's currency. Same reasoning as…, Create-or-update one order from its WooCommerce payload. Shared by the bulk…, Fetch and create-or-update a single WooCommerce order by id — the webhook/queue…

### Community 42 - "v19 · core · test binding (1)"
Cohesion: 0.15
Nodes (6): dotbd.ecommerce.binding uniqueness. Odoo 19 silently ignores the old…, dotbd.ecommerce.binding uniqueness. Odoo 19 silently ignores the old…, product.product also defines `ecommerce_binding_ids` /…, WooCommerce catalogue import: variable-product attributes/variants, categories,…, WooCommerce order mapping: shipping/fee/coupon lines, the total-mismatch guard,…, psycopg2_errors

### Community 43 - "v19 · core · docs: features"
Cohesion: 0.30
Nodes (12): Wordpress Connector DBSL final audit (2026-11-29), Restore live shop: wp-bootstrap.sh, wp-apparmor-fix.sh, Odoo on port 8080, Still open: delivery module, Phase 5, rename to dotbd_wordpress_connector, Features catalogue (Odoo 19), Dashboard & UX (OWL dashboard, Apps Store page), dotbd_ecommerce_account module, dotbd_ecommerce_connector module, dotbd_ecommerce_delivery module (planned) (+4 more)

### Community 44 - "v19 · accounting bridge · payment map"
Cohesion: 0.17
Nodes (6): EcommercePaymentMap, One row per WooCommerce payment gateway: which journal money for it lands in,…, EcommerceQueueLine, EcommerceTaxMap, One row per WooCommerce tax rate, mapped to the Odoo tax that should be applied…, SaleOrder

### Community 46 - "v19 · core · backend (6)"
Cohesion: 0.17
Nodes (5): WooCommerce product payload -> product.template values. `template` is the…, First WooCommerce category, found or created under this backend's configured…, Find or create a product.attribute by name. An attribute that already exists is…, (attribute_line_ids) commands for a variable product, built from the product's…, Best-effort image fetch: base64 content, or False. Must never raise — a slow or…

### Community 47 - "v20 · accounting bridge · payment map"
Cohesion: 0.17
Nodes (6): EcommercePaymentMap, One row per WooCommerce payment gateway: which journal money for it lands in,…, EcommerceQueueLine, EcommerceTaxMap, One row per WooCommerce tax rate, mapped to the Odoo tax that should be applied…, SaleOrder

### Community 49 - "Audit 2026-11-29 (findings A–H) (1)"
Cohesion: 0.24
Nodes (10): Finding D: refund export does network I/O inside action_post, Finding F: queue lines never cleaned up, Finding H: incremental sync window gap, _gc_finished_lines autovacuum, INTEGRATION_PLAN.md §4 (no network I/O inside ORM hooks), Retry queue dotbd.ecommerce.queue.line, Audit fixes phase (core 1.5.0, accounting 1.2.0), Scheduled sync crons (30-min sync, queue worker, webhook health) (+2 more)

### Community 50 - "v19 · core · docs: 04 orders"
Cohesion: 0.24
Nodes (10): Finding G: docs disagree on unmapped tax rates, 04 Orders spec (Odoo 19), F-04.1 Order lines that add up, F-04.2 Taxes, F-04.3 Total guard, F-04.4 Status mapping table (dotbd.ecommerce.order.status.map), Total mismatch guard (ecommerce_total_mismatch), 04 Orders spec (Odoo 20) (+2 more)

### Community 51 - "v19 · core · tests: queue (2)"
Cohesion: 0.22
Nodes (4): freezegun, FakeWooClient, The sync queue: enqueue dedup, batch processing, retry/failure counting, and…, FakeWooClient

### Community 52 - "v19 · core · test binding (2)"
Cohesion: 0.20
Nodes (6): tagged, TransactionCase, Two Odoo records bound to the same (backend, model, external id) must be…, The same Odoo record cannot be bound twice on one backend under two different…, The `bind()` helper (used by every import loop) must keep updating the same row…, TestEcommerceBinding

### Community 53 - "v20 · core · test binding"
Cohesion: 0.20
Nodes (6): tagged, TransactionCase, Two Odoo records bound to the same (backend, model, external id) must be…, The same Odoo record cannot be bound twice on one backend under two different…, The `bind()` helper (used by every import loop) must keep updating the same row…, TestEcommerceBinding

### Community 54 - "v19 · accounting bridge · tests: default tax"
Cohesion: 0.33
Nodes (3): tagged, WooAccountingCommon, TestWooDefaultTax

### Community 55 - "v19 · core · product export wizard"
Cohesion: 0.22
Nodes (3): ProductExportWizard, depends, One-off wizard: export the selected product(s) to a chosen shop. A plain button…

### Community 56 - "v19 · core · test views (1)"
Cohesion: 0.22
Nodes (4): product.product also defines `ecommerce_binding_ids` /…, WooCommerce catalogue import: variable-product attributes/variants, categories,…, Product export Odoo -> WooCommerce: create vs update, the payload sent,…, WooCommerce order mapping: shipping/fee/coupon lines, the total-mismatch guard,…

### Community 57 - "v20 · accounting bridge · tests: default tax"
Cohesion: 0.33
Nodes (3): tagged, WooAccountingCommon, TestWooDefaultTax

### Community 58 - "v20 · core · product export wizard"
Cohesion: 0.22
Nodes (3): ProductExportWizard, depends, One-off wizard: export the selected product(s) to a chosen shop. A plain button…

### Community 59 - "v19 · core · backend (7)"
Cohesion: 0.25
Nodes (4): Create or update one product on WooCommerce from Odoo. Only **simple** (non-…, product.template -> WooCommerce product create/update payload. **Categories are…, This backend's import root (`product_categ_id`, the parent every imported shop…, WooCommerce id for an Odoo product.category: an existing binding, else an exact…

### Community 60 - "v19 · core · log"
Cohesion: 0.25
Nodes (4): EcommerceLog, depends, model, One row per sync run, so a failed import is visible instead of silent.

### Community 61 - "v19 · core · test views (2)"
Cohesion: 0.25
Nodes (4): tagged, TransactionCase, A variant-level binding must not be counted as a template-level one, and vice…, TestEcommerceViews

### Community 62 - "v20 · core · test views"
Cohesion: 0.25
Nodes (4): tagged, TransactionCase, A variant-level binding must not be counted as a template-level one, and vice…, TestEcommerceViews

### Community 63 - "Dev stack scripts (2)"
Cohesion: 0.29
Nodes (3): mysql_is_running(), mysql_start(), wp-env.sh script

### Community 64 - "v19 · core · backend (8)"
Cohesion: 0.33
Nodes (3): Bound product for an order line, created on the fly when missing. A variation…, WooCommerce gives per-line totals, not a unit price. ``total`` is what was…, One product order line's own values, split out from `_woo_product_order_lines`…

### Community 65 - "v19 · core · backend (9)"
Cohesion: 0.29
Nodes (3): {attribute name: option name} used by one WooCommerce variation., Find the product.product Odoo generated from attribute_line_ids that…, Bind each WooCommerce variation of a variable product to the Odoo variant Odoo…

### Community 67 - "v20 · core · log"
Cohesion: 0.33
Nodes (3): EcommerceLog, depends, model

### Community 71 - "v20 · core · docs: 02 catalogue"
Cohesion: 0.40
Nodes (5): Feature 02_catalogue, Exclude product from sync (ecommerce_exclude_ids), First image downloaded once (≤5MB), Export to Shop wizard (draft/publish), Variable products → variants (add-only re-import)

### Community 74 - "Audit 2026-11-29 (findings A–H) (2)"
Cohesion: 0.50
Nodes (4): Finding C: exported products lose category, _woo_category_id, Phase 2 Catalogue & stock, Product export to WooCommerce (wizard, publish/unpublish)

### Community 77 - "v19 · core · docs: 05 customers"
Cohesion: 0.50
Nodes (4): 05 Customers spec, F-05.1 Customer matching: binding -> email -> E.164 phone -> create, F-05.2 Billing/shipping addresses (delivery child partners), F-05.3 Customer updates: fill empty fields only

## Ambiguous Edges - Review These
- `Rename decision (dotbd_ecommerce_connector -> dotbd_wordpress_connector, Shopify removal)` → `dbsl_steadfast_courier auto-books in action_confirm (needs context flag)`  [AMBIGUOUS]
  odoo19/dotbd_ecommerce_connector/doc/features/09_regional_extensions.md · relation: conceptually_related_to

## Knowledge Gaps
- **63 isolated node(s):** `EcommercePaymentMap`, `EcommerceTaxMap`, `SaleOrder`, `EcommercePaymentMap`, `EcommerceTaxMap` (+58 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 353 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **34 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `Rename decision (dotbd_ecommerce_connector -> dotbd_wordpress_connector, Shopify removal)` and `dbsl_steadfast_courier auto-books in action_confirm (needs context flag)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **Why does `EcommerceBackend` connect `v20 · core · backend` to `v19 · core · backend (4)`?**
  _High betweenness centrality (0.104) - this node is a cross-community bridge._
- **Why does `EcommerceBackend` connect `v19 · core · backend (1)` to `v20 · core · backend`, `v19 · core · backend (8)`, `v19 · core · backend (10)`, `v19 · core · backend (9)`, `v19 · core · backend (4)`, `v19 · core · backend (5)`, `v19 · core · backend (6)`, `v19 · core · backend (2)`, `v19 · core · backend (3)`, `v19 · core · backend (7)`?**
  _High betweenness centrality (0.097) - this node is a cross-community bridge._
- **Why does `EcommerceBackend` connect `v19 · accounting bridge · backend` to `v19 · core · pre-migrate`?**
  _High betweenness centrality (0.033) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `Competitor analysis & plan (Odoo 19)` (e.g. with `INTEGRATION_PLAN.md §4 (no network I/O inside ORM hooks)` and `Regional extensions pattern (not scheduled)`) actually correct?**
  _`Competitor analysis & plan (Odoo 19)` has 3 INFERRED edges - model-reasoned connections that need verification._
- **What connects `EcommercePaymentMap`, `EcommerceTaxMap`, `SaleOrder` to the rest of the system?**
  _63 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `v20 · core · backend` be split into smaller, more focused modules?**
  _Cohesion score 0.05238095238095238 - nodes in this community are weakly interconnected._