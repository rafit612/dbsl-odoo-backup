# CLAUDE.md — dotbd_pos_product_modifier (Odoo 15)
See AGENTS.md for this version's POS architecture — DO NOT mix hooks from
other versions (each major version has a different POS JS/data-loading stack:
15 Backbone+load_models, 16 Registries+loader-params, 17 PosStore+popup
service+loader-params, 18/19 related-models+pos.load.mixin).
Verified 2026-07-16: install clean, backend hooks shell-tested, JS node-checked.
