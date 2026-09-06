/** @odoo-module **/

import { Component, proxy, onWillStart, onMounted, onPatched } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { loadJS } from "@web/core/assets";
import { useRef } from "@web/owl2/utils";

class PharmaDashboard extends Component {
    static template = "dbsl_pharma_product_proposal.PharmaDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({
            data: null,
            loading: true,
            dateFilter: 'all',
            activeTab: 'overview',
        });

        // Chart refs
        this.workflowChartRef = useRef("workflowChart");
        this.typeChartRef = useRef("typeChart");
        this.trendChartRef = useRef("trendChart");
        this.therapeuticChartRef = useRef("therapeuticChart");

        this._chartInstances = {};

        onWillStart(async () => {
            await loadJS("/web/static/lib/Chart/Chart.js");
            await this._loadData();
        });

        onMounted(() => {
            this._renderCharts();
        });

        onPatched(() => {
            this._renderCharts();
        });
    }

    async _loadData() {
        this.state.loading = true;
        try {
            const data = await this.orm.call(
                "pharma.dashboard",
                "get_dashboard_data",
                [this.state.dateFilter],
            );
            this.state.data = data;
        } catch (e) {
            console.error("Dashboard data error:", e);
        }
        this.state.loading = false;
    }

    async onDateFilterChange(ev) {
        this.state.dateFilter = ev.target.value;
        await this._loadData();
        this._renderCharts();
    }

    async onRefresh() {
        await this._loadData();
        this._renderCharts();
    }

    setTab(tab) {
        this.state.activeTab = tab;
    }

    // ── Navigation Helpers ─────────────────────────────────────────

    openProposals(domain = []) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Proposals",
            res_model: "pharma.product.proposal",
            views: [[false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }

    onKpiClick(type) {
        const domainMap = {
            total: [],
            approved: [["is_approved", "=", true]],
            in_progress: [["is_approved", "=", false], ["stage_id.is_cancelled", "=", false]],
            cancelled: [["stage_id.is_cancelled", "=", true]],
            workflows: null,
            countries: null,
        };
        if (type === "workflows") {
            this.action.doAction({
                type: "ir.actions.act_window",
                name: "Workflows",
                res_model: "pharma.proposal.workflow",
                views: [[false, "list"], [false, "form"]],
                target: "current",
            });
            return;
        }
        if (type === "countries") {
            this.action.doAction({
                type: "ir.actions.act_window",
                name: "Country Standards",
                res_model: "pharma.country.standard",
                views: [[false, "list"], [false, "form"]],
                target: "current",
            });
            return;
        }
        this.openProposals(domainMap[type] || []);
    }

    onStageClick(stageId) {
        this.openProposals([["stage_id", "=", stageId]]);
    }

    onWorkflowClick(workflowId) {
        this.openProposals([["workflow_id", "=", workflowId]]);
    }

    onProposalClick(proposalId) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Proposal",
            res_model: "pharma.product.proposal",
            views: [[false, "form"]],
            res_id: proposalId,
            target: "current",
        });
    }

    // ── Action Type Utils ──────────────────────────────────────────

    getActionIcon(actionType) {
        const icons = {
            advance: "fa-arrow-right",
            reject: "fa-undo",
            cancel: "fa-times-circle",
            reset: "fa-refresh",
        };
        return icons[actionType] || "fa-circle";
    }

    getActionColor(actionType) {
        const colors = {
            advance: "#10b981",
            reject: "#f59e0b",
            cancel: "#ef4444",
            reset: "#6366f1",
        };
        return colors[actionType] || "#64748b";
    }

    getActionLabel(actionType) {
        const labels = {
            advance: "Advanced",
            reject: "Sent Back",
            cancel: "Cancelled",
            reset: "Reset",
        };
        return labels[actionType] || actionType;
    }

    getDeadlineIcon(status) {
        const icons = {
            overdue: "fa-exclamation-circle",
            critical: "fa-exclamation-triangle",
            warning: "fa-clock-o",
            upcoming: "fa-calendar",
        };
        return icons[status] || "fa-calendar";
    }

    getDeadlineLabel(alert) {
        const d = alert.days_delta;
        if (d < 0) return `${Math.abs(d)} days overdue`;
        if (d === 0) return "Due today";
        if (d === 1) return "Due tomorrow";
        return `Due in ${d} days`;
    }

    // ── Chart Rendering ────────────────────────────────────────────

    _destroyChart(key) {
        if (this._chartInstances[key]) {
            this._chartInstances[key].destroy();
            delete this._chartInstances[key];
        }
    }

    _renderCharts() {
        if (!this.state.data || typeof window.Chart === "undefined") return;

        const palette = [
            "#6366f1", "#8b5cf6", "#ec4899", "#f43f5e",
            "#f97316", "#eab308", "#22c55e", "#14b8a6",
            "#06b6d4", "#3b82f6", "#a855f7", "#64748b",
        ];

        // Donut: by workflow
        this._renderDonut("workflowChart", this.workflowChartRef,
            this.state.data.by_workflow, palette);

        // Bar: by type
        this._renderBar("typeChart", this.typeChartRef,
            this.state.data.by_type, palette);

        // Line: monthly trend
        this._renderLine("trendChart", this.trendChartRef,
            this.state.data.monthly_trend);

        // Horizontal Bar: therapeutic areas
        this._renderHBar("therapeuticChart", this.therapeuticChartRef,
            this.state.data.therapeutic_areas, palette);
    }

    _renderDonut(key, ref, data, palette) {
        this._destroyChart(key);
        const el = ref.el;
        if (!el || !data || !data.length) return;
        const ctx = el.getContext("2d");
        this._chartInstances[key] = new Chart(ctx, {
            type: "doughnut",
            data: {
                labels: data.map((d) => d.label),
                datasets: [{
                    data: data.map((d) => d.count),
                    backgroundColor: palette.slice(0, data.length),
                    borderWidth: 0,
                    hoverOffset: 8,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "65%",
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { color: "#94a3b8", padding: 12, font: { size: 11 } },
                    },
                },
            },
        });
    }

    _renderBar(key, ref, data, palette) {
        this._destroyChart(key);
        const el = ref.el;
        if (!el || !data || !data.length) return;
        const ctx = el.getContext("2d");
        this._chartInstances[key] = new Chart(ctx, {
            type: "bar",
            data: {
                labels: data.map((d) => d.label),
                datasets: [{
                    data: data.map((d) => d.count),
                    backgroundColor: palette.slice(0, data.length),
                    borderRadius: 6,
                    barThickness: 32,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    x: { grid: { display: false }, ticks: { color: "#94a3b8", font: { size: 10 } } },
                    y: { grid: { color: "rgba(148,163,184,0.1)" }, ticks: { color: "#94a3b8", stepSize: 1 } },
                },
            },
        });
    }

    _renderLine(key, ref, data) {
        this._destroyChart(key);
        const el = ref.el;
        if (!el || !data || !data.length) return;
        const ctx = el.getContext("2d");

        const gradient = ctx.createLinearGradient(0, 0, 0, 200);
        gradient.addColorStop(0, "rgba(99,102,241,0.25)");
        gradient.addColorStop(1, "rgba(99,102,241,0)");

        this._chartInstances[key] = new Chart(ctx, {
            type: "line",
            data: {
                labels: data.map((d) => d.month),
                datasets: [{
                    data: data.map((d) => d.count),
                    borderColor: "#6366f1",
                    backgroundColor: gradient,
                    fill: true,
                    tension: 0.4,
                    pointRadius: 4,
                    pointBackgroundColor: "#6366f1",
                    pointBorderColor: "#fff",
                    pointBorderWidth: 2,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    x: { grid: { display: false }, ticks: { color: "#94a3b8", font: { size: 10 } } },
                    y: { grid: { color: "rgba(148,163,184,0.1)" }, ticks: { color: "#94a3b8", stepSize: 1 }, beginAtZero: true },
                },
            },
        });
    }

    _renderHBar(key, ref, data, palette) {
        this._destroyChart(key);
        const el = ref.el;
        if (!el || !data || !data.length) return;
        const ctx = el.getContext("2d");
        this._chartInstances[key] = new Chart(ctx, {
            type: "bar",
            data: {
                labels: data.map((d) => d.label),
                datasets: [{
                    data: data.map((d) => d.count),
                    backgroundColor: palette.slice(0, data.length),
                    borderRadius: 6,
                    barThickness: 20,
                }],
            },
            options: {
                indexAxis: "y",
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    x: { grid: { color: "rgba(148,163,184,0.1)" }, ticks: { color: "#94a3b8", stepSize: 1 } },
                    y: { grid: { display: false }, ticks: { color: "#94a3b8", font: { size: 11 } } },
                },
            },
        });
    }
}

registry.category("actions").add("pharma_dashboard", PharmaDashboard);
