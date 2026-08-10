/** @odoo-module **/
import { registry } from "@web/core/registry";
import { Component } from "@odoo/owl";
import { onWillStart, useState, useEffect } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { loadJS } from "@web/core/assets";

export class CrmDashboard extends Component {
    setup() {
        super.setup(...arguments);
        this.orm = useService("orm");
        this.action = useService("action");

        this.state = useState({
            period: 'month',
            customStartDate: new Date().toISOString().split('T')[0],
            customEndDate: new Date().toISOString().split('T')[0],
            isLoading: false,

            // Initialize with empty data
            leads_by_stage: {},
            leads_by_salesperson: [],
            leads_by_city: {},
            leads_by_month: {},
            activities: {
                appointments: 0,
                calls: 0
            },
            total_revenue: 0,
            lost_opportunities: 0,

            // Tables data
            leads_by_campaign: {},
            leads_by_medium: {},
            leads_by_source: {},
            revenue_by_salesperson: [],
            top_countries: [],
            recent_activities: [],
            upcoming_activities: [],
            // Tables data
            leads_by_campaign: {},
            leads_by_medium: {},
            leads_by_source: {},
            revenue_by_salesperson: [],
            top_countries: [],
            recent_activities: [],
            upcoming_activities: [],
            total_followup_activities: 0,
            total_hair_transplant: 0,

            // Dynamic Mapping
            city_mappings: {}
        });

        this.charts = {}; // Store chart instances
        this.root = null; // Store map root

        onWillStart(async () => {
            await loadJS("/web/static/lib/Chart/Chart.js");
            await this.loadDashboardData();
        });

        useEffect(() => {
            if (this.state.period) {
                if (this.state.period !== 'custom') {
                    this.loadDashboardData();
                } else if (this.state.customStartDate && this.state.customEndDate) {
                    this.loadDashboardData();
                }
            }
        }, () => [this.state.period, this.state.customStartDate, this.state.customEndDate]);

        // Cleanup charts on destroy
        useEffect(() => {
            return () => {
                if (this.charts.leadsByStage) this.charts.leadsByStage.destroy();
                if (this.root) this.root.dispose();
            };
        }, () => []);
    }

    getDateDomain() {
        const now = new Date();
        let startDate;

        switch (this.state.period) {
            case 'today':
                startDate = new Date(now.getFullYear(), now.getMonth(), now.getDate());
                break;
            case 'week':
                startDate = new Date(now.getFullYear(), now.getMonth(), now.getDate() - now.getDay());
                break;
            case 'month':
                startDate = new Date(now.getFullYear(), now.getMonth(), 1);
                break;
            case 'quarter':
                const quarter = Math.floor(now.getMonth() / 3);
                startDate = new Date(now.getFullYear(), quarter * 3, 1);
                break;
            case 'year':
                startDate = new Date(now.getFullYear(), 0, 1);
                break;
            case 'custom':
                if (this.state.customStartDate) {
                    return [
                        ['create_date', '>=', this.state.customStartDate],
                        ['create_date', '<=', this.state.customEndDate || this.state.customStartDate]
                    ];
                }
                return [];
            default:
                return [];
        }

        return [['create_date', '>=', startDate.toISOString().split('T')[0]]];
    }

