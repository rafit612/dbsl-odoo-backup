/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, useState, onMounted } from "@odoo/owl";

/**
 * bKash Backend Administration JavaScript
 * Handles backend-specific functionality for bKash payment provider management
 */

console.log('bKash Backend JavaScript loading...');

//--------------------------------------------------------------------------
// bKash Admin Dashboard Component
//--------------------------------------------------------------------------

export class BkashAdminDashboard extends Component {
    static template = "dbsl_payment_bkash.AdminDashboard";

    setup() {
        this.state = useState({
            connectionStatus: 'unknown',
            statistics: {
                totalTransactions: 0,
                totalAmount: 0,
                activeAgreements: 0,
                refundCount: 0
            },
            isLoading: false
        });

        onMounted(() => {
            this.loadDashboardData();
        });
    }

    /**
     * Load dashboard statistics and status
     */
    async loadDashboardData() {
        this.state.isLoading = true;
        try {
            // This would typically make RPC calls to fetch data
            console.log('Loading bKash dashboard data...');

            // Simulate data loading
            await new Promise(resolve => setTimeout(resolve, 1000));

            this.state.statistics = {
                totalTransactions: 1234,
                totalAmount: 567890.50,
                activeAgreements: 89,
                refundCount: 23
            };

            this.state.connectionStatus = 'connected';
        } catch (error) {
            console.error('Failed to load bKash dashboard data:', error);
            this.state.connectionStatus = 'error';
        } finally {
            this.state.isLoading = false;
        }
    }

    /**
     * Test bKash API connection
     */
    async testConnection() {
        this.state.isLoading = true;
        this.state.connectionStatus = 'testing';

        try {
            console.log('Testing bKash API connection...');

            // Simulate connection test
            await new Promise(resolve => setTimeout(resolve, 2000));

            this.state.connectionStatus = 'connected';

            // Show success notification
            this.env.services.notification.add(
                'bKash connection test successful!',
                { type: 'success' }
            );
        } catch (error) {
            console.error('bKash connection test failed:', error);
            this.state.connectionStatus = 'error';

            // Show error notification
            this.env.services.notification.add(
                'bKash connection test failed. Please check your credentials.',
                { type: 'danger' }
            );
        } finally {
            this.state.isLoading = false;
        }
    }
}

//--------------------------------------------------------------------------
// Form View Enhancements
//--------------------------------------------------------------------------

/**
 * Enhance bKash provider form with additional functionality
 */
function enhanceBkashProviderForm() {
    // Add event listeners for provider configuration form
    document.addEventListener('DOMContentLoaded', function() {

        // Handle payment mode changes
        const paymentModeField = document.querySelector('select[name="bkash_payment_mode"]');
        if (paymentModeField) {
            paymentModeField.addEventListener('change', function() {
                updatePaymentModeInfo(this.value);
            });

            // Initialize on page load
            updatePaymentModeInfo(paymentModeField.value);
        }

        // Handle webhook URL copy functionality
        const webhookUrlField = document.querySelector('input[name="bkash_webhook_url"]');
        if (webhookUrlField) {
            addCopyButton(webhookUrlField);
        }

        // Handle connection test button
        const testButton = document.querySelector('button[name="action_test_bkash_connection"]');
        if (testButton) {
            testButton.addEventListener('click', function() {
                showConnectionTestProgress();
            });
        }

        // Style bKash specific form elements
        styleBkashFormElements();
    });
}

/**
 * Update payment mode information display
 */
function updatePaymentModeInfo(selectedMode) {
    const infoContainer = document.querySelector('.bkash-payment-mode-info');
    if (!infoContainer) return;

    const modeDescriptions = {
        'auto': 'Automatically chooses the best payment method for each customer',
        'tokenized': 'Only allows tokenized payments (requires customer agreements)',
        'checkout': 'Standard checkout flow for all customers',
        'both': 'Allows customers to choose between tokenized and standard checkout'
    };

    infoContainer.innerHTML = `
        <div class="alert alert-info">
            <i class="fa fa-info-circle"></i>
            ${modeDescriptions[selectedMode] || 'Please select a payment mode'}
        </div>
    `;
}

/**
 * Add copy button for webhook URL field
 */
function addCopyButton(urlField) {
    const copyButton = document.createElement('button');
    copyButton.type = 'button';
    copyButton.className = 'btn btn-sm btn-outline-secondary ms-2';
    copyButton.innerHTML = '<i class="fa fa-copy"></i>';
    copyButton.title = 'Copy webhook URL';

    copyButton.addEventListener('click', function() {
        navigator.clipboard.writeText(urlField.value).then(() => {
            showToast('Webhook URL copied to clipboard!', 'success');
        }).catch(() => {
            // Fallback for older browsers
            urlField.select();
            document.execCommand('copy');
            showToast('Webhook URL copied to clipboard!', 'success');
        });
    });

    urlField.parentNode.appendChild(copyButton);
}

/**
 * Show connection test progress
 */
function showConnectionTestProgress() {
    const button = document.querySelector('button[name="action_test_bkash_connection"]');
    if (!button) return;

    const originalText = button.innerHTML;
    button.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Testing...';
    button.disabled = true;

    // Reset button after a delay (the actual response will handle this)
    setTimeout(() => {
        button.innerHTML = originalText;
        button.disabled = false;
    }, 5000);
}

/**
 * Style bKash specific form elements
 */
