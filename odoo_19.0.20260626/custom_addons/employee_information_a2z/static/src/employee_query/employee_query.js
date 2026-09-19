/** @odoo-module **/
/**
 * Employee Query — search one agent by agent ID, mobile, email or name and
 * see their balance, commissions, sales, installment collection, team and
 * trends on one page. All figures come from a single server call
 * (a2z.employee.query.get_employee_summary), so the page never shows a mix
 * of old and new numbers while loading.
 */
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { loadJS } from "@web/core/assets";
import { formatMonetary } from "@web/views/fields/formatters";
import { useSetupAction } from "@web/search/action_hook";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Component, useState, useRef, onWillStart, onPatched, onWillUnmount } from "@odoo/owl";

const MODEL = "a2z.employee.query";

export class EmployeeQuery extends Component {
    static template = "employee_information_a2z.EmployeeQuery";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.state = useState({
            allowed: true,
            term: "",
            suggestions: [],
            open: false,
            active: -1,
            searching: false,
            loading: false,
            searched: false,
            summary: null,
            error: "",
            wd: { amount: "", journalId: false, purposeId: false, purposeNote: "", reference: "", note: "", busy: false },
            statement: { rows: [], total: 0, final: 0, difference: 0, loading: false },
        });
        this.inputRef = useRef("search");
        this.trendRef = useRef("trendChart");
        this.salesRef = useRef("salesChart");
        this.mixRef = useRef("mixChart");
        this.purposeMixRef = useRef("purposeMixChart");
        this.purposeTrendRef = useRef("purposeTrendChart");
        this.charts = [];
        this.chartsFor = null;
        this.debouncedSuggest = useDebounced(this.suggest.bind(this), 250);

        // Opening a smart button and coming back through the breadcrumb
        // re-creates this component. Hand the looked-up employee to the action
        // service so it comes back in props.state instead of a blank page.
        useSetupAction({
            getLocalState: () => ({
                employeeId: this.state.summary?.profile.id || false,
                term: this.state.term,
            }),
        });

