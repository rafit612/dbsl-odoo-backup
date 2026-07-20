/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, useState, onWillStart } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { OrgChart } from "./org_chart_component";

/**
 * Standalone Organization Chart Page.
 * Registered as a client action so it gets its own menu item and page.
 */
export class OrgChartPage extends Component {
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            orgChartData: [],
            loading: true,
            theme: 'light',
        });

        onWillStart(async () => {
            await this._loadOrgChart();
        });
    }

    async _loadOrgChart(departmentId = null) {
        this.state.loading = true;
        try {
            const args = departmentId ? [departmentId] : [];
            const data = await this.orm.call(
                'commission.dashboard', 'get_employee_hierarchy_data', args
            );
            this.state.orgChartData = data || [];
        } catch (e) {
            console.warn('Failed to load org chart:', e);
            this.state.orgChartData = [];
        }
        this.state.loading = false;
    }

    async onFilterChange(departmentId) {
        await this._loadOrgChart(departmentId);
    }
}

OrgChartPage.template = "installment_management.OrgChartPage";
OrgChartPage.components = { OrgChart };

registry.category("actions").add("org_chart_page_action", OrgChartPage, { force: true });
