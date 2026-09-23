/** @odoo-module **/

console.log('bKash Payment JavaScript loading...');

// Define bKash payment functionality without external dependencies
const BkashPayment = {

    //--------------------------------------------------------------------------
    // Private
    //--------------------------------------------------------------------------

    /**
     * Handle the redirection to bKash payment gateway.
     *
     * @private
     * @param {string} bkashURL - The URL to redirect to bKash
     */
    redirectToBkash: function (bkashURL) {
        if (bkashURL) {
            this.showLoadingSpinner("Redirecting to bKash...");

            // Small delay to show the loading message
            setTimeout(() => {
                window.location.href = bkashURL;
            }, 1500);
        } else {
            this.displayError("Payment processing failed", "bKash payment URL not provided. Please try again.");
        }
    },

    /**
     * Process the bKash payment response.
     *
     * @private
     * @param {Object} processingValues - The processing values returned by the provider
     */
    processBkashPayment: function (processingValues) {
        if (processingValues && processingValues.api_url) {
            console.log('bKash Payment Processing:', {
                payment_mode: processingValues.payment_mode || 'unknown',
                has_api_url: !!processingValues.api_url,
                agreement_id: processingValues.agreement_id || null
            });

            this.redirectToBkash(processingValues.api_url);
        } else {
            this.displayError("Payment Error", "Unable to initialize bKash payment. Please try again.");
        }
    },

    /**
     * Show a loading spinner with custom message.
     *
     * @private
     * @param {string} message - The loading message to display
     */
    showLoadingSpinner: function (message) {
        // Remove existing overlay
        const existingOverlay = document.querySelector('.bkash-loading-overlay');
        if (existingOverlay) {
            existingOverlay.remove();
        }

        // Create new overlay
        const overlay = document.createElement('div');
        overlay.className = 'bkash-loading-overlay';
        overlay.innerHTML = `
            <div class="bkash-loading-content">
                <div class="bkash-spinner"></div>
                <p class="bkash-loading-text">${message}</p>
            </div>
        `;

        document.body.appendChild(overlay);
    },

    /**
     * Hide the loading spinner.
     *
     * @private
     */
    hideLoadingSpinner: function () {
        const overlay = document.querySelector('.bkash-loading-overlay');
        if (overlay) {
            overlay.remove();
        }
    },

    /**
     * Display error message
     */
    displayError: function (title, message) {
        this.hideLoadingSpinner();

        // Try to use Odoo's notification system if available
        if (window.odoo && window.odoo.define) {
            // Will be handled by Odoo's notification system
            console.error(`${title}: ${message}`);
        } else {
            // Fallback to browser alert
            alert(`${title}\n\n${message}`);
        }
    }
};

//--------------------------------------------------------------------------
// Payment Form Enhancement
//--------------------------------------------------------------------------

/**
 * Enhance the payment form for bKash specific features
 */
function initializeBkashPaymentForm() {
    // Add bKash payment method styling
    const bkashRadio = document.querySelector('input[value="bkash"]');
    if (bkashRadio) {
        const bkashContainer = bkashRadio.closest('.o_payment_option') ||
                              bkashRadio.closest('.payment_option_card') ||
                              bkashRadio.closest('.form-check');
        if (bkashContainer) {
            bkashContainer.classList.add('bkash-payment-option');
        }

        // Add click handler for bKash payment option
        bkashRadio.addEventListener('change', function() {
            if (this.checked) {
                console.log('bKash payment method selected');

                // Add visual feedback
                document.querySelectorAll('.payment_option_card, .o_payment_option').forEach(option => {
                    option.classList.remove('selected');
                });

                if (bkashContainer) {
                    bkashContainer.classList.add('selected');
                }
            }
        });
    }

    // Handle payment form submission for bKash
    const paymentForm = document.querySelector('#payment_form, .o_payment_form, form[action*="payment"]');
    if (paymentForm) {
        paymentForm.addEventListener('submit', function(e) {
            const selectedProvider = document.querySelector('input[name="provider_id"]:checked') ||
                                   document.querySelector('input[name="provider"]:checked') ||
                                   document.querySelector('input[value="bkash"]:checked');

            if (selectedProvider && (selectedProvider.value === 'bkash' ||
                selectedProvider.getAttribute('data-provider') === 'bkash')) {

                console.log('Processing bKash payment submission...');

                // Show loading state
                BkashPayment.showLoadingSpinner("Processing payment...");

                // Let the form submit normally - the backend will handle bKash redirect
                return true;
            }
        });
    }

    // Handle payment mode selection if multiple modes are available
    const bkashModeSelectors = document.querySelectorAll('.bkash-payment-mode');
    bkashModeSelectors.forEach(selector => {
        selector.addEventListener('change', function() {
            const selectedMode = this.value;
            console.log('bKash payment mode selected:', selectedMode);

            // Update any mode-specific UI elements
            document.querySelectorAll('.bkash-mode-info').forEach(info => {
                info.style.display = 'none';
            });

            const modeInfo = document.querySelector(`.bkash-mode-info[data-mode="${selectedMode}"]`);
            if (modeInfo) {
                modeInfo.style.display = 'block';
            }
        });
    });
}

