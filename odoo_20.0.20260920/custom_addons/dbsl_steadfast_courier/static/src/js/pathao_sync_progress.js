/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, proxy, onMounted, onWillUnmount } from "@odoo/owl";

import { Dialog } from "@web/core/dialog/dialog";

export class PathaoSyncProgressDialog extends Component {
    static template = "dbsl_steadfast_courier.PathaoSyncProgressDialog";

    setup() {
        this.rpc = useService("rpc");
        this.state = proxy({
            status: 'starting',
            current_message: 'Initializing sync...',
            total_cities: 0,
            processed_cities: 0,
            current_city_name: '',
            total_zones: 0,
            processed_zones: 0,
            current_zone_name: '',
            total_areas: 0,
            processed_areas: 0,
            failed_zones: 0,
            failed_areas: 0,
            percentage: 0,
            is_completed: false,
            completion_message: '',
            error_message: '',
        });

        this.sessionId = this.props.sessionId;
        this.interval = null;

        onMounted(() => {
            this.startPolling();
        });

        onWillUnmount(() => {
            this.stopPolling();
        });
    }

    startPolling() {
        // Poll every 1 second for updates
        this.interval = setInterval(() => {
            this.fetchProgress();
        }, 1000);
    }

    stopPolling() {
        if (this.interval) {
            clearInterval(this.interval);
            this.interval = null;
        }
    }

    async fetchProgress() {
        try {
            const progressData = await this.rpc("/web/dataset/call_kw", {
                model: "pathao.sync.progress",
                method: "get_progress_data",
                args: [this.sessionId],
                kwargs: {},
            });

            if (progressData) {
                Object.assign(this.state, progressData);

                // Stop polling when completed
                if (progressData.is_completed || progressData.status === 'error') {
                    this.stopPolling();
                }
            }
        } catch (error) {
            console.error("Error fetching progress:", error);
        }
    }

    onClose() {
        this.stopPolling();
        this.props.close();
    }

    getStatusIcon() {
        switch (this.state.status) {
            case 'starting':
                return 'progress_activity';
            case 'cities':
                return 'location_on';
            case 'zones':
                return 'map';
            case 'areas':
                return 'home';
            case 'completed':
                return 'check_circle';
            case 'error':
                return 'error';
            default:
                return 'progress_activity';
        }
    }

    getStatusClass() {
        // Modifier/colour classes only -- the glyph itself is data-icon.
        switch (this.state.status) {
            case 'completed':
                return 'text-success';
            case 'error':
                return 'text-danger';
            case 'cities':
            case 'zones':
            case 'areas':
                return '';
            default:
                return 'oi-spin';
        }
    }

    getStatusText() {
        switch (this.state.status) {
            case 'starting':
                return 'Starting Sync...';
            case 'cities':
                return 'Syncing Cities';
            case 'zones':
                return 'Syncing Zones';
            case 'areas':
                return 'Syncing Areas';
            case 'completed':
                return 'Sync Completed!';
            case 'error':
                return 'Sync Failed';
            default:
                return 'Processing...';
        }
    }

    getProgressBarClass() {
        if (this.state.status === 'completed') {
            return 'bg-success';
        } else if (this.state.status === 'error') {
            return 'bg-danger';
        } else if (this.state.failed_zones > 0 || this.state.failed_areas > 0) {
            return 'bg-warning';
        } else {
            return 'bg-info';
        }
    }
}

// Register client action
function openPathaoSyncProgressDialog(env, action) {
    const sessionId = action.params.session_id;
    env.services.dialog.add(PathaoSyncProgressDialog, {
        sessionId: sessionId,
    });
}

registry.category("actions").add("pathao_sync_progress_dialog", openPathaoSyncProgressDialog);