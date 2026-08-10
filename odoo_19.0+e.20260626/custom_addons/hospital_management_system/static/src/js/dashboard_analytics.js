/** @odoo-module */

import { registry } from "@web/core/registry";
import { Component, onWillStart, useRef, useEffect, useState, xml } from "@odoo/owl";
import { loadJS } from "@web/core/assets";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class DashboardAnalytics extends Component {
    setup() {
        this.state = useState({
            activeTab: 'overview',
            stats: {} // Store parsed data for template rendering
        });

        this.chartRefs = {
            // Overview Tab
            service: useRef("serviceChart"),
            revenue: useRef("revenueChart"),

            // Service Analysis Tab
            department: useRef("departmentChart"),
            procedure: useRef("procedureChart"),
            treatments: useRef("treatmentsChart"),
            sessionStatus: useRef("sessionStatusChart"),

            // Geographic Tab Maps
            mapRev: useRef("mapRevDiv"),
            mapPat: useRef("mapPatDiv"),
            mapDept: useRef("mapDeptDiv"),
            mapProd: useRef("mapProdDiv"),

            // Geographic Tab Charts
            division: useRef("divisionChart"),
            district: useRef("districtChart"),
            thana: useRef("thanaChart"),



            // Performance Tab
            executive: useRef("executiveChart"),
            provider: useRef("providerChart"),
            consultant: useRef("consultantChart"),

            // Financials Tab
            revenueSource: useRef("revenueSourceChart"),
            topCustomers: useRef("topCustomersChart"),
            quotation: useRef("quotationChart"),
            booking: useRef("bookingChart"),
            referral: useRef("referralChart"),
            paymentStatus: useRef("paymentStatusChart"),
        };

        this.charts = {}; // Store Chart.js instances
        this.mapRoots = {}; // Store amCharts roots

        onWillStart(async () => {
            await loadJS("https://cdn.jsdelivr.net/npm/chart.js");
            await loadJS("https://cdn.amcharts.com/lib/5/index.js");
            await loadJS("https://cdn.amcharts.com/lib/5/map.js");
            await loadJS("https://cdn.amcharts.com/lib/5/geodata/bangladeshHigh.js");
            await loadJS("https://cdn.amcharts.com/lib/5/themes/Animated.js");
        });

        useEffect(() => {
            if (typeof Chart !== "undefined") {
                this.renderCharts();
            }

            return () => {
                Object.values(this.charts).forEach(c => c.destroy());
                this.charts = {};

                if (this.mapRoots) {
                    Object.values(this.mapRoots).forEach(root => root.dispose());
                    this.mapRoots = {};
                }
            };
        }, () => [this.state.activeTab, this.props.record.data[this.props.name]]);
    }

    setActiveTab(tab) {
        this.state.activeTab = tab;
    }

    formatCurrency(value) {
        return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'BDT', minimumFractionDigits: 0 }).format(value || 0);
    }

    renderCharts() {
        const fieldValue = this.props.record.data[this.props.name];
        if (!fieldValue) return;

        let data;
        try {
            data = JSON.parse(fieldValue);
            // Update state for template-based rendering (Tables)
            // We use Object.assign to keep it reactive if needed, though mostly we replace the whole object
            Object.assign(this.state.stats, data);
        } catch (e) {
            console.error("Dashboard JSON Parse Error", e);
            return;
        }

        const render = (refName, type, chartData, options) => {
            if (this.chartRefs[refName] && this.chartRefs[refName].el) {
                this.createChart(refName, type, chartData, options);
            }
        };

        // Overview
        if (this.state.activeTab === 'overview') {
            if (data.service_distribution) render('service', 'doughnut', data.service_distribution);
        }

        // Service Analysis
        if (this.state.activeTab === 'service') {
            if (data.department_summary) render('department', 'bar', data.department_summary);
            if (data.procedure_summary) render('procedure', 'bar', data.procedure_summary, { indexAxis: 'y' });
            if (data.top_treatments) render('treatments', 'bar', data.top_treatments);
            if (data.session_status_summary) render('sessionStatus', 'doughnut', data.session_status_summary);
        }

        // Geographic Analysis
        if (this.state.activeTab === 'geo') {
            // Charts
            if (data.geo_charts) {
                if (data.geo_charts.division_revenue) render('division', 'bar', data.geo_charts.division_revenue);
                if (data.geo_charts.district_revenue) render('district', 'bar', data.geo_charts.district_revenue);
                if (data.geo_charts.thana_revenue) render('thana', 'bar', data.geo_charts.thana_revenue, { indexAxis: 'y' });
            }

            // Maps
            if (data.geo_maps) {
                if (data.geo_maps.district_stats) {
                    this.renderMap('mapRev', data.geo_maps.district_stats, 'value', 0xd63031); // Red
                    this.renderMap('mapPat', data.geo_maps.district_stats, 'count', 0x0984e3); // Blue
                    this.renderMap('mapDept', data.geo_maps.district_stats, 'dept_count', 0x00b894, "Departments"); // Green
                    this.renderMap('mapProd', data.geo_maps.district_stats, 'prod_count', 0x6c5ce7, "Products"); // Purple
                }


            }
        }

        // Performance
        if (this.state.activeTab === 'performance') {
            if (data.executive_summary) render('executive', 'bar', data.executive_summary);
            if (data.provider_summary) render('provider', 'bar', data.provider_summary);
            if (data.top_consultants) render('consultant', 'bar', data.top_consultants, { indexAxis: 'y' });
        }

        // Financials
        if (this.state.activeTab === 'financial') {
            if (data.revenue_source) render('revenueSource', 'pie', data.revenue_source);
            if (data.top_customers) render('topCustomers', 'bar', data.top_customers, { indexAxis: 'y' });
            if (data.sale_quotation_summary) render('quotation', 'doughnut', data.sale_quotation_summary);
            if (data.service_booking_summary) render('booking', 'doughnut', data.service_booking_summary);
            if (data.referral_discount_summary) render('referral', 'bar', data.referral_discount_summary);
            if (data.payment_status_summary) render('paymentStatus', 'pie', data.payment_status_summary);
        }
    }

    renderMap(refName, mapData, metric = 'value', bubbleColor = 0xd63031, labelSuffix = null) {
        if (!mapData || !mapData.length) return;

        const ref = this.chartRefs[refName];
        if (!ref || !ref.el) return;
        const mapDiv = ref.el;

        // Manage Roots
        if (!this.mapRoots) this.mapRoots = {};
        if (this.mapRoots[refName]) {
            this.mapRoots[refName].dispose();
        }

        /* global am5, am5map, am5themes_Animated, am5geodata_bangladeshHigh */
        if (typeof am5 === 'undefined') return;

        const root = am5.Root.new(mapDiv);
        this.mapRoots[refName] = root;

        root.setThemes([am5themes_Animated.new(root)]);

        const chart = root.container.children.push(
            am5map.MapChart.new(root, {
                panX: "translateX",
                panY: "translateY",
                projection: am5map.geoMercator(),
                homeGeoPoint: { longitude: 90.3563, latitude: 23.6850 }, // Center on BD
                homeZoomLevel: 6
            })
        );

        // 1. Base Map
        const polygonSeries = chart.series.push(
            am5map.MapPolygonSeries.new(root, {
                geoJSON: am5geodata_bangladeshHigh,
                exclude: ["AQ"]
            })
        );

        polygonSeries.mapPolygons.template.setAll({
            tooltipText: "{name}",
            interactive: true,
            fill: am5.color(0xdadada),
            stroke: am5.color(0xffffff),
            strokeWidth: 1.5,
        });

        polygonSeries.mapPolygons.template.states.create("hover", {
            fill: am5.color(0x6771dc)
        });

        // 2. Bubble Series
        const pointSeries = chart.series.push(am5map.MapPointSeries.new(root, {}));

        pointSeries.bullets.push((root, series, dataItem) => {
            const container = am5.Container.new(root, {});

            const circle = container.children.push(am5.Circle.new(root, {
                radius: 5,
                fill: am5.color(bubbleColor),
                tooltipText: "{title}: {valueStr}"
            }));

            circle.adapters.add("radius", function (radius, target) {
                return target.dataItem && target.dataItem.dataContext && target.dataItem.dataContext.radius ? target.dataItem.dataContext.radius : radius;
            });

            return am5.Bullet.new(root, { sprite: container });
        });

        let chartData = [];
        let maxVal = 0;

        mapData.forEach(item => {
            let val = item[metric] || 0;
            if (val > maxVal) maxVal = val;
        });

        const cityCoords = {
            'Dhaka': { latitude: 23.8103, longitude: 90.4125 },
            'Faridpur': { latitude: 23.6071, longitude: 89.8429 },
            'Gazipur': { latitude: 24.0950, longitude: 90.4125 },
            'Gopalganj': { latitude: 23.0051, longitude: 89.8266 },
            'Kishoreganj': { latitude: 24.4260, longitude: 90.9821 },
            'Madaripur': { latitude: 23.2393, longitude: 90.1870 },
            'Shibchar': { latitude: 23.3500, longitude: 90.1667 },
            'Manikganj': { latitude: 23.8644, longitude: 90.0047 },
            'Munshiganj': { latitude: 23.5422, longitude: 90.5305 },
            'Narayanganj': { latitude: 23.6337, longitude: 90.4964 },
            'Narsingdi': { latitude: 23.9322, longitude: 90.7154 },
            'Rajbari': { latitude: 23.7574, longitude: 89.6445 },
            'Shariatpur': { latitude: 23.2423, longitude: 90.4348 },
            'Tangail': { latitude: 24.2513, longitude: 89.9167 },
            'Chattogram': { latitude: 22.3569, longitude: 91.7832 },
            'Bandarban': { latitude: 22.1953, longitude: 92.2184 },
            'Brahmanbaria': { latitude: 23.9870, longitude: 91.1083 },
            'Chandpur': { latitude: 23.2709, longitude: 90.8510 },
            'Cumilla': { latitude: 23.4607, longitude: 91.1809 },
            "Cox's Bazar": { latitude: 21.4272, longitude: 92.0058 },
            'Teknaf': { latitude: 20.8583, longitude: 92.2979 },
            'Feni': { latitude: 23.0186, longitude: 91.3966 },
            'Khagrachhari': { latitude: 23.1193, longitude: 91.9847 },
            'Lakshmipur': { latitude: 22.9425, longitude: 90.8282 },
            'Noakhali': { latitude: 22.8724, longitude: 91.0973 },
            'Rangamati': { latitude: 22.6533, longitude: 92.1789 },
            'Rajshahi': { latitude: 24.3636, longitude: 88.6241 },
            'Bogura': { latitude: 24.8481, longitude: 89.3730 },
            'Joypurhat': { latitude: 25.1024, longitude: 89.0255 },
            'Naogaon': { latitude: 24.9137, longitude: 88.7531 },
            'Natore': { latitude: 24.4206, longitude: 89.0006 },
            'Chapainawabganj': { latitude: 24.5965, longitude: 88.2775 },
            'Pabna': { latitude: 24.0040, longitude: 89.2500 },
            'Sirajganj': { latitude: 24.4534, longitude: 89.6996 },
            'Khulna': { latitude: 22.8456, longitude: 89.5403 },
            'Bagerhat': { latitude: 22.6602, longitude: 89.7895 },
            'Chuadanga': { latitude: 23.6402, longitude: 88.8418 },
            'Jashore': { latitude: 23.1634, longitude: 89.2182 },
            'Jhenaidah': { latitude: 23.5450, longitude: 89.1726 },
            'Kushtia': { latitude: 23.9013, longitude: 89.1205 },
            'Magura': { latitude: 23.4873, longitude: 89.4199 },
            'Meherpur': { latitude: 23.7622, longitude: 88.6318 },
            'Narail': { latitude: 23.1725, longitude: 89.5127 },
            'Satkhira': { latitude: 22.7185, longitude: 89.0705 },
            'Barishal': { latitude: 22.7010, longitude: 90.3535 },
            'Barguna': { latitude: 22.1520, longitude: 90.1199 },
            'Bhola': { latitude: 22.6859, longitude: 90.6483 },
            'Jhalokati': { latitude: 22.6406, longitude: 90.1987 },
            'Patuakhali': { latitude: 22.3596, longitude: 90.3299 },
            'Pirojpur': { latitude: 22.5841, longitude: 89.9720 },
            'Sylhet': { latitude: 24.8949, longitude: 91.8687 },
            'Habiganj': { latitude: 24.3840, longitude: 91.4169 },
            'Moulvibazar': { latitude: 24.4829, longitude: 91.7774 },
            'Sunamganj': { latitude: 25.0658, longitude: 91.3956 },
            'Rangpur': { latitude: 25.7439, longitude: 89.2752 },
            'Dinajpur': { latitude: 25.6217, longitude: 88.6355 },
            'Gaibandha': { latitude: 25.3288, longitude: 89.5281 },
            'Kurigram': { latitude: 25.8054, longitude: 89.6362 },
            'Lalmonirhat': { latitude: 25.9165, longitude: 89.4532 },
            'Nilphamari': { latitude: 25.9318, longitude: 88.8560 },
            'Panchagarh': { latitude: 26.3411, longitude: 88.5542 },
            'Thakurgaon': { latitude: 26.0336, longitude: 88.4617 },
            'Mymensingh': { latitude: 24.7471, longitude: 90.4203 },
            'Jamalpur': { latitude: 24.9375, longitude: 89.9378 },
            'Netrokona': { latitude: 24.8709, longitude: 90.7279 },
            'Sherpur': { latitude: 25.0205, longitude: 90.0153 }
        };

        mapData.forEach(item => {
            const cityName = item.id;
            const val = item[metric] || 0;

            let lat = item.lat;
            let lng = item.lng;

            if ((!lat || !lng) && cityCoords[cityName]) {
                lat = cityCoords[cityName].latitude;
                lng = cityCoords[cityName].longitude;
            }

            if (lat && lng && val > 0) {
                let r = 3;
                if (maxVal > 0) r = 3 + (val / maxVal) * 20;

                let vStr = "";
                if (metric === 'value') vStr = this.formatCurrency(val);
                else {
                    vStr = val + " " + (labelSuffix || (metric === 'count' ? "Patients" : "Count"));
                }

                chartData.push({
                    title: cityName,
                    geometry: { type: "Point", coordinates: [lng, lat] },
                    value: val,
                    valueStr: vStr,
                    radius: r
                });
            }
        });

        pointSeries.data.setAll(chartData);
        chart.appear(1000, 100);
    }

    createChart(refName, type, data, options) {
        const ref = this.chartRefs[refName];
        if (!ref || !ref.el) return;
        const canvas = ref.el;

        if (this.charts[refName]) this.charts[refName].destroy();

        const defaultOptions = {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'bottom' }
            }
        };

        this.charts[refName] = new Chart(canvas, {
            type: type,
            data: data,
            options: { ...defaultOptions, ...options }
        });
    }
}

