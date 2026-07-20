# PLAN.md — Odoo 18 → 17 port of dotbd_meta_pixel_capi

## Goal

Make the module (originally `18.0.3.1.2`) fully compatible with Odoo 17 CE,
verify by installing on a clean db with tests, then install on `odoo17ce`.

## Status: ✅ COMPLETE (2026-07-15)

## Steps

| # | Step | Status |
|---|------|--------|
| 1 | Read every py/xml/js file in the module | ✅ done |
| 2 | Cross-check each API against Odoo 17 source (`odoo-17.0.post20260626`) | ✅ done |
| 3 | Manifest: version `18.0.3.1.2` → `17.0.3.1.2` | ✅ done |
| 4 | `payment_transaction.py`: `_post_process` → `_finalize_post_processing` (17 hook; called by `/payment/status/poll` + `_cron_finalize_post_processing`) | ✅ done |
| 5 | `meta_pixel_template.xml`: fix JS src `/dotbd_meta_pixel_capi_18/...` → `/dotbd_meta_pixel_capi/...` | ✅ done |
| 6 | `meta_pixel.js`: bind `view_item_event`/`add_to_cart_event` via jQuery `$(document).on(...)` (Odoo 17 uses jQuery `.trigger()`; payload = extra handler arg). Kept native-listener fallback. Confirmation selector `.oe_website_sale_tx_status` first | ✅ done |
| 7 | Tests: drop `http_routing.tests.common.MockRequest` (18-only path); template tests rewritten as `HttpCase.url_open('/')` (post_install); fixed assertions that never matched the template; added tracker-UUID + PII-hash unit tests | ✅ done |
| 8 | Verify: fresh-db install + `--test-enable` → **6/6 tests pass, 0 errors** | ✅ done |
| 9 | Install on `odoo17ce` → state `installed`, version `17.0.3.1.2` | ✅ done |
| 10 | Create AGENTS.md / CLAUDE.md / PLAN.md / TODO.md | ✅ done |

## Verified-unchanged APIs (no port needed)

- Settings XML `<app>/<block>/<setting>` + `invisible="not field"` /
  `required="field"` expressions — introduced in 17, valid.
- `http.route(type='json', auth='public', website=True, save_session=False)`.
- `res.users._signup_create_user` (auth_signup), `user._is_public()`.
- `payment.transaction.sale_order_ids` (sale), `price_reduce_taxexcl`.
- `utm.utm_source_facebook`, `utm.utm_medium_facebook` data records.
- `.oe_website_sale_tx_status` confirmation div with
  `data-order-id` / `data-order-tracking-info` (items carry `item_id`,
  `price`, `quantity` — same shape the JS expects).

## Manual QA still recommended (needs real FB credentials)

See TODO.md — pixel firing, CAPI relay, Lead Ads webhook end-to-end.
