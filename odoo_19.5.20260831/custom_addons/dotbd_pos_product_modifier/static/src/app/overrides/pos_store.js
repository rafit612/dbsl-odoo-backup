/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { ModifierPopup } from "@dotbd_pos_product_modifier/app/modifier_popup/modifier_popup";

patch(PosStore.prototype, {
    async addLineToCurrentOrder(vals, opts = {}, configure = true) {
        const product = vals.product_id;
        if (configure && product && product.hasModifiers && product.hasModifiers()) {
            const payload = await makeAwaitable(this.dialog, ModifierPopup, { product });
            if (!payload) {
                // user cancelled -> abort adding the product (like combo)
                return;
            }
            if (payload.length) {
                const order = this.get_order();
                vals.combo_line_ids = payload
                    .filter((sel) => sel.product)
                    .map((sel) => [
                        "create",
                        {
                            product_id: sel.product,
                            qty: sel.qty,
                            price_unit: sel.extra_price,
                            price_type: "original",
                            pos_modifier_line_id: sel.line,
                            tax_ids: (sel.product.taxes_id || []).map((t) => ["link", t]),
                            order_id: order,
                        },
                    ]);
            }
        }
        return super.addLineToCurrentOrder(vals, opts, configure);
    },
});
