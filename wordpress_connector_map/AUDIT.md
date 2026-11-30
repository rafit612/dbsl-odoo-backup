# Wordpress Connector DBSL — final audit (2026-11-29)

> **Status: findings A–H fixed the same day** — core `19.0.1.5.0` / `20.0.1.5.0`,
> accounting `19.0.1.2.0` / `20.0.1.2.0`. Tests after the fixes: Odoo 19 90/90
> (fresh install and in-place upgrade from the previous release); Odoo 20 92/92
> fresh, 90/90 upgrade. Section 2 is kept as found; each finding ends with what
> was done.

Scope: `dotbd_wordpress_connector`, `dotbd_wordpress_stock`, `dotbd_wordpress_account`
in `odoo_19.0.20260626/custom_addons` and `odoo_20.0.20260920/custom_addons`, the
local WordPress/WooCommerce stack scripts, the Odoo core modules they depend on,
and the databases. Knowledge graph of the same corpus: `graphify-out/graph.html`.

## 1. What was checked

| Item | Result |
|---|---|
| Python (94 files), XML (33), CSV (4), Markdown (30), shell/PHP stack (9) | read |
| JS / CSS / SCSS / HTML | **none exist** — no dashboard, no Apps Store `index.html` |
| Tests, Odoo 19, fresh install | **76 / 76 pass** (before fixes; 90 / 90 after) |
| Tests, Odoo 20, fresh install | **78 / 78 pass** (before fixes; 92 / 92 after) |
| Odoo databases with any connector module installed | **none** (workspace cluster, port 5433) |
| Local WooCommerce shop (`wordpress/`, `wp-data/`, MariaDB data) | **deleted from disk** — must be re-bootstrapped |
| WordPress plugins the stack needs | WooCommerce only (latest from wordpress.org); Akismet + Hello Dolly deactivated |
| Odoo core dependencies | `base, mail, product, sale_management, contacts, phone_validation` (core); `sale_stock` (stock bridge); `account` (accounting bridge). All present in both 19 and 20 trees |

## 2. Findings, most severe first

### A. Default sales tax is applied to every untaxed shop line (accounting bridge) — high
`account` gives every new product the company's default sales tax
(`account/models/product.py:44`), and sale/invoice lines compute `tax_ids` from the
product. The tax bridge only sets `tax_ids` when a WooCommerce rate is *mapped*
(`dotbd_wordpress_account/models/ecommerce_backend.py:34-53`); otherwise it leaves
the key out, so the line picks up the default tax. Products the connector creates
during import get that default too.

Effect on a real company with a chart of accounts: a tax-free WooCommerce order, or
a line with an unmapped rate, is imported **with** the default tax — totals mismatch
and the auto-workflow can post an over-charged invoice. The documented behaviour
("imports without tax") does not happen.

The tests do not catch it because they clear `taxes_id` on every product they use
(`tests/test_woo_accounting.py:28-33`, `tests/test_woo_refunds.py:36-41`).

Fix: when the bridge is installed, always write `tax_ids` explicitly
(`[(6, 0, mapped_ids)]`, empty when none), and add a test that keeps the chart's
default sales tax on the product.

**Fixed:** every imported order/shipping/fee line now writes `tax_ids` explicitly (mapped or empty); new `tests/test_woo_default_tax.py` keeps a default sales tax on the products.

### B. Partial-refund credit notes add tax on top of the refunded amount — high
Same root cause. The partial-refund line on `refund_product_id`
(`ecommerce_backend.py` `_woo_create_credit_note`) is written without `tax_ids`; the
seeded "Refund" product (`data/product_data.xml`) is created after `account` is
installed, so it carries the default sales tax. A 100.00 refund becomes a
100.00 + tax credit note. Fix: write `tax_ids` explicitly on that line.

**Fixed:** partial-refund line writes an empty tax set; covered by `test_partial_refund_credits_exactly_the_refunded_amount`.

