/** @odoo-module **/
/**
 * "Fetch new agents from A2Z" — sits beside Referred By (investment) and
 * Sales Representative (installment plan).
 *
 * A view widget rather than an object button on purpose: any form button makes
 * Odoo save the record before running, and on a new investment that save fails
 * because Referred By is required — the very field that cannot be filled until
 * the new agent exists. This calls the server directly and leaves the unsaved
 * record alone; the employee picker searches the server on every keystroke, so
 * the new agents are selectable immediately without reloading the form.
 */
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { Component, useState } from "@odoo/owl";

export class A2zFetchAgents extends Component {
    static template = "employee_information_a2z.A2zFetchAgents";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({ busy: false });
    }

    async onClick() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const result = await this.orm.call(
                "a2z.agent.sync.log",
                "action_sync_from_form",
                [this.props.record.resModel]
            );
            this.notification.add(result.message, {
                type: result.type,
                title: result.title,
                sticky: result.type === "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }
}

registry.category("view_widgets").add("a2z_fetch_agents", {
    component: A2zFetchAgents,
});
