/** Call-center KPIs for VoIP administrators. */
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

function normalizeDashboardData(data) {
    if (!data || typeof data !== "object") {
        throw new Error(_t("The server returned no call analytics data."));
    }
    return {
        ...data,
        agents: Array.isArray(data.agents) ? data.agents : [],
        call_volume: Array.isArray(data.call_volume) ? data.call_volume : [],
        recent_calls: Array.isArray(data.recent_calls) ? data.recent_calls : [],
        recent_sms: Array.isArray(data.recent_sms) ? data.recent_sms : [],
        recent_recordings: Array.isArray(data.recent_recordings) ? data.recent_recordings : [],
        recent_verifications: Array.isArray(data.recent_verifications) ? data.recent_verifications : [],
        recent_ai_calls: Array.isArray(data.recent_ai_calls) ? data.recent_ai_calls : [],
        voice_campaigns: data.voice_campaigns || { total: 0, scheduled: 0, running: 0, completed: 0, answered: 0, heard_5: 0, heard_10: 0, failed: 0, recent: [] },
        ai_provider_usage: Array.isArray(data.ai_provider_usage) ? data.ai_provider_usage : [],
        ai_model_usage: Array.isArray(data.ai_model_usage) ? data.ai_model_usage : [],
        ai_job_usage: Array.isArray(data.ai_job_usage) ? data.ai_job_usage : [],
        ai_warnings: Array.isArray(data.ai_warnings) ? data.ai_warnings : [],
        call_costing: data.call_costing || {
            enabled: false, currency: "", currency_symbol: "", calls: 0,
            confirmed_amount: 0, estimated_amount: 0, unrated_calls: 0,
            by_provider: [], by_route: [], recent: [], bundles: [], date_from: "", date_to: "",
        },
    };
}

export class DotbdVoipDashboard extends Component {
    static template = "dotbd_voip.CallDashboard";
    // Owl renders the template as soon as the action component is mounted.
    // Keep render state available before setup/onWillStart are invoked.
    state = useState({ loading: true, error: false, data: false, periodDays: 30, costDateFrom: "", costDateTo: "", tab: "overview" });

    get tabs() {
        const tabs = [
            { id: "overview", label: _t("Overview") },
            { id: "calls", label: _t("Calls & SMS") },
            { id: "automation", label: _t("Automation") },
            { id: "ai", label: _t("AI usage") },
        ];
        if (this.state.data?.call_costing?.enabled) {
            tabs.push({ id: "costing", label: _t("Costing") });
        }
        return tabs;
    }

    setTab(tab) {
        this.state.tab = tab;
    }

    fmt(value) {
        return (Number(value) || 0).toLocaleString();
    }

    get missedRate() {
        const data = this.state.data || {};
        return data.total_calls ? Math.round((data.missed_calls / data.total_calls) * 100) : 0;
    }

    get answerRate() {
        return this.state.data?.total_calls ? 100 - this.missedRate : 0;
    }

    get totalAiTokens() {
        return (this.state.data?.ai_job_usage || []).reduce((sum, row) => sum + (row.total_tokens || 0), 0);
    }

    get totalAiRequests() {
        return (this.state.data?.ai_job_usage || []).reduce((sum, row) => sum + (row.requests || 0), 0);
    }

    get maxJobTokens() {
        return Math.max(1, ...(this.state.data?.ai_job_usage || []).map((row) => row.total_tokens || 0));
    }

    get maxAgentCount() {
        return Math.max(1, ...(this.state.data?.agents || []).map((row) => row.count || 0));
    }

    stateBadge(key) {
        const map = {
            missed: "text-bg-danger", failed: "text-bg-danger", cancel: "text-bg-secondary",
            terminated: "text-bg-success", completed: "text-bg-success", done: "text-bg-success",
            ongoing: "text-bg-info", sent: "text-bg-info", running: "text-bg-info",
            queued: "text-bg-warning", ready: "text-bg-warning",
        };
        return "badge " + (map[key] || "text-bg-light border");
    }

