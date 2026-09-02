/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, useState, useRef, onWillStart, onMounted } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

/**
 * Interactive estate map.
 *
 * Drawn as one inline SVG rather than a tile map, because there is no
 * per-plot geodata: what exists is block / road / plot number, which places a
 * plot in the estate's own coordinate space and not on the globe. The survey
 * plan image can be laid underneath so a generated layout can be checked
 * against the real drawing by eye.
 *
 * Everything is one payload from estate.map.get_map_data(). A request per plot
 * would be 2,800 requests on a normal estate.
 */
export class EstateMapPage extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.svgRef = useRef("svg");

        this.state = useState({
            loading: true,
            error: false,
            project: false,
            projects: [],
            plots: [],
            stats: {},
            legend: [],
            currency: { symbol: "", position: "before" },
            // view
            // Three ways to look at the same estate, because they answer
            // different questions: "plots" is the only one that knows what is
            // sold, "survey" is the only one that is dimensionally true, and
            // "location" is the only one that says where on earth this is.
            view: "plots",
            zoom: 1,
            panX: 0,
            panY: 0,
            showBackground: true,
            backgroundOpacity: 0.35,
            surveyZoom: 1,
            surveyPanX: 0,
            surveyPanY: 0,
            // interaction
            hovered: null,
            hoverX: 0,
            hoverY: 0,
            selected: null,
            // filters
            statusFilter: "all",
            blockFilter: "all",
            search: "",
            revealed: false,
        });

        this.dragging = null;

        onWillStart(async () => {
            await this.load(this.props.action?.context?.default_project_id);
        });

        onMounted(() => {
            // One-shot reveal: plots fade and rise into place on first paint.
            // Staggered by index in CSS, so it reads as the estate filling in
            // rather than 2,800 things blinking at once.
            setTimeout(() => (this.state.revealed = true), 60);
        });
    }

    async load(projectId) {
        this.state.loading = true;
        this.state.error = false;
        try {
            const data = await this.orm.call("estate.map", "get_map_data",
                [projectId ? Number(projectId) : null]);
            this.state.project = data.project;
            this.state.projects = data.projects || [];
            this.state.plots = data.plots || [];
            this.state.stats = data.stats || {};
            this.state.legend = data.legend || [];
            this.state.currency = data.currency || this.state.currency;
            this.resetView();
        } catch (e) {
            this.state.error = (e && e.message) || "Could not load the map.";
            this.state.plots = [];
        }
        this.state.loading = false;
    }

    // ── derived ───────────────────────────────────────────────────────

    get blocks() {
        const seen = new Set();
        for (const plot of this.state.plots) {
            if (plot.block) {
                seen.add(plot.block);
            }
        }
        return [...seen].sort();
    }

    get visiblePlots() {
        const { statusFilter, blockFilter, search } = this.state;
        const needle = (search || "").trim().toLowerCase();
        return this.state.plots.filter((plot) => {
            if (statusFilter !== "all" && plot.status !== statusFilter) {
                return false;
            }
            if (blockFilter !== "all" && plot.block !== blockFilter) {
                return false;
            }
            if (needle) {
                const hay = [plot.name, plot.plot_no, plot.road, plot.block,
                             plot.plan && plot.plan.customer]
                    .filter(Boolean).join(" ").toLowerCase();
                if (!hay.includes(needle)) {
                    return false;
                }
            }
            return !!plot.shape;
        });
    }

    /**
     * Block and road outlines, derived from the plots themselves.
     *
     * The schematic used to be 2,777 bare rectangles over a stretched survey
     * image with nothing naming anything, which is why it read as smears of
     * colour rather than a plan. Blocks and roads are what a person actually
     * navigates by, so they are drawn as labelled frames around their own
     * plots.
     *
     * Computed from the visible plots' bounding boxes rather than stored, so
     * a frame can never disagree with the cells inside it, and filtering the
     * plots shrinks the frames to match.
     */
    get blockFrames() {
        const boxes = new Map();
        for (const plot of this.visiblePlots) {
            if (!plot.shape) {
                continue;
            }
            const nums = plot.shape.split(/[\s,]+/).map(Number);
            if (nums.length < 4 || nums.some(Number.isNaN)) {
                continue;   // a hand-traced shape we cannot read is skipped, not guessed at
            }
            const xs = nums.filter((_, i) => i % 2 === 0);
            const ys = nums.filter((_, i) => i % 2 === 1);
            const key = plot.block || "—";
            const box = boxes.get(key) || {
                label: key, x1: Infinity, y1: Infinity, x2: -Infinity, y2: -Infinity,
                count: 0, roads: new Map(),
            };
            box.x1 = Math.min(box.x1, ...xs);
            box.y1 = Math.min(box.y1, ...ys);
            box.x2 = Math.max(box.x2, ...xs);
            box.y2 = Math.max(box.y2, ...ys);
            box.count += 1;

            const road = plot.road || "—";
            const rbox = box.roads.get(road) || {
                label: road, y1: Infinity, y2: -Infinity, x1: Infinity, count: 0,
            };
            rbox.y1 = Math.min(rbox.y1, ...ys);
            rbox.y2 = Math.max(rbox.y2, ...ys);
            rbox.x1 = Math.min(rbox.x1, ...xs);
            rbox.count += 1;
            box.roads.set(road, rbox);
            boxes.set(key, box);
        }
        const PAD = 14;
        return [...boxes.values()].map((box) => ({
            label: box.label,
            count: box.count,
            x: box.x1 - PAD,
            y: box.y1 - PAD,
            w: box.x2 - box.x1 + PAD * 2,
            h: box.y2 - box.y1 + PAD * 2,
            labelX: box.x1 - PAD + 10,
            labelY: box.y1 - PAD - 8,
            roads: [...box.roads.values()].map((r) => ({
                label: r.label,
                count: r.count,
                x: r.x1 - 12,
                y: (r.y1 + r.y2) / 2,
            })),
        }));
    }

    get viewBox() {
        const p = this.state.project;
        return p ? `0 0 ${p.width} ${p.height}` : "0 0 1600 1200";
    }

    get unshapedCount() {
        return this.state.plots.filter((p) => !p.shape).length;
    }

    money(amount) {
        const value = Math.round(amount || 0).toLocaleString("en-IN");
        const { symbol, position } = this.state.currency;
        return position === "after" ? `${value}${symbol}` : `${symbol}${value}`;
    }

    // ── interaction ───────────────────────────────────────────────────

    toggleStatus(code) {
        this.state.statusFilter = this.state.statusFilter === code ? "all" : code;
    }

    onPlotEnter(plot, ev) {
        this.state.hovered = plot;
        this.moveTooltip(ev);
    }

    onPlotMove(ev) {
        if (this.state.hovered) {
            this.moveTooltip(ev);
        }
    }

    moveTooltip(ev) {
        // Keep the card inside the viewport: near the right or bottom edge it
        // flips to the other side of the cursor instead of being clipped.
        const card = { w: 300, h: 210 };
        const pad = 16;
        let x = ev.clientX + pad;
        let y = ev.clientY + pad;
        if (x + card.w > window.innerWidth) {
            x = ev.clientX - card.w - pad;
        }
        if (y + card.h > window.innerHeight) {
            y = ev.clientY - card.h - pad;
        }
        this.state.hoverX = Math.max(pad, x);
        this.state.hoverY = Math.max(pad, y);
    }

    onPlotLeave() {
        this.state.hovered = null;
    }

    onPlotClick(plot) {
        this.state.selected = this.state.selected === plot.id ? null : plot.id;
    }

    openPlot(plot) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "product.template",
            res_id: plot.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openPlan(plot) {
        if (!plot.plan) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "installment.plan",
            res_id: plot.plan.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    // ── view controls ─────────────────────────────────────────────────

    /**
     * The plot view and the survey view each keep their own zoom and pan, so
     * switching tabs does not throw away where you were looking. One set of
     * handlers drives both by keying off the active view.
     */
    get keys() {
        return this.state.view === "survey"
            ? { zoom: "surveyZoom", x: "surveyPanX", y: "surveyPanY", max: 14 }
            : { zoom: "zoom", x: "panX", y: "panY", max: 8 };
    }

    setView(view) {
        this.state.view = view;
        this.state.hovered = null;
    }

    zoomBy(factor) {
        const k = this.keys;
        this.state[k.zoom] = Math.min(k.max, Math.max(0.2, this.state[k.zoom] * factor));
    }

    onWheel(ev) {
        if (!ev.ctrlKey && !ev.metaKey) {
            return;         // plain scroll still scrolls the page
        }
        ev.preventDefault();
        this.zoomBy(ev.deltaY < 0 ? 1.12 : 0.89);
    }

    resetView() {
        const k = this.keys;
        this.state[k.zoom] = 1;
        this.state[k.x] = 0;
        this.state[k.y] = 0;
    }

    onPointerDown(ev) {
        const k = this.keys;
        this.dragging = { x: ev.clientX, y: ev.clientY,
                          panX: this.state[k.x], panY: this.state[k.y] };
    }

    onPointerMove(ev) {
        if (!this.dragging) {
            return;
        }
        const k = this.keys;
        this.state[k.x] = this.dragging.panX + (ev.clientX - this.dragging.x);
        this.state[k.y] = this.dragging.panY + (ev.clientY - this.dragging.y);
    }

    onPointerUp() {
        this.dragging = null;
    }

    // ── the OpenStreetMap tab ─────────────────────────────────────────

    /**
     * OSM's own embed endpoint, driven by the bounding box the server derived
     * from the project's coordinates. An iframe rather than a mapping library:
     * it needs no bundled dependency, it is the URL OpenStreetMap documents
     * for exactly this, and it degrades to a plain link if it is blocked.
     */
    get osmEmbedUrl() {
        const geo = this.state.project && this.state.project.geo;
        if (!geo) {
            return "";
        }
        return ("https://www.openstreetmap.org/export/embed.html"
                + "?bbox=" + encodeURIComponent(geo.bbox)
                + "&layer=mapnik"
                + "&marker=" + encodeURIComponent(geo.lat + "," + geo.lng));
    }

    get osmLinkUrl() {
        const geo = this.state.project && this.state.project.geo;
        if (!geo) {
            return "";
        }
        return ("https://www.openstreetmap.org/?mlat=" + geo.lat
                + "&mlon=" + geo.lng + "#map=" + geo.zoom + "/" + geo.lat + "/" + geo.lng);
    }

    /**
     * The satellite view the survey plan is actually checked against. OSM's
     * own tiles are vector-drawn and show no fields or river bank, so a
     * side-by-side against the drawing needs imagery, and Google's is the
     * imagery the client already sent coordinates from.
     */
    get satelliteUrl() {
        const geo = this.state.project && this.state.project.geo;
        if (!geo) {
            return "";
        }
        return ("https://www.google.com/maps/@" + geo.lat + "," + geo.lng
                + "," + (geo.zoom + 1) + "z/data=!3m1!1e3");
    }

    async onProjectChange(ev) {
        await this.load(ev.target.value);
    }
}

EstateMapPage.template = "installment_management.EstateMapPage";
EstateMapPage.props = { "*": true };

registry.category("actions").add("estate_map_page_action", EstateMapPage, { force: true });
