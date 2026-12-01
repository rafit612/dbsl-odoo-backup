# DotBD Shopify Connector — plan

Built like the WordPress Connector: each section is built, tested against a
real Shopify store, recorded as a captioned and narrated video, then committed.

* Test store: `dbsl-odoo-connector-test.myshopify.com` (dev store, Plus plan).
* App: "DBSL Odoo Connector" (Dev Dashboard). The credentials are in
  `~/Downloads/odoo/shopify-data/` (gitignored).
* API: GraphQL Admin API 2026-10. Field names are checked against the live
  schema, not from memory. In this version a variant's barcodes are a list,
  a customer's e-mail is `defaultEmailAddress`, a webhook's address is `uri`,
  and `orderCancel` reports `orderCancelUserErrors`.
* Live test: `shopify_connector_map/rec/`
  * Odoo 19 database `shopify_live_test` on :8072 (`odoo-up.sh`).
  * `ngrok http 8072` gives Shopify an https address for webhooks.
  * `dryrun_live.py` runs the checks; `run-tests.sh 19|20` runs the unit tests.

## Phase 1 — base module `dotbd_shopify_connector` (done, live 7/7)

- [x] Connection with an app in the same organization (client credentials).
      The token is renewed before its 24 hours run out and kept in its own
      table, so it never collides with a sync.
- [x] OAuth install for a merchant outside the organization (Install App →
      callback). The callback's HMAC is checked.
- [x] Several stores, several companies.
- [x] Run Automatic Setup: connection, webhooks, automatic sync.
- [x] Webhooks:
  - [x] signed with HMAC-SHA256 and checked
  - [x] queued with retry, and they wait while Shopify is down
  - [x] a delivery Shopify repeats is not processed twice (`X-Shopify-Webhook-Id`)
  - [x] Pause / Activate per topic, keeping its settings
- [x] A total mismatch, or a job that keeps failing, creates an activity for
      the store's responsible.
- [x] Products both ways:
  - [x] variants: options ↔ attributes
  - [x] SKU, barcode, price, product type → category, tags, vendor, SEO
  - [x] status and image
  - [x] Export / Update / Make Active / Set to Draft / Delete from the product
        form; a new product is exported as Draft and added to the Online Store
  - [x] a change in Odoo is sent in seconds
  - [x] exclude a product from the sync
- [x] Customers: matched by e-mail or phone, with their address; a company
      name on the address makes a company contact.
