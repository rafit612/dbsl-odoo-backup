# BATCH PORT RESULTS — completed 2026-07-16

All modules were ported, installed on a fresh scratch database per version,
shell-tested (backend hooks/SQL exercised), boot-tested (/web/login 200,
asset bundles compiled), and documented with AGENTS/CLAUDE/PLAN/TODO md files
in every copy. Scratch databases were dropped afterwards.

## 1. messenger (Facebook & Instagram Messenger Integration)
| Version | Location | Price | Result |
|---|---|---|---|
| 17 (origin) | odoo_17.0.20260626/custom_addons | 99.99 | unchanged |
| 16 | odoo_16.0/custom_addons | **109.99** (+10) | installed on odoo16ce, boot OK |
| 15 | odoo_15.0/custom_addons | **118.99** (+19) | installed on odoo15ce, boot OK; realtime OWL2 component skipped (OWL1 client) |
Key changes: discuss.channel→mail.channel (+member model/seq/bus strings),
action tag per version, inline livechat channel-vals (no 17-only helpers),
_get_random_operator fallback, unpin_dt→is_pinned, 14 view exprs→attrs=;
15 extra: channel_last_seen_partner_ids, request.update_context guard.

## 2. pos_sales_dashboard
| Version | Result |
|---|---|
| 18 (origin) | version-agnostic guards added; retested |
| 19 | installed; get_dashboard_data OK (all 5 filters); boot OK |
| 17 | installed; dashboard data OK; boot OK |
| 16 | installed; dashboard data OK (config_id via pos_session join) |
| 15 | installed; dashboard data OK; /web 200 (OWL1 JS + rpc-emulated orm; plain ppm.name — no JSONB) |
Bug found & fixed by testing: pos_categ_ids (17+) vs pos_categ_id (15/16);
amount_difference guarded (18+ only); po.config_id has no column in 15/16.

## 3. dotbd_pos_product_modifier → "POS Product Modifiers, Toppings & Add-ons | Restaurant Extras"
Branding: Dot BD Solutions Limited / Rafiur Rahman Rafit /
info@dotbdsolutions.com, OPL-1, **9.99 USD**, new Pillow icon.png +
banner.png, store index.html per guide.
| Version | Architecture | Result |
|---|---|---|
| 18 (origin) | pos.load.mixin + PosStore/Dialog | installed, loaders shell-tested |
| 19 | flat data lists, services/* paths, setFullProductName | installed, POS bundle 200 |
| 17 | loader-params + popup service + Orderline JSON hooks | installed, POS bundle 200 |
| 16 | odoo.define + Registries (Model/Component.extend) | installed, JS node-checked |
| 15 | Backbone models + client-side load_models, OWL1 popup | installed, boot OK |

## 4. fraud_check_bd (9.99 USD — provider API subscription additionally required)
New Pillow shield logo + banner; index.html fully rewritten per store guide
(was a full HTML document with CDN image/gradients/emoji — now a clean fragment
).
| Version | Result |
|---|---|
| 17 (origin) | rebranded assets, page rewritten |
| 18 | tree→list, editable attr fix; installed + shell + boot OK |
| 19 | + search group string/expand removed, target inline→current; installed + shell + boot OK |

## Extra (user-reported): broken live store page
employee_information_form + employee_information_a2z (odoo_19 custom_addons):
raw emoji were being mangled to "ð¨âð©" on the live App Store page — both
index.html files fixed per the guide (FA icons/entities, gradients→hex,
external links→text). Re-upload the modules to the store to refresh the page.

## Skipped per user instruction
dotbd_hr_zk_attendance_suite deep backend/UI test suite (module 5).

## Not covered by automated tests (needs real accounts/hardware/browser)
Facebook/Instagram app credentials (messenger), browser POS click-through
(product modifier popup), provider API keys (fraud check) — each module's
TODO.md lists the exact manual QA steps.
