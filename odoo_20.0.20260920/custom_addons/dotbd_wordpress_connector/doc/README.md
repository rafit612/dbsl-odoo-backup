# DotBD WordPress Connector — Odoo 20

Connects Odoo 20 to **WordPress / WooCommerce** shops (WooCommerce REST API v3).

The modules were renamed `dotbd_ecommerce_*` → `dotbd_wordpress_*` on 2026-11-30 and the Shopify code was removed (Shopify gets its own, separate module). Model names (`dotbd.ecommerce.*`) did not change.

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

3. In Odoo: **WordPress Connector → Shops → New**

   | Field | Value |
   |---|---|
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

## What is synced today

* **Products** — Woo simple products → `product.template`.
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

## Upsell and cross-sell offers

Made in Odoo, on the product's **Shop Offers** tab:

* **Upsells** — shown on the product's page on the shop ("You may also
  like…"): a better or bigger product.
* **Cross-sells** — shown in the cart when the product is in it ("You may be
  interested in…"): products that go with it.

They are WooCommerce's own `upsell_ids` / `cross_sell_ids`, so no offer
plugin is needed: sent with the product (a change queues an update), and
offers set in WordPress come into Odoo with the product import. An offered
product that is not on the shop yet is left out until it is. Block themes
have no upsells section on the product page; the DBSL Odoo Connector plugin
(1.1.0+) adds one (WooCommerce → Settings → Products → Odoo connector →
Upsells). Classic themes and the classic cart show both already.

A shop order line whose product is an upsell / cross-sell of another product
in the same order is marked (**Shop Offer** column on the order lines), and
**Reporting → Upsell & Cross-sell Sales** shows what the offers sold.

## Net profit by shop (with Accounting)

On the shop form (*Fiscal Position & Profit by Shop*, *Shop Costs per Order*),
with an **Analytic Account** set on the shop:

* **Revenue** — every line of the shop's orders and invoices carries the
  shop's analytic account.
* **Cost of goods** — each shop order line keeps the product's cost when the
  order came in; invoiced quantity × that cost. It does not depend on the
  inventory valuation (periodic valuation posts no cost of goods), and a
  later cost change does not rewrite past orders.
* **Costs per order** — a payment gateway fee, the courier, packaging: a %
  of the order total or of the shipping charged, a fixed amount, or the
  actual amount the shop stored on the order (e.g. `_stripe_fee`, PayPal
  Payments' `_ppcp_paypal_fees`), optionally for one gateway only. Posted
  once per order as one journal entry (Costs Journal, default Miscellaneous)
  when the order is paid or, for cash on delivery, processing; reversed if
  the order is cancelled. A gateway fee is paid from the gateway's journal
  unless *Paid From* says otherwise.
* **Shop expenses** — **Add Shop Expense** opens a vendor bill already on the
  shop's analytic account (advertising, subscriptions…).

**Net Profit by Shop** (on the shop form, and Reporting) adds it up by shop,
kind, account and month: revenue without taxes, minus cost of goods, minus
every cost.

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

## Installation and setup

**WordPress (each shop)**
1. Plugins → Add New → Upload Plugin → `dbsl-odoo-connector.zip` → Install → Activate.
2. WooCommerce → Settings → Products → **Odoo**: new products from Odoo arrive as
   Draft (default) or Published.
3. WooCommerce → Settings → Advanced → REST API → **Add key**, Read/Write. Copy the
   consumer key and secret (shown once).
4. Permalinks must not be "Plain" (Settings → Permalinks), or `/wp-json/` does not exist.
5. Live shop: run WordPress's jobs from a server cron (`* * * * * wp action-scheduler run`).

**Odoo**
1. Put the modules in the server's addons path; Apps → search "WooCommerce" →
   **Activate** *DotBD WordPress Connector*. The stock, accounting and coupon
   bridges install themselves with Inventory, Invoicing and Discount & Loyalty.
2. E-commerce → Shops → New: name, **company**, shop URL, consumer key and secret →
   **Test Connection**.
3. Payment methods (gateway → journal + confirm / invoice / payment), stock and
   product settings; **Webhook Base URL** = this Odoo's address as the shop reaches it.
4. **Register Webhooks**, **Import Products**, **Import Customers**.
5. **Turn On Automatic Sync** (sync queue, safety-net sync, webhook health, stock push).

## Several companies, several websites

One Odoo can serve many companies, each with its own WooCommerce website(s):
create one shop per website and set its **Company**. Everything a shop does runs in
that company, whichever company the user or the scheduled job has active:
orders, customers' orders, invoices and payments (its journals), taxes, stock (its
own warehouses, unless warehouses are chosen), coupons. A product or promo code
created while working in a company goes only to that company's shops. Users see the
shops, orders, queues and logs of the companies they are allowed in.
*Imported Products Belong to This Company Only* gives a company its own catalogue;
off, imported products are shared.

## Products both ways, automatically

| | Shop → Odoo | Odoo → shop |
|---|---|---|
| Products and variants | created / updated (setting *Products Shop → Odoo*: off, update only, create and update) | created as soon as a sellable product is saved; every edit follows. Variants: the shop's global attributes and terms are found or created, variations created / updated / removed |
| Images | re-downloaded when the shop's image changes | sent (signed URL) when the Odoo image changes |
| Publish / unpublish | the shop's status shows on the product (badge) | *Publish on Shop* / *Unpublish* buttons; archiving hides it |
| Attributes and terms, tags, categories | ✅ (HTML-escaped names handled) | ✅ (categories by id) |
| Prices | regular price | product price, plus the price push |
| Coupons | `dotbd_wordpress_loyalty`: shop coupon → promo code | promo code → shop coupon |
| Stock | — (Odoo is the stock master) | scheduled push, only what changed; real / percentage / fixed quantity |
| Deleted | archived in Odoo (setting) | *Delete from Shop* moves it to the shop trash |

New products from Odoo arrive as Draft unless the shop's **DBSL Odoo Connector**
plugin (WooCommerce → Settings → Products → Odoo) says Published; a product
exported by hand keeps the choice made in Odoo. Manual buttons on the product
form stay as a fail-safe: *Export to Shop* (first time only), then *Update on
Shop*, *Publish / Unpublish*, *Delete from Shop*.

Everything Odoo sends goes through the sync queue: if the shop is offline the
job waits (1, 2, 4 … 60 minutes, no attempt limit) and goes out when the shop
answers. Changes that came from the shop are never sent back (no loop).

Inside WooCommerce, the plugin keeps an **odoo-sync** log (WooCommerce →
Status → Logs) of every change Odoo makes and every update the shop sends to
Odoo (OK / failed), and Odoo writes notes on each order (received as S0000x,
invoiced, paid, shipped). Plugin source: `wordpress_plugins/dbsl-odoo-connector/`.

## Real time needs WordPress's own job runner

WooCommerce sends webhooks from its Action Scheduler queue, which WordPress
only runs when someone visits the site. On a quiet shop that means minutes of
delay. A live shop should run it from a server cron, e.g.
`* * * * * wp action-scheduler run --path=/var/www/shop`
(or a real cron calling `wp-cron.php` with `DISABLE_WP_CRON`). Odoo's side is
immediate: a delivered webhook is processed in about a second.

## Scheduled sync

`data/ir_cron_data.xml` installs a 30-minute cron, **inactive by default**.
Enable it once a backend is connected and its mapping has been checked. The
same file also installs (also inactive by default) the sync-queue worker
(every 5 minutes) and the webhook health check (hourly). **Turn the sync-queue
worker on for any live shop**: webhook deliveries and refunds created in Odoo
(with `dotbd_wordpress_account`) both wait in the queue until it runs.

Done and skipped queue lines are deleted by Odoo's daily cleanup after the
shop's **Keep Finished Queue Lines (days)** (default 30, 0 keeps everything);
failed lines are kept until someone retries or skips them.

Each sync's next incremental window starts from when that sync *started*, so
a record changed while a sync is running is picked up by the next one.

## Exporting products to a shop (WooCommerce)

Select one or more products, then **Action → Export to Shop** (also on a
single product's own form) opens a wizard: pick the shop, and Draft or
Publish. A product with variants is skipped with a warning — only simple
products can be exported for now. Re-exporting an already-exported product
updates the same WooCommerce record instead of creating a second one.

Once exported, its binding (*Shops* smart button on the product, or
*E-commerce → External IDs*) has its own **Publish**, **Unpublish** and
**Re-export Now** buttons — a product can be exported to more than one shop,
and each shop's publish state is independent. Tags are sent by name
(WooCommerce creates a missing tag). The category is sent by its WooCommerce
**id** — WooCommerce silently drops a category given only by name — so on
first export the connector finds the shop category with the same name, or
creates it, and remembers the link (an External ID on the category). The
shop's import root category (*Odoo Defaults → Product Category*) is never
exported as a category. Images are not exported yet.

## Version history

* **20.0.1.10.0** — **Upsell and cross-sell offers made in Odoo**: Shop
  Offers tab on the product (Upsells shown on the product page, Cross-sells in
  the cart), sent with the product and brought in from WordPress; order lines
  bought from an offer are marked, and **Upsell & Cross-sell Sales** reports
  them (the DBSL Odoo Connector plugin 1.1.0 shows upsells on block themes'
  product page). **Net profit by shop** (account 20.0.1.6.0): costs per order
  (gateway fee, courier, packaging — % of the total or shipping, fixed, or
  the actual amount from the shop's order meta) posted once an order is paid,
  reversed on cancel; each order line keeps the product's cost as the cost of
  goods; Add Shop Expense (a vendor bill on the shop's analytic account); and
  **Net Profit by Shop** (revenue without taxes, cost of goods, every other
  cost).
* **20.0.1.9.0** — Renamed to WordPress Connector (`dotbd_wordpress_*`),
  Shopify removed; model names unchanged, so existing data stays
  (`wordpress_connector_map/rec/rename_modules.sql` renames an existing database's
  module rows, then update the modules). New on the shop form: **Run Automatic
  Setup** (connection, taxes, gateways, shipping methods, webhooks, automatic
  sync); **Import by Date / ID**; import only chosen order statuses; item and
  shipping-address changes on the shop followed until something ships;
  customers matched by email / phone / name + city, companies as company
  contacts, VAT from a meta key; a Responsible who gets the mismatch and
  failed-job activities. Products: **Exclude from Shop Sync**; fields mapped
  to shop meta are sent when they change. Webhooks: Pause / Activate per
  topic. Customers import reads every WordPress role. **Sales by Shop** report.
  Bridges: stock pushed on every movement (one job per shop, retried while
  another push runs), Push Stock to Shops on selected products, Import Stock
  from Shop, stock of all companies, warehouse by ZIP range / stock, tracking
  numbers both ways, Completed on the shop validates the delivery (stock
  1.4.0); fiscal position on the shop taxes, analytic account per shop →
  Profit by Shop (account 1.5.0). Then: nightly stock check against the
  shop, correcting only what differs (stock 1.5.0, switched on with the
  other automatic jobs); Load Payment Gateways sets the bank journal on
  online gateways; a record imported concurrently by the queue and the
  scheduled sync is skipped instead of failing the run. Tested on Odoo 19
  Enterprise (with `accountant`) and live on Odoo 20 against the shop.
* **20.0.1.8.0** — Orders with every detail (addresses, note, payment,
  shop status), Mark as Shipped → Completed, cancel both ways, metadata
  mapping, customer-role pricelists; tax / gateway loaders (account 1.4.0),
  shipping methods (`dotbd_wordpress_delivery`), kits (`dotbd_wordpress_mrp`).
* **20.0.1.7.0** — Multi-company: every shop action, scheduled job and queue
  job runs in the shop's own company (`in_shop_company`); stock counts only the
  shop company's warehouses; new products and promo codes go only to the shops
  of the company they were made in; option *Imported Products Belong to This
  Company Only*. **Turn On Automatic Sync** button (no trip to Scheduled Actions).
* **20.0.1.6.0** — Products both ways without buttons (see "Products both
  ways"); variable-product export with attributes, terms and variations;
  images both ways; shop publish status; deletions both ways; Update /
  Publish / Unpublish / Delete buttons on the product form; offline shop →
  queue waits with back-off; order notes on the shop; `X-DBSL-Source` /
  `X-DBSL-Auto` headers for the plugin. Fixed on the way (live test):
  crons were reset to inactive by every module update (now `noupdate`, with
  a pre-migration for existing databases); WordPress HTML-escaped term names
  ("Home &amp; Table") broke category matching; Odoo 20 image read/write
  (BinaryValue); the queue list shows newest first.
* **19.0.1.5.0** — Audit fixes (2026-11-29). Product export sends the
  category as a WooCommerce id instead of a name (WooCommerce ignored the
  name, so every exported product landed in "Uncategorized"). Daily cleanup
  of finished sync-queue lines (`queue_retention_days`, new stored field).
  The incremental sync window is stamped from the start of a run, not the end.
  From the live end-to-end test against a real WooCommerce 11.3 shop (same day):
  a webhook now wakes the queue worker at once (orders reach Odoo in about a
  second once WooCommerce sends them, instead of on the next 5-minute tick);
  `product.created/updated` webhooks for a *variation* import its parent
  instead of creating a stray "<product> - <Color>, <Size>" template (every
  stock push used to make more of them); the Export to Shop wizard pre-selects
  the shop when only one is connected (an empty required Shop made Export do
  nothing).
* **19.0.1.4.0** — Real-time sync: webhooks (order/product/customer,
  HMAC-verified, WooCommerce's activation ping recognised) processed through
  a retry queue rather than inline; hourly webhook health check; the
  scheduled sync stays as a fallback. Company-scoped record rules extended
  to bindings and logs (previously only the shop record itself had one).
  `woo_consumer_key/secret` (and the since-removed Shopify token) are now readable only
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
  -u dotbd_wordpress_connector --test-enable \
  --test-tags /dotbd_wordpress_connector --stop-after-init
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
