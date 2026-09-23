/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { ProductProduct } from "@point_of_sale/app/models/product_product";

function idOf(v) {
    // a relation may come back as a record ({id}) or a raw id (number)
    return v && typeof v === "object" ? v.id : v;
}

patch(ProductProduct.prototype, {
    /** True when this product should pop the modifier dialog. */
    hasModifiers() {
        if (!this.pos_modifier_ok) {
            return false;
        }
        const tmplId = idOf(this.product_tmpl_id);
        return this.models["pos.modifier.line"]
            .getAll()
            .some((l) => idOf(l.product_tmpl_id) === tmplId && idOf(l.product_id));
    },
});
