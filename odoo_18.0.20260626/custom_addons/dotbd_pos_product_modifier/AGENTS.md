# AGENTS.md — dotbd_pos_product_modifier (Odoo 18)
POS Product Modifiers, Toppings & Add-ons — popup with priced extras when a
modifier-enabled product is added in POS; add-ons become priced order lines.
Branding: Dot BD Solutions Limited / Rafiur Rahman Rafit /
info@dotbdsolutions.com, OPL-1, 9.99 USD. Version 18.1.0.0. Dep: point_of_sale.

## Architecture used on THIS version
- pos.load.mixin + _load_pos_data_{models,fields,domain}(config_id); data['product.product']['data'] nested dict
- JS: PosStore.addLineToCurrentOrder + makeAwaitable Dialog (app/store paths), set_full_product_name, combo_line_ids child lines

## Test loop
Fresh scratch db -i dotbd_pos_product_modifier; shell: create template+addon,
create pos.modifier.line, assert addon auto-available_in_pos + loader/search
returns the line; node --check every JS file; boot server (login 200).
Full popup flow needs a browser POS session (see TODO.md).
