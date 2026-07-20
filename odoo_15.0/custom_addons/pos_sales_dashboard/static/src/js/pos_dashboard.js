/** @odoo-module **/

import { registry } from "@web/core/registry";
// Odoo 15: OWL1 — components/hooks come from the global owl object
const { Component } = owl;
const { onWillStart, useState } = owl.hooks;
import { useService } from "@web/core/utils/hooks";

class PosDashboard extends Component {

    setup(){

        this.rpc = useService("rpc");
        // Odoo 15 has no orm service — emulate orm.call via the rpc service
        this.orm = { call: (model, method, args=[], kwargs={}) => this.rpc(`/web/dataset/call_kw/${model}/${method}`, { model, method, args, kwargs }) };

        this.state = useState({
            sales: 0,
            products: [],
            stores: [],
            store_report: [],
            payments: [],
            customers: [],

            sessions: [],
            all_sessions: [],

            total_order_count: 0,
            filter: "today",
            date_from: "",
            date_to: "",
            selected_session: false,

            // Company > Branch > Session(type) filters
            company_id: false,
            config_id: false,
            session_type: "",   // "" | "open" | "closed"
            companies: [],
            branches: [],
            open_sessions_list: [],
            closed_sessions_list: [],

            // grids
            discount_orders: [],
            cancelled_orders: [],

            notifications: [],
            notification_count: 0,
            showNotifications: false,

            user: {},
            current_datetime: "",

            dark_mode: localStorage.getItem("pos_dashboard_theme") === "dark",

            showSessionPopup: false,
            showProductPopup: false,
            showStoreRankingPopup: false,

            showProductDetails: false,
            product_details: [],

            store_ranking: [],
            showProductChart: false,
            showStorePopup: false,
            categories: [],
            showCategoryPopup: false,
            category_products: [],
            showCategoryProducts: false,
            currency: {},
            showStoreChart:false,
            open_sessions: 0,
            closed_sessions: 0,
            activity_feed: [],
            store_comparison: [],
            showCustomerPopup: false,
            filtered_products: [],
            top_cashiers: [],
            showCashierPopup: false,

            greeting: "",
            today_label: "",
        });

        // Greeting + date label (attendance-dashboard style top bar)
        const now = new Date();
        const hour = now.getHours();
        this.state.greeting =
            (hour < 12 ? "Good Morning" : hour < 17 ? "Good Afternoon" : "Good Evening") +
            ", let's check sales.";
        this.state.today_label = now.toLocaleDateString(undefined, {
            weekday: "long",
            year: "numeric",
            month: "long",
            day: "numeric",
        });

        onWillStart(async () => {
            await this.loadDashboard();
            //  setInterval(()=>{
            //     this.loadActivityFeed();
            // },5000); // refresh every 5 seconds
            
        });

    }


// ==============================
// SALES BY OUTLET — totals row
// ==============================

    get storeTotals(){
        const rows = this.state.store_report || [];
        const sum = (k) => rows.reduce((a, b) => a + (b[k] || 0), 0);
        const t = {
            orders: sum("orders"),
            guests: sum("guests"),
            gross: sum("gross"),
            untaxed: sum("untaxed"),
            tax: sum("tax"),
            discount: sum("discount"),
            ret_amt: sum("ret_amt"),
            ret_qty: sum("ret_qty"),
            items: sum("items"),
            customers: sum("customers"),
            cost: sum("cost"),
            profit: sum("profit"),
            cash: sum("cash"),
            card: sum("card"),
            other: sum("other"),
            tips: sum("tips"),
            rounding: sum("rounding"),
        };
        t.avg_order = t.orders ? t.gross / t.orders : 0;
        t.avg_guest = t.guests ? t.gross / t.guests : 0;
        return t;
    }

// ==============================
// THEME TOGGLE
// ==============================

    toggleTheme(){

        this.state.dark_mode = !this.state.dark_mode;

        if (this.state.dark_mode){
            localStorage.setItem("pos_dashboard_theme","dark");
        }else{
            localStorage.setItem("pos_dashboard_theme","light");
        }

    }

// toggle for store performance pie chart

