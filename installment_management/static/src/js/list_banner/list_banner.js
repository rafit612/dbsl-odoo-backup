/** @odoo-module **/
/**
 * List-view KPI banner for Odoo 19.
 *
 * Watches for list views that carry one of the marker classes
 * (`o_list_dbsl_banner_plans`, `o_list_dbsl_banner_customers`,
 * `o_list_dbsl_banner_investors`) and injects a small KPI strip *inside*
 * the list view's own container. Because the banner becomes a child of
 * the list element, it gets destroyed automatically when Odoo swaps to a
 * different list — so navigating between pages always shows the right
 * banner (or none).
 *
 * Replaces the `banner_route` list attribute that Odoo 19 removed.
 */
import { rpc } from "@web/core/network/rpc";

const ROUTES = {
    "o_list_dbsl_banner_plans":     "/installment/banner/plans",
    "o_list_dbsl_banner_customers": "/installment/banner/customers",
    "o_list_dbsl_banner_investors": "/installment/banner/investors",
};

const MARKER_ATTR = "data-dbsl-banner-loaded";

function pickRoute(listEl) {
    for (const cls of Object.keys(ROUTES)) {
        if (listEl.classList.contains(cls)) return { cls, route: ROUTES[cls] };
    }
    return null;
}

async function injectBanner(listEl) {
    // Already injected for *this* class? Nothing to do.
    const match = pickRoute(listEl);
    if (!match) return;
    if (listEl.getAttribute(MARKER_ATTR) === match.cls) return;

    // Different list class → wipe any previously-injected banner inside this listEl
    const previous = listEl.querySelector(":scope > .dbsl-list-banner-wrap");
    if (previous) previous.remove();

    listEl.setAttribute(MARKER_ATTR, match.cls);
    try {
        const result = await rpc(match.route, {});
        if (!result || !result.html) return;
        // Re-check before mutating; the listEl may have been swapped while
        // the RPC was in flight.
        const stillCurrent = pickRoute(listEl);
        if (!stillCurrent || stillCurrent.cls !== match.cls) return;
        const wrap = document.createElement("div");
        wrap.className = "dbsl-list-banner-wrap";
        wrap.innerHTML = result.html;
        listEl.prepend(wrap);
    } catch (_) { /* ignore — never break the page if the RPC fails */ }
}

function scan() {
    document
        .querySelectorAll(".o_list_view.o_list_dbsl_banner_plans, .o_list_view.o_list_dbsl_banner_customers, .o_list_view.o_list_dbsl_banner_investors")
        .forEach(injectBanner);
}

const observer = new MutationObserver(() => scan());
function start() {
    scan();
    observer.observe(document.body, { childList: true, subtree: true });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
} else {
    start();
}
