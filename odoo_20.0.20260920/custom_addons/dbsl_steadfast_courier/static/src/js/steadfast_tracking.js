/** @odoo-module **/

import { Component, proxy, usePlugin } from "@odoo/owl";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

/**
 * Steadfast Tracking Widget
 * Provides real-time tracking functionality for consignments
 */
class SteadfastTrackingWidget extends Component {
    setup() {
        this.orm = useService("orm");
        this.notification = usePlugin(NotificationPlugin);
        this.state = proxy({
            isTracking: false,
            trackingData: null,
            error: null
        });
    }

    /**
     * Track consignment by tracking code
     */
    async trackConsignment(trackingCode) {
        if (!trackingCode) {
            this.notification.add("Please provide a tracking code", { type: "warning" });
            return;
        }

        this.state.isTracking = true;
        this.state.error = null;

        try {
            const result = await this.orm.call(
                "steadfast.consignment",
                "search_read",
                [[["tracking_code", "=", trackingCode]]],
                {
                    fields: [
                        "display_name",
                        "tracking_code",
                        "delivery_status",
                        "state",
                        "recipient_name",
                        "recipient_address",
                        "last_status_sync"
                    ]
                }
            );

            if (result.length > 0) {
                this.state.trackingData = result[0];
                this.notification.add("Consignment found!", { type: "success" });
            } else {
                this.state.error = "No consignment found with this tracking code";
                this.notification.add(this.state.error, { type: "warning" });
            }
        } catch (error) {
            this.state.error = "Error occurred while tracking consignment";
            this.notification.add(this.state.error, { type: "danger" });
            console.error("Tracking error:", error);
        } finally {
            this.state.isTracking = false;
        }
    }

    /**
     * Sync status for a specific consignment
     */
    async syncConsignmentStatus(consignmentId) {
        if (!consignmentId) return;

        try {
            await this.orm.call("steadfast.consignment", "sync_status", [consignmentId]);
            this.notification.add("Status synchronized successfully", { type: "success" });

            // Refresh tracking data
            if (this.state.trackingData && this.state.trackingData.id === consignmentId) {
                await this.trackConsignment(this.state.trackingData.tracking_code);
            }
        } catch (error) {
            this.notification.add("Failed to sync status", { type: "danger" });
            console.error("Sync error:", error);
        }
    }

    /**
     * Open external tracking link
     */
    openExternalTracking(trackingCode) {
        if (trackingCode) {
            window.open(`https://steadfast.com.bd/track/${trackingCode}`, '_blank');
        }
    }

    /**
     * Get status badge class
     */
    getStatusBadgeClass(status) {
        const statusClasses = {
            'delivered': 'bg-success',
            'partial_delivered': 'bg-warning',
            'pending': 'bg-info',
            'cancelled': 'bg-danger',
            'in_review': 'bg-secondary',
            'hold': 'bg-warning',
            'unknown': 'bg-secondary'
        };
        return statusClasses[status] || 'bg-secondary';
    }

    /**
     * Format delivery status for display
     */
    formatDeliveryStatus(status) {
        const statusMap = {
            'pending': 'Pending',
            'delivered_approval_pending': 'Delivered (Approval Pending)',
            'partial_delivered_approval_pending': 'Partially Delivered (Approval Pending)',
            'cancelled_approval_pending': 'Cancelled (Approval Pending)',
            'unknown_approval_pending': 'Unknown (Approval Pending)',
            'delivered': 'Delivered',
            'partial_delivered': 'Partially Delivered',
            'cancelled': 'Cancelled',
            'hold': 'On Hold',
            'in_review': 'In Review',
            'unknown': 'Unknown'
        };
        return statusMap[status] || status;
    }
}

SteadfastTrackingWidget.template = "dbsl_steadfast_courier.SteadfastTrackingWidget";

// Register the widget
registry.category("fields").add("steadfast_tracking", {
    component: SteadfastTrackingWidget
});

/**
 * Auto-refresh functionality for consignment views
 */
class SteadfastAutoRefresh {
    constructor() {
        this.intervalId = null;
        this.refreshInterval = 300000; // 5 minutes
    }

    startAutoRefresh(viewController) {
        if (this.intervalId) {
            clearInterval(this.intervalId);
        }

        this.intervalId = setInterval(() => {
            if (viewController && viewController.model && viewController.model.root) {
                viewController.model.root.load();
            }
        }, this.refreshInterval);
    }

    stopAutoRefresh() {
        if (this.intervalId) {
            clearInterval(this.intervalId);
            this.intervalId = null;
        }
    }
}

// Initialize auto-refresh for steadfast views
const autoRefresh = new SteadfastAutoRefresh();

// Hook into view lifecycle
registry.category("services").add("steadfast_auto_refresh", {
    start() {
        return {
            startAutoRefresh: autoRefresh.startAutoRefresh.bind(autoRefresh),
            stopAutoRefresh: autoRefresh.stopAutoRefresh.bind(autoRefresh)
        };
    }
});

export { SteadfastTrackingWidget, SteadfastAutoRefresh };