/** Project map built on Leaflet + CARTO tiles.
 *
 * Leaflet is pulled from a CDN (with fallbacks) only when the map actually
 * scrolls into view, so it costs nothing on pages that do not use the snippet.
 * The pins are read from the `.rdb-map-locations` list inside the snippet, which
 * means locations are edited in the page, not in this file.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

const JS_CDNS = [
    "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",
    "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js",
    "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.js",
];
const CSS_CDNS = [
    "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
    "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css",
    "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.css",
];
const STATUS_LABELS = {
    hq: "Headquarters",
    completed: "Completed",
    ongoing: "Ongoing",
    upcoming: "Upcoming",
};

/** Try each url in turn; resolve on the first that loads, reject if all fail. */
function loadFirst(urls, makeEl) {
    return new Promise((resolve, reject) => {
        const attempt = (i) => {
            if (i >= urls.length) {
                reject(new Error("all sources failed"));
                return;
            }
            const el = makeEl(urls[i]);
            el.onload = () => resolve();
            el.onerror = () => attempt(i + 1);
            document.head.appendChild(el);
        };
        attempt(0);
    });
}

let leafletPromise = null;
function loadLeaflet() {
    if (window.L) {
        return Promise.resolve();
    }
    if (!leafletPromise) {
        leafletPromise = Promise.all([
            loadFirst(CSS_CDNS, (href) =>
                Object.assign(document.createElement("link"), { rel: "stylesheet", href })
            ).catch(() => {}), // missing styles must not block the map itself
            loadFirst(JS_CDNS, (src) =>
                Object.assign(document.createElement("script"), { src, async: false })
            ),
        ]);
    }
    return leafletPromise;
}

export class RdbMap extends Interaction {
    static selector = ".s_rdb_map";

    setup() {
        this.mapEl = this.el.querySelector(".rdb-j-leaf-map");
        this.boxEl = this.el.querySelector(".rdb-j-map-container");
        this.cardEl = this.el.querySelector(".rdb-j-map-card");
        this.leafMap = null;
        this.timeouts = [];

        if (!this.mapEl || !this.boxEl) {
            return;
        }
        this.registerCleanup(() => {
            this.timeouts.forEach((t) => clearTimeout(t));
            this.observer?.disconnect();
            this.leafMap?.remove();
        });

        if (!("IntersectionObserver" in window)) {
            this.load();
            return;
        }
        this.observer = new IntersectionObserver(
            (entries) => {
                if (entries[0].isIntersecting) {
                    this.observer.disconnect();
                    this.load();
                }
            },
            { threshold: 0.35 }
        );
        this.observer.observe(this.boxEl);
    }

    // addListener() is only usable once the interaction has started.
    start() {
        const closeEl = this.el.querySelector(".rdb-j-map-card-close");
        if (closeEl) {
            this.addListener(closeEl, "click", () => this.cardEl?.classList.remove("show"));
        }
    }

    load() {
        loadLeaflet().then(
            () => this.initMap(),
            () => this.showFallback()
        );
    }

    /** Read the pins from the markup so they stay editable in the page.
     *  Name/address come from the visible text (so edits in the builder show up
     *  on the map); coordinates come from data attributes. */
    get locations() {
        return [...this.el.querySelectorAll(".rdb-map-locations > li")]
            .map((li) => {
                const lat = parseFloat(li.dataset.lat);
                const lng = parseFloat(li.dataset.lng);
                if (Number.isNaN(lat) || Number.isNaN(lng)) {
                    return null; // a row without usable coordinates is skipped
                }
                const nameEl = li.querySelector("b");
                const subEl = li.querySelector("span");
                return {
                    lat,
                    lng,
                    name: (nameEl?.textContent || li.dataset.name || "").trim(),
                    sub: (subEl?.textContent || li.dataset.sub || "").trim(),
                    status: li.dataset.status || "ongoing",
                    pin: li.dataset.pin || "gold",
                    isHQ: li.dataset.status === "hq",
                };
            })
            .filter(Boolean);
    }

    /** Force every attribution credit to open in a new tab.
     *  Leaflet's own "Leaflet" credit is re-rendered whenever the control
     *  updates, so it is replaced via setPrefix rather than patched in place. */
    hardenAttributionLinks() {
        this.leafMap?.attributionControl?.setPrefix(
            '<a href="https://leafletjs.com" target="_blank" rel="noopener noreferrer">Leaflet</a>'
        );
        for (const a of this.el.querySelectorAll(".leaflet-control-attribution a")) {
            a.setAttribute("target", "_blank");
            a.setAttribute("rel", "noopener noreferrer");
        }
    }