    normalizeCity(city) {
        if (!city) return 'No City';
        const lowerCity = city.toLowerCase().trim();

        // 1. Check Dynamic Mappings (from DB)
        if (this.state.city_mappings[lowerCity]) {
            return this.state.city_mappings[lowerCity];
        }

        // 2. Dictionary mapping for correction (V2 - Extended Fallback)
        const mapping = {
            'dheka': 'Dhaka',
            'dakha': 'Dhaka',
            'daka': 'Dhaka',
            'chittagong': 'Chattogram',
            'chattagram': 'Chattogram',
            'chattogram': 'Chattogram',
            'chattogran': 'Chattogram', // Fix typo
            'coxs bazar': "Cox's Bazar",
            'cox bazar': "Cox's Bazar",
            'comilla': 'Cumilla',
            'cumilla': 'Cumilla',
            'barisal': 'Barishal',
            'jessore': 'Jashore',
            'bogura': 'Bogura',
            'mymensingh': 'Mymensingh',
            'mymansing': 'Mymensingh',
            'maymansing': 'Mymensingh', // Fix typo
            'sylhet': 'Sylhet',
            'syllet': 'Sylhet', // Fix typo
            'khulna': 'Khulna',
            'rajshahi': 'Rajshahi',
            'rangpur': 'Rangpur',
            'kishorgange': 'Kishoreganj',
            'shibcor': 'Shibchar',
            'sirajgange': 'Sirajganj',
            'habigange': 'Habiganj',
            'habigang': 'Habiganj',
            'teknaf': 'Teknaf',
            'feni': 'Feni',
            'nilfamari': 'Nilphamari',
            "nilfamari'": 'Nilphamari', // Fix quote
            'noakhali': 'Noakhali',
            'narsingdi': 'Narsingdi',
            'patuakhali': 'Patuakhali'
        };

        // Check mapping
        for (const [typo, correct] of Object.entries(mapping)) {
            if (lowerCity.includes(typo)) return correct;
        }

        // Return capitalized original if no map found
        // Capitalize first letter of each word
        return city.replace(/\w\S*/g, (w) => (w.replace(/^\w/, (c) => c.toUpperCase())));
    }

