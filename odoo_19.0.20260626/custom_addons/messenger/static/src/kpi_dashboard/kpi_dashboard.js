import { Component, onMounted, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const { DateTime } = luxon;

const COLORS = {
    incoming: "#4c7ce0",
    odoo: "#26a269",
    meta: "#e0a33a",
    facebook: "#1877f2",
    instagram: "#d62976",
};

const PRESETS = [
    { id: "7", label: _t("Last 7 days"), days: 7 },
    { id: "30", label: _t("Last 30 days"), days: 30 },
    { id: "90", label: _t("Last 90 days"), days: 90 },
    { id: "month", label: _t("This month") },
    { id: "custom", label: _t("Custom") },
];

export class MessengerKpiDashboard extends Component {
    static template = "messenger.KpiDashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.presets = PRESETS;
        this.trendRef = useRef("trend");
        this.hoursRef = useRef("hours");
        this.platformRef = useRef("platform");
        this.charts = [];
        const today = DateTime.local();
        this.state = useState({
            preset: "30",
            dateFrom: today.minus({ days: 29 }).toISODate(),
            dateTo: today.toISODate(),
            pageId: "",
            platform: "",
            data: null,
            loading: true,
        });
        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
            await this.load();
        });
        onMounted(() => this.renderCharts());
        onWillUnmount(() => this.destroyCharts());
    }

    async load() {
        this.state.loading = true;
        this.state.data = await this.orm.call("messenger.dashboard", "get_kpi_data", [], {
            date_from: this.state.dateFrom,
            date_to: this.state.dateTo,
            page_id: this.state.pageId ? parseInt(this.state.pageId) : false,
            platform: this.state.platform || false,
        });
        this.state.loading = false;
    }

    async refresh() {
        await this.load();
        this.renderCharts();
    }

    // ---------------------------------------------------------------- filters

    onPreset(ev) {
        const preset = PRESETS.find((p) => p.id === ev.target.value);
        this.state.preset = preset.id;
        const today = DateTime.local();
        if (preset.days) {
            this.state.dateFrom = today.minus({ days: preset.days - 1 }).toISODate();
            this.state.dateTo = today.toISODate();
        } else if (preset.id === "month") {
            this.state.dateFrom = today.startOf("month").toISODate();
            this.state.dateTo = today.toISODate();
        }
        if (preset.id !== "custom") {
            this.refresh();
        }
    }

    onDate(field, ev) {
        this.state[field] = ev.target.value;
        this.state.preset = "custom";
        if (this.state.dateFrom && this.state.dateTo) {
            this.refresh();
        }
    }

    onFilter(field, ev) {
        this.state[field] = ev.target.value;
        this.refresh();
    }

    // -------------------------------------------------------------- formatting

    get kpis() {
        return this.state.data.kpis;
    }

    get periodLabel() {
        const fmt = (d) => DateTime.fromISO(d).toLocaleString(DateTime.DATE_MED);
        const { date_from, date_to } = this.state.data.period;
        return `${fmt(date_from)} – ${fmt(date_to)}`;
    }

    formatMinutes(minutes) {
        if (minutes === null || minutes === undefined) {
            return "—";
        }
        if (minutes < 1) {
            return `${Math.round(minutes * 60)}s`;
        }
        if (minutes < 60) {
            return `${Math.round(minutes)} min`;
        }
        const hours = Math.floor(minutes / 60);
        const rest = Math.round(minutes % 60);
        return rest ? `${hours} h ${rest} min` : `${hours} h`;
    }

    formatPercent(value) {
        return value === null || value === undefined ? "—" : `${value}%`;
    }

    get queueAlert() {
        const q = this.state.data.queue;
        return q.retry + q.failed;
    }

    // --------------------------------------------------------------- drilldown

    openMessages(domainKey, name, extra = []) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: "messenger.message",
            views: [[false, "list"], [false, "form"]],
            domain: [...this.state.data.domains[domainKey], ...extra],
            target: "current",
        });
    }

    openContacts(domain, name) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: "messenger.sender",
            views: [[false, "list"], [false, "form"]],
            domain,
            target: "current",
        });
    }

    openUnanswered() {
        this.openContacts([["id", "in", this.kpis.unanswered_sender_ids]], _t("Waiting for a reply"));
    }

    openConversations(filter) {
        this.action.doAction("messenger.action_messenger_conversations", {
            additionalContext: { search_default_open: 0, [`search_default_${filter}`]: 1 },
        });
    }

    openQueue(states) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Message Queue"),
            res_model: "messenger.queue",
            views: [[false, "list"], [false, "form"]],
            domain: [["state", "in", states]],
            target: "current",
        });
    }

    openAgent(agent) {
        this.openMessages("agent", _t("Replies by %s", agent.name), [["create_uid", "=", agent.user_id]]);
    }

    // ------------------------------------------------------------------ charts

    destroyCharts() {
        for (const chart of this.charts) {
            chart.destroy();
        }
        this.charts = [];
    }

    renderCharts() {
        this.destroyCharts();
        const data = this.state.data;
        if (!data || !this.trendRef.el) {
            return;
        }
        const labels = data.daily.map((d) => DateTime.fromISO(d.date).toFormat("dd LLL"));
        const common = {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { position: "bottom", labels: { boxWidth: 12 } } },
        };
        this.charts.push(
            new Chart(this.trendRef.el, {
                type: "bar",
                data: {
                    labels,
                    datasets: [
                        { label: _t("Customer messages"), data: data.daily.map((d) => d.incoming), backgroundColor: COLORS.incoming },
                        { label: _t("Replies from Odoo"), data: data.daily.map((d) => d.odoo_replies), backgroundColor: COLORS.odoo },
                        { label: _t("Meta inbox & auto-replies"), data: data.daily.map((d) => d.meta_replies), backgroundColor: COLORS.meta },
                    ],
                },
                options: {
                    ...common,
                    scales: { x: { stacked: false, grid: { display: false } }, y: { beginAtZero: true, ticks: { precision: 0 } } },
                },
            })
        );
        this.charts.push(
            new Chart(this.hoursRef.el, {
                type: "bar",
                data: {
                    labels: [...Array(24).keys()].map((h) => `${String(h).padStart(2, "0")}:00`),
                    datasets: [{ label: _t("Customer messages"), data: data.hours, backgroundColor: COLORS.incoming }],
                },
                options: {
                    ...common,
                    plugins: { legend: { display: false } },
                    scales: { x: { grid: { display: false } }, y: { beginAtZero: true, ticks: { precision: 0 } } },
                },
            })
        );
        const platformTotal = data.platforms.facebook + data.platforms.instagram;
        this.charts.push(
            new Chart(this.platformRef.el, {
                type: "doughnut",
                data: {
                    labels: [_t("Facebook Messenger"), _t("Instagram Direct")],
                    datasets: [{
                        data: platformTotal ? [data.platforms.facebook, data.platforms.instagram] : [1, 1],
                        backgroundColor: platformTotal ? [COLORS.facebook, COLORS.instagram] : ["#d0d4da", "#e4e7eb"],
                    }],
                },
                options: { ...common, cutout: "65%", plugins: { ...common.plugins, tooltip: { enabled: !!platformTotal } } },
            })
        );
    }
}

registry.category("actions").add("messenger_kpi_dashboard", MessengerKpiDashboard);
