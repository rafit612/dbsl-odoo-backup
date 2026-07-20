# AGENTS.md — dotbd_pos_product_modifier (Odoo 17)
POS Product Modifiers, Toppings & Add-ons — popup with priced extras when a
modifier-enabled product is added in POS; add-ons become priced order lines.
Branding: Dot BD Solutions Limited / Rafiur Rahman Rafit /
info@dotbdsolutions.com, OPL-1, 9.99 USD. Version 17.1.0.0. Dep: point_of_sale.

## Architecture used on THIS version
- Loader params on pos.session: _pos_ui_models_to_load + _loader_params_pos_modifier_line + _get_pos_ui_* + product fields appended in _loader_params_product_product
- JS: patch(PosStore) _processData + addProductToCurrentOrder + popup service (AbstractAwaitablePopup, getPayload); patch(Orderline) init/export_as_JSON + get_full_product_name; add-ons added as separate lines via order.add_product({extras}) (no combo child linking in 17)
- View: <tree> not <list>

## Test loop
Fresh scratch db -i dotbd_pos_product_modifier; shell: create template+addon,
create pos.modifier.line, assert addon auto-available_in_pos + loader/search
returns the line; node --check every JS file; boot server (login 200).
Full popup flow needs a browser POS session (see TODO.md).
