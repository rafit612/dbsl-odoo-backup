import { Component, onWillStart, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

const STAGES = {
    checking: _t("Checking stock"), quotation: _t("Quotation"), pre_order: _t("Pre-order"),
    to_deliver: _t("To deliver"), partial: _t("Partly delivered"), to_invoice: _t("To invoice"),
    complete: _t("Complete"), closed_short: _t("Closed with shortage"), cancelled: _t("Cancelled"),
    restricted: _t("Restricted order"), draft: _t("Draft"), confirmed: _t("Waiting"),
    assigned: _t("Ready"), done: _t("Done"), cancel: _t("Cancelled"), paid: _t("Paid"),
    not_paid: _t("Unpaid"), in_payment: _t("In payment"), posted: _t("Posted"),
    new: _t("New"), verified: _t("Verified"), duplicate: _t("Linked demand"), quoted: _t("Quoted"),
    won: _t("Won"), lost: _t("Lost"), expired: _t("Expired"), sale: _t("Sales order"),
};

export class MetalWorkspace extends Component {
    static template = "dotbd_metal_trade.Workspace";
    static props = ["*"];
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({
            boot: null, data: null, loading: false, error: "", tab: "queries", page: 1, groupBy: "",
            filters: {date_from: "", date_to: "", warehouse_id: "", customer_id: false, search: "", stage: ""},
            detail: null, detailLoading: false, busy: false, confirmation: "",
        });
        this.timers = {};
        this.serial = {overview: 0, detail: 0};
        this.alive = true;
        onWillStart(async () => {
            await this.run(async () => {
                this.state.boot = await this.rpc("bootstrap");
                this.state.filters.date_from = this.state.boot.date_from;
                this.state.filters.date_to = this.state.boot.date_to;
                await this.load();
            });
        });
        onWillUnmount(() => {
            this.alive = false;
            Object.values(this.timers).forEach(clearTimeout);
        });
    }
    rpc(method, args = []) { return this.orm.call("metal.trade.workspace", method, args); }
    async run(callback) {
        this.state.error = "";
        try { return await callback(); }
        catch (error) {
            if (this.alive) {
                this.state.error = error.data?.message || error.message || _t("Unable to load the workspace.");
                this.notification.add(this.state.error, {type: "danger"});
            }
        }
    }
    debounce(key, callback) {
        clearTimeout(this.timers[key]);
        this.timers[key] = setTimeout(() => this.alive && this.run(callback), 280);
    }
    fmt(value) { return Number(value || 0).toLocaleString(undefined, {maximumFractionDigits: 2}); }
    label(stage) { return STAGES[stage] || stage || "—"; }
    stageStyle(stage) {
        return ["complete", "done", "paid", "won"].includes(stage) ? "good" :
            ["cancelled", "cancel", "lost", "closed_short"].includes(stage) ? "bad" : "pending";
    }
    barStyle(row) { return `width:${row.width}%;`; }
    stageBar(stage) {
        return `width:${Math.max(2, stage.count / (this.state.data.stats.queries || 1) * 100)}%;`;
    }
    get stageOptions() {
        return ["checking", "quotation", "pre_order", "to_deliver", "partial", "to_invoice", "complete", "closed_short", "cancelled"];
    }
    async load() {
        const serial = ++this.serial.overview;
        this.state.loading = true;
        try {
            const data = await this.rpc("overview", [{...this.state.filters}, this.state.tab, this.state.page, this.state.groupBy]);
            if (this.alive && serial === this.serial.overview) this.state.data = data;
        } finally {
            if (this.alive && serial === this.serial.overview) this.state.loading = false;
        }
    }
    async refresh() {
        await this.run(async () => {
            await Promise.all([this.load(), this.state.detail ? this.openQuery(this.state.detail.id) : Promise.resolve()]);
        });
    }
    changeFilter(name, ev) {
        this.state.filters[name] = ev.target.value;
        this.state.page = 1;
        if (name === "search") {
            ++this.serial.overview;
            this.debounce("overview", () => this.load());
        } else this.run(() => this.load());
    }
    setStage(stage) {
        this.state.filters.stage = this.state.filters.stage === stage ? "" : stage;
        this.state.tab = "queries";
        this.state.page = 1;
        this.run(() => this.load());
    }
    selectTab(tab) { this.state.tab = tab; this.state.page = 1; this.state.groupBy = ""; this.run(() => this.load()); }
    changeGrouping(ev) { this.state.groupBy = ev.target.value; this.run(() => this.load()); }
    changePage(delta) { this.state.page += delta; this.run(() => this.load()); }
    openQuickQuote() {
        this.action.doAction("dotbd_metal_trade.action_metal_quick_quote");
    }
    async openQuery(id) {
        const serial = ++this.serial.detail;
        this.state.detailLoading = true;
        this.state.confirmation = "";
        try {
            const detail = await this.rpc("query_detail", [id]);
            if (this.alive && serial === this.serial.detail) this.state.detail = detail;
        } finally { if (this.alive && serial === this.serial.detail) this.state.detailLoading = false; }
    }
    openRow(row) {
        if (this.state.tab === "queries" || row.query_id) {
            this.run(() => this.openQuery(this.state.tab === "queries" ? row.id : row.query_id));
        } else this.openDocument(this.state.tab === "requests" ? "metal.demand.request" : "metal.demand.shortage", row.id);
    }
    closeDetail() { ++this.serial.detail; this.state.detail = null; this.state.detailLoading = false; this.state.confirmation = ""; }
    async decide(decision) {
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            await this.run(async () => {
                this.state.detail = await this.rpc("apply_decision", [this.state.detail.id, decision]);
                this.state.confirmation = "";
                this.notification.add(_t("Query updated. Linked documents and shortages are shown below."), {type: "success"});
                await this.load();
            });
        } finally { this.state.busy = false; }
    }
    async openDocument(model, id) {
        await this.action.doAction({type: "ir.actions.act_window", res_model: model, res_id: id,
            views: [[false, "form"]], target: "new"}, {onClose: () => this.refresh()});
    }
    async exportPdf(queryId = false) {
        await this.run(async () => this.action.doAction(await this.rpc("export_queries", [{...this.state.filters}, queryId])));
    }
}
registry.category("actions").add("metal_trade_workspace", MetalWorkspace);
