/** @odoo-module **/
/* Odoo 17 version — legacy Orderline class from app/store/models. */
import { patch } from "@web/core/utils/patch";
import { Orderline } from "@point_of_sale/app/store/models";

patch(Orderline.prototype, {
    init_from_JSON(json) {
        super.init_from_JSON(...arguments);
        this.pos_modifier_line_id = json.pos_modifier_line_id || false;
    },
    export_as_JSON() {
        const json = super.export_as_JSON(...arguments);
        json.pos_modifier_line_id = this.pos_modifier_line_id || false;
        return json;
    },
    get_full_product_name() {
        let name = super.get_full_product_name(...arguments);
        if (this.pos_modifier_line_id) {
            const price = this.get_unit_price() || 0;
            const suffix = `  (+ ${this.env.utils.formatCurrency(price)})`;
            if (price && name && !name.includes(suffix)) {
                name = `${name}${suffix}`;
            }
        }
        return name;
    },
});
