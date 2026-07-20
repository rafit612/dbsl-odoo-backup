# AGENTS.md — dotbd_pos_product_modifier (Odoo 16)
POS Product Modifiers, Toppings & Add-ons — popup with priced extras when a
modifier-enabled product is added in POS; add-ons become priced order lines.
Branding: Dot BD Solutions Limited / Rafiur Rahman Rafit /
info@dotbdsolutions.com, OPL-1, 9.99 USD. Version 16.1.0.0. Dep: point_of_sale.

## Architecture used on THIS version
- Same loader-params backend as 17
- JS: legacy odoo.define modules — Registries.Model.extend(PosGlobalState/Orderline), Registries.Component.extend(ProductScreen._clickProduct), Registries.Component.add(ModifierPopup extends AbstractAwaitablePopup); bundle point_of_sale.assets (JS+XML); this.pos.format_currency
- View: <tree> + attrs= (no new-style expressions in 16)

## Test loop
Fresh scratch db -i dotbd_pos_product_modifier; shell: create template+addon,
create pos.modifier.line, assert addon auto-available_in_pos + loader/search
returns the line; node --check every JS file; boot server (login 200).
Full popup flow needs a browser POS session (see TODO.md).
