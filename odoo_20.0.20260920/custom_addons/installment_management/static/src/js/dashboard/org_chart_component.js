/** @odoo-module **/

import { Component, onMounted, proxy, usePlugin, signal } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

export class OrgChartNode extends Component {
    setup() {
        // Collapsed by default so a large org tree stays compact; users expand
        // each branch with the chevron (which shows the child count).
        this.state = proxy({ expanded: false, showRates: false });
        this.action = usePlugin(ActionPlugin);
    }

    openEmployee() {
        if (!this.props.node || !this.props.node.id) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hr.employee",
            res_id: this.props.node.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    get hasChildren() {
        return this.props.node.children && this.props.node.children.length > 0;
    }

    get childCount() {
        return this.props.node.children ? this.props.node.children.length : 0;
    }

    toggleChildren() {
        this.state.expanded = !this.state.expanded;
    }

    toggleRates() {
        this.state.showRates = !this.state.showRates;
    }

    formatCurrency(value) {
        return new Intl.NumberFormat('en-BD', {
            style: 'currency',
            currency: 'BDT',
            minimumFractionDigits: 0,
            maximumFractionDigits: 0,
        }).format(value || 0);
    }

    formatNumber(value) {
        return new Intl.NumberFormat('en-BD').format(value || 0);
    }

    getLevelClass() {
        const level = this.props.node.hierarchy_level;
        if (level <= 1) return 'level-ceo';
        if (level <= 2) return 'level-vp';
        if (level <= 3) return 'level-manager';
        if (level <= 5) return 'level-supervisor';
        return 'level-employee';
    }

    get isHighlighted() {
        return this.props.highlightId && this.props.highlightId === this.props.node.id;
    }

    get designation() {
        return this.props.node.designation || '';
    }

    get department() {
        return this.props.node.department || '';
    }

    get commissionRates() {
        return this.props.node.commission_rates || [];
    }

    get hasRates() {
        return this.commissionRates.length > 0;
    }

    formatRate(rate) {
        if (rate.rate_type === 'flat') {
            return this.formatCurrency(rate.flat_amount);
        }
        return `${rate.rate}%`;
    }
}

OrgChartNode.template = "installment_management.OrgChartNode";
OrgChartNode.components = { OrgChartNode };
OrgChartNode.props = {
    node: Object,
    highlightId: { type: Number, optional: true },
};


export class OrgChart extends Component {
    setup() {
        this.orm = useService("orm");
        this.searchRef = signal.ref();
        this.state = proxy({
            searchQuery: '',
            suggestions: [],
            showSuggestions: false,
            departments: [],
            selectedDeptId: null,
            focusedData: null,    // { upline: [...], node: {...} }
            viewMode: 'tree',     // 'tree' | 'focused'
            loading: false,
        });

        onMounted(async () => {
            await this._loadDepartments();
        });
    }

    // ─── Department filter ─────────────────────────────────
    async _loadDepartments() {
        try {
            const depts = await this.orm.call(
                'commission.dashboard', 'get_departments', []
            );
            this.state.departments = depts || [];
        } catch (e) {
            console.warn('Failed to load departments:', e);
        }
    }

    async onDepartmentChange(ev) {
        const val = ev.target.value;
        this.state.selectedDeptId = val ? parseInt(val) : null;
        this.state.focusedData = null;
        this.state.viewMode = 'tree';
        // Trigger parent reload with department filter
        if (this.props.onFilterChange) {
            this.props.onFilterChange(this.state.selectedDeptId);
        }
    }

    // ─── Search autocomplete ───────────────────────────────
    _debounceTimer = null;

    onSearchInput(ev) {
        const query = ev.target.value;
        this.state.searchQuery = query;

        if (this._debounceTimer) clearTimeout(this._debounceTimer);

        if (!query || query.length < 2) {
            this.state.suggestions = [];
            this.state.showSuggestions = false;
            return;
        }

        this._debounceTimer = setTimeout(async () => {
            try {
                const results = await this.orm.call(
                    'commission.dashboard', 'search_employees', [query, 8]
                );
                this.state.suggestions = results || [];
                this.state.showSuggestions = results.length > 0;
            } catch (e) {
                console.warn('Search failed:', e);
                this.state.suggestions = [];
                this.state.showSuggestions = false;
            }
        }, 300);
    }

    async onSelectEmployee(emp) {
        this.state.searchQuery = emp.name;
        this.state.showSuggestions = false;
        this.state.loading = true;

        try {
            const result = await this.orm.call(
                'commission.dashboard', 'get_focused_hierarchy', [emp.id]
            );
            this.state.focusedData = result;
            this.state.viewMode = 'focused';
        } catch (e) {
            console.warn('Focused hierarchy failed:', e);
        }

        this.state.loading = false;
    }

    onSearchBlur() {
        // Delay so click on suggestion can fire first
        setTimeout(() => {
            this.state.showSuggestions = false;
        }, 200);
    }

    onSearchFocus() {
        if (this.state.suggestions.length > 0 && this.state.searchQuery.length >= 2) {
            this.state.showSuggestions = true;
        }
    }

    clearSearch() {
        this.state.searchQuery = '';
        this.state.suggestions = [];
        this.state.showSuggestions = false;
        this.state.focusedData = null;
        this.state.viewMode = 'tree';
    }

    // ─── Helpers ───────────────────────────────────────────
    formatCurrency(value) {
        return new Intl.NumberFormat('en-BD', {
            style: 'currency',
            currency: 'BDT',
            minimumFractionDigits: 0,
            maximumFractionDigits: 0,
        }).format(value || 0);
    }

    get isTreeView() {
        return this.state.viewMode === 'tree';
    }

    get isFocusedView() {
        return this.state.viewMode === 'focused' && this.state.focusedData;
    }

    get focusedNode() {
        return this.state.focusedData ? this.state.focusedData.node : null;
    }

    get uplineChain() {
        return this.state.focusedData ? (this.state.focusedData.upline || []) : [];
    }

    get highlightId() {
        return this.focusedNode ? this.focusedNode.id : 0;
    }
}

OrgChart.template = "installment_management.OrgChart";
OrgChart.props = {
    data: Array,
    onFilterChange: { type: Function, optional: true },
};
OrgChart.components = { OrgChartNode };
