/** Site chrome: intro splash, scroll progress bar, back-to-top, brand-film modal.
 *
 * Any element carrying `data-rdb-play-film` (the play button in the film band,
 * for instance) opens the modal.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class RdbChrome extends Interaction {
    static selector = ".rdb-chrome";

    dynamicContent = {
        _window: { "t-on-scroll.passive": this.onScroll },
        ".rdb-j-to-top": { "t-on-click": () => window.scrollTo({ top: 0, behavior: "smooth" }) },
        ".rdb-j-modal-close": { "t-on-click": this.closeFilm },
    };

    setup() {
        this.progressEl = this.el.querySelector(".rdb-j-sprog-bar");
        this.toTopEl = this.el.querySelector(".rdb-j-to-top");
        this.modalEl = this.el.querySelector(".rdb-j-modal");
        this.videoEl = this.el.querySelector(".rdb-j-video");

        // The splash only plays on the first page of a session.
        try {
            if (sessionStorage.getItem("rdbIntroSeen")) {
                this.el.classList.add("rdb-introskip");
            } else {
                sessionStorage.setItem("rdbIntroSeen", "1");
            }
        } catch {
            // storage unavailable: always play the intro
        }

        if (this.modalEl) {
            this.onKeydown = (ev) => ev.key === "Escape" && this.closeFilm();
        }
    }

    // addListener() is only usable once the interaction has started.
    start() {
        if (!this.modalEl) {
            return;
        }
        this.addListener(this.modalEl, "click", (ev) => {
            if (ev.target === this.modalEl) {
                this.closeFilm();
            }
        });
        this.addListener(document, "click", (ev) => {
            if (ev.target.closest("[data-rdb-play-film]")) {
                ev.preventDefault();
                this.openFilm();
            }
        });
    }

    onScroll() {
        if (this.progressEl) {
            const docHeight = document.documentElement.scrollHeight - window.innerHeight;
            const pct = docHeight > 0 ? (window.scrollY / docHeight) * 100 : 0;
            this.progressEl.style.width = `${pct}%`;
        }
        if (this.toTopEl) {
            this.toTopEl.classList.toggle("rdb-show", window.scrollY > 500);
        }
    }

    openFilm() {
        this.modalEl.classList.add("open");
        this.videoEl?.play().catch(() => {});
        document.addEventListener("keydown", this.onKeydown);
        this.registerCleanup(() => document.removeEventListener("keydown", this.onKeydown));
    }

    closeFilm() {
        this.modalEl.classList.remove("open");
        if (this.videoEl) {
            this.videoEl.pause();
            this.videoEl.currentTime = 0;
        }
        document.removeEventListener("keydown", this.onKeydown);
    }
}

registry.category("public.interactions").add("rangdhonu_snippets.chrome", RdbChrome);
