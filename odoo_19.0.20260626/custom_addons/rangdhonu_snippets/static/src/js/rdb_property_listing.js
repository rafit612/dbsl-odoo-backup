/** Property listing: filter cards by location, phase and type. */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class RdbPropertyListing extends Interaction {
    static selector = ".s_rdb_property_listing";

    setup() {
        this.selects = [".rdb-j-f-loc", ".rdb-j-f-phase", ".rdb-j-f-type"]
            .map((sel) => this.el.querySelector(sel))
            .filter(Boolean);
        this.cards = [...this.el.querySelectorAll(".rdb-pc")];
        this.countEl = this.el.querySelector(".rdb-j-count");
        this.emptyEl = this.el.querySelector(".rdb-j-empty");
    }

    // addListener() is only usable once the interaction has started.
    start() {
        for (const select of this.selects) {
            this.addListener(select, "change", () => this.apply());
        }
        for (const sel of [".rdb-j-f-reset", ".rdb-j-f-reset2"]) {
            const btn = this.el.querySelector(sel);
            if (btn) {
                this.addListener(btn, "click", () => this.reset());
            }
        }
    }

    /** A card matches when every filter is either "all" or equal to its value. */
    apply() {
        const filters = this.selects.map((s) => [s.dataset.field, s.value]);
        let shown = 0;
        for (const card of this.cards) {
            const match = filters.every(
                ([field, value]) => value === "all" || card.dataset[field] === value
            );
            card.style.display = match ? "" : "none";
            shown += match ? 1 : 0;
        }
        if (this.countEl) {
            this.countEl.textContent = shown;
        }
        if (this.emptyEl) {
            this.emptyEl.classList.toggle("show", shown === 0);
        }
    }

    reset() {
        this.selects.forEach((s) => (s.value = "all"));
        this.apply();
    }
}

registry
    .category("public.interactions")
    .add("rangdhonu_snippets.property_listing", RdbPropertyListing);
