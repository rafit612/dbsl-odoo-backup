# AGENTS.md — dotbd_pos_product_modifier (Odoo 15)
POS Product Modifiers, Toppings & Add-ons — popup with priced extras when a
modifier-enabled product is added in POS; add-ons become priced order lines.
Branding: Dot BD Solutions Limited / Rafiur Rahman Rafit /
info@dotbdsolutions.com, OPL-1, 9.99 USD. Version 15.1.0.0. Dep: point_of_sale.

## Architecture used on THIS version
- NO server loader hooks: client-side models.load_models + models.load_fields in JS (15 architecture); pos_session.py removed
- JS: Backbone-style models.PosModel/Orderline .extend with _super pattern; popup is OWL1 (hooks in constructor, owl.hooks.useState); JS bundle point_of_sale.assets, templates in web.assets_qweb
- View: <tree> + attrs=

## Test loop
Fresh scratch db -i dotbd_pos_product_modifier; shell: create template+addon,
create pos.modifier.line, assert addon auto-available_in_pos + loader/search
returns the line; node --check every JS file; boot server (login 200).
Full popup flow needs a browser POS session (see TODO.md).