    makeIcon(loc) {
        const style = loc.isHQ ? "hq" : loc.pin;
        const dark = style === "black" ? " dark" : "";
        const size = (loc.isHQ ? 28 : 22) + 20;
        return window.L.divIcon({
            className: "",
            html:
                `<div class="rdb-mpin"><div class="rdb-mpin-ring${dark}"></div>` +
                `<div class="rdb-mpin-ring r2${dark}"></div>` +
                `<div class="rdb-mpin-dot ${style}"></div></div>`,
            iconSize: [size, size],
            iconAnchor: [size / 2, size / 2],
        });
    }

    initMap() {
        const locations = this.locations;
        if (this.leafMap || !locations.length) {
            return;
        }
        const L = window.L;
        const bounds = L.latLngBounds(locations.map((l) => [l.lat, l.lng]));
        this.leafMap = L.map(this.mapEl, {
            zoomControl: true,
            scrollWheelZoom: false,
            attributionControl: true,
        });
        L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
            // target=_blank matters here: without it, clicking an attribution
            // link inside the website builder navigates the editor iframe to
            // another origin, after which Odoo's onIframeLoad hits a null
            // contentDocument and throws "Cannot read properties of null
            // (reading 'body')".
            attribution:
                '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> ' +
                '&copy; <a href="https://carto.com/" target="_blank" rel="noopener noreferrer">CARTO</a>',
            subdomains: "abcd",
            maxZoom: 19,
        }).addTo(this.leafMap);

        // Leaflet adds its own "Leaflet" credit link too. Any attribution link
        // left without target=_blank would navigate the whole page — and inside
        // the Odoo website preview that means navigating the editor iframe
        // cross-origin, which breaks the builder (see comment above).
        this.hardenAttributionLinks();

        const markerEls = [];
        for (const loc of locations) {
            const marker = L.marker([loc.lat, loc.lng], { icon: this.makeIcon(loc) }).addTo(
                this.leafMap
            );
            const markerEl = marker.getElement?.();
            if (markerEl) {
                markerEl.style.opacity = "0";
                markerEl.style.transform = "translateY(-16px)";
                markerEls.push(markerEl);
            }
            marker.on("click", () => this.showCard(loc));
        }
        this.leafMap.fitBounds(bounds, { padding: [52, 52], maxZoom: 12 });

        // Leaflet needs a second pass once the container has its final size.
        this.timeouts.push(
            setTimeout(() => {
                this.leafMap.invalidateSize({ animate: false });
                this.leafMap.fitBounds(bounds, { padding: [52, 52], maxZoom: 12 });
                markerEls.forEach((el, i) => {
                    this.timeouts.push(
                        setTimeout(() => {
                            el.style.transition =
                                "opacity .4s ease, transform .5s cubic-bezier(.36,.07,.19,.97)";
                            el.style.opacity = "1";
                            el.style.transform = "translateY(0)";
                        }, i * 120 + 80)
                    );
                });
            }, 200)
        );
    }

    showCard(loc) {
        const card = this.cardEl;
        if (!card) {
            return;
        }
        const set = (sel, text) => {
            const el = this.el.querySelector(sel);
            if (el) {
                el.textContent = text;
            }
        };
        set(".rdb-j-mc-label", loc.isHQ ? "Office" : "Project");
        set(".rdb-j-mc-name", loc.name);
        set(".rdb-j-mc-addr", loc.sub);
        const badge = this.el.querySelector(".rdb-j-mc-badge");
        if (badge) {
            badge.textContent = STATUS_LABELS[loc.status] || loc.status;
            badge.className = `rdb-map-card-badge rdb-j-mc-badge ${loc.status}`;
        }
        card.classList.remove("show");
        requestAnimationFrame(() => requestAnimationFrame(() => card.classList.add("show")));
        this.leafMap.panTo([loc.lat, loc.lng], { animate: true, duration: 0.8 });
    }

    showFallback() {
        const fallback = this.el.querySelector(".rdb-map-fallback");
        if (fallback) {
            fallback.classList.remove("d-none");
            this.mapEl.classList.add("d-none");
        }
    }
}

registry.category("public.interactions").add("rangdhonu_snippets.map", RdbMap);
