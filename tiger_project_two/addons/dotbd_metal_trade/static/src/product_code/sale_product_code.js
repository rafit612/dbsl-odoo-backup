import { patch } from "@web/core/utils/patch";
import { SaleOrderLineProductField } from "@sale/js/sale_product_field";

// What was typed in the product box of a quotation line: the code tells which variant, or where the wizard starts.
let typedTerm = "";
document.addEventListener("input", (ev) => {
    if (ev.target.closest?.('[name="product_template_id"]')) {
        typedTerm = ev.target.value;
    }
}, true);

patch(SaleOrderLineProductField.prototype, {
    async _onProductTemplateUpdate() {
        const term = typedTerm;
        typedTerm = "";
        this.mtCodePtavs = null;
        if (term) {
            const match = await this.orm.call("product.template", "mt_code_match",
                [[this.props.record.data.product_template_id.id], term]);
            if (match.product_id) {  // the whole code: no question to ask
                await this.props.record.update({
                    product_id: {id: match.product_id, display_name: match.product_name},
                });
                return this._onProductUpdate();
            }
            this.mtCodePtavs = match.ptav_ids || null;
        }
        return super._onProductTemplateUpdate(...arguments);
    },

    _getVariantPtavIds(saleOrderLine) {
        if (this.mtCodePtavs?.length) {
            const ptavIds = this.mtCodePtavs;
            this.mtCodePtavs = null;
            return ptavIds;
        }
        return super._getVariantPtavIds(...arguments);
    },
});
