/** @odoo-module **/
/**
 * "A2Z Invoice / Voucher" field on investment.record: type an invoice number,
 * press Fetch, and the collection fills the investor, the Customer ID, the
 * amount, the funding date, the product and the journal.
 *
 * The invoice is the way in now — the Customer ID is a result of the fetch,
 * not something anyone types (that endpoint is the previous generation of
 * this integration).
 *
 * Two behaviours worth knowing:
 *  - The number is completed to the canonical form as you leave the field:
 *    "1323" becomes "INSV-001323". The A2Z endpoint matches that exact form
 *    only, so this is not cosmetic — an uncompleted number finds nothing.
 *  - The fetch is routed through a real server-side onchange (a nonce field)
 *    rather than an RPC applied by hand, for the same reason as the customer
 *    widget: only the onchange round-trip converts Many2one values to
 *    [id, display_name] and dates to real date objects for the browser.
 *    A button would force a save first, which is impossible on a new record
 *    whose required fields are exactly what the fetch is about to fill in.
 */
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Component, useState } from "@odoo/owl";

const VOUCHER_PREFIX = "INSV-";
const VOUCHER_DIGITS = 6;

/** Mirrors res.partner.normalise_voucher() on the server. */
export function normaliseVoucher(raw) {
    const text = (raw || "").trim().toUpperCase();
    if (!text) {
        return "";
    }
    const digits = text.replace(/\D/g, "").replace(/^0+/, "");
    if (!digits) {
        return text;
    }
    return VOUCHER_PREFIX + digits.padStart(VOUCHER_DIGITS, "0");
}

export class MarylandInvoiceFetchField extends Component {
    static template = "installment_management.MarylandInvoiceFetchField";
    static props = { ...standardFieldProps };

    setup() {
        this.notification = useService("notification");
        this.state = useState({ fetching: false, hint: "" });
    }

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    onInput(ev) {
        this.props.record.update({ [this.props.name]: ev.target.value });
        this.state.hint = "";
    }

    onBlur(ev) {
        const completed = normaliseVoucher(ev.target.value);
        if (completed && completed !== ev.target.value) {
            this.props.record.update({ [this.props.name]: completed });
        }
    }

    async onKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            ev.stopPropagation();
            await this.onFetchClick();
        }
    }

    async onFetchClick() {
        const typed = this.value.trim();
        if (!typed) {
            this.notification.add("Enter the A2Z invoice number first.", { type: "warning" });
            return;
        }
        const voucher = normaliseVoucher(typed);
        this.state.fetching = true;
        this.state.hint = "";
        try {
            await this.props.record.update({ [this.props.name]: voucher });
            // Random suffix so pressing Fetch twice on the same number still
            // fires the onchange (onchange dedupes on unchanged values).
            await this.props.record.update({
                maryland_voucher_nonce: `${voucher}::${Math.random()}`,
            });
            if (this.props.record.data.partner_id) {
                this.notification.add(`Fetched ${voucher}.`, { type: "success" });
            }
        } finally {
            this.state.fetching = false;
        }
    }
}

export const marylandInvoiceFetchField = {
    component: MarylandInvoiceFetchField,
    supportedTypes: ["char"],
};

registry.category("fields").add("maryland_invoice_fetch", marylandInvoiceFetchField);
