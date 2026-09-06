/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, proxy, usePlugin } from "@odoo/owl";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { loadJS } from "@web/core/assets";
import { useRef } from "@web/owl2/utils";

console.log("Loading Uptime Monitor Dashboard module...");

class UptimeMonitorDashboard extends Component {
    setup() {
        console.log("Setting up Uptime Monitor Dashboard");
        this.orm = useService("orm");
        this.notification = usePlugin(NotificationPlugin);
        this.state = proxy({
            loading: true,
            dashboardData: null,
            monitors: [],
            statusLogs: [],
        });

        // Chart references
        this.statusChartRef = useRef("statusChart");
        this.uptimeChartRef = useRef("uptimeChart");
        this.responseChartRef = useRef("responseChart");
        this.typeChartRef = useRef("typeChart");
        this.trendsChartRef = useRef("trendsChart");
        this.incidentsChartRef = useRef("incidentsChart");
        this.scatterChartRef = useRef("scatterChart");
        this.bubbleChartRef = useRef("bubbleChart");
        this.polarChartRef = useRef("polarChart");

        this.charts = {};
        this.isMounted = false;

        // Auto-refresh interval (10 minutes = 600000 ms)
        this.refreshInterval = null;

        onWillStart(async () => {
            await loadJS("/web/static/lib/Chart/Chart.js");
            await this.loadDashboardData();
        });

        onMounted(() => {
            this.isMounted = true;
            this.renderCharts();
            // Set up auto-refresh every 10 minutes
            this.refreshInterval = setInterval(() => {
                console.log("Auto-refreshing dashboard data...");
                this.loadDashboardData();
            }, 600000); // 10 minutes
        });

        onWillUnmount(() => {
            // Clear interval when component is destroyed
            if (this.refreshInterval) {
                clearInterval(this.refreshInterval);
            }
            // Destroy all charts
            Object.values(this.charts).forEach(chart => {
                if (chart) chart.destroy();
            });
        });
    }

    async loadDashboardData() {
        try {
            console.log("Loading dashboard data...");
            this.state.loading = true;

            // Load dashboard stats
            const data = await this.orm.call(
                'uptime.monitor',
                'get_dashboard_data',
                []
            );
            console.log("Dashboard data loaded:", data);
            this.state.dashboardData = data;

            // Load all monitors
            const monitors = await this.orm.searchRead(
                'uptime.monitor',
                [],
                [
                    'name', 'url', 'monitor_type', 'status', 'status_label',
                    'uptime_ratio', 'response_time', 'interval', 'timeout',
                    'uptimerobot_id', 'last_check_datetime', 'current_state_duration',
                    'last_incident_id', 'last_incident_status', 'last_incident_cause',
                    'last_incident_reason', 'last_incident_started', 'last_incident_duration',
                    'calculated_uptime_percentage', 'approx_uptime_percentage',
                    'total_up_days', 'total_down_days', 'total_up_time_hours', 'total_down_time_hours',
                    'last_uptime_calculation', 'favicon', 'favicon_url'
                ],
                { limit: 100, order: 'sequence, name' }
            );
            console.log("Monitors loaded:", monitors);
            this.state.monitors = monitors;

            // Load recent status logs for trends
            const statusLogs = await this.orm.searchRead(
                'uptime.monitor.status.log',
                [],
                ['monitor_id', 'old_status', 'new_status', 'timestamp', 'duration_hours'],
                { limit: 50, order: 'timestamp desc' }
            );
            this.state.statusLogs = statusLogs;

            this.state.loading = false;

            // Update charts if component is mounted and charts exist
            if (this.isMounted && Object.keys(this.charts).length > 0) {
                // Use setTimeout to ensure DOM is ready
                setTimeout(() => {
                    this.updateCharts();
                }, 100);
            }
        } catch (error) {
            console.error("Error loading dashboard data:", error);
            this.notification.add("Error loading dashboard data", {
                type: "danger",
            });
            this.state.loading = false;
        }
    }