    renderCharts() {
        // Helper to destroy if exists
        const destroyChart = (chartInstance) => {
            if (chartInstance) chartInstance.destroy();
        };

        const colors = ['#71639e', '#5b4f80', '#9c88ff', '#fbc531', '#4cd137', '#487eb0', '#e84118', '#f5f6fa', '#7f8fa6'];

        // --- 1. Leads by Stage (Bar Chart) ---
        const ctxStage = document.getElementById('leadsByStageChart');
        if (ctxStage) {
            destroyChart(this.charts.leadsByStage);
            const labels = Object.keys(this.state.leads_by_stage);
            const data = Object.values(this.state.leads_by_stage);

            this.charts.leadsByStage = new Chart(ctxStage, {
                type: 'bar',
                data: {
                    labels: labels,
                    datasets: [{
                        label: 'Leads',
                        data: data,
                        backgroundColor: '#71639e',
                        borderColor: '#5b4f80',
                        borderWidth: 1
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: { y: { beginAtZero: true } }
                }
            });
        }

        // --- 2. Leads by Source (Pie Chart) ---
        const ctxSource = document.getElementById('leadsBySourceChart');
        if (ctxSource) {
            destroyChart(this.charts.leadsBySource);
            // Sort by value desc
            const entries = Object.entries(this.state.leads_by_source).sort((a, b) => b[1] - a[1]);

            this.charts.leadsBySource = new Chart(ctxSource, {
                type: 'pie',
                data: {
                    labels: entries.map(e => e[0]),
                    datasets: [{
                        data: entries.map(e => e[1]),
                        backgroundColor: colors
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { position: 'right' } }
                }
            });
        }

        // --- 3. Leads by Medium (Doughnut Chart) ---
        const ctxMedium = document.getElementById('leadsByMediumChart');
        if (ctxMedium) {
            destroyChart(this.charts.leadsByMedium);
            const entries = Object.entries(this.state.leads_by_medium).sort((a, b) => b[1] - a[1]);

            this.charts.leadsByMedium = new Chart(ctxMedium, {
                type: 'doughnut',
                data: {
                    labels: entries.map(e => e[0]),
                    datasets: [{
                        data: entries.map(e => e[1]),
                        backgroundColor: colors
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { position: 'right' } }
                }
            });
        }

        // --- 4. Leads by Campaign (Bar Chart) ---
        const ctxCampaign = document.getElementById('leadsByCampaignChart');
        if (ctxCampaign) {
            destroyChart(this.charts.leadsByCampaign);
            const entries = Object.entries(this.state.leads_by_campaign).sort((a, b) => b[1] - a[1]).slice(0, 5); // Top 5

            this.charts.leadsByCampaign = new Chart(ctxCampaign, {
                type: 'bar',
                data: {
                    labels: entries.map(e => e[0]),
                    datasets: [{
                        label: 'Leads',
                        data: entries.map(e => e[1]),
                        backgroundColor: '#4cd137'
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    indexAxis: 'y', // Horizontal
                }
            });
        }

        // --- 5. Activities (Bar Chart) ---
        const ctxActivities = document.getElementById('activitiesChart');
        if (ctxActivities) {
            destroyChart(this.charts.activities);
            // Calculate breakdown from state.activities
            const labels = ['Appointments', 'Calls', 'Follow-ups'];
            const data = [
                this.state.activities.appointments || 0,
                this.state.activities.calls || 0,
                this.state.total_followup_activities || 0
            ];

            this.charts.activities = new Chart(ctxActivities, {
                type: 'bar',
                data: {
                    labels: labels,
                    datasets: [{
                        label: 'Count',
                        data: data,
                        backgroundColor: ['#e1b12c', '#0097e6', '#44bd32']
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: { y: { beginAtZero: true } }
                }
            });
        }

        // --- 6. Top 10 Cities (Horizontal Bar) ---
        const ctxCity = document.getElementById('leadsByCityChart');
        if (ctxCity) {
            destroyChart(this.charts.leadsByCity);
            const entries = Object.entries(this.state.leads_by_city).sort((a, b) => b[1] - a[1]).slice(0, 10);

            this.charts.leadsByCity = new Chart(ctxCity, {
                type: 'bar',
                data: {
                    labels: entries.map(e => e[0]),
                    datasets: [{
                        label: 'Leads',
                        data: entries.map(e => e[1]),
                        backgroundColor: '#273c75'
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    indexAxis: 'y'
                }
            });
        }
    }

    renderMap() {
        if (typeof am5 === 'undefined') return;

        // Dispose previous map if exists
        if (this.root) {
            this.root.dispose();
        }

        const cityData = [];
        // Map city names to coordinates (Approximate Lat/Long for all 64 Districts of Bangladesh)
        const cityCoords = {
            // Division: Dhaka
            'Dhaka': { latitude: 23.8103, longitude: 90.4125 },
            'Faridpur': { latitude: 23.6071, longitude: 89.8429 },
            'Gazipur': { latitude: 24.0950, longitude: 90.4125 },
            'Gopalganj': { latitude: 23.0051, longitude: 89.8266 },
            'Kishoreganj': { latitude: 24.4260, longitude: 90.9821 },
            'Madaripur': { latitude: 23.2393, longitude: 90.1870 },
            'Shibchar': { latitude: 23.3500, longitude: 90.1667 }, // Maintained as per user data
            'Manikganj': { latitude: 23.8644, longitude: 90.0047 },
            'Munshiganj': { latitude: 23.5422, longitude: 90.5305 },
            'Narayanganj': { latitude: 23.6337, longitude: 90.4964 },
            'Narsingdi': { latitude: 23.9322, longitude: 90.7154 },
            'Rajbari': { latitude: 23.7574, longitude: 89.6445 },
            'Shariatpur': { latitude: 23.2423, longitude: 90.4348 },
            'Tangail': { latitude: 24.2513, longitude: 89.9167 },

            // Division: Chattogram
            'Chattogram': { latitude: 22.3569, longitude: 91.7832 },
            'Bandarban': { latitude: 22.1953, longitude: 92.2184 },
            'Brahmanbaria': { latitude: 23.9870, longitude: 91.1083 },
            'Chandpur': { latitude: 23.2709, longitude: 90.8510 },
            'Cumilla': { latitude: 23.4607, longitude: 91.1809 },
            "Cox's Bazar": { latitude: 21.4272, longitude: 92.0058 },
            'Teknaf': { latitude: 20.8583, longitude: 92.2979 }, // Maintained
            'Feni': { latitude: 23.0186, longitude: 91.3966 },
            'Khagrachhari': { latitude: 23.1193, longitude: 91.9847 },
            'Lakshmipur': { latitude: 22.9425, longitude: 90.8282 },
            'Noakhali': { latitude: 22.8724, longitude: 91.0973 },
            'Rangamati': { latitude: 22.6533, longitude: 92.1789 },

            // Division: Rajshahi
            'Rajshahi': { latitude: 24.3636, longitude: 88.6241 },
            'Bogura': { latitude: 24.8481, longitude: 89.3730 },
            'Joypurhat': { latitude: 25.1024, longitude: 89.0255 },
            'Naogaon': { latitude: 24.9137, longitude: 88.7531 },
            'Natore': { latitude: 24.4206, longitude: 89.0006 },
            'Chapainawabganj': { latitude: 24.5965, longitude: 88.2775 },
            'Pabna': { latitude: 24.0040, longitude: 89.2500 },
            'Sirajganj': { latitude: 24.4534, longitude: 89.6996 },

            // Division: Khulna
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

            // Division: Barishal
            'Barishal': { latitude: 22.7010, longitude: 90.3535 },
            'Barguna': { latitude: 22.1520, longitude: 90.1199 },
            'Bhola': { latitude: 22.6859, longitude: 90.6483 },
            'Jhalokati': { latitude: 22.6406, longitude: 90.1987 },
            'Patuakhali': { latitude: 22.3596, longitude: 90.3299 },
            'Pirojpur': { latitude: 22.5841, longitude: 89.9720 },

            // Division: Sylhet
            'Sylhet': { latitude: 24.8949, longitude: 91.8687 },
            'Habiganj': { latitude: 24.3840, longitude: 91.4169 },
            'Moulvibazar': { latitude: 24.4829, longitude: 91.7774 },
            'Sunamganj': { latitude: 25.0658, longitude: 91.3956 },

            // Division: Rangpur
            'Rangpur': { latitude: 25.7439, longitude: 89.2752 },
            'Dinajpur': { latitude: 25.6217, longitude: 88.6355 },
            'Gaibandha': { latitude: 25.3288, longitude: 89.5281 },
            'Kurigram': { latitude: 25.8054, longitude: 89.6362 },
            'Lalmonirhat': { latitude: 25.9165, longitude: 89.4532 },
            'Nilphamari': { latitude: 25.9318, longitude: 88.8560 },
            'Panchagarh': { latitude: 26.3411, longitude: 88.5542 },
            'Thakurgaon': { latitude: 26.0336, longitude: 88.4617 },

            // Division: Mymensingh
            'Mymensingh': { latitude: 24.7471, longitude: 90.4203 },
            'Jamalpur': { latitude: 24.9375, longitude: 89.9378 },
            'Netrokona': { latitude: 24.8709, longitude: 90.7279 },
            'Sherpur': { latitude: 25.0205, longitude: 90.0153 }
        };

        for (const [city, count] of Object.entries(this.state.leads_by_city)) {
            if (cityCoords[city]) {
                cityData.push({
                    title: city,
                    geometry: { type: "Point", coordinates: [cityCoords[city].longitude, cityCoords[city].latitude] },
                    value: count
                });
            }
        }

        // Create root element
        // https://www.amcharts.com/docs/v5/getting-started/#Root_element
        let root = am5.Root.new("chartdiv");
        this.root = root;

        // Set themes
        // https://www.amcharts.com/docs/v5/concepts/themes/
        root.setThemes([
            am5themes_Animated.new(root)
        ]);

        // Create the map chart
        // https://www.amcharts.com/docs/v5/charts/map-chart/
        let chart = root.container.children.push(am5map.MapChart.new(root, {
            panX: "translateX",
            panY: "translateY",
            projection: am5map.geoMercator()
        }));

        // Create main polygon series for countries
        // https://www.amcharts.com/docs/v5/charts/map-chart/map-polygon-series/
        let polygonSeries = chart.series.push(am5map.MapPolygonSeries.new(root, {
            geoJSON: am5geodata_bangladeshHigh
        }));

        polygonSeries.mapPolygons.template.setAll({
            tooltipText: "{name}",
            toggleKey: "active",
            interactive: true,
            fill: am5.color(0xdadada),
            stroke: am5.color(0xffffff),
            strokeWidth: 1.5,
        });

        polygonSeries.mapPolygons.template.states.create("hover", {
            fill: am5.color(0x6771dc)
        });

        // Add point series for cities
        let pointSeries = chart.series.push(am5map.MapPointSeries.new(root, {}));

        pointSeries.bullets.push(function () {
            let container = am5.Container.new(root, {});

            let circle = container.children.push(am5.Circle.new(root, {
                radius: 5,
                fill: am5.color(0xff0000),
                tooltipText: "{title}: {value} Leads"
            }));

            // Pulse animation
            circle.animate({
                key: "radius",
                to: Math.min(20, 10 + Math.random() * 10),
                duration: 2000,
                easing: am5.ease.out(am5.ease.cubic),
                loops: Infinity
            });
            circle.animate({
                key: "opacity",
                to: 0,
                from: 1,
                duration: 2000,
                easing: am5.ease.out(am5.ease.cubic),
                loops: Infinity
            });

            // Add Label
            container.children.push(am5.Label.new(root, {
                text: "{value}",
                fill: am5.color(0xffffff), // White text
                fontSize: 10,
                centerX: am5.p50,
                centerY: am5.p50,
                populateText: true
            }));

            return am5.Bullet.new(root, {
                sprite: container
            });
        });

        pointSeries.data.setAll(cityData);

        // Zoom to Bangladesh
        chart.appear(1000, 100);
    }

    async loadDashboardData() {
        this.state.isLoading = true;

        try {
            const dateDomain = this.getDateDomain();

            // Fetch leads by stage with date filter
            const leads = await this.orm.searchRead(
                'crm.lead',
                dateDomain,
                ['stage_id', 'expected_revenue', 'type', 'campaign_id', 'medium_id', 'source_id', 'user_id', 'city', 'tag_ids']
            );

            // Fetch City Mappings
            const mappings = await this.orm.searchRead(
                'crm.city.mapping',
                [],
                ['input_city', 'district_id']
            );

            // Create mapping dictionary
            const dynamicMapping = {};
            mappings.forEach(m => {
                if (m.input_city && m.district_id) {
                    dynamicMapping[m.input_city.toLowerCase().trim()] = m.district_id;
                }
            });
            this.state.city_mappings = dynamicMapping;

            // Process leads by stage
            const stageCount = {};
            const campaignCount = {};
            const mediumCount = {};
            const sourceCount = {};
            const salespersonLeads = {};
            const cityCount = {};
            let totalRevenue = 0;
            let lostCount = 0;
            let hairTransplantCount = 0;

            leads.forEach(lead => {
                // Count by stage
                const stageName = lead.stage_id ? lead.stage_id[1] : 'No Stage';
                stageCount[stageName] = (stageCount[stageName] || 0) + 1;

                // Count lost opportunities
                if (lead.type === 'opportunity' && stageName === 'Lost') {
                    lostCount++;
                }

                // Sum revenue for won opportunities
                if (lead.type === 'opportunity' && stageName === 'Won') {
                    totalRevenue += lead.expected_revenue || 0;
                }

                // Count by campaign
                const campaignName = lead.campaign_id ? lead.campaign_id[1] : 'No Campaign';
                campaignCount[campaignName] = (campaignCount[campaignName] || 0) + 1;

                // Count by medium
                const mediumName = lead.medium_id ? lead.medium_id[1] : 'No Medium';
                mediumCount[mediumName] = (mediumCount[mediumName] || 0) + 1;

                // Count by source
                const sourceName = lead.source_id ? lead.source_id[1] : 'No Source';
                sourceCount[sourceName] = (sourceCount[sourceName] || 0) + 1;

                // Count by city (NORMALIZED)
                const rawCity = lead.city || 'No City';
                const cityName = this.normalizeCity(rawCity);
                cityCount[cityName] = (cityCount[cityName] || 0) + 1;

                // Count by salesperson
                const salespersonId = lead.user_id ? lead.user_id[0] : 0;
                const salespersonName = lead.user_id ? lead.user_id[1] : 'Unassigned';

                if (!salespersonLeads[salespersonId]) {
                    salespersonLeads[salespersonId] = {
                        id: salespersonId,
                        name: salespersonName,
                        leads_count: 0,
                        opportunities_count: 0
                    };
                }

                salespersonLeads[salespersonId].leads_count++;
                if (lead.type === 'opportunity') {
                    salespersonLeads[salespersonId].opportunities_count++;
                }
            });

            // Fetch hair transplant leads by checking tags with date filter
            const hairTransplantLeads = await this.orm.searchRead(
                'crm.lead',
                [['tag_ids.name', 'ilike', 'hair transplant'], ...dateDomain],
                ['id']
            );
            hairTransplantCount = hairTransplantLeads.length;

            // Fetch activities with date filter
            const activities = await this.orm.searchRead(
                'mail.activity',
                [['res_model', '=', 'crm.lead'], ...dateDomain],
                ['activity_type_id', 'summary', 'user_id', 'res_id', 'date_deadline', 'create_date']
            );

            let appointmentCount = 0;
            let callCount = 0;
            let followupCount = 0;

            activities.forEach(activity => {
                const typeName = activity.activity_type_id ? activity.activity_type_id[1].toLowerCase() : '';
                const summary = activity.summary ? activity.summary.toLowerCase() : '';

                if (typeName.includes('appointment')) {
                    appointmentCount++;
                } else if (typeName.includes('call')) {
                    callCount++;
                }

                // Count follow-up activities
                if (typeName.includes('follow') || summary.includes('follow')) {
                    followupCount++;
                }
            });

            // Fetch recent activities with lead names and date filter
            const recentActivitiesDateFilter = this.state.period === 'week'
                ? new Date(Date.now() - 7 * 24 * 60 * 60 * 1000).toISOString().split('T')[0]
                : dateDomain.length > 0
                    ? dateDomain[0][2]
                    : new Date(Date.now() - 7 * 24 * 60 * 60 * 1000).toISOString().split('T')[0];

            const recentActivities = await this.orm.searchRead(
                'mail.activity',
                [
                    ['res_model', '=', 'crm.lead'],
                    ['create_date', '>=', recentActivitiesDateFilter]
                ],
                ['activity_type_id', 'summary', 'user_id', 'res_id', 'create_date'],
                { limit: 10, order: 'create_date desc' }
            );

            // Get lead names for recent activities
            const leadIds = recentActivities.map(activity => activity.res_id).filter(id => id);
            const leadsData = leadIds.length > 0 ? await this.orm.searchRead(
                'crm.lead',
                [['id', 'in', leadIds]],
                ['id', 'name']
            ) : [];

            const leadNameMap = {};
            leadsData.forEach(lead => {
                leadNameMap[lead.id] = lead.name;
            });

            // Process recent activities
            const processedActivities = recentActivities.map(activity => {
                const createDate = new Date(activity.create_date);
                const day = createDate.getDate().toString().padStart(2, '0');
                const month = createDate.toLocaleDateString('en-US', { month: 'short' });

                return {
                    id: activity.id,
                    day: day,
                    month: month,
                    type: activity.activity_type_id ? activity.activity_type_id[1] : 'Activity',
                    name: leadNameMap[activity.res_id] || 'Unknown Lead',
                    summary: activity.summary || 'No summary',
                    rep: activity.user_id ? activity.user_id[1] : 'Unassigned'
                };
            });

            // Update state
            this.state.leads_by_stage = stageCount;
            this.state.leads_by_campaign = campaignCount;
            this.state.leads_by_medium = mediumCount;
            this.state.leads_by_source = sourceCount;
            this.state.leads_by_city = cityCount;
            this.state.leads_by_salesperson = Object.values(salespersonLeads); // Convert to array
            this.state.activities.appointments = appointmentCount;
            this.state.activities.calls = callCount;
            this.state.total_revenue = totalRevenue;
            this.state.lost_opportunities = lostCount;
            this.state.recent_activities = processedActivities; // Use dynamic data
            this.state.total_followup_activities = followupCount;
            this.state.total_hair_transplant = hairTransplantCount;

            // Fetch real revenue by salesperson data with date filter
            const revenueData = await this.orm.readGroup(
                'crm.lead',
                [['type', '=', 'opportunity'], ['stage_id.name', '=', 'Won'], ...dateDomain],
                ['expected_revenue:sum', 'user_id'],
                ['user_id']
            );

            const revenueBySalesperson = revenueData.map(item => ({
                id: item.user_id ? item.user_id[0] : 0,
                name: item.user_id ? item.user_id[1] : 'Unassigned',
                revenue: item.expected_revenue || 0
            }));

            this.state.revenue_by_salesperson = revenueBySalesperson;

            // Fetch real top countries data with date filter
            const countryData = await this.orm.readGroup(
                'crm.lead',
                [['type', '=', 'opportunity'], ['stage_id.name', '=', 'Won'], ...dateDomain],
                ['expected_revenue:sum', 'country_id'],
                ['country_id']
            );

            const topCountries = countryData
                .map(item => ({
                    name: item.country_id ? item.country_id[1] : 'Unknown',
                    revenue: item.expected_revenue || 0,
                    count: item.country_id__count || 0
                }))
                .sort((a, b) => b.revenue - a.revenue)
                .slice(0, 5);

            this.state.top_countries = topCountries;

            // RENDER CHARTS AND MAP
            // Delay slightly to ensure DOM is ready
            setTimeout(() => {
                this.renderCharts();
                this.renderMap();
            }, 100);

        } catch (error) {
            console.error('Error loading dashboard data:', error);
        } finally {
            this.state.isLoading = false;
        }
    }

    onChangePeriod(event) {
        // If changing period selector or custom date inputs, state updates automatically via t-model.
        // The useEffect hook will detect changes and trigger reload.
    }

    formatCurrency(amount) {
        return new Intl.NumberFormat('en-US', {
            style: 'currency',
            currency: 'USD',
            minimumFractionDigits: 0,
            maximumFractionDigits: 0
        }).format(amount || 0);
    }

    getObjectEntries(obj) {
        return Object.entries(obj || {});
    }

    // Click handlers
    onClickLeads(stage) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: `Leads - ${stage}`,
            res_model: 'crm.lead',
            views: [[false, "list"], [false, "form"]],
            target: "current",
            domain: [['stage_id.name', '=', stage]]
        });
    }

    onClickSalespersonLeads(salespersonId) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Salesperson Leads",
            res_model: 'crm.lead',
            views: [[false, "list"], [false, "form"]],
            target: "current",
            domain: [['user_id', '=', salespersonId]]
        });
    }

    onClickActivities(type) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: `${type} Activities`,
            res_model: 'mail.activity',
            views: [[false, "list"], [false, "form"]],
            target: "current",
            domain: [
                ['res_model', '=', 'crm.lead'],
                ['activity_type_id.name', 'ilike', type]
            ]
        });
    }

    onClickRevenue() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Won Opportunities",
            res_model: 'crm.lead',
            views: [[false, "list"], [false, "form"]],
            target: "current",
            domain: [
                ['type', '=', 'opportunity'],
                ['stage_id.name', '=', 'Won']
            ]
        });
    }

    // NEW: Missing click handlers
    onClickFollowupActivities() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Follow-up Activities",
            res_model: 'mail.activity',
            views: [[false, "list"], [false, "form"]],
            target: "current",
            domain: [
                ['res_model', '=', 'crm.lead'],
                '|',
                ['activity_type_id.name', 'ilike', 'follow'],
                ['summary', 'ilike', 'follow']
            ]
        });
    }

    onClickHairTransplantLeads() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Hair Transplant Leads",
            res_model: 'crm.lead',
            views: [[false, "list"], [false, "form"]],
            target: "current",
            domain: [['tag_ids.name', 'ilike', 'hair transplant']]
        });
    }
}

CrmDashboard.template = 'CrmDashboard';
registry.category("actions").add("crm_dashboard", CrmDashboard);