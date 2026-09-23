/** @odoo-module **/
// FILE: static/src/js/dashboard_auto_refresh.js

import { usePlugin } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

export class DashboardController extends FormController {
    setup() {
        super.setup();
        this.action = usePlugin(ActionPlugin);

        // Auto-refresh when component is mounted (dashboard is opened)
        this.onMounted(() => {
            if (this.props.resModel === 'reception.dashboard') {
                this.autoRefreshDashboard();
            }
        });
    }

    async autoRefreshDashboard() {
        // Only auto-refresh if we're viewing the dashboard
        if (this.props.resModel === 'reception.dashboard') {
            try {
                // Call the refresh method on the current record
                if (this.model.root.resId) {
                    await this.model.orm.call(
                        'reception.dashboard',
                        'action_refresh_dashboard',
                        [this.model.root.resId]
                    );

                    // Reload the form view to show updated data
                    await this.model.load();
                }
            } catch (error) {
                console.log('Dashboard auto-refresh skipped:', error);
                // Fail silently - user can still manually refresh
            }
        }
    }

    // Override the default action execution to handle refresh after return
    async executeButtonCallback(clickParams) {
        const result = await super.executeButtonCallback(clickParams);

        // If this was a button click that navigated away, we'll refresh when they return
        if (clickParams.name && clickParams.name.startsWith('open_')) {
            // Store that we should refresh when user returns
            sessionStorage.setItem('dashboard_needs_refresh', 'true');
        }

        return result;
    }
}

// Check for refresh flag when page loads
document.addEventListener('DOMContentLoaded', function() {
    if (sessionStorage.getItem('dashboard_needs_refresh') === 'true') {
        sessionStorage.removeItem('dashboard_needs_refresh');

        // Small delay to ensure DOM is ready
        setTimeout(() => {
            const refreshButton = document.querySelector('button[name="action_refresh_dashboard"]');
            if (refreshButton) {
                refreshButton.click();
            }
        }, 500);
    }
});

// Register the enhanced controller
registry.category("views").add("dashboard_form", {
    ...registry.category("views").get("form"),
    Controller: DashboardController,
});