/** @odoo-module **/
/* Odoo 17 version — addProductToCurrentOrder + popup service
   (18's addLineToCurrentOrder/makeAwaitable do not exist here). */
import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/store/pos_store";
import { ModifierPopup } from "@dotbd_pos_product_modifier/app/modifier_popup/modifier_popup";

function idOf(v) {
    return Array.isArray(v) ? v[0] : v && typeof v === "object" ? v.id : v;
}

patch(PosStore.prototype, {
    async _processData(loadedData) {
        await super._processData(...arguments);
        this.pos_modifier_lines = loadedData["pos.modifier.line"] || [];
    },

    productHasModifiers(product) {
        if (!product || !product.pos_modifier_ok) {
            return false;
        }
        const tmplId = idOf(product.product_tmpl_id);
        return (this.pos_modifier_lines || []).some(
            (l) => idOf(l.product_tmpl_id) === tmplId && idOf(l.product_id)
        );
    },

    async addProductToCurrentOrder(product, options = {}) {
        if (Number.isInteger(product)) {
            product = this.db.get_product_by_id(product);
        }
        if (product && this.productHasModifiers(product) && !options.pd_skip_modifiers) {
            const { confirmed, payload } = await this.env.services.popup.add(
                ModifierPopup, { product });
            if (!confirmed) {
                // user cancelled -> abort adding the product (like combo)
                return;
            }
            await super.addProductToCurrentOrder(product, options);
            const order = this.get_order();
            for (const sel of payload || []) {
                await order.add_product(sel.product, {
                    quantity: sel.qty,
                    price: sel.extra_price,
                    merge: false,
                    extras: { pos_modifier_line_id: sel.line_id },
                });
            }
            return;
        }
        return super.addProductToCurrentOrder(product, options);
    },
});
