/** @odoo-module **/

import { Component, onMounted, onPatched } from "@odoo/owl";
import { loadJS } from "@web/core/assets";
import { useRef } from "@web/owl2/utils";

export class CommissionChart extends Component {
    setup() {
        this.canvasRef = useRef("canvas");
        this.chart = null;

        onMounted(() => {
            this.renderChart();
        });

        onPatched(() => {
            if (this.chart) {
                this.chart.destroy();
            }
            this.renderChart();
        });
    }

    async renderChart() {
        // Load Chart.js library
        await loadJS("/web/static/lib/Chart/Chart.js");

        if (!this.canvasRef.el) {
            return;
        }

        let chartData;
        if (this.props.chartData) {
            chartData = this.props.chartData;
        } else if (this.props.data && this.props.data.length) {
            const labels = this.props.data.map(d => d.period);
            chartData = {
                labels: labels,
                datasets: [
                    {
                        label: 'Total Commission',
                        data: this.props.data.map(d => d.total_commission),
                        borderColor: 'rgb(75, 192, 192)',
                        backgroundColor: 'rgba(75, 192, 192, 0.2)',
                        tension: 0.1,
                    },
                    {
                        label: 'Direct Sales',
                        data: this.props.data.map(d => d.direct_commission),
                        borderColor: 'rgb(54, 162, 235)',
                        backgroundColor: 'rgba(54, 162, 235, 0.2)',
                        tension: 0.1,
                    },
                    {
                        label: 'Team Commission',
                        data: this.props.data.map(d => d.hierarchy_commission),
                        borderColor: 'rgb(255, 205, 86)',
                        backgroundColor: 'rgba(255, 205, 86, 0.2)',
                        tension: 0.1,
                    },
                ],
            };
        } else {
            return;
        }

        const ctx = this.canvasRef.el.getContext('2d');

        this.chart = new Chart(ctx, {
            type: this.props.chartType || 'line',
            data: chartData,
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: true,
                        position: 'top',
                    },
                    title: {
                        display: true,
                        text: this.props.title || 'Commission Analytics'
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: function(value) {
                                return '৳' + value.toLocaleString();
                            }
                        }
                    }
                }
            }
        });
    }

    willUnmount() {
        if (this.chart) {
            this.chart.destroy();
        }
    }
}

CommissionChart.template = "installment_management.CommissionChart";
CommissionChart.props = {
    data: { type: Array, optional: true },
    chartData: { type: Object, optional: true },
    chartType: { type: String, optional: true },
    title: { type: String, optional: true },
    height: { type: [String, Number], optional: true },
};