    get maxCallVolume() {
        return Math.max(1, ...(this.state.data?.call_volume || []).map((bucket) => bucket.count || 0));
    }

    callVolumeHeight(count) {
        return Math.max(count ? 8 : 2, (count / this.maxCallVolume) * 100);
    }

    get maxAiModelTokens() {
        return Math.max(1, ...this.aiModelTokenRows.map((row) => row.total_tokens || 0));
    }

    get aiModelTokenRows() {
        return (this.state.data?.ai_model_usage || []).filter((row) => row.total_tokens > 0);
    }

    aiModelUsageWidth(tokens) {
        return Math.max(tokens ? 2 : 0, (tokens / this.maxAiModelTokens) * 100);
    }

    providerUsagePercent(provider) {
        if (!provider.usage_limit) {
            return 0;
        }
        return Math.min(100, Math.round((provider.usage_value / provider.usage_limit) * 100));
    }

    formatCost(amount) {
        const costing = this.state.data?.call_costing || {};
        return new Intl.NumberFormat(undefined, {
            style: "currency",
            currency: costing.currency || "BDT",
            maximumFractionDigits: 2,
        }).format(amount || 0);
    }

    formatMinutes(seconds) {
        return (Math.max(0, Number(seconds) || 0) / 60).toLocaleString(undefined, {
            maximumFractionDigits: 1,
        });
    }

    async setCostDate(event) {
        this.state[event.target.name === "cost_date_from" ? "costDateFrom" : "costDateTo"] = event.target.value;
    }

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        onWillStart(async () => {
            try {
                this.state.data = normalizeDashboardData(await this.orm.call(
                    "dotbd.voip.call", "get_call_dashboard_data", [this.state.periodDays, false, false]
                ));
                this.state.costDateFrom = this.state.data.call_costing.date_from || "";
                this.state.costDateTo = this.state.data.call_costing.date_to || "";
            } catch (error) {
                this.state.error = error.message || _t("Could not load call analytics.");
            } finally {
                this.state.loading = false;
            }
        });
    }

    async openCall(callId) {
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "dotbd.voip.call",
            res_id: callId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async openSms(id) {
        await this.action.doAction({ type: "ir.actions.act_window", res_model: "dotbd.voip.sms.log", res_id: id, views: [[false, "form"]], target: "current" });
    }

    async openRecording(id) {
        await this.action.doAction({ type: "ir.actions.act_window", res_model: "dotbd.voip.recording", res_id: id, views: [[false, "form"]], target: "current" });
    }

    async openVerification(id) {
        await this.action.doAction({ type: "ir.actions.act_window", res_model: "dotbd.voip.outbound.call", res_id: id, views: [[false, "form"]], target: "current" });
    }

    async openVoiceCampaign(id) {
        await this.action.doAction({ type: "ir.actions.act_window", res_model: "dotbd.voip.voice.campaign", res_id: id, views: [[false, "form"]], target: "current" });
    }

    async openVoiceCampaignReports() {
        await this.action.doAction("dotbd_voip.action_dotbd_voip_voice_campaign_report");
    }

    async fixQueue() {
        const action = await this.orm.call("dotbd.voip.outbound.call", "action_fix_stuck_queue", [[]]);
        if (action?.params?.message) {
            this.notification.add(action.params.message, { type: action.params.type || "success" });
        }
        await this.refresh();
    }

    async refresh() {
        this.state.loading = true;
        this.state.error = false;
        try {
            this.state.data = normalizeDashboardData(await this.orm.call(
                "dotbd.voip.call", "get_call_dashboard_data", [
                    this.state.periodDays,
                    this.state.costDateFrom || false,
                    this.state.costDateTo || false,
                ]
            ));
        } catch (error) {
            this.state.error = error.message || _t("Could not load call analytics.");
        } finally {
            this.state.loading = false;
        }
    }

    async setPeriod(event) {
        this.state.periodDays = Number(event.target.value) || 30;
        await this.refresh();
    }
}

registry.category("actions").add("dotbd_voip.CallDashboard", DotbdVoipDashboard);
