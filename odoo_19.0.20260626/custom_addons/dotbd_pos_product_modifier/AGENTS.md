# AGENTS.md — dotbd_pos_product_modifier (Odoo 19)
POS Product Modifiers, Toppings & Add-ons — popup with priced extras when a
modifier-enabled product is added in POS; add-ons become priced order lines.
Branding: Dot BD Solutions Limited / Rafiur Rahman Rafit /
info@dotbdsolutions.com, OPL-1, 9.99 USD. Version 19.1.0.0. Dep: point_of_sale.

## Architecture used on THIS version
- pos.load.mixin with (data, config)/(config) signatures; data['product.product'] is a FLAT list
- JS: services/pos_store + utils/make_awaitable_dialog + hooks/pos_hook paths; setFullProductName (camelCase); pos_config.get_limited_products_loading removed in 19 (override dropped)

## Test loop
Fresh scratch db -i dotbd_pos_product_modifier; shell: create template+addon,
create pos.modifier.line, assert addon auto-available_in_pos + loader/search
returns the line; node --check every JS file; boot server (login 200).
Full popup flow needs a browser POS session (see TODO.md).
