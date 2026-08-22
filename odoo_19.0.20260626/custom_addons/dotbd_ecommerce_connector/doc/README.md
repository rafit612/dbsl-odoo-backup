# DotBD E-commerce Connector — Odoo 19

Connects Odoo 19 to **WooCommerce** (REST API v3) and **Shopify** (Admin REST API).

## Models

| Model | Purpose |
|---|---|
| `dotbd.ecommerce.backend` | One record per shop: URL, credentials, what to sync, sync buttons. |
| `dotbd.ecommerce.binding` | Mapping `Odoo record ↔ shop ID`. Unique per (backend, model, external id). |
| `dotbd.ecommerce.log` | One row per sync run, with counters and the error message when it fails. |

The API clients live in `tools/` and know nothing about Odoo — they only
authenticate, page, and raise a readable error.

## Connecting the local WooCommerce shop

1. Start the stack from the workspace root:

   ```bash
   ./wp-bootstrap.sh      # once — installs PHP + MariaDB, WordPress, WooCommerce
   ./wp-start.sh          # or just ./run-odoo.sh, which starts it too
   ```

2. Read the generated credentials:

   ```bash
   cat wp-data/woocommerce-api-keys.txt
   ```

3. In Odoo: **E-commerce → Shops → New**

   | Field | Value |
   |---|---|
   | Platform | WooCommerce |
   | Shop URL | `http://localhost:8090` |
   | Consumer Key | `ck_…` from the keys file |
   | Consumer Secret | `cs_…` from the keys file |

4. **Test Connection**, then **Import Products**.

Because the local shop is plain HTTP, the client sends the key and secret as
query parameters — WooCommerce's documented fallback for non-TLS shops. Over
HTTPS it switches to HTTP Basic automatically. Never point a production
backend at an `http://` URL.

## Connecting Shopify

Shopify has no local server. Create a development store, then a **custom app**
with the Admin API scopes `read_products`, `read_customers`, `read_orders`, and
use its `shpat_…` access token.

For offline work, `shopify/mock_server.py` in the workspace root serves a small
fake Admin API on `http://localhost:8095` that answers `shop.json`,
`products.json`, `customers.json` and `orders.json`.

## What is synced today

* **Products** — Woo simple products and Shopify products → `product.template`.
  Variable/variant products are counted as skipped; variant mapping is the next
  step.
* **Customers** → `res.partner` (billing/default address, country matched by code).
* **Orders** → `sale.order`, confirmed or cancelled to follow the shop status.
  An already-imported order is never rewritten — only its state is followed.

Incremental syncs use `Import Records Modified After`, which is stamped after
every successful full sync.

## Scheduled sync

`data/ir_cron_data.xml` installs a 30-minute cron, **inactive by default**.
Enable it once a backend is connected and its mapping has been checked.
