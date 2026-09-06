/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component } from "@odoo/owl";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

// Custom widget for installment amount highlighting
export class InstallmentAmountWidget extends Component {
    static props = {
        ...standardFieldProps,
    };

    static template = "web.FieldMonetary";
}

registry.category("fields").add("installment_amount", {
    component: InstallmentAmountWidget,
});

// Toast notification helper
export function showInstallmentNotification(env, title, message, type = 'success') {
    env.services.notification.add(message, {
        title: title,
        type: type,
    });
}

// Format currency helper
export function formatCurrency(amount, currency) {
    return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: currency || 'USD',
    }).format(amount);
}

// Calculate EMI helper function
export function calculateEMI(principal, rate, months) {
    if (months === 0 || rate === 0) {
        return principal / months || 0;
    }

    const monthlyRate = rate / 100 / 12;
    const emi = principal * monthlyRate * Math.pow(1 + monthlyRate, months) /
                (Math.pow(1 + monthlyRate, months) - 1);

    return Math.round(emi * 100) / 100;
}

// Installment dashboard widget
export class InstallmentDashboard extends Component {
    static template = "installment_management.Dashboard";
    static props = {};

    setup() {
        this.state = {
            totalPlans: 0,
            activePlans: 0,
            overduePayments: 0,
            totalCollected: 0,
        };
    }

    async loadDashboardData() {
        // Load dashboard statistics
        const data = await this.env.services.orm.call(
            'commission.dashboard',
            'get_dashboard_statistics',
            []
        );

        Object.assign(this.state, data);
    }
}

registry.category("actions").add("installment_dashboard", {
    Component: InstallmentDashboard,
    display_name: "Installment Dashboard",
    type: "ir.actions.client",
});