    toggleStoreChart(){

        this.state.showStoreChart = !this.state.showStoreChart;

        if(this.state.showStoreChart){
            setTimeout(()=>{
                this.renderStoreChart();
            },100);
        }

    }
// ==============================
// LOAD DASHBOARD DATA
// ==============================
    async loadDashboard(){

        const sessionId = this.state.selected_session || false;

        const data = await this.orm.call(
            "pos.sales.dashboard",
            "get_dashboard_data",
            [this.state.filter, sessionId,
             this.state.date_from, this.state.date_to,
             this.state.company_id, this.state.config_id]
            );

        this.state.sales = data.total_sales;
        this.state.products = data.products;
        this.state.stores = data.stores;
        this.state.store_report = data.store_report || [];
        this.state.companies = data.companies || [];
        this.state.branches = data.branches || [];
        this.state.open_sessions_list = data.open_sessions_list || [];
        this.state.closed_sessions_list = data.closed_sessions_list || [];
        this.state.discount_orders = data.discount_orders || [];
        this.state.cancelled_orders = data.cancelled_orders || [];
        this.state.total_order_count = data.total_order_count;
        this.state.payments = data.payments;
        this.state.customers = data.customers;
        this.state.store_ranking = data.store_ranking || [];

        this.state.sessions = data.sessions;
        this.state.all_sessions = data.all_sessions;

        this.state.user = data.user;

        this.state.notifications = data.notifications || [];
        this.state.notification_count = data.notification_count || 0;
        this.state.categories = data.categories || [];
        this.state.currency = data.currency || {};
        this.state.open_sessions = data.open_sessions || 0;
        this.state.closed_sessions = data.closed_sessions || 0;
        this.state.store_comparison = data.store_comparison || [];
        this.state.filtered_products = data.products;
        this.state.top_cashiers = data.top_cashiers || [];


// render charts if enabled
        setTimeout(()=>{

            if(this.state.showProductChart){
                this.renderProductChart();
            }

            if(this.state.showStoreChart){
                this.renderStoreChart();
            }

            this.renderStoreComparisonChart();

        },50);

    }


// ==============================
// FILTER BUTTONS
// ==============================

    async changeFilter(ev){

        const filter = ev.currentTarget.dataset.filter;

        this.state.filter = filter;
        // a preset overrides any custom range
        this.state.date_from = "";
        this.state.date_to = "";

        await this.loadDashboard();

    }

// ==============================
// CUSTOM DATE RANGE
// ==============================

    async onDateFrom(ev){
        this.state.date_from = ev.target.value;
        await this.applyCustomRange();
    }

    async onDateTo(ev){
        this.state.date_to = ev.target.value;
        await this.applyCustomRange();
    }

    async applyCustomRange(){
        // only reload once both ends are picked
        if(this.state.date_from && this.state.date_to){
            this.state.filter = "custom";
            await this.loadDashboard();
        }
    }

    async clearCustomRange(){
        this.state.date_from = "";
        this.state.date_to = "";
        this.state.filter = "today";
        await this.loadDashboard();
    }




// load activity feed

    async loadActivityFeed(){

        const data = await this.orm.call(
            "pos.sales.dashboard",
            "get_activity_feed",
            []
            );

        this.state.activity_feed = data;

    }


// ==============================
// SESSION CHANGE
// ==============================

    async changeSession(ev){

        const value = ev.target.value;

        if(!value){
            this.state.selected_session = null;
        }else{
            this.state.selected_session = parseInt(value);
        }

        await this.loadDashboard();

    }

// ==============================
// COMPANY > BRANCH > SESSION FILTERS
// ==============================

    async onCompanyChange(ev){
        this.state.company_id = ev.target.value ? parseInt(ev.target.value) : false;
        // reset downstream selections
        this.state.config_id = false;
        this.state.session_type = "";
        this.state.selected_session = false;
        await this.loadDashboard();
    }

    async onBranchChange(ev){
        this.state.config_id = ev.target.value ? parseInt(ev.target.value) : false;
        this.state.session_type = "";
        this.state.selected_session = false;
        await this.loadDashboard();
    }

    // Session type toggle (Open / Closed) — click again to clear
    async onSessionType(type){
        this.state.session_type = (this.state.session_type === type) ? "" : type;
        this.state.selected_session = false;
        await this.loadDashboard();
    }

    // Pick a specific session from the (open/closed) list
    async onSessionPick(ev){
        this.state.selected_session = ev.target.value ? parseInt(ev.target.value) : false;
        await this.loadDashboard();
    }

    // branches = child companies of the selected main company
    get filteredBranches(){
        const cid = this.state.company_id;
        return (this.state.branches || []).filter(b => !cid || b.root_id === cid);
    }

