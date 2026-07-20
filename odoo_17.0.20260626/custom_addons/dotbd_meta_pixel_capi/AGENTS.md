# AGENTS.md — dotbd_meta_pixel_capi (Odoo 17)

Guidance for AI agents / developers working on this module. Keep this file,
PLAN.md and TODO.md updated after every change.

## What this module is

Meta (Facebook) Pixel + Conversions API (CAPI) tracking with event
deduplication, plus a Facebook Lead Ads webhook that creates `crm.lead`
records. Ported from Odoo 18 (`18.0.3.1.2`) to **Odoo 17** (`17.0.3.1.2`).

## Environment

- Odoo 17 CE source: `../../odoo-17.0.post20260626/` (run via
  `PYTHONPATH=odoo-17.0.post20260626 ./venv/bin/python -m odoo -c odoo.conf ...`
  from `odoo_17.0.20260626/`; there is **no odoo-bin**, and odoo is not
  pip-installed in the venv — PYTHONPATH is required).
- PostgreSQL: start with `/home/odoo-dbsl/Downloads/odoo/pg-start.sh`
  (socket `/tmp`, port 5432, user `odoo`).
- Dev database: `odoo17ce` (dbfilter in odoo.conf). Use a throwaway db
  (e.g. `metapixel17_test`) with `--db-filter=<db>` for test runs.

## Run tests

```bash
cd /home/odoo-dbsl/Downloads/odoo/odoo_17.0.20260626
PYTHONPATH=odoo-17.0.post20260626 ./venv/bin/python -m odoo -c odoo.conf \
  -d metapixel17_test --db-filter=metapixel17_test \
  -i dotbd_meta_pixel_capi --test-enable --test-tags /dotbd_meta_pixel_capi \
  --stop-after-init --logfile= --log-level=info
```

## Odoo 17 vs 18 API differences baked into this port

| Area | Odoo 18 (original) | Odoo 17 (this port) |
|---|---|---|
| Purchase hook | `payment.transaction._post_process()` | `_finalize_post_processing()` (called by `/payment/status/poll` and `_cron_finalize_post_processing`) |
| Shop JS events | native `CustomEvent` → `addEventListener` | jQuery `.trigger('view_item_event'/'add_to_cart_event')` from `variant_mixin.js` / `website_sale.js` → must bind with `$(document).on(...)`; payload is the handler's **extra arg**, not `ev.detail` |
| Confirmation page | `div[name="order_confirmation"]` (19) / `.oe_website_sale_tx_status` (18) | `.oe_website_sale_tx_status` with `data-order-id` / `data-order-tracking-info` |
| Test MockRequest | `odoo.addons.http_routing.tests.common` | `odoo.addons.website.tools` (but tests now use `HttpCase.url_open('/')` instead — full `website.layout` QWeb render under MockRequest breaks on menu mocks) |
| JS asset path | `/dotbd_meta_pixel_capi_18/...` (bug) | `/dotbd_meta_pixel_capi/static/src/js/meta_pixel.js` |

Unchanged and verified valid in 17: `<app>/<block>/<setting>` settings XML,
new-style `invisible="not field"` expressions, `http.route(type='json',
save_session=False)`, `res.users._signup_create_user`, `sale_order_ids` on
payment.transaction, `sale.order.line.price_reduce_taxexcl`,
`utm.utm_source_facebook` / `utm.utm_medium_facebook`, `user._is_public()`.

## Architecture map

- `utils.py` — SHA-256 PII hashing per CAPI spec, event builder, CAPI POST
  (Graph API v21.0). Pure functions, no ORM.
- `controllers/main.py` — `/meta_pixel/event` (JSON relay from browser JS)
  and `/facebook/leads/webhook` (GET verify + POST leadgen, HMAC-verified).
- `models/meta_pixel_tracker.py` — AbstractModel; generates PageView
  event_id in QWeb and fires CAPI in a daemon thread (no ORM in thread).
- `models/payment_transaction.py` — CAPI Purchase on done transactions,
  deterministic `event_id = purchase_<order_id>` for dedup with JS pixel.
- `models/crm_lead.py` — Lead Ads webhook processing, Graph API fetch,
  UTM attribution, unique constraint on `facebook_lead_id`.
- `models/res_users.py` — CAPI CompleteRegistration on signup.
- `models/res_config_settings.py` — config params under
  `dotbd_meta_pixel_capi.*`; booleans stored as `'True'`/deleted (never the
  string `'False'`).
- `views/meta_pixel_template.xml` — injects pixel base code into
  `website.layout` head.
- `static/src/js/meta_pixel.js` — plain JS (not an Odoo module/widget);
  loaded via `<script src>` from the template, NOT via assets bundle.

## Conventions

- Never let tracking failures break business flows: every CAPI call is
  wrapped in try/except and only logged.
- All PII must go through the `utils.py` hash helpers; IP/UA/fbp/fbc are
  sent plain per spec.
- Config params are namespaced `dotbd_meta_pixel_capi.*`.
