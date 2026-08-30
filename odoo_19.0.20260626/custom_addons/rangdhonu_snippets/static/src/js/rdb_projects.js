/** Projects grid: filter the cards by their data-status. */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class RdbProjects extends Interaction {
    static selector = ".s_rdb_projects";

    setup() {
        this.buttons = [...this.el.querySelectorAll(".rdb-filter")];
        this.cards = [...this.el.querySelectorAll(".rdb-j-proj-grid .rdb-card")];
    }

    // addListener() is only usable once the interaction has started.
    start() {
        for (const btn of this.buttons) {
            this.addListener(btn, "click", () => this.filter(btn));
        }
    }

    filter(activeBtn) {
        this.buttons.forEach((b) => b.classList.toggle("active", b === activeBtn));
        const wanted = activeBtn.dataset.filter;
        for (const card of this.cards) {
            const show = wanted === "all" || card.dataset.status === wanted;
            card.classList.toggle("rdb-hidden", !show);
            if (show) {
                card.style.animation = "none";
                void card.offsetWidth; // force reflow so the animation replays
                card.style.animation = "rdbFadeUp .5s ease both";
            }
        }
    }
}

registry.category("public.interactions").add("rangdhonu_snippets.projects", RdbProjects);
