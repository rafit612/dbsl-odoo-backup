/** @odoo-module **/
import { Component, onMounted, onWillUnmount, proxy, usePlugin, signal } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

const SEARCH_MODELS = [
    { model: "installment.plan", label: "Plan", icon: "format_list_bulleted", fields: ["name", "partner_id"] },
    { model: "investment.record", label: "Investment", icon: "payments", fields: ["name", "partner_id"] },
    { model: "project.project", label: "Project", icon: "business", fields: ["name", "project_code"], domain: [["is_real_estate", "=", true]] },
    { model: "hr.employee", label: "Employee", icon: "person", fields: ["name"] },
    { model: "res.partner", label: "Customer", icon: "badge", fields: ["name", "phone", "email"] },
];

export class DbslCommandPalette extends Component {
    static template = "installment_management.CommandPalette";
    static props = { close: Function };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.inputRef = signal.ref();
        this.state = proxy({ q: "", results: [] });
        onMounted(() => this.inputRef() && this.inputRef().focus());
    }

    async onInput(ev) {
        this.state.q = ev.target.value;
        if (!this.state.q.trim()) { this.state.results = []; return; }
        const term = this.state.q;
        const buckets = await Promise.all(SEARCH_MODELS.map(async (cfg) => {
            try {
                const domain = (cfg.domain || []).concat([
                    "|".repeat(cfg.fields.length - 1),
                    ...cfg.fields.map(f => [f, "ilike", term]),
                ]);
                const flat = [];
                if (cfg.fields.length === 1) {
                    flat.push([cfg.fields[0], "ilike", term]);
                } else {
                    for (let i = 0; i < cfg.fields.length - 1; i++) flat.push("|");
                    cfg.fields.forEach(f => flat.push([f, "ilike", term]));
                }
                const finalDomain = (cfg.domain || []).concat(flat);
                const records = await this.orm.searchRead(cfg.model, finalDomain, ["display_name"], { limit: 5 });
                return records.map(r => ({ ...cfg, id: r.id, name: r.display_name }));
            } catch (_) { return []; }
        }));
        this.state.results = buckets.flat();
    }

    async openResult(r) {
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: r.model,
            res_id: r.id,
            views: [[false, "form"]],
            target: "current",
        });
        this.props.close();
    }

    onKey(ev) {
        if (ev.key === "Escape") this.props.close();
    }
}

// Global Ctrl+K listener — opens the palette via the dialog service
export function setupCommandPalette(env) {
    const dialog = env.services.dialog;
    if (!dialog) return;
    const handler = (ev) => {
        if ((ev.ctrlKey || ev.metaKey) && (ev.key === "k" || ev.key === "K")) {
            ev.preventDefault();
            dialog.add(DbslCommandPalette, {});
        }
    };
    document.addEventListener("keydown", handler);
}

registry.category("services").add("dbsl_command_palette", {
    dependencies: ["dialog"],
    start(env) { setupCommandPalette(env); return {}; },
});