    // sessions filtered by main company (root) and/or the chosen branch company
    get filteredOpenSessions(){
        const cid = this.state.company_id, bid = this.state.config_id;
        return (this.state.open_sessions_list || []).filter(
            s => (!cid || s.root_id === cid) && (!bid || s.company_id === bid));
    }

    get filteredClosedSessions(){
        const cid = this.state.company_id, bid = this.state.config_id;
        return (this.state.closed_sessions_list || []).filter(
            s => (!cid || s.root_id === cid) && (!bid || s.company_id === bid));
    }

    // Session list for the active toggle
    get sessionOptions(){
        if(this.state.session_type === "open") return this.filteredOpenSessions;
        if(this.state.session_type === "closed") return this.filteredClosedSessions;
        return [];
    }

// ==============================
// NOTIFICATIONS
// ==============================

    toggleNotifications(){
        this.state.showNotifications = !this.state.showNotifications;
    }

    async markNotificationsRead(){

        await this.orm.call(
            "pos.sales.dashboard",
            "mark_notifications_read",
            []
            );

        this.state.notifications = [];
        this.state.notification_count = 0;
        this.state.showNotifications = false;

    }


// ==============================
// SESSION POPUP
// ==============================

    openSessionPopup(){
        this.state.showSessionPopup = true;
    }

    closeSessionPopup(){
        this.state.showSessionPopup = false;
    }


// ==============================
// PRODUCT POPUP
// ==============================

    openProductPopup(){
        this.state.showProductPopup = true;
    }

    closeProductPopup(){
        this.state.showProductPopup = false;
    }


// ==============================
// STORE RANKING POPUP
// ==============================

    openStoreRankingPopup(){
        this.state.showStoreRankingPopup = true;
    }

    closeStoreRankingPopup(){
        this.state.showStoreRankingPopup = false;
    }

// ==============================
// Cashier Ranking Popup
// ==============================

    openCashierPopup() {
        this.state.showCashierPopup = true;
    }

    closeCashierPopup() {
        this.state.showCashierPopup = false;
    }


// ==============================
// PRODUCT DETAILS
// ==============================

    async openProductDetails(ev){

        const productId = parseInt(ev.currentTarget.dataset.product);

        const details = await this.orm.call(
            "pos.sales.dashboard",
            "get_product_sales_details",
            [
                productId,
                this.state.filter,
                this.state.selected_session,
                this.state.date_from,
                this.state.date_to
            ]
            );

        this.state.product_details = details;
        this.state.showProductDetails = true;

    }

    closeProductDetails(){
        this.state.showProductDetails = false;
    }

// customer open popup
    openCustomerPopup() {
        this.state.showCustomerPopup = true;
    }
// customer close popup

    closeCustomerPopup() {
        this.state.showCustomerPopup = false;
    }


// ==============================
// PRODUCT CHART TOGGLE
// ==============================

    toggleProductChart(){

        this.state.showProductChart = !this.state.showProductChart;

        if(this.state.showProductChart){
            setTimeout(()=>{
                this.renderProductChart();
            },100);
        }

    }


// Search Function

    onProductSearch(ev) {
        const query = ev.target.value.toLowerCase();

        if (!query) {
            this.state.filtered_products = this.state.products;
            return;
        }

        this.state.filtered_products = this.state.products.filter(p =>
            p[0].toLowerCase().includes(query)
            );
    }

// category related product popup

    async openCategoryProducts(ev){

        const categoryId = parseInt(ev.currentTarget.dataset.category);

        const products = await this.orm.call(
            "pos.sales.dashboard",
            "get_category_products",
            [
                categoryId,
                this.state.filter,
                this.state.selected_session,
                this.state.date_from,
                this.state.date_to
            ]
            );

        this.state.category_products = products;
        this.state.showCategoryProducts = true;

    }


// ==============================
// STORE POPUP
// ==============================

    openStorePopup(){
        this.state.showStorePopup = true;
    }

    closeStorePopup(){
        this.state.showStorePopup = false;
    }

// product categories

    openCategoryPopup(){
        this.state.showCategoryPopup = true;
    }

    closeCategoryPopup(){
        this.state.showCategoryPopup = false;
    }

// category related product close popup
    closeCategoryProducts(){
        this.state.showCategoryProducts = false;
    }


// ==============================
// PRODUCT BAR CHART
// ==============================

// Top selling products bar chart

