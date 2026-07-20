# TODO.md — dotbd_meta_pixel_capi (Odoo 16)

Keep this list current after every change.

## Done (2026-07-15 — Odoo 18 → 17 port)

- [x] Manifest version → `16.0.3.1.2`
- [x] `_post_process` → `_finalize_post_processing` (Odoo 16 payment hook)
- [x] Fix wrong JS asset path (`dotbd_meta_pixel_capi_18` → module name)
- [x] jQuery bindings for `view_item_event` / `add_to_cart_event`
- [x] Tests fixed for 17 (HttpCase homepage render; correct assertions)
- [x] Fresh-db install + tests: 6/6 pass
- [x] Installed on `odoo16ce` (state: installed)
- [x] AGENTS.md / CLAUDE.md / PLAN.md / TODO.md created
- [x] index.html rewritten per ODOO_APP_STORE_HTML_GUIDE.md (2026-07-16): no gradients/rgba/inline box-shadow/inline flex-alignment/raw emoji/external links; missing screenshot_both_events.png section removed; per-website override section removed (feature not in this code); compatibility badges now 15-19
- [x] Module copied + ported to Odoo 15 and 16 (2026-07-16): old-style app_settings_block/o_setting_box settings XML with attrs=; installed on odoo15ce/odoo16ce, 6/6 tests green on both

## Open — manual QA (needs real Facebook credentials)

- [ ] Configure real Pixel ID + CAPI token on odoo16ce and confirm events in
      Meta Events Manager (Test Events tab) — PageView, ViewContent,
      AddToCart, InitiateCheckout, Purchase dedup pairs.
- [ ] Browser-check on a product page that jQuery `view_item_event` reaches
      `meta_pixel.js` (console: network POST to `/meta_pixel/event`).
- [ ] End-to-end Purchase with a test payment provider → verify CAPI event
      `purchase_<order_id>` and browser/CAPI dedup in Events Manager.
- [ ] Lead Ads webhook: subscribe a dev FB app, verify GET challenge +
      POST leadgen creates a crm.lead with UTM attribution.
- [ ] CompleteRegistration: signup a portal user, confirm CAPI event.

## Ideas / nice-to-have

- [ ] Consider Graph API version bump (currently `v21.0`) before FB sunsets it.
- [ ] Queue CAPI sends through `ir.cron`/job instead of daemon thread for
      PageView (survives process restarts, adds retry).
- [ ] Optional: sanitize `pixel_id` input (strip spaces) in settings.
