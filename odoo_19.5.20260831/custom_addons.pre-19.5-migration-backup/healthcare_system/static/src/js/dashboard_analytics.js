// Dashboard Analytics Charts - Chart.js Integration
odoo.define('healthcare_system.dashboard_analytics', function(require) {
    'use strict';

    var AbstractField = require('web.AbstractField');
    var core = require('web.core');
    var fieldRegistry = require('web.field_registry');

    var DashboardAnalytics = AbstractField.extend({
        className: 'o_dashboard_analytics',
        
        init: function() {
            this._super.apply(this, arguments);
            this.charts = {};
        },

        start: function() {
            var self = this;
            this._super.apply(this, arguments);
            
            // Load Chart.js if not already loaded
            if (typeof Chart === 'undefined') {
                this._loadChartJS().then(function() {
                    self._renderCharts();
                });
            } else {
                this._renderCharts();
            }
        },

        _loadChartJS: function() {
            return new Promise(function(resolve) {
                var script = document.createElement('script');
                script.src = 'https://cdn.jsdelivr.net/npm/chart.js';
                script.onload = resolve;
                document.head.appendChild(script);
            });
        },

        _renderCharts: function() {
            var self = this;
            
            // Wait for DOM to be ready
            setTimeout(function() {
                self._createDivisionChart();
                self._createServiceChart();
                self._createTrendsChart();
                self._createSourcesChart();
            }, 100);
        },

        _createDivisionChart: function() {
            var ctx = document.getElementById('divisionChart');
            if (!ctx) return;

            var dataEl = document.querySelector('input[name="registration_by_division"]');
            if (!dataEl || !dataEl.value) return;

            try {
                var data = JSON.parse(dataEl.value);
                this.charts.division = new Chart(ctx, {
                    type: 'doughnut',
                    data: {
                        labels: data.labels,
                        datasets: [{
                            data: data.data,
                            backgroundColor: [
                                '#667eea', '#764ba2', '#f093fb', '#f5576c', 
                                '#4facfe', '#00f2fe', '#43e97b', '#38f9d7'
                            ]
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: 'bottom' },
                            tooltip: {
                                callbacks: {
                                    label: function(context) {
                                        return context.label + ': ' + context.parsed + ' patients';
                                    }
                                }
                            }
                        }
                    }
                });
            } catch (e) {
                console.error('Error creating division chart:', e);
            }
        },

        _createServiceChart: function() {
            var ctx = document.getElementById('serviceChart');
            if (!ctx) return;

            var dataEl = document.querySelector('input[name="appointments_by_service"]');
            if (!dataEl || !dataEl.value) return;

            try {
                var data = JSON.parse(dataEl.value);
                this.charts.service = new Chart(ctx, {
                    type: 'pie',
                    data: {
                        labels: data.labels,
                        datasets: [{
                            data: data.data,
                            backgroundColor: [
                                '#fa709a', '#fee140', '#667eea', '#764ba2',
                                '#f093fb', '#f5576c', '#4facfe', '#00f2fe'
                            ]
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: { position: 'bottom' },
                            tooltip: {
                                callbacks: {
                                    label: function(context) {
                                        return context.label + ': ' + context.parsed + ' appointments';
                                    }
                                }
                            }
                        }
                    }
                });
            } catch (e) {
                console.error('Error creating service chart:', e);
            }
        },

        _createTrendsChart: function() {
            var ctx = document.getElementById('trendsChart');
            if (!ctx) return;

            var dataEl = document.querySelector('input[name="monthly_trends"]');
            if (!dataEl || !dataEl.value) return;

            try {
                var data = JSON.parse(dataEl.value);
                this.charts.trends = new Chart(ctx, {
                    type: 'line',
                    data: {
                        labels: data.labels,
                        datasets: [
                            {
                                label: 'Patients Registered',
                                data: data.patients,
                                borderColor: '#667eea',
                                backgroundColor: 'rgba(102, 126, 234, 0.1)',
                                tension: 0.4,
                                fill: true
                            },
                            {
                                label: 'Appointments Booked',
                                data: data.appointments,
                                borderColor: '#f093fb',
                                backgroundColor: 'rgba(240, 147, 251, 0.1)',
                                tension: 0.4,
                                fill: true
                            }
                        ]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        scales: {
                            y: { 
                                beginAtZero: true,
                                title: {
                                    display: true,
                                    text: 'Count'
                                }
                            },
                            x: {
                                title: {
                                    display: true,
                                    text: 'Month'
                                }
                            }
                        },
                        plugins: {
                            legend: { position: 'top' },
                            tooltip: {
                                mode: 'index',
                                intersect: false
                            }
                        }
                    }
                });
            } catch (e) {
                console.error('Error creating trends chart:', e);
            }
        },

        _createSourcesChart: function() {
            var ctx = document.getElementById('sourcesChart');
            if (!ctx) return;

            var dataEl = document.querySelector('input[name="registration_sources"]');
            if (!dataEl || !dataEl.value) return;

            try {
                var data = JSON.parse(dataEl.value);
                this.charts.sources = new Chart(ctx, {
                    type: 'bar',
                    data: {
                        labels: data.labels,
                        datasets: [{
                            label: 'Registrations',
                            data: data.data,
                            backgroundColor: [
                                '#43e97b', '#38f9d7', '#4facfe', '#00f2fe',
                                '#667eea', '#764ba2', '#f093fb', '#f5576c'
                            ]
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        scales: {
                            y: { 
                                beginAtZero: true,
                                title: {
                                    display: true,
                                    text: 'Number of Registrations'
                                }
                            },
                            x: {
                                title: {
                                    display: true,
                                    text: 'Registration Source'
                                }
                            }
                        },
                        plugins: {
                            legend: { display: false },
                            tooltip: {
                                callbacks: {
                                    label: function(context) {
                                        return 'Registrations: ' + context.parsed.y;
                                    }
                                }
                            }
                        }
                    }
                });
            } catch (e) {
                console.error('Error creating sources chart:', e);
            }
        },

        destroy: function() {
            // Clean up charts
            Object.values(this.charts).forEach(function(chart) {
                if (chart && typeof chart.destroy === 'function') {
                    chart.destroy();
                }
            });
            this._super.apply(this, arguments);
        }
    });

    // Auto-initialize charts on dashboard load
    $(document).ready(function() {
        setTimeout(function() {
            if (typeof Chart !== 'undefined') {
                new DashboardAnalytics()._renderCharts();
            }
        }, 1000);
    });

    return DashboardAnalytics;
});