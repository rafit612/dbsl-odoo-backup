odoo.define('dotbd_pos_product_modifier.models', function (require) {
    'use strict';
    /* Odoo 15/16 version — Registries.Model.extend on PosGlobalState/Orderline. */
    const { PosGlobalState, Orderline } = require('point_of_sale.models');
    const Registries = require('point_of_sale.Registries');

    function idOf(v) {
        return Array.isArray(v) ? v[0] : v && typeof v === 'object' ? v.id : v;
    }

    const PDPosGlobalState = (PosGlobalState) => class extends PosGlobalState {
        async _processData(loadedData) {
            await super._processData(...arguments);
            this.pos_modifier_lines = loadedData['pos.modifier.line'] || [];
        }
        productHasModifiers(product) {
            if (!product || !product.pos_modifier_ok) {
                return false;
            }
            const tmplId = idOf(product.product_tmpl_id);
            return (this.pos_modifier_lines || []).some(
                (l) => idOf(l.product_tmpl_id) === tmplId && idOf(l.product_id)
            );
        }
    };
    Registries.Model.extend(PosGlobalState, PDPosGlobalState);

    const PDOrderline = (Orderline) => class extends Orderline {
        init_from_JSON(json) {
            super.init_from_JSON(...arguments);
            this.pos_modifier_line_id = json.pos_modifier_line_id || false;
        }
        export_as_JSON() {
            const json = super.export_as_JSON(...arguments);
            json.pos_modifier_line_id = this.pos_modifier_line_id || false;
            return json;
        }
        get_full_product_name() {
            let name = super.get_full_product_name(...arguments);
            if (this.pos_modifier_line_id) {
                const price = this.get_unit_price() || 0;
                const suffix = `  (+ ${this.pos.format_currency(price)})`;
                if (price && name && !name.includes(suffix)) {
                    name = `${name}${suffix}`;
                }
            }
            return name;
        }
    };
    Registries.Model.extend(Orderline, PDOrderline);
});
