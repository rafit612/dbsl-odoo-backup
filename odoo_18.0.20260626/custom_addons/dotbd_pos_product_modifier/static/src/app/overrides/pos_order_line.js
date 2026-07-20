/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import { formatCurrency } from "@point_of_sale/app/models/utils/currency";

/**
 * Plan B — render the add-on price ourselves.
 *
 * Some installations run custom POS modules that override the order-line and/or
 * receipt templates and drop the price of child / combo lines. To stay
 * independent of all of that, we bake the extra price straight into the STORED
 * `full_product_name` of every modifier add-on line. That field is used by the
 * cart, the receipt, the kitchen ticket and the backend order, so the price is
 * always visible no matter which template renders it.
 */
patch(PosOrderline.prototype, {
    set_full_product_name() {
        super.set_full_product_name();
        if (this.pos_modifier_line_id) {
            // price_unit is reliably set from the create vals; avoid price
            // helpers that may not be ready during setup().
            const price = this.price_unit || 0;
            const suffix = `  (+ ${formatCurrency(price, this.currency)})`;
            if (price && !this.full_product_name.includes(suffix)) {
                this.full_product_name = `${this.full_product_name}${suffix}`;
            }
        }
    },
});
