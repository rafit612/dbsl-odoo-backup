/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onWillStart, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class CustomDashboard extends Component {
    static template = "custom_dashboard.CustomDashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.state = useState({ report_lines: [] });

        onWillStart(async () => {
            this.state.report_lines = await this.orm.call(
                "hr.employee",
                "fetch_emp_data",
                []
            );
        });
    }
}

registry.category("actions").add("custom_dashboard_action_tag", CustomDashboard);
