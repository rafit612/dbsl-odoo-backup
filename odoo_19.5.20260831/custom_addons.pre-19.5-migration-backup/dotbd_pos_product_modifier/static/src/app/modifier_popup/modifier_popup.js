/** @odoo-module **/
import { Dialog } from "@web/core/dialog/dialog";
import { Component, useState } from "@odoo/owl";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";

function idOf(v) {
    return v && typeof v === "object" ? v.id : v;
}

export class ModifierPopup extends Component {
    static template = "dotbd_pos_product_modifier.ModifierPopup";
    static components = { Dialog };
    static props = {
        product: Object,
        getPayload: Function,
        close: Function,
    };

    setup() {
        this.pos = usePos();
        this.lines = this._modifierLines();
        this.state = useState({
            qty: Object.fromEntries(this.lines.map((l) => [l.id, 0])),
        });
    }

    _addonProduct(line) {
        // resolve the add-on to a real product.product record
        const p = line.product_id;
        if (p && typeof p === "object") {
            return p;
        }
        return this.pos.models["product.product"].get(p);
    }

    _modifierLines() {
        const tmplId = idOf(this.props.product.product_tmpl_id);
        return this.pos.models["pos.modifier.line"]
            .getAll()
            .filter((l) => idOf(l.product_tmpl_id) === tmplId && idOf(l.product_id))
            .sort((a, b) => a.sequence - b.sequence || a.id - b.id);
    }

    addonName(line) {
        const p = this._addonProduct(line);
        return p ? p.display_name : "";
    }

    priceLabel(line) {
        if (!line.extra_price) {
            return "";
        }
        return "+ " + this.env.utils.formatCurrency(line.extra_price);
    }

    inc(line) {
        this.state.qty[line.id] = (this.state.qty[line.id] || 0) + 1;
    }

    dec(line) {
        this.state.qty[line.id] = Math.max(0, (this.state.qty[line.id] || 0) - 1);
    }

    confirm() {
        const payload = this.lines
            .filter((l) => (this.state.qty[l.id] || 0) > 0)
            .map((l) => ({
                line_id: l.id,
                line: l,
                product: this._addonProduct(l),
                extra_price: l.extra_price,
                qty: this.state.qty[l.id],
            }));
        this.props.getPayload(payload);
        this.props.close();
    }

    cancel() {
        this.props.close();
    }
}