        onWillStart(async () => {
            this.state.allowed = await this.orm.call(MODEL, "can_query", []);
            const restored = this.props.state || {};
            const preset = restored.employeeId || this.props.action?.context?.employee_id;
            if (restored.term) {
                this.state.term = restored.term;
            }
            if (this.state.allowed && preset) {
                await this.load(preset);
            }
        });
        onPatched(() => this.renderCharts());
        onWillUnmount(() => this.destroyCharts());
    }

    // ── search ───────────────────────────────────────────────────────
    onInput(ev) {
        this.state.term = ev.target.value;
        this.state.active = -1;
        if (this.state.term.trim().length >= 2) {
            this.debouncedSuggest();
        } else {
            this.state.suggestions = [];
            this.state.open = false;
        }
    }

    async suggest() {
        const term = this.state.term.trim();
        if (term.length < 2) {
            return [];
        }
        this.state.searching = true;
        try {
            const rows = await this.orm.call(MODEL, "search_employees", [term], { limit: 8 });
            if (term === this.state.term.trim()) {
                this.state.suggestions = rows;
                this.state.open = true;
            }
            return rows;
        } finally {
            this.state.searching = false;
        }
    }

    onKeydown(ev) {
        const n = this.state.suggestions.length;
        if (ev.key === "ArrowDown" && n) {
            ev.preventDefault();
            this.state.open = true;
            this.state.active = (this.state.active + 1) % n;
        } else if (ev.key === "ArrowUp" && n) {
            ev.preventDefault();
            this.state.active = (this.state.active - 1 + n) % n;
        } else if (ev.key === "Enter") {
            ev.preventDefault();
            this.submit();
        } else if (ev.key === "Escape") {
            this.state.open = false;
        }
    }

    onBlur() {
        // Let a click on a suggestion land before the list closes.
        setTimeout(() => (this.state.open = false), 180);
    }

    async submit() {
        const term = this.state.term.trim();
        if (this.state.active >= 0 && this.state.suggestions[this.state.active]) {
            return this.pick(this.state.suggestions[this.state.active]);
        }
        if (term.length < 2) {
            this.notification.add(_t("Type at least 2 characters: an agent ID, mobile number, email or name."), { type: "warning" });
            return;
        }
        const rows = await this.suggest();
        if (rows.length === 1) {
            return this.pick(rows[0]);
        }
        this.state.searched = true;
        this.state.open = rows.length > 0;
        if (!rows.length) {
            this.state.summary = null;
        }
    }

    async pick(card) {
        this.state.open = false;
        this.state.term = card.agent_code || card.name;
        await this.load(card.id);
    }

    async load(employeeId) {
        this.state.loading = true;
        this.state.error = "";
        this.state.searched = true;
        try {
            const summary = await this.orm.call(MODEL, "get_employee_summary", [employeeId]);
            if (!summary.found) {
                this.state.summary = null;
                this.state.error = _t("That employee no longer exists.");
            } else {
                this.state.summary = summary;
                Object.assign(this.state.wd, {
                    amount: "", reference: "", note: "", purposeNote: "", busy: false,
                    journalId: summary.withdraw.default_journal_id || false,
                    purposeId: summary.withdraw.default_purpose_id || false,
                });
                this.loadStatement();
            }
        } finally {
            this.state.loading = false;
        }
    }

    clear() {
        this.destroyCharts();
        Object.assign(this.state, { term: "", suggestions: [], open: false, active: -1, summary: null, searched: false, error: "" });
        this.inputRef.el?.focus();
    }

    // ── formatting ───────────────────────────────────────────────────
    money(value) {
        return formatMonetary(value || 0, { currencyId: this.state.summary?.currency_id });
    }
    compact(value) {
        const v = Math.abs(value || 0);
        const sign = value < 0 ? "-" : "";
        if (v >= 1e7) return `${sign}${(v / 1e7).toFixed(2)} Cr`;
        if (v >= 1e5) return `${sign}${(v / 1e5).toFixed(2)} Lac`;
        if (v >= 1e3) return `${sign}${(v / 1e3).toFixed(1)}K`;
        return `${sign}${Math.round(v)}`;
    }
    count(value) {
        return (value || 0).toLocaleString("en-IN");
    }
    initials(name) {
        return (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
    }
    get collectedWidth() {
        return `width:${Math.max(0, Math.min(100, this.state.summary?.installment.collected_pct || 0))}%`;
    }

    // ── navigation ───────────────────────────────────────────────────
    openRecord(model, resId, name) {
        if (!resId) return;
        this.action.doAction({ type: "ir.actions.act_window", name, res_model: model, res_id: resId, views: [[false, "form"]], target: "current" });
    }
    openList(model, domain, name) {
        this.action.doAction({ type: "ir.actions.act_window", name, res_model: model, domain, views: [[false, "list"], [false, "form"]], target: "current" });
    }
    openEmployee() {
        const p = this.state.summary.profile;
        this.openRecord("hr.employee", p.id, p.name);
    }
    openContact() {
        const p = this.state.summary.profile;
        this.openRecord("res.partner", p.contact_id, p.contact_name);
    }
    openCommissions() {
        const p = this.state.summary.profile;
        this.openList("commission.record", [["employee_id", "=", p.id]], _t("Commissions — %s", p.name));
    }
    // Plans and customers under this employee's reference: the record ids
    // are resolved server-side (a senior agent can have thousands).
    async openReferred(kind) {
        const p = this.state.summary.profile;
        const action = await this.orm.call(MODEL, "action_open_referred", [p.id, kind]);
        if (action) {
            await this.action.doAction(action);
        }
    }
    openInvestments() {
        return this.openReferred("investment");
    }
    openPlans() {
        return this.openReferred("plan");
    }
    openCustomers() {
        return this.openReferred("customer");
    }
    openWithdrawals() {
        const p = this.state.summary.profile;
        this.openList("commission.withdrawal", [["employee_id", "=", p.id]], _t("Withdrawals — %s", p.name));
    }
    async openPurposeWithdrawals(purposeId) {
        const p = this.state.summary.profile;
        const action = await this.orm.call(MODEL, "action_open_withdrawals", [p.id], {
            purpose_id: purposeId || false,
        });
        if (action) {
            await this.action.doAction(action);
        }
    }
    async printWithdrawHistory() {
        const p = this.state.summary.profile;
        const action = await this.orm.call(MODEL, "print_withdrawal_history", [p.id]);
        if (action) {
            await this.action.doAction(action);
        }
    }
    openWithdraw() {
        const panel = document.getElementById("eq_withdraw_panel");
        panel?.scrollIntoView({ behavior: "smooth", block: "start" });
        setTimeout(() => document.getElementById("eq_wd_amount")?.focus(), 350);
    }
    openWithdrawalForm(id) {
        this.openRecord("commission.withdrawal", id, _t("Withdrawal"));
    }

    // ── withdraw: Draft -> Confirm ───────────────────────────────────
    ask(title, body, confirmLabel) {
        return new Promise((resolve) => {
            this.dialog.add(ConfirmationDialog, {
                title, body, confirmLabel,
                confirm: () => resolve(true),
                cancel: () => resolve(false),
            }, { onClose: () => resolve(false) });
        });
    }
    get selectedPurpose() {
        const list = this.state.summary?.withdraw.purposes || [];
        return list.find((p) => p.id === Number(this.state.wd.purposeId)) || null;
    }
    setMax() {
        const after = this.state.summary?.balance.available_after_drafts || 0;
        this.state.wd.amount = after > 0 ? String(after) : "";
    }
    async submitWithdraw(confirm) {
        const s = this.state.summary;
        const wd = this.state.wd;
        const amount = parseFloat(String(wd.amount).replace(/,/g, ""));
        if (!(amount > 0)) {
            this.notification.add(_t("Enter the amount to withdraw."), { type: "warning" });
            return;
        }
        const purpose = this.selectedPurpose;
        if (purpose && purpose.requires_note && !String(wd.purposeNote).trim()) {
            this.notification.add(
                _t('Write the reason for "%s" — it is kept with the withdrawal.', purpose.name),
                { type: "warning" }
            );
            document.getElementById("eq_wd_purpose_note")?.focus();
            return;
        }
        if (confirm) {
            const journal = s.withdraw.journals.find((j) => j.id === Number(wd.journalId));
            const ok = await this.ask(
                _t("Confirm withdrawal"),
                _t("Pay %s to %s from %s, for %s? The commissions are allocated, the bill is posted to the employee and the payment is recorded. This cannot be undone from here.",
                   this.money(amount), s.profile.name, journal ? journal.name : _t("the default cash journal"),
                   purpose ? purpose.name : _t("the default purpose")),
                _t("Confirm")
            );
            if (!ok) return;
        }
        wd.busy = true;
        try {
            const res = await this.orm.call(MODEL, "create_withdrawal", [s.profile.id, amount], {
                journal_id: wd.journalId ? Number(wd.journalId) : false,
                purpose_id: wd.purposeId ? Number(wd.purposeId) : false,
                purpose_note: wd.purposeNote,
                reference: wd.reference, note: wd.note, confirm,
            });
            this.notification.add(
                confirm ? _t("%s confirmed — bill %s posted and paid from %s.", res.name, res.bill, res.journal)
                        : _t("%s saved as draft. The balance is not reduced until it is confirmed.", res.name),
                { type: "success" }
            );
            await this.load(s.profile.id);
        } finally {
            wd.busy = false;
        }
    }
    async confirmDraft(draft) {
        const s = this.state.summary;
        const ok = await this.ask(
            _t("Confirm withdrawal"),
            _t("Confirm %s for %s? The bill is posted and the payment is recorded from %s.",
               draft.name, this.money(draft.amount), draft.journal || _t("the default cash journal")),
            _t("Confirm")
        );
        if (!ok) return;
        this.state.wd.busy = true;
        try {
            const res = await this.orm.call(MODEL, "confirm_withdrawal", [draft.id]);
            this.notification.add(_t("%s confirmed — bill %s posted and paid from %s.", res.name, res.bill, res.journal), { type: "success" });
            await this.load(s.profile.id);
        } finally {
            this.state.wd.busy = false;
        }
    }
    async discardDraft(draft) {
        const s = this.state.summary;
        const ok = await this.ask(_t("Discard draft"), _t("Discard %s (%s)?", draft.name, this.money(draft.amount)), _t("Discard"));
        if (!ok) return;
        await this.orm.call(MODEL, "discard_withdrawal", [draft.id]);
        this.notification.add(_t("%s discarded.", draft.name), { type: "info" });
        await this.load(s.profile.id);
    }

    // ── statement ────────────────────────────────────────────────────
    async loadStatement(append = false) {
        const s = this.state.summary;
        if (!s) return;
        const st = this.state.statement;
        st.loading = true;
        try {
            const res = await this.orm.call(MODEL, "get_statement", [s.profile.id], {
                limit: 40, offset: append ? st.rows.length : 0,
            });
            if (this.state.summary !== s) return;
            st.rows = append ? [...st.rows, ...res.rows] : res.rows;
            Object.assign(st, { total: res.total, final: res.final_balance, difference: res.difference });
        } finally {
            st.loading = false;
        }
    }
    async openPerson(card) {
        this.state.term = card.agent_code || card.name;
        await this.load(card.id);
        document.querySelector(".o_a2z_eq")?.scrollTo({ top: 0, behavior: "smooth" });
    }

    // ── charts ───────────────────────────────────────────────────────
    destroyCharts() {
        for (const chart of this.charts) {
            chart.destroy();
        }
        this.charts = [];
        this.chartsFor = null;
    }

    async renderCharts() {
        const summary = this.state.summary;
        if (!summary || this.state.loading || !this.trendRef.el) {
            return;
        }
        if (this.chartsFor === summary) {
            return;
        }
        this.destroyCharts();
        this.chartsFor = summary;
        await loadJS("/web/static/lib/Chart/Chart.js");
        if (this.chartsFor !== summary || !this.trendRef.el) {
            return;
        }
        const css = getComputedStyle(this.trendRef.el);
        const token = (name, fallback) => css.getPropertyValue(name).trim() || fallback;
        const ink = token("--eq-muted", "#667085");
        const grid = token("--eq-grid", "rgba(16,24,40,.06)");
        const green = token("--eq-green", "#12805c");
        const amber = token("--eq-amber", "#c2780a");
        const blue = token("--eq-blue", "#2f5bd8");
        const violet = token("--eq-violet", "#6d4fd6");
        const c = summary.charts;
        const axis = {
            x: { grid: { display: false }, ticks: { color: ink, font: { size: 11 } } },
            y: { beginAtZero: true, grid: { color: grid }, border: { display: false },
                 ticks: { color: ink, font: { size: 11 }, callback: (v) => this.compact(v) } },
        };
        const tooltip = { callbacks: { label: (ctx) => ` ${ctx.dataset.label}: ${this.money(ctx.parsed.y ?? ctx.parsed)}` } };
        const legend = { position: "bottom", labels: { color: ink, usePointStyle: true, boxWidth: 8, font: { size: 11 } } };
        const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const animation = reduce ? false : { duration: 450 };

        this.charts.push(new Chart(this.trendRef.el, {
            type: "line",
            data: { labels: c.labels, datasets: [
                { label: _t("Earned (approved + paid)"), data: c.commission_earned, borderColor: green,
                  backgroundColor: green + "22", fill: true, tension: 0.35, pointRadius: 2.5, borderWidth: 2 },
                { label: _t("Pending"), data: c.commission_pending, borderColor: amber,
                  backgroundColor: "transparent", borderDash: [5, 4], tension: 0.35, pointRadius: 2, borderWidth: 2 },
            ] },
            options: { responsive: true, maintainAspectRatio: false, animation, scales: axis,
                       plugins: { legend, tooltip }, interaction: { mode: "index", intersect: false } },
        }));
        this.charts.push(new Chart(this.salesRef.el, {
            type: "bar",
            data: { labels: c.labels, datasets: [
                { label: _t("Investments"), data: c.sales_investment, backgroundColor: blue, borderRadius: 4, maxBarThickness: 18 },
                { label: _t("Installment plans"), data: c.sales_installment, backgroundColor: violet, borderRadius: 4, maxBarThickness: 18 },
            ] },
            options: { responsive: true, maintainAspectRatio: false, animation,
                       scales: { x: { ...axis.x, stacked: true }, y: { ...axis.y, stacked: true } },
                       plugins: { legend, tooltip }, interaction: { mode: "index", intersect: false } },
        }));
        // ── withdrawals by purpose: share, and the last 12 months ──
        const palette12 = [green, blue, violet, amber, token("--eq-teal", "#0f8a8a"),
                           token("--eq-rose", "#c23b64"), ink];
        if (this.purposeMixRef.el && c.withdraw_purpose_mix.length) {
            this.charts.push(new Chart(this.purposeMixRef.el, {
                type: "doughnut",
                data: { labels: c.withdraw_purpose_mix.map((m) => m.label),
                        datasets: [{ data: c.withdraw_purpose_mix.map((m) => m.amount),
                                     backgroundColor: c.withdraw_purpose_mix.map((_, i) => palette12[i % palette12.length]),
                                     borderWidth: 0, hoverOffset: 6 }] },
                options: { responsive: true, maintainAspectRatio: false, animation, cutout: "66%",
                           plugins: { legend: { ...legend, position: "right" },
                                      tooltip: { callbacks: { label: (ctx) => ` ${ctx.label}: ${this.money(ctx.parsed)}` } } } },
            }));
        }
        if (this.purposeTrendRef.el && c.withdraw_purpose_months.length) {
            this.charts.push(new Chart(this.purposeTrendRef.el, {
                type: "bar",
                data: { labels: c.labels, datasets: c.withdraw_purpose_months.map((d, i) => ({
                    label: d.label, data: d.data, backgroundColor: palette12[i % palette12.length],
                    borderRadius: 4, maxBarThickness: 18,
                })) },
                options: { responsive: true, maintainAspectRatio: false, animation,
                           scales: { x: { ...axis.x, stacked: true }, y: { ...axis.y, stacked: true } },
                           plugins: { legend, tooltip }, interaction: { mode: "index", intersect: false } },
            }));
        }
        if (this.mixRef.el && c.commission_mix.length) {
            const palette = [green, blue, violet, amber, token("--eq-teal", "#0f8a8a"), token("--eq-rose", "#c23b64"), ink];
            this.charts.push(new Chart(this.mixRef.el, {
                type: "doughnut",
                data: { labels: c.commission_mix.map((m) => m.label),
                        datasets: [{ data: c.commission_mix.map((m) => m.amount),
                                     backgroundColor: c.commission_mix.map((_, i) => palette[i % palette.length]),
                                     borderWidth: 0, hoverOffset: 6 }] },
                options: { responsive: true, maintainAspectRatio: false, animation, cutout: "68%",
                           plugins: { legend: { ...legend, position: "right" },
                                      tooltip: { callbacks: { label: (ctx) => ` ${ctx.label}: ${this.money(ctx.parsed)}` } } } },
            }));
        }
    }
}

registry.category("actions").add("a2z_employee_query_action", EmployeeQuery, { force: true });