### C. Exported products lose their category — medium
`_woo_export_payload` sends `categories: [{"name": ...}]`. WooCommerce's current
source: tags are created by name (`class-wc-rest-products-controller.php:1146-1174`,
`wp_insert_term`), but categories go through `save_taxonomy_terms`, which reads only
`id` (`class-wc-rest-products-v2-controller.php:1632`). The category is silently
dropped; the product lands in "Uncategorized". Fix: look up / create the category
via `products/categories` and send its `id`.

**Fixed:** `_woo_category_id` matches the shop category by name or creates it, binds it, sends `{"id": ...}`; the backend import root is never exported. 6 export tests.

### D. Refund export does network I/O inside `action_post`, with no retry — medium
`dotbd_wordpress_account/models/account_move.py:14` posts to WooCommerce
synchronously during posting. A network failure is only logged — the refund never
reaches the shop; a rollback after a successful call leaves a refund on the shop
that Odoo does not have. This contradicts INTEGRATION_PLAN.md §4 ("no network I/O
inside ORM hooks"; "record the queue line before the POST"). Fix: enqueue an
`export_refund` queue line in `action_post`, send it from the worker.

**Fixed:** posting enqueues a `credit_note` queue line; the worker sends it and raises on error so it retries. New outage test. Needs the sync-queue cron active (documented).

### E. Odoo 20 smart-button icons are blank — low
The Odoo 20 copy still uses `icon="fa-…"` on 6 buttons. Odoo 20 core uses no `fa-`
icons in any view and the FontAwesome stylesheet is not in the web bundle, so these
render empty. Fix: switch to the `oi` icon names core uses (e.g. `shopping_cart`).

**Fixed (Odoo 20):** `swap_horiz`, `list_alt`, `flash_on`, `shopping_cart`, `arrow_forward` — all names Odoo 20 core already uses (the Material Symbols font is a subset).

### F. Queue lines are never cleaned up — low
F-01.4 specifies an `@api.autovacuum` for done lines older than
`queue_retention_days`; neither exists. `dotbd_ecommerce_queue_line` grows forever.

**Fixed:** `queue_retention_days` (default 30) + `@api.autovacuum` `_gc_finished_lines`; failed lines kept. 2 tests.

### G. Docs disagree on unmapped tax rates — low
`features/04_orders.md` (F-04.2) says an unmapped rate sends the order to a failed
queue line; the accounting README, FEATURES.md and the code import the line and rely
on the mismatch guard. Pick one and update the other (and see finding A — neither
describes what the code really does today).

**Fixed:** F-04.2 now says: unmapped rate → imported untaxed, mismatch flag (both versions).

### H. Small edge: incremental sync window — low
`action_sync_all` stamps `import_from_date = now()` *after* the sync, so a record
modified between the fetch and the stamp is skipped by the next poll. Webhooks
usually cover it; stamping the start time instead closes the gap.

**Fixed:** the window is stamped from the start of the run; frozen-clock test.

## 3. Things verified as correct
- HMAC webhook check uses `hmac.compare_digest`; ping handled before signature; payload
  re-fetched from the API, never trusted.
- Bindings, queue idempotency and webhook topics use `models.Constraint` (Odoo 19 rule).
- Credentials are field-gated to managers; company rules on every model (19: `ir.rule`,
  20: `ir.access.csv` restrictions).
- OAuth 1.0a signing over HTTP, against the shop's own `home_url`.
- Odoo 19 XML conventions (`<list>`, `<chatter/>`, expression `invisible=`, bare
  search `<group>`, `res.groups.privilege`).

## 4. Still open from the roadmap
- `dotbd_wordpress_delivery` (carrier map, tracking → `completed`, cancel sync) — next.
- Phase 5: OWL dashboard, meta-field mapping, setup checklist, Apps Store page.
- Variable-product and image export, exclude-from-sync, status-map table,
  company-vs-person, kit stock, recorded Woo fixtures, Odoo Online spike.
- Decision: rename to `dotbd_wordpress_connector` and drop Shopify code before any
  real install.

## 5. To get a live shop back
`git checkout -- wp-data/` (restores `router.php`, `make-wc-key.php`), then
`./wp-bootstrap.sh` (needs ~1 GB free; disk is at 94%), `./wp-apparmor-fix.sh` if
MariaDB fails with Errcode 13, and run Odoo on port 8080 for webhook delivery.
