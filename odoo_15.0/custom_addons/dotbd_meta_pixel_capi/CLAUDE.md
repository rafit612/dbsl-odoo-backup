# CLAUDE.md — dotbd_meta_pixel_capi

Read AGENTS.md first — it has the full environment setup, Odoo 15 vs 18 API
difference table, architecture map, and test commands. This file only holds
the quick facts.

## Quick facts

- **Target version: Odoo 15.0** (module version `15.0.3.1.2`, ported from 18).
- Installed and verified on db `odoo15ce`; tests green (6/6) on a throwaway db.
- Depends: `base, website_sale, payment, crm, utm, auth_signup`.
- License OPL-1 (proprietary — Dot BD Solutions Limited).

## Critical do-nots

- Do NOT rename `_finalize_post_processing` back to `_post_process` — that
  is the Odoo 18+ name and silently never fires on 17.
- Do NOT switch the shop-event bindings in `meta_pixel.js` to
  `addEventListener` only — Odoo 15 fires `view_item_event` /
  `add_to_cart_event` via jQuery `.trigger()`, which native listeners never
  receive. The jQuery binding (`$(document).on(...)`) is the primary path.
- Do NOT store the string `'False'` in any `ir.config_parameter` — QWeb
  truthiness and `bool('False') == True` bugs. Store `'True'` or delete.
- The Purchase browser/CAPI dedup contract is
  `event_id == 'purchase_<sale_order_id>'` on BOTH sides
  (`meta_pixel.js onPurchase` ↔ `payment_transaction._send_order_purchase`).
  Change both or neither.
- `meta_pixel.js` is loaded by direct `<script src>` from
  `views/meta_pixel_template.xml` — it is intentionally NOT in the assets
  bundle and must stay framework-free plain JS.

## Workflow

- After every change: update PLAN.md / TODO.md status, run the test suite
  (command in AGENTS.md), and reinstall/upgrade on `odoo15ce` with
  `-u dotbd_meta_pixel_capi --stop-after-init`.
