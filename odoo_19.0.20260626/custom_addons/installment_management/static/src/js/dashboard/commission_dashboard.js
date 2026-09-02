/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, useState, onWillStart } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { CommissionChart } from "./chart_component";
import { Sparkline, ProgressRing, Funnel, Gauge } from "./primitives";

export class CommissionDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        // Resolve current user name once at setup. The "user" service exists in
        // Odoo 19 but isn't reachable inside templates via env.services.user;
        // we copy what we need onto component state instead.
        let userName = "there";
        try {
            const userService = this.env && this.env.services ? this.env.services.user : null;
            if (userService && userService.name) userName = userService.name;
        } catch (_) { /* ignore */ }
        this.userName = userName;
        this.state = useState({
            statistics: {},
            analytics: [],
            topPerformers: [],
            topCustomers: [],
            topProducts: [],
            employeeTargets: [],
            generationStats: {},
            recordsStats: {},
            withdrawalStats: {},
            customerAnalytics: {},
            investmentAnalytics: {},
            selectedPeriod: 'month',
            failedSections: [],
            sectionsExpected: 0,
            sectionsLoaded: 0,
            accounting: {},
            dateFrom: null,
            dateTo: null,
            loading: true,
            theme: this._readSavedTheme(),
            // Accounting shortcut cards are shown per the user's ACCOUNTING
            // access level (Odoo's own account.* groups), not our
            // installment/investment groups — so a Sales Manager who has also
            // been given accounting rights sees them, and one who hasn't
            // doesn't. All false until _loadAccountingAccess() resolves, so
            // the row never flashes into view for someone without access.
            accounting: {
                any: false,       // can see the accounting section at all
                invoicing: false, // account.group_account_invoice - Billing
                accountant: false,// account.group_account_user - full Accountant
                adviser: false,   // account.group_account_manager - Adviser/Manager
            },
            // Batch-download cards, shown only to a user who actually holds the
            // matching download right. False until resolved so the card never
            // flashes into view for someone who would only get an AccessError.
            downloads: {
                commission: false,
                investment: false,
            },
        });

        onWillStart(async () => {
            await Promise.all([
                this.loadData(),
                this._loadAccountingAccess(),
                this._loadDownloadAccess(),
            ]);
        });
    }

    _readSavedTheme() {
        try {
            const saved = window.localStorage.getItem('dbsl_dashboard_theme');
            if (saved === 'dark' || saved === 'light') {
                return saved;
            }
            // Auto-pick from OS preference for first visit
            if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
                return 'dark';
            }
        } catch (_) {
            /* localStorage unavailable, fall back */
        }
        return 'light';
    }

    toggleTheme() {
        this.state.theme = this.state.theme === 'dark' ? 'light' : 'dark';
        try {
            window.localStorage.setItem('dbsl_dashboard_theme', this.state.theme);
        } catch (_) {
            /* ignore */
        }
    }

    async _loadAccountingAccess() {
        // Read-only group probe. Wrapped so a failure here can never stop the
        // rest of the dashboard from rendering — worst case the accounting
        // row stays hidden, which is the safe direction.
        try {
            const [invoicing, accountant, adviser, readonly] = await Promise.all([
                user.hasGroup('account.group_account_invoice'),
                user.hasGroup('account.group_account_user'),
                user.hasGroup('account.group_account_manager'),
                user.hasGroup('account.group_account_readonly'),
            ]);
            Object.assign(this.state.accounting, {
                invoicing, accountant, adviser,
                any: Boolean(invoicing || accountant || adviser || readonly),
            });
        } catch (error) {
            console.warn('Could not resolve accounting access level:', error);
        }
    }

    async _loadDownloadAccess() {
        // Same read-only probe pattern as the accounting row: a failure here
        // hides the cards rather than breaking the dashboard.
        try {
            const [commission, investment] = await Promise.all([
                user.hasGroup('installment_management.group_feature_export_commission_records'),
                user.hasGroup('installment_management.group_feature_export_investment_records'),
            ]);
            Object.assign(this.state.downloads, { commission, investment });
        } catch (error) {
            console.warn('Could not resolve download access level:', error);
        }
    }

    async loadData() {
        this.state.loading = true;

        try {
            // Build params with date filters
            const params = {
                date_from: this.state.dateFrom || null,
                date_to: this.state.dateTo || null,
            };

            // allSettled, NOT all.
            //
            // Promise.all rejects the moment ONE of these eleven rejects, and
            // the catch below then leaves every assignment undone — so a
            // single broken endpoint rendered the whole dashboard as zeros
            // with nothing on screen to say why. Four of these routes pointed
            // at model methods that did not exist, and the dashboard had
            // therefore never shown a number. Each endpoint now stands or
            // falls on its own, and the ones that fail are named on the page
            // instead of only in the console.
            const requests = [
                ['statistics',         '/commission/dashboard/statistics',         params],
                ['analytics',          '/commission/dashboard/analytics',          {...params, period: this.state.selectedPeriod}],
                ['topPerformers',      '/commission/dashboard/top_performers',     {...params, period: this.state.selectedPeriod, limit: 10}],
                ['topCustomers',       '/commission/dashboard/top_customers',      {...params, limit: 5}],
                ['topProducts',        '/commission/dashboard/top_products',       {...params, limit: 10}],
                ['employeeTargets',    '/commission/dashboard/employee_targets',   {...params, limit: 10}],
                ['generationStats',    '/commission/dashboard/generation_stats',   params],
                ['recordsStats',       '/commission/dashboard/records_stats',      params],
                ['withdrawalStats',    '/commission/dashboard/withdrawal_stats',   params],
                ['customerAnalytics',  '/commission/dashboard/customer_analytics', params],
                ['investmentAnalytics','/commission/dashboard/investment_analytics', params],
                ['accounting',         '/commission/dashboard/accounting_stats',   params],
            ];
            // Assign each result AS IT ARRIVES, rather than waiting for all
            // twelve. The endpoints differ by two orders of magnitude —
            // top_performers returns in milliseconds, statistics takes about
            // a second and a half — so waiting for the slowest before drawing
            // anything means staring at a spinner while eleven answers sit
            // ready. Sections now fill in as their data lands.
            const failed = [];
            this.state.sectionsExpected = requests.length;
            this.state.sectionsLoaded = 0;

            await Promise.allSettled(requests.map(([key, route, args]) =>
                rpc(route, args).then(
                    (value) => {
                        this.state[key] = value;
                        this.state.sectionsLoaded += 1;
                        // Stop covering the page the moment there is
                        // something real to show.
                        this.state.loading = false;
                    },
                    (reason) => {
                        failed.push(route);
                        this.state.sectionsLoaded += 1;
                        this.state.loading = false;
                        console.error(`Dashboard: ${route} failed`, reason);
                    },
                )));

            this.state.failedSections = failed;
        } catch (error) {
            // Reaching here now means something outside the eleven requests
            // broke, since each of those is settled individually above.
            console.error('Error loading dashboard data:', error);
            this.state.failedSections = ['dashboard'];
        } finally {
            this.state.loading = false;
        }
    }

    async onPeriodChange(event) {
        this.state.selectedPeriod = event.target.value;
        await this.loadData();
    }

    async onDateChange() {
        // Reload data when date filter changes
        await this.loadData();
    }

    async clearDateFilter() {
        this.state.dateFrom = null;
        this.state.dateTo = null;
        await this.loadData();
    }

    async downloadPDF() {
        try {
            // Build query params
            const params = new URLSearchParams({
                period: this.state.selectedPeriod,
            });

            if (this.state.dateFrom) {
                params.append('date_from', this.state.dateFrom);
            }
            if (this.state.dateTo) {
                params.append('date_to', this.state.dateTo);
            }

            // Open PDF download URL in new window
            const url = `/commission/dashboard/download_pdf?${params.toString()}`;
            window.open(url, '_blank');
        } catch (error) {
            console.error('Error downloading PDF:', error);
        }
    }

    async createNewPlan() {
        // Open form to create new installment plan
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'New Installment Plan',
            res_model: 'installment.plan',
            views: [[false, 'form']],
            target: 'current',
            // No default_state: it propagates into Confirm and would poison
            // the schedule/commission creates (no 'draft' in their states).
        });
    }

    async createNewInvestment() {
        // Open form to create new investment plan
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'New Investment Plan',
            res_model: 'investment.record',
            views: [[false, 'form']],
            target: 'current',
            // No default_state here: the form context propagates into Confirm,
            // and default_state='draft' would poison the royalty/renewal line
            // creates (their state selections have no 'draft').
        });
    }

    async openAction(xmlId) {
        try {
            await this.action.doAction(xmlId);
        } catch (error) {
            console.error(`Failed to open action ${xmlId}:`, error);
        }
    }

    formatCurrency(value) {
        // Abbreviate large figures the way they are read in Bangladesh
        // (Lakh / Crore) so KPI cards never overflow. Small amounts stay exact.
        const v = Number(value) || 0;
        const sign = v < 0 ? '-' : '';
        const abs = Math.abs(v);
        const trim = (n) => n.toFixed(2).replace(/\.?0+$/, '');
        if (abs >= 1e7) {
            return `${sign}BDT ${trim(abs / 1e7)} Cr`;
        }
        if (abs >= 1e5) {
            return `${sign}BDT ${trim(abs / 1e5)} Lakh`;
        }
        return `${sign}BDT ${new Intl.NumberFormat('en-BD', {
            maximumFractionDigits: 0,
        }).format(abs)}`;
    }

    formatNumber(value) {
        return new Intl.NumberFormat('en-BD').format(value);
    }

    async openCommissionRecords(state = null) {
        const domain = state ? [['state', '=', state]] : [];
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Commission Records',
            res_model: 'commission.record',
            views: [[false, 'list'], [false, 'form']],
            domain: domain,
            target: 'current',
        });
    }

    async openEmployeeBalances() {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Employee Balances',
            res_model: 'hr.employee',
            views: [[false, 'list'], [false, 'form']],
            domain: [['enable_commission', '=', true]],
            context: { list_view_ref: 'installment_management.view_employee_balance_list' },
            target: 'current',
        });
    }

    async openCommissionWithdrawals(state = null) {
        const domain = state ? [['state', '=', state]] : [];
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Commission Withdrawals',
            res_model: 'commission.withdrawal',
            views: [[false, 'list'], [false, 'form']],
            domain: domain,
            target: 'current',
        });
    }

    async openInvoices(paymentState = null) {
        const domain = paymentState ? [['payment_state', '=', paymentState]] : [];
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Invoices',
            res_model: 'account.move',
            views: [[false, 'list'], [false, 'form']],
            domain: [['move_type', '=', 'out_invoice'], ...domain],
            target: 'current',
        });
    }

    /**
     * Open the journal items behind an accounting card.
     *
     * Scoped to POSTED lines, because that is what every figure on those
     * cards is measured from — landing the user on a list that includes
     * drafts would show a different total from the card they clicked.
     */
    async openJournalItems(accountType = null) {
        const domain = [['parent_state', '=', 'posted']];
        if (accountType === 'income') {
            // Revenue on the card sums both income types.
            domain.push(['account_id.account_type', 'in', ['income', 'income_other']]);
        } else if (accountType) {
            domain.push(['account_id.account_type', '=', accountType]);
        }
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Journal Items',
            res_model: 'account.move.line',
            views: [[false, 'list'], [false, 'form']],
            domain: domain,
            target: 'current',
        });
    }

    async openJournalEntries(state = null) {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Journal Entries',
            res_model: 'account.move',
            views: [[false, 'list'], [false, 'form']],
            domain: state ? [['state', '=', state]] : [],
            target: 'current',
        });
    }

    async openInstallmentPlans(state = null) {
        const domain = state ? [['state', '=', state]] : [];
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Installment Plans',
            res_model: 'installment.plan',
            views: [[false, 'list'], [false, 'form']],
            domain: domain,
            target: 'current',
        });
    }

    async openInstallmentSchedules(state = null) {
        let domain = [];
        if (state === 'paid') {
            domain = [['state', '=', 'paid']];
        } else if (state === 'unpaid') {
            domain = [['state', '=', 'pending']];
        } else if (state === 'overdue') {
            domain = [['state', '=', 'overdue']];
        }
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Payment Schedules',
            res_model: 'installment.schedule',
            views: [[false, 'list'], [false, 'form'], [false, 'calendar']],
            domain: domain,
            target: 'current',
        });
    }

    async openPaymentReceipts() {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Payment Receipts',
            res_model: 'installment.payment.receipt',
            views: [[false, 'list'], [false, 'form']],
            target: 'current',
        });
    }

    async openRefunds() {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Refunds',
            res_model: 'installment.payment.refund',
            views: [[false, 'list'], [false, 'form']],
            target: 'current',
        });
    }

    async openUpfrontPayments(paid = null) {
        let domain = [];
        if (paid === true) {
            domain = [['is_paid', '=', true]];
        } else if (paid === false) {
            domain = [['is_paid', '=', false]];
        }
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Upfront Payments',
            res_model: 'installment.payment.structure',
            views: [[false, 'list'], [false, 'form']],
            domain: domain,
            target: 'current',
        });
    }

    async generateCommissions() {
        // Check if there are invoices in "in_payment" state
        const generationStats = this.state.generationStats;
        const inPaymentCount = generationStats?.by_payment_state?.in_payment?.count || 0;

        if (inPaymentCount > 0) {
            // Show warning dialog
            const confirmed = window.confirm(
                `Warning: There are ${inPaymentCount} invoice(s) with "In Payment" status.\n\n` +
                `Commissions for these invoices will be created as PENDING.\n\n` +
                `Do you want to proceed?`
            );

            if (!confirmed) {
                return;
            }
        }

        this.state.loading = true;

        try {
            const result = await rpc('/commission/dashboard/generate_commissions', {
                force: false
            });

            let message = `Commission Generation Complete!\n\n`;
            message += `Total Invoices: ${result.total}\n`;
            message += `Generated: ${result.generated}\n`;
            message += `Skipped (duplicates): ${result.skipped}\n`;
            message += `Errors: ${result.errors}\n\n`;
            message += `Paid Invoices: ${result.paid_count}\n`;
            message += `In Payment: ${result.in_payment_count}\n`;

            if (result.error_messages && result.error_messages.length > 0) {
                message += `\nErrors:\n`;
                result.error_messages.forEach(err => {
                    message += `- ${err.invoice}: ${err.error}\n`;
                });
            }

            alert(message);

            // Reload data
            await this.loadData();
        } catch (error) {
            console.error('Error generating commissions:', error);
            alert('Error generating commissions: ' + error.message);
        } finally {
            this.state.loading = false;
        }
    }

    async approveCommissions() {
        const pendingCount = this.state.recordsStats?.by_state?.pending?.count || 0;

        if (pendingCount === 0) {
            alert('No pending commissions to approve.');
            return;
        }

        const confirmed = window.confirm(
            `You are about to approve ${pendingCount} pending commission(s).\n\n` +
            `Do you want to proceed?`
        );

        if (!confirmed) {
            return;
        }

        this.state.loading = true;

        try {
            const result = await rpc('/commission/dashboard/approve_commissions');

            let message = `Commission Approval Complete!\n\n`;
            message += `Total Pending: ${result.total}\n`;
            message += `Approved: ${result.approved}\n`;
            message += `Errors: ${result.errors}\n`;

            if (result.error_messages && result.error_messages.length > 0) {
                message += `\nErrors:\n`;
                result.error_messages.forEach(err => {
                    message += `- ${err.employee} (${err.commission}): ${err.error}\n`;
                });
            }

            alert(message);

            // Reload data
            await this.loadData();
        } catch (error) {
            console.error('Error approving commissions:', error);
            alert('Error approving commissions: ' + error.message);
        } finally {
            this.state.loading = false;
        }
    }

    async approveWithdrawals() {
        const submittedCount = this.state.withdrawalStats?.by_state?.submitted?.count || 0;

        if (submittedCount === 0) {
            alert('No submitted withdrawals to approve.');
            return;
        }

        const confirmed = window.confirm(
            `You are about to approve ${submittedCount} submitted withdrawal(s).\n\n` +
            `Do you want to proceed?`
        );

        if (!confirmed) {
            return;
        }

        this.state.loading = true;

        try {
            const result = await rpc('/commission/dashboard/approve_withdrawals');

            let message = `Withdrawal Approval Complete!\n\n`;
            message += `Total Submitted: ${result.total}\n`;
            message += `Approved: ${result.approved}\n`;
            message += `Errors: ${result.errors}\n`;

            if (result.error_messages && result.error_messages.length > 0) {
                message += `\nErrors:\n`;
                result.error_messages.forEach(err => {
                    message += `- ${err.employee} (${err.withdrawal}): ${err.error}\n`;
                });
            }

            alert(message);

            // Reload data
            await this.loadData();
        } catch (error) {
            console.error('Error approving withdrawals:', error);
            alert('Error approving withdrawals: ' + error.message);
        } finally {
            this.state.loading = false;
        }
    }

    async openCustomerAnalytics(classification = null) {
        let domain = [['installment_plan_ids', '!=', false]];
        let name = 'Customer Analytics';
        if (classification === 'good') {
            domain.push(['payment_classification', 'in', ['fully_paid_on_time', 'paying_on_time', 'repeat_customer']]);
            name = 'Good Standing Customers';
        } else if (classification === 'bad') {
            domain.push(['payment_classification', 'in', ['defaulter', 'partial_defaulter', 'non_payer']]);
            name = 'Defaulter Customers';
        } else if (classification) {
            domain.push(['payment_classification', '=', classification]);
            name = `Customers - ${classification}`;
        }
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: name,
            res_model: 'res.partner',
            views: [[false, 'list'], [false, 'kanban'], [false, 'form']],
            domain: domain,
            target: 'current',
        });
    }

    async openMassCommunication() {
        await this.action.doAction({
            type: 'ir.actions.act_window',
            name: 'Mass Communication',
            res_model: 'customer.mass.communication.wizard',
            views: [[false, 'form']],
            target: 'new',
        });
    }

    getClassificationColor(classification) {
        const colors = {
            'fully_paid_on_time': '#28a745',
            'paying_on_time': '#20c997',
            'repeat_customer': '#17a2b8',
            'late_payer': '#ffc107',
            'chronic_late': '#ff9800',
            'partial_defaulter': '#fd7e14',
            'defaulter': '#dc3545',
            'non_payer': '#6f42c1',
        };
        return colors[classification] || '#6c757d';
    }

    getClassificationLabel(classification) {
        const labels = {
            'fully_paid_on_time': 'Fully Paid On Time',
            'paying_on_time': 'Paying On Time',
            'repeat_customer': 'Repeat Customer',
            'late_payer': 'Late Payer',
            'chronic_late': 'Chronic Late',
            'partial_defaulter': 'Partial Defaulter',
            'defaulter': 'Defaulter',
            'non_payer': 'Non-Payer',
        };
        return labels[classification] || classification;
    }

    async syncPaymentStatus() {
        const confirmed = window.confirm(
            `This will sync payment status with invoice payment status for:\n` +
            `1. Installment schedules (monthly payments)\n` +
            `2. Payment structures (booking money, down payment)\n\n` +
            `This is useful when accountants reconcile payments from the Accounting module.\n\n` +
            `Do you want to proceed?`
        );

        if (!confirmed) {
            return;
        }

        this.state.loading = true;

        try {
            const result = await rpc('/commission/dashboard/sync_payment_status');

            let message = `Payment Status Sync Complete!\n\n`;
            message += `📅 Installment Schedules:\n`;
            message += `  - Checked: ${result.total_schedules}\n`;
            message += `  - Synced: ${result.synced_schedules}\n\n`;
            message += `💰 Payment Structures:\n`;
            message += `  - Checked: ${result.total_structures}\n`;
            message += `  - Synced: ${result.synced_structures}\n\n`;
            message += `❌ Errors: ${result.errors}\n`;

            if (result.error_messages && result.error_messages.length > 0) {
                message += `\nError Details:\n`;
                result.error_messages.slice(0, 5).forEach(err => {
                    message += `- [${err.type}] ${err.record}: ${err.error}\n`;
                });
                if (result.error_messages.length > 5) {
                    message += `... and ${result.error_messages.length - 5} more errors\n`;
                }
            }

            alert(message);

            // Reload data
            await this.loadData();
        } catch (error) {
            console.error('Error syncing payment status:', error);
            alert('Error syncing payment status: ' + error.message);
        } finally {
            this.state.loading = false;
        }
    }
}

CommissionDashboard.template = "installment_management.CommissionDashboard";
CommissionDashboard.components = { CommissionChart, Sparkline, ProgressRing, Funnel, Gauge };

console.log("Registering commission_dashboard_action");
registry.category("actions").add("commission_dashboard_action", CommissionDashboard, { force: true });
console.log("Dashboard action registered successfully");
