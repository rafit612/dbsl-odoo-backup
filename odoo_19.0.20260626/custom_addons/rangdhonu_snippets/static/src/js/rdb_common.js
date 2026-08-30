/** Shared behaviour for every Rongdhanu snippet: scroll reveal, counters, ripple.
 *
 * Runs once per snippet root, so a snippet keeps working wherever it is dropped
 * and however many times it is used on a page.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

const ROOTS = ".rdb-site, .rdb-about-pg, .rdb-prop-pg";

export class RdbCommon extends Interaction {
    static selector = ROOTS;

    setup() {
        this.observers = [];
        // Marks the block as "JS is live" — handy when debugging a page.
        this.el.dataset.rdbReady = "1";
        this.registerCleanup(() => this.observers.forEach((o) => o.disconnect()));
        this.revealOnScroll();
        this.countUp();
    }

    // addListener() is only usable once the interaction has started.
    start() {
        this.ripples();
    }

    /** `.rdb-reveal`/`.rdb-in` (home) and `.rdb-rev`/`.in` (about, properties). */
    revealOnScroll() {
        const groups = [
            { sel: ".rdb-reveal", cls: "rdb-in", mod: 4, step: 0.09 },
            { sel: ".rdb-rev", cls: "in", mod: 3, step: 0.08 },
        ];
        for (const { sel, cls, mod, step } of groups) {
            const els = [...this.el.querySelectorAll(sel)];
            if (!els.length) {
                continue;
            }
            if (!("IntersectionObserver" in window)) {
                els.forEach((el) => el.classList.add(cls));
                continue;
            }
            const io = new IntersectionObserver(
                (entries) => {
                    for (const entry of entries) {
                        if (entry.isIntersecting) {
                            entry.target.classList.add(cls);
                            io.unobserve(entry.target);
                        }
                    }
                },
                { threshold: 0.1, rootMargin: "0px 0px -6% 0px" }
            );
            els.forEach((el, i) => {
                if (!el.style.getPropertyValue("--sd")) {
                    el.style.transitionDelay = `${(i % mod) * step}s`;
                }
                io.observe(el);
            });
            this.observers.push(io);
        }
    }

    /** Animate any `[data-count]` number when it scrolls into view. */
    countUp() {
        const els = [...this.el.querySelectorAll("[data-count]")];
        if (!els.length || !("IntersectionObserver" in window)) {
            els.forEach((el) => (el.textContent = el.dataset.count));
            return;
        }
        const io = new IntersectionObserver(
            (entries) => {
                for (const entry of entries) {
                    if (entry.isIntersecting) {
                        this.animateNumber(entry.target);
                        io.unobserve(entry.target);
                    }
                }
            },
            { threshold: 0.5 }
        );
        els.forEach((el) => io.observe(el));
        this.observers.push(io);
    }

    animateNumber(el) {
        const target = parseInt(el.dataset.count, 10) || 0;
        if (el.dataset.plain) {
            el.textContent = target;
            return;
        }
        const duration = 1600;
        let start = null;
        const easeOutQuart = (t) => 1 - Math.pow(1 - t, 4);
        const step = (now) => {
            start = start || now;
            const p = Math.min((now - start) / duration, 1);
            el.textContent = Math.floor(easeOutQuart(p) * target);
            if (p < 1) {
                requestAnimationFrame(step);
            } else {
                el.textContent = target;
            }
        };
        requestAnimationFrame(step);
    }

    /** Material-style ripple on the gold buttons. */
    ripples() {
        for (const btn of this.el.querySelectorAll(".rdb-btn, .rdb-hi-btn")) {
            this.addListener(btn, "click", (ev) => {
                const rect = btn.getBoundingClientRect();
                const size = Math.max(rect.width, rect.height) * 2;
                const ripple = document.createElement("span");
                ripple.className = "rdb-ripple";
                ripple.style.cssText =
                    `width:${size}px;height:${size}px;` +
                    `left:${ev.clientX - rect.left - size / 2}px;` +
                    `top:${ev.clientY - rect.top - size / 2}px;`;
                btn.appendChild(ripple);
                ripple.addEventListener("animationend", () => ripple.remove());
            });
        }
    }
}

registry.category("public.interactions").add("rangdhonu_snippets.common", RdbCommon);
