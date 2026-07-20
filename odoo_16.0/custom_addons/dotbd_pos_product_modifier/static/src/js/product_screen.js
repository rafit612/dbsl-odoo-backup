odoo.define('dotbd_pos_product_modifier.ProductScreen', function (require) {
    'use strict';
    /* Odoo 15/16 version — hook the product click on ProductScreen. */
    const ProductScreen = require('point_of_sale.ProductScreen');
    const Registries = require('point_of_sale.Registries');

    const PDProductScreen = (ProductScreen) => class extends ProductScreen {
        async _clickProduct(event) {
            const product = event.detail;
            if (product && this.env.pos.productHasModifiers(product)) {
                const { confirmed, payload } = await this.showPopup('ModifierPopup', { product });
                if (!confirmed) {
                    // user cancelled -> abort adding the product (like combo)
                    return;
                }
                await super._clickProduct(event);
                const order = this.env.pos.get_order();
                for (const sel of payload || []) {
                    order.add_product(sel.product, {
                        quantity: sel.qty,
                        price: sel.extra_price,
                        merge: false,
                        extras: { pos_modifier_line_id: sel.line_id },
                    });
                }
                return;
            }
            return super._clickProduct(event);
        }
    };
    Registries.Component.extend(ProductScreen, PDProductScreen);
    return ProductScreen;
});