- [x] Orders:
  - [x] each line at the price actually paid (Shopify's discount allocations)
  - [x] shipping lines and discount codes
  - [x] store currency or the customer's currency
  - [x] filters: payment status, fulfilment status, test orders
  - [x] cancel both ways
  - [x] total check
- [x] Scheduled sync as a safety net behind the webhooks.

## Phase 2 — stock `dotbd_shopify_stock` (done, live 5/5)

- [x] Shopify locations ↔ Odoo warehouses (Load Locations). Several
      warehouses can feed one location.
- [x] Stock sent to Shopify:
  - [x] on every stock movement (one job per store, only the products that
        moved, only what changed), by hand, or on a schedule
  - [x] as free, on hand or forecasted quantity
  - [x] for chosen products only (product list action)
  - [x] a share of the stock, or a fixed / percentage rule per product
  - [x] the stock of all companies together
  - [x] kit stock: with Manufacturing installed, Odoo already computes a
        kit's quantity from its components
  - [x] an item not stocked at a location is activated there first
  - [x] a location without a warehouse is never sent 0
- [x] Import Shopify's stock per location into chosen warehouses.
- [x] Fulfilment:
  - [x] a delivery validated in Odoo fulfils the order on Shopify, with its
        tracking number
  - [x] a fulfilment made on Shopify brings its tracking number into Odoo
        and, as an option, validates the delivery
  - [x] a "Shipped Without Tracking" filter
- [x] Warehouse per order by ZIP range / country, or by stock.
- [x] Products imported before Inventory was installed: the ones Shopify
      tracks become storable.
- 2026-10 API notes:
  - inventory mutations need `@idempotent(key:)`
  - each quantity needs `changeFromQuantity`; `null` means Odoo overwrites

## Phase 3 — accounting `dotbd_shopify_account` (done; live 4/5, one check waits for a real checkout)

- [x] Taxes:
  - [x] each Shopify tax line mapped to an Odoo tax: the mapping table, then
        a tax with the same rate, else a new tax in the store's tax group and
        tax account
  - [x] taxes included or excluded
  - [x] fiscal positions
- [x] Payment workflow per gateway: confirm / + invoice / + invoice + payment
      into the gateway's journal. A gateway seen for the first time is
      invoiced without payment; Run Automatic Setup loads the gateways.
- [x] Refunds:
  - [x] a Shopify refund becomes a credit note, paid back (unit-tested)
  - [x] an Odoo credit note goes to Shopify (live). Money moves only when
        the store says so.
- [x] Shopify Payments payouts become journal entries: net to the bank, fees
      to the fee account (unit-tested).
- [x] Net Profit by Store & Channel (analytic account per store).
- [x] An order in a currency with no pricelist gets one, instead of showing
      Shopify's amounts in the wrong currency.
- Open:
  - [ ] Payouts need the `read_shopify_payments_accounts` scope on the app,
        and a store with Shopify Payments.
  - [x] Live check of "Shopify refund → credit note": a draft order completed
        as paid (manual gateway), then refunded with the sale as parent
        transaction → credit note posted in Odoo. A refund on an orderCreate
        test order is refused ("Reference can't be blank").
  - [ ] Returns both ways (move to phase 4, with the delivery returns).
- 2026-10 API note: `refundCreate` needs `@idempotent(key:)`. The key is the
  credit note, so a retried job never refunds twice.

## Phase 4 — advanced orders and customers (done, live 8/8)

- [x] Import by date range (created / changed) or by ID / order name;
      historical orders the same way.
- [x] Items and shipping address changed on Shopify (order edits,
      post-purchase upsells) are followed in Odoo until something ships.
- [x] A Shopify order edited in Odoo is edited on Shopify (order edit
      begin → set quantity / add variant → commit). Needs the
      `write_order_edits` scope.
- [x] Customers and orders sent from Odoo to Shopify (`customerSet` +
      address; `orderCreate` on the linked variants).
- [x] Point of Sale orders can be left out. App / Buy-with-Prime orders keep
      their channel.
- [x] Abandoned checkouts become CRM leads, won when the customer orders
      (`dotbd_shopify_crm`).
- [x] Customer segments become contact tags.
- [x] B2B companies, with their locations and contacts, become company
      contacts; a B2B order is invoiced to the company (B2B mode).
- [x] Returns both ways (stock bridge): an open Shopify return becomes an
      Odoo return; an Odoo return becomes a Shopify return.
- [x] A page over Shopify's query-cost limit (1000) is fetched again with
      fewer records per page.

## Phase 5 — catalogue and markets (done, live 4/4 + translations 2/2 + bundle → kit live)

- [x] Sale price from a pricelist, with the list price as the compare-at
      price; Shopify's compare-at price kept on the variant.
- [x] Markets:
  - [x] loaded with their countries, catalog price list and currency
  - [x] each mapped to an Odoo pricelist (its prices sent to the catalog), a
        company / branch, and a warehouse
  - [x] an order matched to its market by shipping country
- [x] Metafields: all of them kept on the product / contact, and mapped ones
      synced both ways.
- [x] Translations both ways: name and description, for the Odoo languages
      that match a published Shopify locale.
- [x] Bundles become Odoo kits; a kit's stock is computed from its
      components (`dotbd_shopify_mrp`).

## More 2026-10 API notes (found in the live checks)

- A Shopify return needs a return reason definition: the store's Return
  Reason, `other-reason` by default.
- `customerSegmentMembers` has only `edges`, no `nodes`: paging reads both.
- After a scope change, `APP_SCOPES_UPDATE` drops the cached token. The app
  has `write_order_edits` and `read_shopify_payments_accounts` since
  version 2.

## Afterwards

- [x] Port to Odoo 20: `shopify_connector_map/port_19_to_20.py` (one ir.access.csv; returns without the wizard). Tests: Odoo 20 47/47, Odoo 19 45/45.
- [x] A video for each section, real time (cursor, red boxes, captions, voice), in
      ~/Downloads/Shopify_Odoo_Live_Test (8 videos). Shopify admin parts play over
      real Edge screenshots; Odoo / WordPress parts are live recordings.
- [x] Found while recording (fixed, tests 19 + 20):
  - `orderCancel` refunds by default: new store option *Refund the Payment on
    Cancel*, off by default (`refundMethod.originalPaymentMethodsRefund`).
  - A money refund needs `parentId` (the SALE/CAPTURE transaction) on its gateway.
  - A refund key whose first attempt failed cannot be retried: the key now
    includes a digest of the request; an existing refund whose note starts with
    the credit note's number is bound instead of made twice.
- [x] WordPress + Shopify in one Odoo (`dotbd_ecommerce_hub`): installed in the
      WordPress live DB `woo_live_test`; Odoo → both, WordPress → Odoo → Shopify,
      Shopify → Odoo → WordPress all checked live (video 8).
- [x] Store form tab *Shopify App Setup*: Scopes, App URL and Allowed Redirection
      URL with copy buttons (one scope list, `tools/shopify_api.APP_SCOPES`, also
      used by OAuth installs). Video 1 now starts there, then shows where each
      value goes in the Dev Dashboard (App URL, Embed unticked, redirect, scopes)
      and how to release a new version for an existing app.
- Setup guide: doc/SETUP.md.

## 2026-12-01: one module

The add-on modules (stock, account, crm, mrp) were folded into this module by
`shopify_connector_map/merge_addons.py`: their code sits in models/tests under the same or a
`<part>_` file name, their XML as `<part>_<file>.xml`, their access CSV in `security/<part>/`. A
database that had the add-ons is moved over by `migrations/<version>/pre-migrate.py`. Mentions of
the add-on module names in the older notes above now mean the matching part of this module.