//--------------------------------------------------------------------------
// Integration with Odoo Payment Flow
//--------------------------------------------------------------------------

/**
 * Integration with Odoo's payment processing
 */
function integrateBkashWithOdoo() {
    // Hook into Odoo's payment processing if available
    if (window.odoo && window.odoo.define) {
        // Try to integrate with Odoo's payment system
        try {
            // This will be called by Odoo's payment framework
            window.bkashProcessPayment = function(processingValues) {
                return BkashPayment.processBkashPayment(processingValues);
            };

            console.log('bKash payment integration registered with Odoo');
        } catch (error) {
            console.log('Could not register with Odoo payment system:', error);
        }
    }

    // Alternative: Listen for payment processing events
    document.addEventListener('paymentProcessing', function(event) {
        if (event.detail && event.detail.provider === 'bkash') {
            BkashPayment.processBkashPayment(event.detail.processingValues);
        }
    });
}

//--------------------------------------------------------------------------
// Utility Functions
//--------------------------------------------------------------------------

/**
 * Utility functions for bKash payment
 */
window.bKashUtils = {
    /**
     * Check if bKash is available
     */
    isAvailable: function() {
        return document.querySelector('input[value="bkash"]') !== null;
    },

    /**
     * Get selected payment mode for bKash
     */
    getSelectedMode: function() {
        const modeSelector = document.querySelector('.bkash-payment-mode:checked');
        return modeSelector ? modeSelector.value : 'auto';
    },

    /**
     * Process payment manually (for testing or manual integration)
     */
    processPayment: function(processingValues) {
        return BkashPayment.processBkashPayment(processingValues);
    },

    /**
     * Show loading spinner
     */
    showLoading: function(message) {
        BkashPayment.showLoadingSpinner(message || "Processing...");
    },

    /**
     * Hide loading spinner
     */
    hideLoading: function() {
        BkashPayment.hideLoadingSpinner();
    },

    /**
     * Display bKash specific information
     */
    showInfo: function(message, type = 'info') {
        const alertClass = type === 'error' ? 'alert-danger' :
                          type === 'warning' ? 'alert-warning' : 'alert-info';

        const alertHtml = `
            <div class="alert ${alertClass} bkash-alert" role="alert">
                <strong>bKash:</strong> ${message}
                <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
            </div>
        `;

        const container = document.querySelector('.o_payment_form') ||
                         document.querySelector('#wrap') ||
                         document.body;
        container.insertAdjacentHTML('afterbegin', alertHtml);

        // Auto-hide after 5 seconds for info messages
        if (type === 'info') {
            setTimeout(() => {
                const alert = document.querySelector('.bkash-alert');
                if (alert) {
                    alert.remove();
                }
            }, 5000);
        }
    }
};

// Make BkashPayment available globally for external access
window.BkashPayment = BkashPayment;

//--------------------------------------------------------------------------
// Initialization
//--------------------------------------------------------------------------

// Initialize when DOM is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function() {
        initializeBkashPaymentForm();
        integrateBkashWithOdoo();
    });
} else {
    // DOM is already ready
    initializeBkashPaymentForm();
    integrateBkashWithOdoo();
}

// Also initialize when new content is loaded (for SPA-like behavior)
document.addEventListener('DOMContentLoaded', function() {
    // Re-initialize if new payment forms are loaded dynamically
    const observer = new MutationObserver(function(mutations) {
        mutations.forEach(function(mutation) {
            if (mutation.type === 'childList') {
                const addedNodes = Array.from(mutation.addedNodes);
                const hasPaymentForm = addedNodes.some(node =>
                    node.nodeType === 1 && (
                        node.querySelector && (
                            node.querySelector('.o_payment_form') ||
                            node.querySelector('input[value="bkash"]') ||
                            node.classList.contains('o_payment_form')
                        )
                    )
                );

                if (hasPaymentForm) {
                    setTimeout(initializeBkashPaymentForm, 100);
                }
            }
        });
    });

    observer.observe(document.body, {
        childList: true,
        subtree: true
    });
});

console.log('bKash Payment JavaScript loaded successfully');