DashboardAnalytics.template = xml`
    <div class="o_dashboard_analytics container-fluid">
        <!-- Navigation Tabs -->
        <ul class="nav nav-tabs mb-4">
            <li class="nav-item">
                <a t-attf-class="nav-link #{state.activeTab === 'overview' ? 'active' : ''}" href="#" t-on-click="() => this.setActiveTab('overview')">Overview</a>
            </li>
            <li class="nav-item">
                <a t-attf-class="nav-link #{state.activeTab === 'service' ? 'active' : ''}" href="#" t-on-click="() => this.setActiveTab('service')">Service Analysis</a>
            </li>
            <li class="nav-item">
                <a t-attf-class="nav-link #{state.activeTab === 'geo' ? 'active' : ''}" href="#" t-on-click="() => this.setActiveTab('geo')">Geographic Analytics</a>
            </li>
            <li class="nav-item">
                <a t-attf-class="nav-link #{state.activeTab === 'performance' ? 'active' : ''}" href="#" t-on-click="() => this.setActiveTab('performance')">Performance</a>
            </li>
            <li class="nav-item">
                <a t-attf-class="nav-link #{state.activeTab === 'financial' ? 'active' : ''}" href="#" t-on-click="() => this.setActiveTab('financial')">Financials</a>
            </li>
        </ul>

         <!-- 1. Overview -->
        <div t-if="state.activeTab === 'overview'" class="row fade-in">
             <div class="col-md-12 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Service Distribution</h5>
                       <div style="height: 300px;"><canvas t-ref="serviceChart"/></div>
                   </div>
               </div>
           </div>
        </div>

        <!-- 2. Service Analysis -->
        <div t-if="state.activeTab === 'service'" class="row fade-in">
             <div class="col-md-6 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">By Department</h5>
                       <div style="height: 300px;"><canvas t-ref="departmentChart"/></div>
                   </div>
               </div>
           </div>
           <div class="col-md-6 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">By Procedure</h5>
                       <div style="height: 300px;"><canvas t-ref="procedureChart"/></div>
                   </div>
               </div>
           </div>
           <div class="col-md-12 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Top 5 Treatments</h5>
                       <div style="height: 300px;"><canvas t-ref="treatmentsChart"/></div>
                   </div>
               </div>
           </div>
            <div class="col-md-12 mb-4">
                <div class="card shadow-sm h-100">
                    <div class="card-body">
                        <h5 class="card-title text-center text-secondary">Session Status (Comp vs Remain)</h5>
                        <div style="height: 300px;"><canvas t-ref="sessionStatusChart"/></div>
                    </div>
                </div>
            </div>
        </div>

        <!-- 3. Geographic Analytics (Consolidated) -->
        <div t-if="state.activeTab === 'geo'" class="row fade-in">
             <!-- Maps Section Row 1 -->
             <div class="col-md-6 mb-4">
                <div class="card shadow-sm h-100">
                    <div class="card-body">
                        <h5 class="card-title text-center text-secondary">Revenue by District (Heatmap)</h5>
                        <div t-ref="mapRevDiv" style="height: 400px; width: 100%;"></div>
                    </div>
                </div>
             </div>
             <div class="col-md-6 mb-4">
                <div class="card shadow-sm h-100">
                    <div class="card-body">
                        <h5 class="card-title text-center text-secondary">Patient Volume by District</h5>
                        <div t-ref="mapPatDiv" style="height: 400px; width: 100%;"></div>
                    </div>
                </div>
             </div>
             
             <!-- Maps Section Row 2 -->
             <div class="col-md-6 mb-4">
                <div class="card shadow-sm h-100">
                    <div class="card-body">
                        <h5 class="card-title text-center text-secondary">Department Diversity</h5>
                        <div t-ref="mapDeptDiv" style="height: 400px; width: 100%;"></div>
                    </div>
                </div>
             </div>
             <div class="col-md-6 mb-4">
                <div class="card shadow-sm h-100">
                    <div class="card-body">
                        <h5 class="card-title text-center text-secondary">Procedure/Product Diversity</h5>
                        <div t-ref="mapProdDiv" style="height: 400px; width: 100%;"></div>
                    </div>
                </div>
             </div>

             <div class="w-100 my-3 border-top"></div>

             <!-- Division Analysis -->
            <div class="col-md-6 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Revenue by Division</h5>
                       <div style="height: 300px;"><canvas t-ref="divisionChart"/></div>
                   </div>
               </div>
           </div>
           <div class="col-md-6 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Division Data</h5>
                       <div class="table-responsive" style="max-height: 300px; overflow-y: auto;">
                           <table class="table table-sm table-striped">
                               <thead>
                                   <tr>
                                       <th>Division</th>
                                       <th class="text-end">Revenue</th>
                                       <th class="text-end">Patients</th>
                                   </tr>
                               </thead>
                               <tbody>
                                   <t t-if="state.stats.geo_lists and state.stats.geo_lists.division">
                                       <tr t-foreach="state.stats.geo_lists.division" t-as="item" t-key="item.name">
                                           <td><t t-esc="item.name"/></td>
                                           <td class="text-end"><t t-esc="formatCurrency(item.revenue)"/></td>
                                           <td class="text-end"><t t-esc="item.patient_count"/></td>
                                       </tr>
                                   </t>
                               </tbody>
                           </table>
                       </div>
                   </div>
               </div>
           </div>

           <!-- District Analysis -->
           <div class="col-md-6 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Revenue by District</h5>
                       <div style="height: 300px;"><canvas t-ref="districtChart"/></div>
                   </div>
               </div>
           </div>
           <div class="col-md-6 mb-4">
                <div class="card shadow-sm h-100">
                    <div class="card-body">
                        <h5 class="card-title text-center text-secondary">District Data</h5>
                        <div class="table-responsive" style="max-height: 300px; overflow-y: auto;">
                            <table class="table table-sm table-striped">
                                <thead>
                                    <tr>
                                        <th>District</th>
                                        <th class="text-end">Revenue</th>
                                        <th class="text-end">Patients</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <t t-if="state.stats.geo_lists and state.stats.geo_lists.district">
                                        <tr t-foreach="state.stats.geo_lists.district" t-as="item" t-key="item.name">
                                            <td><t t-esc="item.name"/></td>
                                            <td class="text-end"><t t-esc="formatCurrency(item.revenue)"/></td>
                                            <td class="text-end"><t t-esc="item.patient_count"/></td>
                                        </tr>
                                    </t>
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Thana Analysis -->
            <div class="col-md-6 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Revenue by Thana/Upazila</h5>
                       <div style="height: 300px;"><canvas t-ref="thanaChart"/></div>
                   </div>
               </div>
           </div>
           <div class="col-md-6 mb-4">
                <div class="card shadow-sm h-100">
                    <div class="card-body">
                        <h5 class="card-title text-center text-secondary">Thana Data</h5>
                        <div class="table-responsive" style="max-height: 300px; overflow-y: auto;">
                            <table class="table table-sm table-striped">
                                <thead>
                                    <tr>
                                        <th>Thana</th>
                                        <th class="text-end">Revenue</th>
                                        <th class="text-end">Patients</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <t t-if="state.stats.geo_lists and state.stats.geo_lists.thana">
                                        <tr t-foreach="state.stats.geo_lists.thana" t-as="item" t-key="item.name">
                                            <td><t t-esc="item.name"/></td>
                                            <td class="text-end"><t t-esc="formatCurrency(item.revenue)"/></td>
                                            <td class="text-end"><t t-esc="item.patient_count"/></td>
                                        </tr>
                                    </t>
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </div>
            

        </div>

        <!-- 4. Performance -->
        <div t-if="state.activeTab === 'performance'" class="row fade-in">
             <div class="col-md-6 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Executive Summary (Booked By)</h5>
                       <div style="height: 300px;"><canvas t-ref="executiveChart"/></div>
                   </div>
               </div>
           </div>
           <div class="col-md-6 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Provider Summary (Treatment By)</h5>
                       <div style="height: 300px;"><canvas t-ref="providerChart"/></div>
                   </div>
               </div>
           </div>
           <div class="col-md-12 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Top Consultants (Revenue)</h5>
                       <div style="height: 300px;"><canvas t-ref="consultantChart"/></div>
                   </div>
               </div>
           </div>
        </div>

        <!-- 5. Financials -->
        <div t-if="state.activeTab === 'financial'" class="row fade-in">
             <div class="col-md-6 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Revenue Source Split</h5>
                       <div style="height: 300px;"><canvas t-ref="revenueSourceChart"/></div>
                   </div>
               </div>
           </div>
           <div class="col-md-6 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Top Customers</h5>
                       <div style="height: 300px;"><canvas t-ref="topCustomersChart"/></div>
                   </div>
               </div>
           </div>
           <div class="col-md-4 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Quotations Status</h5>
                       <div style="height: 250px;"><canvas t-ref="quotationChart"/></div>
                   </div>
               </div>
           </div>
           <div class="col-md-4 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Booking Status</h5>
                       <div style="height: 250px;"><canvas t-ref="bookingChart"/></div>
                   </div>
               </div>
           </div>
            <div class="col-md-4 mb-4">
                <div class="card shadow-sm h-100">
                    <div class="card-body">
                        <h5 class="card-title text-center text-secondary">Payment Status</h5>
                        <div style="height: 250px;"><canvas t-ref="paymentStatusChart"/></div>
                    </div>
                </div>
            </div>
           <div class="col-md-4 mb-4">
               <div class="card shadow-sm h-100">
                   <div class="card-body">
                       <h5 class="card-title text-center text-secondary">Referral Discounts</h5>
                       <div style="height: 250px;"><canvas t-ref="referralChart"/></div>
                   </div>
               </div>
           </div>
        </div>
    </div>
    <style>
        .fade-in {
            animation: fadeIn 0.5s;
        }
        @keyframes fadeIn {
            from { opacity: 0; }
            to { opacity: 1; }
        }
        .nav-link.active {
            font-weight: bold;
            border-bottom: 3px solid #007bff;
        }
    </style>
`;

DashboardAnalytics.props = {
    ...standardFieldProps,
};

export const dashboardAnalytics = {
    component: DashboardAnalytics,
    supportedTypes: ["text", "char"],
};

registry.category("fields").add("hospital_dashboard_analytics", dashboardAnalytics);