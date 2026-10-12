import { Component, onMounted, onPatched, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const PALETTE = ["#e1664b", "#171717", "#e9a18e", "#a8aaa8", "#cc5941", "#d9d9d7", "#efc1b5", "#777777"];

function fmt(value, digits = 0) {
    return Number(value || 0).toLocaleString(undefined, {maximumFractionDigits: digits, minimumFractionDigits: 0});
}

/** A Chart.js canvas that redraws when its config changes. */
export class MtdChart extends Component {
    static template = "dotbd_metal_trade.MtdChart";
    static props = {config: Object, height: {type: Number, optional: true}};

    setup() {
        this.canvas = useRef("canvas");
        this.chart = null;
        onMounted(() => this.draw());
        onPatched(() => { if (this.lastConfig !== this.props.config) this.draw(); });
        onWillUnmount(() => this.chart?.destroy());
    }
    draw() {
        this.chart?.destroy();
        this.lastConfig = this.props.config;
        const color = getComputedStyle(this.canvas.el).color;
        window.Chart.defaults.color = color;
        window.Chart.defaults.borderColor = "rgba(127,127,127,.18)";
        window.Chart.defaults.font.family = getComputedStyle(this.canvas.el).fontFamily;
        this.chart = new window.Chart(this.canvas.el, this.props.config);
    }
}

/** Autocomplete for one filter: type, pick, clear. */
export class MtdPicker extends Component {
    static template = "dotbd_metal_trade.MtdPicker";
    static props = {kind: String, label: String, placeholder: String, value: {optional: true}, onSelect: Function, search: Function};

    setup() {
        this.state = useState({term: "", results: [], open: false});
        this.timer = null;
        this.serial = 0;
        onWillUnmount(() => clearTimeout(this.timer));
    }
    onInput(ev) {
        this.state.term = ev.target.value;
        clearTimeout(this.timer);
        const serial = ++this.serial;
        this.timer = setTimeout(async () => {
            const results = await this.props.search(this.props.kind, this.state.term);
            if (serial === this.serial) {
                this.state.results = results;
                this.state.open = true;
            }
        }, 250);
    }
    async onFocus() {
        if (!this.state.results.length) {
            this.state.results = await this.props.search(this.props.kind, this.state.term);
        }
        this.state.open = true;
    }
    onBlur() { setTimeout(() => (this.state.open = false), 180); }
    choose(item) {
        this.state.term = "";
        this.state.open = false;
        this.props.onSelect(item);
    }
    clear() { this.props.onSelect(null); }
}

export class MetalDashboard extends Component {
    static template = "dotbd_metal_trade.MetalDashboard";
    static components = {MtdChart, MtdPicker};
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.fmt = fmt;
        this.state = useState({
            boot: null, data: null, loading: false, error: "",
            quickTerm: "", quickResults: [], lcNetwork: null, selectedShipment: null, counters: {},
            filters: {date_from: "", date_to: "", warehouse_id: "", product: null, partner: null, lc: null, category: null,
                      group_by: "product"},
            preset: "month", tableSearch: "", sort: {field: "", desc: true},
        });
        this.serial = 0;
        this.quickSerial = 0;
        this.networkSerial = 0;
        this.countFrame = null;
        onWillUnmount(() => cancelAnimationFrame(this.countFrame));
        this.chartConfigs = {};
        this.onGlobalKey = (ev) => {
            if (ev.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
                ev.preventDefault();
                this.openGlobalSearch();
            }
        };
        window.addEventListener("keydown", this.onGlobalKey);
        onWillUnmount(() => window.removeEventListener("keydown", this.onGlobalKey));
        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
            await this.run(async () => {
                this.state.boot = await this.orm.call("metal.dashboard", "bootstrap", []);
                this.state.filters.date_from = this.state.boot.date_from;
                this.state.filters.date_to = this.state.boot.date_to;
                await this.load();
            });
        });
    }

    // ------------------------------------------------------------------ data
    get payload() {
        const f = this.state.filters;
        return {
            date_from: f.date_from, date_to: f.date_to, warehouse_id: f.warehouse_id || false,
            product_id: f.product?.id || false, partner_id: f.partner?.id || false, lc_id: f.lc?.id || false,
            categ_id: f.category?.id || false, group_by: f.group_by,
        };
    }
    async run(callback) {
        this.state.error = "";
        try { return await callback(); }
        catch (error) {
            this.state.error = error.data?.message || error.message || _t("The dashboard could not be loaded.");
        }
    }
    async load() {
        const serial = ++this.serial;
        this.state.loading = true;
        try {
            const data = await this.orm.call("metal.dashboard", "get_data", [this.payload]);
            if (serial === this.serial) {
                this.chartConfigs = this.buildCharts(data);  // built once per load: typing elsewhere keeps the charts
                this.state.data = data;
                this.animateKpis(data.kpis);
                if (data.can?.lc && data.lists?.lcs?.length) {
                    const current = data.lists.lcs.find((lc) => lc.id === this.state.lcNetwork?.id) || data.lists.lcs[0];
                    this.loadNetwork(current.id);
                } else {
                    this.state.lcNetwork = null;
                }
            }
        } finally {
            if (serial === this.serial) this.state.loading = false;
        }
    }
    reload() { return this.run(() => this.load()); }
    search(kind, term) { return this.orm.call("metal.dashboard", "suggest", [kind, term]); }

    async quickSearch(ev) {
        const term = ev.target.value.trim();
        this.state.quickTerm = ev.target.value;
        if (term.length < 2) { this.state.quickResults = []; return; }
        const serial = ++this.quickSerial;
        const kinds = ["product", "partner", ...(this.state.boot.can.lc ? ["lc"] : [])];
        const result = await Promise.all(kinds.map((kind) => this.search(kind, term)));
        if (serial === this.quickSerial) {
            this.state.quickResults = result.flatMap((items, index) => items.map((item) => ({...item, kind: kinds[index]}))).slice(0, 8);
        }
    }
    chooseQuick(item) {
        this.state.quickTerm = "";
        this.state.quickResults = [];
        if (item.kind === "product") this.setFilter("product", item);
        else if (item.kind === "partner") this.setFilter("partner", item);
        else this.setFilter("lc", item);
    }
    async loadNetwork(id) {
        const serial = ++this.networkSerial;
        this.state.lcNetwork = null;
        try {
            const network = await this.orm.call("metal.dashboard", "lc_network", [id]);
            if (serial === this.networkSerial) this.state.lcNetwork = network?.id ? network : null;
        } catch { if (serial === this.networkSerial) this.state.lcNetwork = null; }
    }
    selectNetwork(lc) { this.state.selectedShipment = null; return this.loadNetwork(lc.id); }
    selectShipment(shipment) { this.state.selectedShipment = shipment; }
    backToNetwork() { this.state.selectedShipment = null; }
    get networkGraph() {
        const shipments = this.state.lcNetwork?.shipments || [];
        const centerY = 150;
        const gap = shipments.length > 1 ? 470 / (shipments.length - 1) : 0;
        return shipments.map((shipment, index) => {
            const x = 145 + gap * index;
            const y = centerY + (index % 2 ? 42 : -42);
            return {shipment, x, y, products: (shipment.products || []).slice(0, 3).map((product, pIndex) => ({
                ...product, x: x + (pIndex - 1) * 28, y: y + 62 + pIndex * 5,
            }))};
        });
    }
    networkPath(x, y) { return `M 82 150 C 170 150, ${Math.round(x * .62)} ${Math.round(y)}, ${Math.round(x)} ${Math.round(y)}`; }
    productPath(x, y, px, py) { return `M ${Math.round(x)} ${Math.round(y)} Q ${Math.round(x + (px - x) * .55)} ${Math.round(y + 38)}, ${Math.round(px)} ${Math.round(py)}`; }
    get salesBars() {
        const rows = this.state.data?.charts?.sales_month || [];
        const max = Math.max(1, ...rows.map((row) => row.revenue || 0));
        return rows.map((row, index) => ({...row, height: Math.max(5, (row.revenue || 0) / max * 100), current: index === rows.length - 1}));
    }
    get reminders() {
        const data = this.state.data;
        if (!data) return [];
        const lc = data.lists.lcs?.find((row) => row.days_left !== null && row.days_left >= 0);
        const lorry = data.lists.lorries?.[0];
        const alert = data.lists.alerts?.[0];
        return [
            ...(lc ? [{icon: "fa-calendar", title: "LC expiry coming up", detail: `${lc.name} · ${lc.days_left} days`, target: "lcs"}] : []),
            ...(lorry ? [{icon: "fa-truck", title: "Lorry on site", detail: `${lorry.vehicle} · ${lorry.state_label}`, target: "weighbridge"}] : []),
            ...(alert ? [{icon: "fa-exclamation-circle", title: "Low stock", detail: alert.name, target: "alerts"}] : []),
        ];
    }
    get revenueChange() {
        const prev = this.state.data?.previous_period?.revenue;
        const now = this.state.data?.kpis?.revenue;
        if (!prev || !now) return "";
        return `${now >= prev ? "+" : "−"}${fmt(Math.abs((now - prev) / prev * 100), 1)}%`;
    }
    openGlobalSearch() {
        document.querySelector(".mtd-global-search input")?.focus();
    }
    openShortcut(actionXmlid) { return this.action.doAction(actionXmlid); }
    openMainApp() {
        const can = this.state.boot.can;
        const action = can.order_query ? "dotbd_metal_trade.action_metal_workspace" :
            can.sales_kiosk ? "dotbd_metal_trade.action_metal_sales_kiosk" : "dotbd_metal_trade.action_metal_stock_kiosk";
        return this.openShortcut(action);
    }
    animateKpis(kpis) {
        cancelAnimationFrame(this.countFrame);
        const keys = ["revenue", "stock_kg", "lc_running", "short_kg"];
        const from = Object.fromEntries(keys.map((key) => [key, this.state.counters[key] ?? 0]));
        const to = Object.fromEntries(keys.map((key) => [key, Number(kpis?.[key] || 0)]));
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            Object.assign(this.state.counters, to);
            return;
        }
        const start = performance.now();
        const tick = (now) => {
            const progress = Math.min((now - start) / 800, 1);
            const eased = 1 - (1 - progress) ** 3;
            for (const key of keys) this.state.counters[key] = from[key] + (to[key] - from[key]) * eased;
            if (progress < 1) this.countFrame = requestAnimationFrame(tick);
        };
        this.countFrame = requestAnimationFrame(tick);
    }
    count(key, fallback = 0) { return this.state.counters[key] ?? fallback; }

    // ------------------------------------------------------------------ filters
    setFilter(name, value) {
        this.state.filters[name] = value;
        if (name === "date_from" || name === "date_to") this.state.preset = "";
        this.reload();
    }
    setPreset(preset) {
        const today = new Date();
        const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
        let start;
        if (preset === "month") start = new Date(today.getFullYear(), today.getMonth(), 1);
        else if (preset === "30") start = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 29);
        else if (preset === "quarter") start = new Date(today.getFullYear(), Math.floor(today.getMonth() / 3) * 3, 1);
        else start = new Date(today.getFullYear(), 0, 1);
        Object.assign(this.state.filters, {date_from: iso(start), date_to: iso(today)});
        this.state.preset = preset;
        this.reload();
    }
    clearFilters() {
        Object.assign(this.state.filters, {warehouse_id: "", product: null, partner: null, lc: null, category: null});
        this.setPreset("month");
    }
    get activeFilters() {
        const f = this.state.filters;
        const chips = [];
        if (f.product) chips.push({key: "product", label: _t("Product"), value: f.product.name});
        if (f.category) chips.push({key: "category", label: _t("Category"), value: f.category.name});
        if (f.partner) chips.push({key: "partner", label: _t("Customer"), value: f.partner.name});
        if (f.lc) chips.push({key: "lc", label: _t("LC"), value: f.lc.name});
        if (f.warehouse_id) {
            const wh = this.state.boot.warehouses.find((w) => String(w.id) === String(f.warehouse_id));
            chips.push({key: "warehouse_id", label: _t("Warehouse"), value: wh?.name || ""});
        }
        return chips;
    }
    removeChip(key) { this.setFilter(key, key === "warehouse_id" ? "" : null); }

    // ------------------------------------------------------------------ helpers for the template
    money(value) {
        const cur = this.state.boot.currency;
        const text = fmt(value, 0);
        return cur.position === "before" ? `${cur.symbol} ${text}` : `${text} ${cur.symbol}`;
    }
    has(section) { return this.state.data?.can?.[section]; }
    get operations() {
        return this.state.data?.ops || {links: [], status: [], forms: [], origins: [], sold: [], desk: []};
    }
    get hasOperations() {
        const ops = this.operations;
        return [ops.links, ops.status, ops.forms, ops.origins, ops.sold, ops.desk].some((items) => items?.length);
    }
    operationProgress(value, total) {
        return total ? Math.min(100, Math.max(0, Number(value || 0) / Number(total) * 100)) : 0;
    }
    originProgress(origin, row) {
        const maximum = Math.max(0, ...(origin.rows || []).map((item) => Number(item.kg || 0)));
        return this.operationProgress(row.kg, maximum);
    }
    openOperation(target, recordId = false) {
        return this.run(async () => this.action.doAction(
            await this.orm.call("metal.dashboard", "open_operation", [target, this.payload, recordId])));
    }
    open(target) {
        return this.run(async () => this.action.doAction(
            await this.orm.call("metal.dashboard", "open_records", [target, this.payload])));
    }
    openRecord(model, id) {
        if (!id) return;
        this.action.doAction({type: "ir.actions.act_window", res_model: model, res_id: id,
            views: [[false, "form"]], target: "current"});
    }
    pickProduct(item) { this.setFilter("product", item && {id: item.id, name: item.name}); }
    lcTone(row) {
        if (row.days_left !== null && row.days_left < 0) return "bad";
        if (row.days_left !== null && row.days_left <= 30) return "warn";
        return "good";
    }
    print() { window.print(); }

    // ------------------------------------------------------------------ charts
    buildCharts(data) {
        const c = data?.charts || {};
        const out = {};
        const bar = (labels, datasets, extra = {}) => ({
            type: "bar", data: {labels, datasets},
            options: Object.assign({responsive: true, maintainAspectRatio: false,
                animation: {duration: 700},
                plugins: {legend: {display: datasets.length > 1, position: "bottom"}},
                scales: {y: {beginAtZero: true}}}, extra),
        });
        if (c.sales_month) {
            out.sales = {
                type: "bar",
                data: {labels: c.sales_month.map((r) => r.label), datasets: [
                    {label: _t("Revenue"), data: c.sales_month.map((r) => r.revenue), backgroundColor: PALETTE[0], yAxisID: "y", borderRadius: 4},
                    {label: _t("Sold kg"), type: "line", data: c.sales_month.map((r) => r.kg), borderColor: PALETTE[1], backgroundColor: PALETTE[1], yAxisID: "kg", tension: .3},
                    {label: _t("Delivered kg"), type: "line", data: c.sales_month.map((r) => r.delivered || 0), borderColor: PALETTE[2], backgroundColor: PALETTE[2], yAxisID: "kg", tension: .3},
                ]},
                options: {responsive: true, maintainAspectRatio: false, animation: {duration: 700}, plugins: {legend: {position: "bottom"}},
                    scales: {y: {beginAtZero: true, position: "left"}, kg: {beginAtZero: true, position: "right", grid: {drawOnChartArea: false}}}},
            };
        }
        if (c.stock_form) {
            out.form = {
                type: "doughnut",
                data: {labels: c.stock_form.map((r) => r.label), datasets: [{data: c.stock_form.map((r) => r.kg), backgroundColor: PALETTE, borderWidth: 0}]},
                options: {responsive: true, maintainAspectRatio: false, cutout: "62%", plugins: {legend: {position: "right"}}},
            };
        }
        if (c.stock_warehouse) {
            out.warehouse = bar(c.stock_warehouse.map((r) => r.label),
                [{label: _t("kg on hand"), data: c.stock_warehouse.map((r) => r.kg), backgroundColor: PALETTE[1], borderRadius: 4}]);
        }
        if (c.top_products) {
            out.products = bar(c.top_products.map((r) => r.label),
                [{label: _t("Sold kg"), data: c.top_products.map((r) => r.kg), backgroundColor: PALETTE[0], borderRadius: 4}],
                {indexAxis: "y", scales: {x: {beginAtZero: true}}});
        }
        if (c.lc_profit) {
            out.lc = bar(c.lc_profit.map((r) => r.label),
                [{label: _t("Gross profit"), data: c.lc_profit.map((r) => r.profit),
                  backgroundColor: c.lc_profit.map((r) => (r.profit < 0 ? PALETTE[4] : PALETTE[5])), borderRadius: 4}],
                {indexAxis: "y", scales: {x: {beginAtZero: true}}});
        }
        if (c.cutting_week) {
            out.cutting = bar(c.cutting_week.map((r) => r.label), [
                {label: _t("Cut kg"), data: c.cutting_week.map((r) => r.kg), backgroundColor: PALETTE[3], borderRadius: 4},
                {label: _t("Wastage kg"), data: c.cutting_week.map((r) => r.wastage), backgroundColor: PALETTE[4], borderRadius: 4},
            ]);
        }
        if (c.short_products) {
            out.short = bar(c.short_products.map((r) => r.label),
                [{label: _t("Not served kg"), data: c.short_products.map((r) => r.kg), backgroundColor: PALETTE[2], borderRadius: 4}],
                {indexAxis: "y", scales: {x: {beginAtZero: true}}});
        }
        if (c.weighbridge_day) {
            const days = [...new Set(c.weighbridge_day.map((r) => r.label))];
            const series = (direction) => days.map((d) => c.weighbridge_day.filter((r) => r.label === d && r.direction === direction).reduce((s, r) => s + r.kg, 0));
            out.weighbridge = bar(days, [
                {label: _t("Coming in"), data: series("in"), backgroundColor: PALETTE[1], borderRadius: 4},
                {label: _t("Going out"), data: series("out"), backgroundColor: PALETTE[2], borderRadius: 4},
            ], {scales: {x: {stacked: true}, y: {stacked: true, beginAtZero: true}}});
        }
        return out;
    }
    chartEmpty(key) {
        const c = this.state.data?.charts?.[key];
        return !c || !c.length;
    }

    // ------------------------------------------------------------------ analysis table
    get analysisRows() {
        const rows = this.state.data?.analysis?.rows || [];
        const term = this.state.tableSearch.trim().toLowerCase();
        let result = term ? rows.filter((r) => String(r.label).toLowerCase().includes(term)) : [...rows];
        const {field, desc} = this.state.sort;
        if (field) {
            result.sort((a, b) => {
                const x = a[field], y = b[field];
                const cmp = typeof x === "number" ? x - y : String(x).localeCompare(String(y));
                return desc ? -cmp : cmp;
            });
        }
        return result;
    }
    get analysisTotal() {
        return this.analysisRows.reduce((t, r) => {
            for (const k of ["orders", "sold_kg", "revenue", "delivered_kg", "short_kg"]) t[k] += r[k] || 0;
            return t;
        }, {orders: 0, sold_kg: 0, revenue: 0, delivered_kg: 0, short_kg: 0});
    }
    sortBy(field) {
        this.state.sort = {field, desc: this.state.sort.field === field ? !this.state.sort.desc : true};
    }
    sortIcon(field) {
        if (this.state.sort.field !== field) return "fa fa-sort opacity-25";
        return this.state.sort.desc ? "fa fa-sort-desc" : "fa fa-sort-asc";
    }
    groupLabel() {
        return this.state.boot.group_bys.find((g) => g.id === this.state.filters.group_by)?.name || "";
    }
    openAnalysisRow(row) {
        const model = {product: "product.product", customer: "res.partner", warehouse: "stock.warehouse",
                       category: "product.category", salesperson: "res.users"}[this.state.filters.group_by];
        if (model && row.key) this.openRecord(model, row.key);
    }
}

registry.category("actions").add("metal_dashboard", MetalDashboard);