    createChart(chartRef, chartName, chartConfig) {
        if (!chartRef.el) {
            console.warn(`Chart ref ${chartName} not available`);
            return null;
        }

        try {
            const ctx = chartRef.el.getContext('2d');
            if (!ctx) {
                console.warn(`Cannot get context for chart ${chartName}`);
                return null;
            }
            return new Chart(ctx, chartConfig);
        } catch (error) {
            console.error(`Error creating chart ${chartName}:`, error);
            return null;
        }
    }

    renderCharts() {
        if (!this.state.dashboardData || !this.state.monitors) {
            console.log("Cannot render charts: missing data");
            return;
        }

        if (!this.isMounted) {
            console.log("Cannot render charts: component not mounted yet");
            return;
        }

        console.log("Rendering charts...");

        // Destroy existing charts
        Object.values(this.charts).forEach(chart => {
            if (chart) {
                try {
                    chart.destroy();
                } catch (e) {
                    console.warn("Error destroying chart:", e);
                }
            }
        });
        this.charts = {};

        // 1. Status Distribution Pie Chart
        if (this.statusChartRef.el) {
            const statusCtx = this.statusChartRef.el.getContext('2d');
            this.charts.status = new Chart(statusCtx, {
                type: 'doughnut',
                data: {
                    labels: ['Up', 'Down', 'Paused', 'Other'],
                    datasets: [{
                        data: [
                            this.state.dashboardData.monitors_up || 0,
                            this.state.dashboardData.monitors_down || 0,
                            this.state.dashboardData.monitors_paused || 0,
                            this.state.dashboardData.status_data?.other || 0
                        ],
                        backgroundColor: ['#28a745', '#dc3545', '#ffc107', '#6c757d'],
                        borderWidth: 2,
                        borderColor: '#ffffff'
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: 'bottom' },
                        title: { display: true, text: 'Monitor Status Distribution' }
                    }
                }
            });
        }

        // 2. Uptime Comparison Bar Chart
        if (this.uptimeChartRef.el) {
            const uptimeCtx = this.uptimeChartRef.el.getContext('2d');
            const monitorNames = this.state.monitors.slice(0, 10).map(m => m.name.substring(0, 20));
            const uptimeData = this.state.monitors.slice(0, 10).map(m => m.total_up_time_hours || 0);
            const downtimeData = this.state.monitors.slice(0, 10).map(m => m.total_down_time_hours || 0);

            this.charts.uptime = new Chart(uptimeCtx, {
                type: 'bar',
                data: {
                    labels: monitorNames,
                    datasets: [
                        {
                            label: 'Uptime (hours)',
                            data: uptimeData,
                            backgroundColor: '#28a745',
                            borderColor: '#1e7e34',
                            borderWidth: 1
                        },
                        {
                            label: 'Downtime (hours)',
                            data: downtimeData,
                            backgroundColor: '#dc3545',
                            borderColor: '#bd2130',
                            borderWidth: 1
                        }
                    ]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: 'top' },
                        title: { display: true, text: 'Uptime vs Downtime (Top 10 Monitors)' }
                    },
                    scales: {
                        y: { beginAtZero: true, title: { display: true, text: 'Hours' } },
                        x: { ticks: { maxRotation: 45, minRotation: 45 } }
                    }
                }
            });
        }

        // 3. Response Time Line Chart
        if (this.responseChartRef.el) {
            const responseCtx = this.responseChartRef.el.getContext('2d');
            const activeMonitors = this.state.monitors.filter(m => m.response_time > 0).slice(0, 10);

            this.charts.response = new Chart(responseCtx, {
                type: 'line',
                data: {
                    labels: activeMonitors.map(m => m.name.substring(0, 20)),
                    datasets: [{
                        label: 'Response Time (ms)',
                        data: activeMonitors.map(m => Math.round(m.response_time || 0)),
                        backgroundColor: 'rgba(23, 162, 184, 0.2)',
                        borderColor: '#17a2b8',
                        borderWidth: 2,
                        fill: true,
                        tension: 0.4
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: 'top' },
                        title: { display: true, text: 'Response Time by Monitor' }
                    },
                    scales: {
                        y: { beginAtZero: true, title: { display: true, text: 'Milliseconds' } },
                        x: { ticks: { maxRotation: 45, minRotation: 45 } }
                    }
                }
            });
        }

        // 4. Monitor Type Distribution Bar Chart
        if (this.typeChartRef.el) {
            const typeCtx = this.typeChartRef.el.getContext('2d');
            const typeData = this.state.dashboardData.type_data || {};

            this.charts.type = new Chart(typeCtx, {
                type: 'bar',
                data: {
                    labels: ['HTTP(s)', 'Ping', 'Port', 'Keyword'],
                    datasets: [{
                        label: 'Number of Monitors',
                        data: [
                            typeData.http || 0,
                            typeData.ping || 0,
                            typeData.port || 0,
                            typeData.keyword || 0
                        ],
                        backgroundColor: ['#17a2b8', '#6f42c1', '#fd7e14', '#20c997'],
                        borderWidth: 1
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false },
                        title: { display: true, text: 'Monitor Types Distribution' }
                    },
                    scales: {
                        y: { beginAtZero: true, ticks: { stepSize: 1 } }
                    }
                }
            });
        }

        // 5. Uptime Percentage Trends (Radar Chart)
        if (this.trendsChartRef.el) {
            const trendsCtx = this.trendsChartRef.el.getContext('2d');
            const topMonitors = this.state.monitors.slice(0, 6);

            this.charts.trends = new Chart(trendsCtx, {
                type: 'radar',
                data: {
                    labels: topMonitors.map(m => m.name.substring(0, 15)),
                    datasets: [{
                        label: 'Calculated Uptime %',
                        data: topMonitors.map(m => (m.calculated_uptime_percentage || 0).toFixed(2)),
                        backgroundColor: 'rgba(40, 167, 69, 0.2)',
                        borderColor: '#28a745',
                        borderWidth: 2,
                        pointBackgroundColor: '#28a745'
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: 'top' },
                        title: { display: true, text: 'Uptime Percentage Comparison' }
                    },
                    scales: {
                        r: {
                            beginAtZero: true,
                            max: 100,
                            ticks: { stepSize: 20 }
                        }
                    }
                }
            });
        }

        // 6. Incidents Timeline Bar Chart
        if (this.incidentsChartRef.el) {
            const incidentsCtx = this.incidentsChartRef.el.getContext('2d');
            const monitorsWithIncidents = this.state.monitors.filter(m => m.last_incident_reason).slice(0, 10);

            this.charts.incidents = new Chart(incidentsCtx, {
                type: 'bar',
                data: {
                    labels: monitorsWithIncidents.map(m => m.name.substring(0, 20)),
                    datasets: [{
                        label: 'Incident Duration (hours)',
                        data: monitorsWithIncidents.map(m => (m.last_incident_duration || 0) / 3600),
                        backgroundColor: '#dc3545',
                        borderColor: '#c82333',
                        borderWidth: 1
                    }]
                },
                options: {
                    indexAxis: 'y',
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false },
                        title: { display: true, text: 'Recent Incidents Duration' }
                    },
                    scales: {
                        x: { beginAtZero: true, title: { display: true, text: 'Hours' } }
                    }
                }
            });
        }

        // 7. Scatter Plot - Response Time vs Uptime
        if (this.scatterChartRef.el) {
            const scatterCtx = this.scatterChartRef.el.getContext('2d');
            const activeMonitors = this.state.monitors.filter(m => m.response_time > 0);

            this.charts.scatter = new Chart(scatterCtx, {
                type: 'scatter',
                data: {
                    datasets: [{
                        label: 'Monitors',
                        data: activeMonitors.map(m => ({
                            x: m.response_time || 0,
                            y: m.calculated_uptime_percentage || 0
                        })),
                        backgroundColor: 'rgba(23, 162, 184, 0.6)',
                        borderColor: '#17a2b8',
                        borderWidth: 1,
                        pointRadius: 6,
                        pointHoverRadius: 8
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false },
                        title: { display: true, text: 'Response Time vs Uptime %' },
                        tooltip: {
                            callbacks: {
                                label: function(context) {
                                    const monitor = activeMonitors[context.dataIndex];
                                    return `${monitor.name}: ${context.parsed.x}ms, ${context.parsed.y.toFixed(2)}%`;
                                }
                            }
                        }
                    },
                    scales: {
                        x: { title: { display: true, text: 'Response Time (ms)' } },
                        y: { title: { display: true, text: 'Uptime %' }, min: 0, max: 100 }
                    }
                }
            });
        }

        // 8. Bubble Chart - Monitors Performance
        if (this.bubbleChartRef.el) {
            const bubbleCtx = this.bubbleChartRef.el.getContext('2d');
            const activeMonitors = this.state.monitors.filter(m => m.response_time > 0).slice(0, 15);

            this.charts.bubble = new Chart(bubbleCtx, {
                type: 'bubble',
                data: {
                    datasets: [{
                        label: 'Monitor Performance',
                        data: activeMonitors.map(m => ({
                            x: m.response_time || 0,
                            y: m.calculated_uptime_percentage || 0,
                            r: (m.total_down_time_hours || 0) + 5
                        })),
                        backgroundColor: 'rgba(111, 66, 193, 0.5)',
                        borderColor: '#6f42c1',
                        borderWidth: 1
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false },
                        title: { display: true, text: 'Performance Bubble (size = downtime)' },
                        tooltip: {
                            callbacks: {
                                label: function(context) {
                                    const monitor = activeMonitors[context.dataIndex];
                                    return `${monitor.name}: ${context.parsed.x}ms, ${context.parsed.y.toFixed(2)}%, Downtime: ${monitor.total_down_time_hours.toFixed(1)}h`;
                                }
                            }
                        }
                    },
                    scales: {
                        x: { title: { display: true, text: 'Response Time (ms)' } },
                        y: { title: { display: true, text: 'Uptime %' }, min: 0, max: 100 }
                    }
                }
            });
        }

        // 9. Polar Area Chart - Status Distribution
        if (this.polarChartRef.el) {
            const polarCtx = this.polarChartRef.el.getContext('2d');

            this.charts.polar = new Chart(polarCtx, {
                type: 'polarArea',
                data: {
                    labels: ['Monitors Up', 'Monitors Down', 'Monitors Paused'],
                    datasets: [{
                        data: [
                            this.state.dashboardData.monitors_up || 0,
                            this.state.dashboardData.monitors_down || 0,
                            this.state.dashboardData.monitors_paused || 0
                        ],
                        backgroundColor: [
                            'rgba(40, 167, 69, 0.6)',
                            'rgba(220, 53, 69, 0.6)',
                            'rgba(255, 193, 7, 0.6)'
                        ],
                        borderColor: [
                            '#28a745',
                            '#dc3545',
                            '#ffc107'
                        ],
                        borderWidth: 2
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: 'right' },
                        title: { display: true, text: 'Status Distribution (Polar)' }
                    }
                }
            });
        }
    }

    updateCharts() {
        console.log("Updating charts with new data...");

        if (!this.isMounted) {
            console.log("Cannot update charts: component not mounted");
            return;
        }

        try {
            // Destroy and re-render all charts with new data
            this.renderCharts();
            console.log("Charts updated successfully");
        } catch (error) {
            console.error("Error updating charts:", error);
        }
    }

    async syncAllMonitors() {
        try {
            console.log("Syncing all monitors...");
            const result = await this.orm.call(
                'uptime.monitor',
                'cron_sync_all_monitors',
                []
            );
            this.notification.add("Monitors synced successfully", {
                type: "success",
            });
            await this.loadDashboardData();
        } catch (error) {
            console.error("Error syncing monitors:", error);
            this.notification.add("Error syncing monitors", {
                type: "danger",
            });
        }
    }
}

UptimeMonitorDashboard.template = "uptime_monitor.Dashboard";

console.log("Registering Uptime Monitor Dashboard action");
registry.category("actions").add("uptime_monitor.dashboard_action", UptimeMonitorDashboard);
console.log("Uptime Monitor Dashboard registered successfully");
