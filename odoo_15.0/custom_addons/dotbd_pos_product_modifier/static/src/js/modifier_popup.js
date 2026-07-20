odoo.define('dotbd_pos_product_modifier.ModifierPopup', function (require) {
    'use strict';
    /* Odoo 15 version — legacy odoo.define + Registries architecture. */
    const AbstractAwaitablePopup = require('point_of_sale.AbstractAwaitablePopup');
    const Registries = require('point_of_sale.Registries');
    const { useState } = owl.hooks;  // Odoo 15: OWL1 hooks namespace

    function idOf(v) {
        return Array.isArray(v) ? v[0] : v && typeof v === 'object' ? v.id : v;
    }

    class ModifierPopup extends AbstractAwaitablePopup {
        constructor() {
            super(...arguments);  // Odoo 15: OWL1 — hooks run in constructor, no setup()
            this.lines = this._modifierLines();
            this.state = useState({
                qty: Object.fromEntries(this.lines.map((l) => [l.id, 0])),
            });
        }
        get pos() {
            return this.env.pos;
        }
        _addonProduct(line) {
            return this.pos.db.get_product_by_id(idOf(line.product_id));
        }
        _modifierLines() {
            const tmplId = idOf(this.props.product.product_tmpl_id);
            return (this.env.pos.pos_modifier_lines || [])
                .filter((l) => idOf(l.product_tmpl_id) === tmplId && idOf(l.product_id))
                .sort((a, b) => a.sequence - b.sequence || a.id - b.id);
        }
        addonName(line) {
            const p = this._addonProduct(line);
            return p ? p.display_name : (Array.isArray(line.product_id) ? line.product_id[1] : '');
        }
        priceLabel(line) {
            if (!line.extra_price) {
                return '';
            }
            return '+ ' + this.pos.format_currency(line.extra_price);
        }
        inc(line) {
            this.state.qty[line.id] = (this.state.qty[line.id] || 0) + 1;
        }
        dec(line) {
            this.state.qty[line.id] = Math.max(0, (this.state.qty[line.id] || 0) - 1);
        }
        getPayload() {
            return this.lines
                .filter((l) => (this.state.qty[l.id] || 0) > 0)
                .map((l) => ({
                    line_id: l.id,
                    product: this._addonProduct(l),
                    extra_price: l.extra_price,
                    qty: this.state.qty[l.id],
                }))
                .filter((sel) => sel.product);
        }
    }
    ModifierPopup.template = 'dotbd_pos_product_modifier.ModifierPopup';
    ModifierPopup.defaultProps = { confirmKey: 'Enter', cancelKey: 'Escape' };
    Registries.Component.add(ModifierPopup);
    return ModifierPopup;
});
