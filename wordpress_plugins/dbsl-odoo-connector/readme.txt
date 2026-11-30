=== DBSL Odoo Connector ===
Contributors: dotbdsolutions
Tags: odoo, woocommerce, erp, sync, inventory
Requires at least: 6.5
Tested up to: 7.1
Requires PHP: 7.4
Stable tag: 1.1.0
License: LGPLv3 or later

Companion for the "Wordpress Connector DBSL" Odoo module.

== Description ==

The Odoo module does the syncing through the normal WooCommerce REST API and
webhooks. This plugin adds what only the shop side can do:

* **New products from Odoo** (WooCommerce → Settings → Products → Odoo):
  arrive as Draft (review first) or Published (on sale at once). Products
  exported by hand from Odoo keep the choice made in Odoo.
* **odoo-sync log** (WooCommerce → Status → Logs, source "odoo-sync"): every
  product, variation, stock, price, coupon, refund and order note Odoo writes
  to the shop; every order / product / customer / coupon update the shop sends
  to Odoo, with OK or FAILED; every failed API request.

When Odoo is offline the shop keeps selling. The failed deliveries are in the
log, and Odoo's scheduled sync fetches everything it missed when it is back.

== Installation ==

1. Upload the `dbsl-odoo-connector` folder to `/wp-content/plugins/` and activate it.
2. In Odoo, connect the shop (E-commerce → Shops) and press Register Webhooks.
3. Choose the status for new products under WooCommerce → Settings → Products → Odoo.

== Changelog ==

= 1.1.0 =
* Upsells set in Odoo show on the product page of block themes too.

= 1.0.0 =
* New-product status setting, odoo-sync log.
