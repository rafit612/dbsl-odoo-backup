/** @odoo-module **/
/**
 * One field, two jobs, for investment.record's "Maryland Customer ID" input:
 *
 * 1. Type a mobile number, name, or Agent ID -> live dropdown of matching
 *    EXISTING Contacts (searched locally via res.partner.name_search, same
 *    widened search used by the normal Investor picker) — pick one and
 *    Investor is set immediately, no API call.
 * 2. Type a Maryland Customer ID that matches nothing locally -> once the
 *    text is long enough to plausibly BE a full Customer ID (sample IDs
 *    like "U0ZOKP09N1" are 10 characters — AUTO_FETCH_MIN_LENGTH allows a
 *    couple of characters' tolerance either side), it's checked against
 *    the API automatically, silently — no popup if it's not a real ID yet
 *    (e.g. still mid-typing). The "Fetch" button repeats the same check
 *    on demand and DOES show a "not found" message, for a clear manual
 *    retry after a typo.
 *
 * Local search runs via orm.call (RPC); the actual fetch-and-apply runs
 * through a real onchange (see maryland_fetch_nonce on investment.record)
 * rather than a normal object-button click — a button click always forces
 * Odoo to save the record first, which is impossible here since
 * Investor/Project/Amount are still required-and-blank on a brand-new
 * record. The onchange route also correctly types Many2one/Date fields
 * for the browser, which a hand-built RPC response could not do reliably.
 */
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Component, useState } from "@odoo/owl";

// A real Customer ID looks like "U0ZOKP09N1" (10 chars). Auto-fetch triggers
// a couple of characters either side of that, since IDs may vary in length.
const AUTO_FETCH_MIN_LENGTH = 8;

export class MarylandCustomerFetchField extends Component {
    static template = "installment_management.MarylandCustomerFetchField";
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({ suggestions: [], showDropdown: false, searching: false, hint: "" });
        this.debouncedSearch = useDebounced(this.searchLocal.bind(this), 300);
        this.lastAutoFetchAttempt = null;
    }

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    onInput(ev) {
        const value = ev.target.value;
        this.props.record.update({ [this.props.name]: value });
        this.state.hint = "";
        if (value && value.trim().length >= 2) {
            this.debouncedSearch(value.trim());
        } else {
            this.state.suggestions = [];
            this.state.showDropdown = false;
        }
    }

    onBlur() {
        // Delay so a click on a dropdown suggestion registers before it closes.
        setTimeout(() => { this.state.showDropdown = false; }, 200);
    }

    async searchLocal(value) {
        this.state.searching = true;
        try {
            // Word-by-word match (not a single substring) so stray spaces/
            // punctuation in real-world name entry ("Md .Almas ali" vs a
            // contact stored as "Md. Almas Ali") still finds the contact.
            const results = await this.orm.call("res.partner", "maryland_fuzzy_search", [value], { limit: 8 });
            this.state.suggestions = results.map(([id, display_name]) => ({ id, display_name }));
            this.state.showDropdown = this.state.suggestions.length > 0;
        } finally {
            this.state.searching = false;
        }
        if (this.state.suggestions.length > 0) {
            return;
        }
        // No local match, and the text is long enough to plausibly be a
        // full Customer ID -> check the API automatically, silently.
        if (value.length >= AUTO_FETCH_MIN_LENGTH) {
            const found = await this.attemptFetch(value, { silent: true });
            if (!found) {
                this.state.hint = "No match in Contacts or Maryland — fill Investor manually below to add a new customer.";
            }
        } else {
            this.state.hint = "No match yet in Contacts — keep typing, or enter a full Maryland Customer ID.";
        }
    }

    async selectSuggestion(partner) {
        this.state.showDropdown = false;
        this.state.suggestions = [];
        this.state.hint = "";
        await this.props.record.update({
            partner_id: [partner.id, partner.display_name],
            [this.props.name]: partner.display_name,
        });
        this.notification.add(`Investor set to "${partner.display_name}".`, { type: "success" });
    }

    async attemptFetch(value, { silent = false } = {}) {
        // Guards against the same failed value being auto-retried on every
        // subsequent debounce tick while the user keeps typing past the
        // threshold without the text actually changing meaning.
        if (silent && this.lastAutoFetchAttempt === value) {
            return false;
        }
        if (silent) {
            this.lastAutoFetchAttempt = value;
        }
        // Routed through a real server-side onchange (see
        // _onchange_maryland_fetch_nonce on investment.record) rather than
        // an RPC whose result we'd apply by hand — onchange's client/server
        // round-trip is what correctly turns a Many2one into [id, name]
        // and a date string into a real date on the client; hand-applying
        // those ourselves was the earlier bug (Investor/Amount/Date all
        // silently failed to appear despite the lookup succeeding). A
        // random suffix guarantees this fires even when retrying the
        // exact same text (onchange dedupes on unchanged values).
        const nonce = `${value}::${silent ? "silent" : "manual"}::${Math.random()}`;
        await this.props.record.update({ maryland_fetch_nonce: nonce });
        const found = Boolean(this.props.record.data.partner_id);
        if (found) {
            this.state.hint = "";
            this.notification.add("Fetched successfully.", { type: "success" });
        }
        return found;
    }

    async onFetchClick() {
        const value = this.value.trim();
        if (!value) {
            this.notification.add("Enter a Customer ID, mobile number, or name first.", { type: "warning" });
            return;
        }
        this.state.showDropdown = false;
        await this.attemptFetch(value, { silent: false });
    }
}

export const marylandCustomerFetchField = {
    component: MarylandCustomerFetchField,
    supportedTypes: ["char"],
};

registry.category("fields").add("maryland_customer_fetch", marylandCustomerFetchField);