    renderProductChart(){

        const canvas = document.getElementById("productChart");
        if(!canvas) return;

        const ctx = canvas.getContext("2d");

        if(this.productChart){
            this.productChart.destroy();
        }

        const products = this.state.products.slice(0,5);

        const labels = products.map(p => p[0]);
        const qtyValues = products.map(p => p[1]);

// total sales amount
        const amountValues = products.map(p => p[3] || 0);

        this.productChart = new Chart(ctx,{
            type:"bar",
            data:{
                labels:labels,
                datasets:[{
                    label:"Qty Sold",
                    data:qtyValues,
                    backgroundColor:[
                        "#4e73df",
                        "#1cc88a",
                        "#f6c23e",
                        "#e74a3b",
                        "#36b9cc"
                    ],
                    borderRadius:6,
                    barPercentage:0.6,
                    categoryPercentage:0.6
                }]
            },
            options:{
                responsive:true,
                maintainAspectRatio:false,

                plugins:{
                    legend:{
                        display:false
                    },

                    tooltip:{
                        callbacks:{
                            label:(context)=>{
                                const qty = context.raw;
                                const amount = amountValues[context.dataIndex] || 0;

                                return [
                                    "Qty Sold : " + qty,
                                    "Sales : " + this.state.currency.symbol + amount.toLocaleString()
                                ];
                            }
                        }
                    }

                },

                scales:{

                    x:{
                        ticks:{
                            color:this.state.dark_mode ? "#e5e7eb" : "#333",
                            autoSkip:false,
                            maxRotation:45,
                            minRotation:30,
                            font:{size:10}
                        },
                        grid:{
                            display:false
                        }
                    },

                    y:{
                        beginAtZero:true,
                        ticks:{
                            color:this.state.dark_mode ? "#e5e7eb" : "#333",
                            font:{size:10}
                        },
                        grid:{
                            color:this.state.dark_mode ? "#334155" : "#e5e7eb"
                        }
                    }

                }

            }
        });

    }

// Store performance pie chart

    renderStoreChart(){

        const canvas = document.getElementById("storeChart");
        if(!canvas) return;

        const ctx = canvas.getContext("2d");

        if(this.storeChart){
            this.storeChart.destroy();
        }

        const stores = this.state.stores.slice(0,5);

        const labels = stores.map(s => s[0]);
        const values = stores.map(s => s[2]);

        this.storeChart = new Chart(ctx,{
            type:"pie",
            data:{
                labels:labels,
                datasets:[{
                    data:values,
                    backgroundColor:[
                        "#4e73df",
                        "#1cc88a",
                        "#f6c23e",
                        "#e74a3b",
                        "#36b9cc"
                    ],
                    borderWidth:1,
                    borderColor:this.state.dark_mode ? "#0f172a" : "#ffffff"
                }]
            },
            options:{
                responsive:true,
                maintainAspectRatio:false,

                plugins:{

                    legend:{
                        position:"bottom",
                        labels:{
                            color:this.state.dark_mode ? "#e5e7eb" : "#333",
                            font:{
                                size:12
                            }
                        }
                    },

                    tooltip:{
                        callbacks:{
                            label:(context)=>{
                                return context.label + " : " +
                                this.state.currency.symbol +
                                context.raw.toLocaleString();
                            }
                        }
                    }

                }
            }
        });

    }

// Comparison Chart Render

    renderStoreComparisonChart(){

        const canvas = document.getElementById("storeComparisonChart");
        if(!canvas) return;

        const ctx = canvas.getContext("2d");

        if(this.storeComparisonChart){
            this.storeComparisonChart.destroy();
        }

        const data = this.state.store_comparison;

        const labels = data.map(s => s.store);
        const current = data.map(s => s.current);
        const previous = data.map(s => s.previous);

        this.storeComparisonChart = new Chart(ctx,{
            type:"bar",
            data:{
                labels:labels,
                datasets:[
                    {
                        label:"Current Period",
                        data:current,
                        backgroundColor:"#4e73df"
                    },
                    {
                        label:"Previous Period",
                        data:previous,
                        backgroundColor:"#f59e0b"
                    }
                ]
            },
            options:{
                responsive:true,
                maintainAspectRatio:false,
                plugins:{
                    legend:{
                        position:"bottom"
                    }
                },
                scales:{
                    y:{
                        beginAtZero:true
                    }
                }
            }
        });
    }

}

PosDashboard.template = "pos_sales_dashboard.Template";
registry.category("actions").add("pos_dashboard",PosDashboard);