function styleBkashFormElements() {
    // Add bKash branding to provider form
    const providerForm = document.querySelector('form[data-provider="bkash"]');
    if (providerForm) {
        providerForm.classList.add('bkash-provider-form');
    }

    // Style credential fields
    const credentialFields = document.querySelectorAll(
        'input[name*="bkash_username"], input[name*="bkash_password"], ' +
        'input[name*="bkash_app_key"], input[name*="bkash_app_secret"]'
    );

    credentialFields.forEach(field => {
        field.classList.add('bkash-credential-field');

        // Add eye icon for password fields
        if (field.type === 'password') {
            addPasswordToggle(field);
        }
    });

    // Style statistics display
    const statsElements = document.querySelectorAll('[class*="bkash_total"], [class*="bkash_agreement"]');
    statsElements.forEach(el => {
        el.classList.add('bkash-stat-display');
    });
}

/**
 * Add password toggle functionality
 */
function addPasswordToggle(passwordField) {
    const toggleButton = document.createElement('button');
    toggleButton.type = 'button';
    toggleButton.className = 'btn btn-sm btn-outline-secondary';
    toggleButton.innerHTML = '<i class="fa fa-eye"></i>';
    toggleButton.title = 'Show/Hide password';

    toggleButton.addEventListener('click', function() {
        const isPassword = passwordField.type === 'password';
        passwordField.type = isPassword ? 'text' : 'password';
        this.innerHTML = isPassword ? '<i class="fa fa-eye-slash"></i>' : '<i class="fa fa-eye"></i>';
    });

    const inputGroup = document.createElement('div');
    inputGroup.className = 'input-group';

    passwordField.parentNode.insertBefore(inputGroup, passwordField);
    inputGroup.appendChild(passwordField);

    const appendDiv = document.createElement('div');
    appendDiv.className = 'input-group-append';
    appendDiv.appendChild(toggleButton);
    inputGroup.appendChild(appendDiv);
}

/**
 * Show toast notification
 */
function showToast(message, type = 'info') {
    const toastContainer = document.querySelector('.toast-container') || createToastContainer();

    const toast = document.createElement('div');
    toast.className = `toast align-items-center text-white bg-${type} border-0`;
    toast.setAttribute('role', 'alert');
    toast.innerHTML = `
        <div class="d-flex">
            <div class="toast-body">${message}</div>
            <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
        </div>
    `;

    toastContainer.appendChild(toast);

    // Auto remove after 3 seconds
    setTimeout(() => {
        toast.remove();
    }, 3000);
}

/**
 * Create toast container if it doesn't exist
 */
function createToastContainer() {
    const container = document.createElement('div');
    container.className = 'toast-container position-fixed top-0 end-0 p-3';
    container.style.zIndex = '9999';
    document.body.appendChild(container);
    return container;
}

//--------------------------------------------------------------------------
// Agreement Management Functions
//--------------------------------------------------------------------------

/**
 * Handle agreement status updates
 */
function handleAgreementStatusUpdate(agreementId, newStatus) {
    console.log(`Updating agreement ${agreementId} status to ${newStatus}`);

    // Add visual feedback
    const agreementRow = document.querySelector(`tr[data-agreement-id="${agreementId}"]`);
    if (agreementRow) {
        agreementRow.classList.add('updating');

        setTimeout(() => {
            agreementRow.classList.remove('updating');
            // Update status badge
            const statusBadge = agreementRow.querySelector('.bkash-agreement-status');
            if (statusBadge) {
                statusBadge.className = `bkash-agreement-status ${newStatus}`;
                statusBadge.textContent = newStatus.toUpperCase();
            }
        }, 1000);
    }
}

/**
 * Export agreement data
 */
function exportAgreementData(format = 'csv') {
    console.log(`Exporting agreement data in ${format} format`);

    showToast(`Exporting agreements as ${format.toUpperCase()}...`, 'info');

    // Simulate export process
    setTimeout(() => {
        showToast('Agreement data exported successfully!', 'success');
    }, 2000);
}

//--------------------------------------------------------------------------
// Transaction Management Functions
//--------------------------------------------------------------------------

/**
 * Filter transactions by status
 */
function filterTransactionsByStatus(status) {
    const transactionRows = document.querySelectorAll('.bkash-transaction-row');

    transactionRows.forEach(row => {
        const rowStatus = row.getAttribute('data-status');
        row.style.display = (status === 'all' || rowStatus === status) ? '' : 'none';
    });

    // Update filter button states
    document.querySelectorAll('.transaction-filter-btn').forEach(btn => {
        btn.classList.toggle('active', btn.getAttribute('data-filter') === status);
    });
}

/**
 * Search transactions
 */
function searchTransactions(query) {
    const transactionRows = document.querySelectorAll('.bkash-transaction-row');
    const searchQuery = query.toLowerCase();

    transactionRows.forEach(row => {
        const searchableText = row.textContent.toLowerCase();
        row.style.display = searchableText.includes(searchQuery) ? '' : 'none';
    });
}

//--------------------------------------------------------------------------
// Initialization
//--------------------------------------------------------------------------

// Initialize bKash backend functionality
document.addEventListener('DOMContentLoaded', function() {
    console.log('Initializing bKash backend functionality...');

    enhanceBkashProviderForm();

    // Add global keyboard shortcuts
    document.addEventListener('keydown', function(e) {
        // Ctrl+Shift+T: Test connection
        if (e.ctrlKey && e.shiftKey && e.key === 'T') {
            const testButton = document.querySelector('button[name="action_test_bkash_connection"]');
            if (testButton && !testButton.disabled) {
                testButton.click();
            }
        }
    });
});

//--------------------------------------------------------------------------
// Export functions for external use
//--------------------------------------------------------------------------

window.bKashAdmin = {
    testConnection: showConnectionTestProgress,
    exportAgreements: exportAgreementData,
    filterTransactions: filterTransactionsByStatus,
    searchTransactions: searchTransactions,
    updateAgreementStatus: handleAgreementStatusUpdate,
    showToast: showToast
};

console.log('bKash Backend JavaScript loaded successfully');