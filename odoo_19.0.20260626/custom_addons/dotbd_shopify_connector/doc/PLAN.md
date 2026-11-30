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
  - [ ] Live check of "Shopify refund → credit note" with a storefront
        checkout. A refund on an API-made test order is refused ("Reference
        can't be blank").
  - [ ] Returns both ways (move to phase 4, with the delivery returns).
- 2026-10 API note: `refundCreate` needs `@idempotent(key:)`. The key is the
  credit note, so a retried job never refunds twice.

## Phase 4 — advanced orders and customers

- [ ] Import by date range or by ID.
- [ ] Historical orders.
- [ ] Follow item and shipping-address changes on Shopify.
- [ ] Edit Shopify orders from Odoo.
- [ ] Export customers and orders from Odoo to Shopify.
- [ ] Point of Sale orders, Buy with Prime orders, and post-purchase upsells.
- [ ] Abandoned checkouts become CRM leads, moved to Won when the customer
      orders.
- [ ] Customer segments and B2B companies.
- [ ] Customer metafields.

## Phase 5 — catalogue and markets

- [ ] Prices:
  - [ ] regular and sale price from pricelists
  - [ ] compare-at price
  - [ ] per-market prices through Shopify Catalogs
- [ ] Metafields ↔ Odoo fields (import all, map, sync both ways).
- [ ] Multi-language products (translations).
- [ ] Bundles and kits.
- [ ] Shopify Markets: import them and map each to a company / branch,
      warehouse and pricelist.

## Afterwards

- [ ] Port to Odoo 20 (port script, as for the WordPress connector).
- [ ] A video for each section.
