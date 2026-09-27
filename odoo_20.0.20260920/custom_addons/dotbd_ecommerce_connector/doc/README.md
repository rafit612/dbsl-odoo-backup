# DotBD E-commerce Connector — Odoo 20

Connects Odoo 20 to **WooCommerce** (REST API v3) and **Shopify** (Admin REST API).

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

Because the local shop is plain HTTP, the client signs every request with
OAuth 1.0a (HMAC-SHA256) — WooCommerce ignores a plain key/secret in the query
string on a non-TLS shop and answers 401. Over HTTPS it switches to HTTP Basic
automatically. The signature is built against the shop's own `home_url`
(discovered from `/wp-json/`), so pointing the backend at `http://127.0.0.1:8090`
still works when the shop's home is `http://localhost:8090`.

## Connecting Shopify

Shopify has no local server. Create a development store, then a **custom app**
with the Admin API scopes `read_products`, `read_customers`, `read_orders`, and
use its `shpat_…` access token.

For offline work, `shopify/mock_server.py` in the workspace root serves a small
fake Admin API on `http://localhost:8095` that answers `shop.json`,
`products.json`, `customers.json` and `orders.json`.

## What is synced today

* **Products** — Woo simple products and Shopify products → `product.template`.
  A WooCommerce **variable** product becomes a template with
  `attribute_line_ids` built from its own attributes (only the ones flagged
  "used for variations" — others are informational and skipped); each
  WooCommerce **variation** is matched to the Odoo variant Odoo generated for
  the same attribute/value combination and bound individually. A second
  import only ever ADDS attributes/values — nothing already there is
  removed, so a variant a user has since customised (price, stock, barcode)
  survives every re-sync. WooCommerce's own category and tags come along too
  (`categ_id` from the product's first category, found-or-created under the
  backend's configured root; `product_tag_ids` from its tags), plus the first
  product image, downloaded once on first import — never re-downloaded on a
  later sync, and a failed or oversized (>5MB) download is skipped with a
  warning rather than failing the whole import.
* **Customers** → `res.partner` (billing/default address, country matched by
  code). A WooCommerce order's customer is matched, in order: an existing
  binding, then email, then phone (E.164) — so a guest checkout with a new
  email but a known phone doesn't create a duplicate contact.
* **Orders** → `sale.order`, confirmed or cancelled to follow the shop status.
  An already-imported order is never rewritten — only its state is followed.
  For WooCommerce, the order lines include the product lines (using WooCommerce's
  post-discount `total`, so a per-line coupon is reflected in the price), a
  shipping line and a fee line (each on a configurable product, see **Shipping
  and fee products** below), and the coupon code(s) are kept on the order
  (`ecommerce_coupon_codes`). If the resulting Odoo total still doesn't match
  what WooCommerce reports — most commonly because the shop applies taxes,
  which this module does not map yet — the order is flagged
  (`ecommerce_total_mismatch`, shown as a red ribbon) with a chatter note
  instead of importing a silently wrong total.

Incremental syncs use `Import Records Modified After`, which is stamped after
every successful full sync.

## Shipping and fee products (WooCommerce)

Each backend has a **Shipping Product** and a **Fee / Discount Product**
(*Order Totals* section of the shop form), defaulting to two service products
this module creates on install (`Shipping`, `Fee / Adjustment`) — rename or
replace them per shop as needed. A WooCommerce shipping or fee line with no
product configured is dropped from the order (logged as a warning) rather
than silently under-totalling it; the total-mismatch guard above then catches
the resulting difference.

## Not yet mapped (WooCommerce)

* **Taxes** — order totals assume the shop's lines are tax-exempt/tax-exclusive
  for now; a shop that applies taxes will trip the total-mismatch guard rather
  than import a wrong total. Tax mapping ships in a later module that depends
  on Accounting.
* **Payment method** and a configurable **order-status mapping** (today's
  status handling covers every standard WooCommerce status via a fixed table)
  are likewise planned for a later release.

## Real-time sync (WooCommerce webhooks)

On a connected shop, set a **Webhook Base URL** (an address WooCommerce
itself can reach this Odoo on — defaults to this database's own address) and
click **Register Webhooks**. Order, product and customer changes then arrive
within seconds instead of waiting for the next scheduled sync, processed
through a retry queue (*E-commerce → Sync Queue*) rather than inline — a
failing change retries automatically up to 3 times, then raises an activity
on the shop for someone to look at (Retry / Skip buttons on the queue line).

WooCommerce disables a webhook after 5 failed deliveries; an hourly check
(*E-commerce → Webhooks*) notices this and raises an activity, with a
**Re-enable** button once the delivery URL is reachable again. The scheduled
sync below keeps running as a fallback for anything a webhook ever misses.

## Scheduled sync

`data/ir_cron_data.xml` installs a 30-minute cron, **inactive by default**.
Enable it once a backend is connected and its mapping has been checked. The
same file also installs (also inactive by default) the sync-queue worker
(every 5 minutes) and the webhook health check (hourly).

## Exporting products to a shop (WooCommerce)

Select one or more products, then **Action → Export to Shop** (also on a
single product's own form) opens a wizard: pick the shop, and Draft or
Publish. A product with variants is skipped with a warning — only simple
products can be exported for now. Re-exporting an already-exported product
updates the same WooCommerce record instead of creating a second one.

Once exported, its binding (*Shops* smart button on the product, or
*E-commerce → External IDs*) has its own **Publish**, **Unpublish** and
**Re-export Now** buttons — a product can be exported to more than one shop,
and each shop's publish state is independent. Category and tags are sent by
name (WooCommerce creates the term if it doesn't already exist); images are
not exported yet.

## Version history

* **19.0.1.4.0** — Real-time sync: webhooks (order/product/customer,
  HMAC-verified, WooCommerce's activation ping recognised) processed through
  a retry queue rather than inline; hourly webhook health check; the
  scheduled sync stays as a fallback. Company-scoped record rules extended
  to bindings and logs (previously only the shop record itself had one).
  `woo_consumer_key/secret` and `shopify_access_token` are now readable only
  by managers, matching the existing `webhook_secret` (a "user"-role member
  could previously read them in plaintext via RPC despite the form masking
  them visually).
* **19.0.1.3.0** — Product export Odoo → WooCommerce: a wizard (Draft or
  Publish) reachable from product.template's own Action menu; Publish /
  Unpublish / Re-export on the product's binding record, since a product can
  be exported to several shops independently. Simple products only —
  exporting one with variants is refused with a clear error.
* **19.0.1.2.0** — WooCommerce catalogue: variable products → attributes,
  values and matched variants; category and tags; the first product image
  (fetched once, on first import only). Re-importing a variable product only
  adds attributes/values, never removes them, so a customised variant is
  never silently archived. `product.product` also exposes its own shop
  bindings (a variant's WooCommerce variation), separate from its parent
  template's.
* **19.0.1.1.0** — WooCommerce order totals: shipping/fee lines, coupon codes,
  a total-mismatch guard, and a real bug fix (line prices were read from
  WooCommerce's pre-discount `subtotal` instead of the post-discount `total`,
  silently dropping per-line coupon discounts). Customer matching now falls
  back to phone. Order lines prefer a variant-level binding over the parent
  product. The external-ID binding's uniqueness is now actually enforced
  (`_sql_constraints` was silently ignored by Odoo 19); a migration script
  deduplicates any pre-existing violations on upgrade.
* **19.0.1.0.0** — initial release: connection test, product/customer/order
  import for WooCommerce and Shopify, external-ID bindings, sync log,
  scheduled sync.

## Running the tests

```bash
cd odoo_19.0.20260626
PYTHONPATH=odoo-19.0.post20260626 ./venv/bin/python -m odoo -c odoo.conf \
  -d <testdb> --db-filter='^<testdb>$' \
  -u dotbd_ecommerce_connector --test-enable \
  --test-tags /dotbd_ecommerce_connector --stop-after-init
```

`--db-filter` is not optional. `odoo.conf` pins `db_name = odoo19ce`, so without
it the HttpCase webhook tests send their requests to *that* database instead of
the test one, and all eight fail with 500s that have nothing to do with the code.

## Odoo 20 notes (this copy)

This tree is the Odoo 20 build. What it does differently from the 19.0 copy:

* **Security is one file.** Odoo 19.5 merged `ir.model.access` and `ir.rule` into
  `ir.access`, so `security/ir.access.csv` carries both: a row with a group is a
  permission (`operation` from `crud`), a row with no group and a domain is a
  restriction — which is what the old global `ir.rule` records did for
  multi-company. `ir.model.access.csv` and the `<record model="ir.rule">` blocks
  are gone; either one crashes a v20 install with a bare `KeyError`.
* **`res.partner.company_type` is gone** (so is `company_name`). `is_company` is
  computed-and-stored from the commercial-entity + VAT heuristic and cannot be
  written, so customer import no longer sets it; a billing company still becomes
  the contact's name when no person name is supplied.
* **`ir.config_parameter.get_param`/`set_param` are gone** → typed getters
  (`get_str`, `get_bool`, `get_int`).
* **Phone validation is stricter.** `_phone_format` rejects numbers that older
  builds accepted (e.g. `+1 555-0100`, only 7 digits after the country code),
  leaving `phone_sanitized` empty — which silently disables matching a guest
  checkout to an existing contact by phone. Fixtures use valid NANP numbers.

Everything else — models, API clients, webhooks, the sync queue — is shared with
the 19.0 copy.
