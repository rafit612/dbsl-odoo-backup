/** @odoo-module **/
import { Component, onMounted, onWillStart, onWillUnmount, proxy, usePlugin, signal } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { loadBundle } from "@web/core/assets";
import { browser } from "@web/core/browser/browser";
import { AutoComplete } from "@web/core/autocomplete/autocomplete";
import { useLayoutEffect, } from "@web/owl2/utils";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

const NAV_OPEN_KEY = "gp_dashboard_nav_open";

const COLORS = ["#147d78", "#4e77bf", "#e0a238", "#9c6fb6", "#d16b67", "#61998e", "#596579", "#8fa449", "#b98058"];
class GarmentChart extends Component {
    static template = "dotbd_garment_planning.Chart";
    static props = ["spec"];
    setup() {
        this.canvas = signal.ref();
        useLayoutEffect(() => {
            const s = this.props.spec;
            // Chart.js paints its labels in a fixed dark grey, which disappears on Odoo's dark scheme.
            // Take the colours from the dashboard's own tokens so both schemes stay readable.
            const token = (name, fallback) =>
                getComputedStyle(this.canvas()).getPropertyValue(name).trim() || fallback;
            const ink = token("--gp-ink", "#18343f");
            const muted = token("--gp-muted", "#596b77");
            const grid = token("--gp-grid", "#00000014");
            const axis = (title) => ({
                ticks: { color: muted }, grid: { color: grid }, border: { color: grid },
                title: { display: !!title, text: title || "", color: muted },
            });
            this.chart = new Chart(this.canvas(), {
                type: s.type,
                data: { labels: s.labels, datasets: s.datasets.map((d, i) => ({
                    backgroundColor: s.type === "doughnut" ? COLORS : COLORS[i % COLORS.length],
                    borderColor: COLORS[i % COLORS.length], borderWidth: s.type === "line" ? 2 : 0,
                    tension: 0.25, ...d,
                })) },
                options: { responsive: true, maintainAspectRatio: false,
                    color: ink,
                    plugins: { legend: { position: "bottom", labels: { color: ink } } },
                    scales: s.type === "doughnut" ? {} : {
                        x: axis(s.xTitle),
                        y: { beginAtZero: true, ...axis(s.yTitle) },
                    },
                },
            });
            return () => this.chart.destroy();
        }, () => [this.props.spec]);
    }
}
class GarmentDashboard extends Component {
    static template = "dotbd_garment_planning.Dashboard";
    static components = { GarmentChart, AutoComplete };
    static props = ["*"];
    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.menus = useService("menu");
        this.state = proxy({ data: null, loading: true, error: "", auto: false,
            filters: this.defaults(), query: "", navQuery: "", navOpen: this.storedNavOpen() });
        onMounted(() => this.syncAppMenu());
        onWillStart(async () => { await loadBundle("web.chartjs_lib"); await this.refresh(); });
        onWillUnmount(() => {
            clearInterval(this.timer);
            this.dead = true;
            document.body.classList.remove("gp-hide-app-menu");  // other screens keep Odoo's menus
        });
    }
    defaults() { return {date_basis: "create_date", date_from: "", date_to: "", partner_id: "", style_id: "", season_id: "", production_manager_id: "", state: "", current_stage: "", group_by: "current_stage"}; }
    async refresh() {
        if (this.fetching) return;
        this.fetching = true;
        this.state.loading = true;
        this.state.error = "";
        try {
            const data = await this.orm.call("garment.plan", "get_management_dashboard", [this.state.filters]);
            if (!this.dead) { this.state.data = data; this.applied = {...this.state.filters}; }
        } catch (e) { if (!this.dead) this.state.error = e.data?.message || e.message || "Unable to load dashboard."; }
        finally { this.fetching = false; if (!this.dead) this.state.loading = false; }
    }
    async reset() { this.state.filters = this.defaults(); this.state.query = ""; await this.refresh(); }
    preset(event) {
        const value = event.target.value;
        const now = new Date();
        const date = (d) => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;
        this.state.filters.date_to = value ? date(now) : "";
        if (value === "month") now.setDate(1);
        if (value === "30") now.setDate(now.getDate()-29);
        this.state.filters.date_from = value ? date(now) : "";
    }
    toggleAuto() {
        this.state.auto = !this.state.auto;
        clearInterval(this.timer);
        if (this.state.auto) this.timer = setInterval(() => this.refresh(), 60000);
    }
    number(value) { return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value || 0); }

    // --- Filters ----------------------------------------------------------
    // Customer, style, season, manager and stage are type-to-find fields rather than plain
    // dropdowns: a factory with a few hundred customers cannot scroll a <select>. Odoo's own
    // AutoComplete is reused, so keyboard navigation and positioning behave like the rest of Odoo.
    filterOptions(key) { return (this.state.data && this.state.data.options[key]) || []; }
    filterLabel(key) {
        const current = this.state.filters[key];
        if (!current) return "";
        const chosen = this.filterOptions(key).find((o) => String(o.id) === String(current));
        return chosen ? chosen.name : "";
    }
    filterSources(key) {
        return [{
            options: (request) => {
                const typed = (request || "").trim().toLowerCase();
                const matches = typed
                    ? this.filterOptions(key).filter((o) => o.name.toLowerCase().includes(typed))
                    : this.filterOptions(key);
                const options = matches.slice(0, 50).map((o) => ({
                    label: o.name,
                    onSelect: () => { this.state.filters[key] = String(o.id); },
                }));
                // always a way back to no filter, and never a silently empty dropdown
                options.unshift({ label: "All", onSelect: () => { this.state.filters[key] = ""; } });
                return options;
            },
        }];
    }

    // --- Navigation -------------------------------------------------------
    // Built from the web client's own menu tree, so the sidebar always lists exactly the screens
    // this user is allowed to open (ir.ui.menu is filtered by group, ir_ui_menu.py `_filter_visible_menus`)
    // and can never drift from the menus themselves.
    _leaves(menu, found) {
        for (const child of menu.childrenTree || []) {
            if (child.actionID) found.push(child);
            this._leaves(child, found);
        }
        return found;
    }
    get navSections() {
        const app = this.menus.getApps().find((a) => a.xmlid === "dotbd_garment_planning.menu_garment_root");
        if (!app) return [];
        const query = this.state.navQuery.trim().toLowerCase();
        const sections = [];
        for (const category of this.menus.getMenuAsTree(app.id).childrenTree) {
            // a category groups screens; a top-level entry that is itself a screen stands alone
            const items = category.childrenTree.length ? this._leaves(category, [])
                : (category.actionID ? [category] : []);
            const shown = query ? items.filter((i) => i.name.toLowerCase().includes(query)) : items;
            if (shown.length) sections.push({ id: category.id, name: category.name, items: shown });
        }
        return sections;
    }
    // While the sidebar is open it replaces Odoo's menu row, which the factory found hard to
    // navigate. Hiding both at once would leave no way out, so the menus come back when it is closed.
    storedNavOpen() {
        try { return browser.localStorage.getItem(NAV_OPEN_KEY) !== "0"; } catch { return true; }
    }
    syncAppMenu() {
        document.body.classList.toggle("gp-hide-app-menu", this.state.navOpen);
        // the navbar fits its menus to the space it has and only recomputes on resize
        // (navbar.js:48 `useExternalListener(window, "resize", debouncedAdapt)`), so showing the
        // menus again without this leaves the last entry overlapping the systray
        browser.dispatchEvent(new Event("resize"));
    }
    toggleNav() {
        this.state.navOpen = !this.state.navOpen;
        try { browser.localStorage.setItem(NAV_OPEN_KEY, this.state.navOpen ? "1" : "0"); } catch { /* private window */ }
        this.syncAppMenu();
    }
    get navCount() { return this.navSections.reduce((total, section) => total + section.items.length, 0); }
    openMenu(menu) { return this.menus.selectMenu(menu); }
    navEnter(event) {
        if (event.key !== "Enter") return;
        const first = this.navSections[0];
        if (first) this.openMenu(first.items[0]);
    }
    get cards() {
        const d = this.state.data;
        return [{label:"Orders in view",value:d.count,unit:"orders"},
            {label:"Produced",value:d.totals.produced,unit:"pcs"},
            {label:"Awaiting production",value:d.totals.wip,unit:"pcs"},
            {label:"Ready to ship",value:d.totals.ready,unit:"pcs"},
            {label:"Delivered",value:d.totals.delivered,unit:"pcs"},
            {label:"Overdue deliveries",value:d.late_count,unit:"orders",warning:true}];
    }
    get charts() {
        const d = this.state.data;
        const simple = (key, title, type, label, note) => ({key,title,note,type,labels:d[key].map(x=>x.label),datasets:[{label,data:d[key].map(x=>x.value)}],rows:d[key]});
        return [
            {key:"comparison", title:"Production & WIP", note:"Current quantities for the selected order cohort, grouped by your selection.", type:"bar", labels:d.groups.map(g=>g.label), datasets:[{label:"Ordered pcs",data:d.groups.map(g=>g.ordered)},{label:"Produced pcs",data:d.groups.map(g=>g.produced)},{label:"Delivered pcs",data:d.groups.map(g=>g.delivered)}], rows:d.groups.map(g=>({label:g.label,value:`${this.number(g.ordered)} / ${this.number(g.produced)} / ${this.number(g.delivered)}`}))},
            simple("stages","Where orders are waiting","doughnut","Orders","Order count by current stage."),
            simple("months","Order intake by month","line","Ordered pcs","Creation-month cohorts; this is not daily factory output."),
            simple("histogram","Delivery lateness distribution","bar","Open orders","Open orders grouped into delivery-delay intervals."),
            simple("quality","Fabric inspection results","doughnut","Rolls","Roll counts for the selected orders; not a piece defect rate."),
            {key:"scatter",title:"Order size vs production completion",note:`Pearson r: ${d.correlation === null ? "not enough variation / observations" : d.correlation}. Association does not establish causation.`,type:"scatter",xTitle:"Ordered pieces",yTitle:"Produced / ordered (%)",datasets:[{label:"Orders",data:d.scatter}],rows:d.scatter.map(x=>({label:x.name,value:`${this.number(x.x)} pcs / ${this.number(x.y)}%`}))},
        ];
    }
    get rows() { const q = this.state.query.toLowerCase(); return this.state.data.rows.filter(r => `${r.name} ${r.customer} ${r.stage}`.toLowerCase().includes(q)); }
    openRecords(model, domain, name, views = [[false,"list"],[false,"form"]]) { return this.action.doAction({type:"ir.actions.act_window",name,res_model:model,domain,views}); }
    openOrders() { return this.openRecords("garment.plan",this.state.data.domain,"Orders in overview"); }
    openPlan(id) { return this.action.doAction({type:"ir.actions.act_window",res_model:"garment.plan",res_id:id,views:[[false,"form"]]}); }
    openQuality() { return this.openRecords("garment.rejection",[["plan_id","in",this.state.data.rows.map(r=>r.id)],["state","!=","cancel"]],"Quality decisions"); }
    openStock() { return this.openRecords("stock.quant",this.state.data.stock_domain,"Current garment stock"); }
    openReport(id) { return this.action.doAction(`dotbd_garment_planning.${id}`); }
    print() { return this.action.doAction({type:"ir.actions.report",report_type:"qweb-pdf",report_name:"dotbd_garment_planning.report_management_overview",data:{filters:this.applied},context:{active_model:"garment.plan",active_ids:this.state.data.rows.map(r=>r.id)}}); }
}
registry.category("actions").add("garment_management_dashboard", GarmentDashboard);
