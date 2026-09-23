/** @odoo-module **/

console.log('aamarPay Payment JavaScript loading...');

// Define aamarPay payment functionality without external dependencies
const AamarpayPayment = {

    /**
     * Handle the redirection to aamarPay payment gateway.
     */
    redirectToAamarpay: function (aamarpayURL) {
        if (aamarpayURL) {
            this.showLoadingSpinner("Redirecting to aamarPay...");

            // Small delay to show the loading message
            setTimeout(() => {
                window.location.href = aamarpayURL;
            }, 1500);
        } else {
            this.displayError("Payment processing failed", "aamarPay payment URL not provided. Please try again.");
        }
    },

    /**
     * Process the aamarPay payment response.
     */
    processAamarpayPayment: function (processingValues) {
        if (processingValues && processingValues.api_url) {
            console.log('aamarPay Payment Processing:', {
                has_api_url: !!processingValues.api_url
            });

            this.redirectToAamarpay(processingValues.api_url);
        } else {
            this.displayError("Payment Error", "Unable to initialize aamarPay payment. Please try again.");
        }
    },

    /**
     * Show a loading spinner with custom message.
     */
    showLoadingSpinner: function (message) {
        const existingOverlay = document.querySelector('.aamarpay-loading-overlay');
        if (existingOverlay) {
            existingOverlay.remove();
        }

        const overlay = document.createElement('div');
        overlay.className = 'aamarpay-loading-overlay';
        overlay.innerHTML = `
            <div class="aamarpay-loading-content">
                <div class="aamarpay-spinner"></div>
                <p class="aamarpay-loading-text">${message}</p>
            </div>
        `;

        document.body.appendChild(overlay);
    },

    /**
     * Hide the loading spinner.
     */
    hideLoadingSpinner: function () {
        const overlay = document.querySelector('.aamarpay-loading-overlay');
        if (overlay) {
            overlay.remove();
        }
    },

    /**
     * Display error message
     */
    displayError: function (title, message) {
        this.hideLoadingSpinner();
        console.error(`${title}: ${message}`);
    }
};

/**
 * Enhance the payment form for aamarPay specific features
 */
function initializeAamarpayPaymentForm() {
    const aamarpayRadio = document.querySelector('input[value="aamarpay"]');
    if (aamarpayRadio) {
        const aamarpayContainer = aamarpayRadio.closest('.o_payment_option') ||
                              aamarpayRadio.closest('.payment_option_card') ||
                              aamarpayRadio.closest('.form-check');
        if (aamarpayContainer) {
            aamarpayContainer.classList.add('aamarpay-payment-option');
        }

        aamarpayRadio.addEventListener('change', function() {
            if (this.checked) {
                console.log('aamarPay payment method selected');
            }
        });
    }

    const paymentForm = document.querySelector('#payment_form, .o_payment_form, form[action*="payment"]');
    if (paymentForm) {
        paymentForm.addEventListener('submit', function(e) {
            const selectedProvider = document.querySelector('input[name="provider_id"]:checked') ||
                                   document.querySelector('input[name="provider"]:checked') ||
                                   document.querySelector('input[value="aamarpay"]:checked');

            if (selectedProvider && (selectedProvider.value === 'aamarpay' ||
                selectedProvider.getAttribute('data-provider') === 'aamarpay')) {

                console.log('Processing aamarPay payment submission...');
                AamarpayPayment.showLoadingSpinner("Processing payment...");
                return true;
            }
        });
    }
}

/**
 * Integration with Odoo's payment processing
 */
function integrateAamarpayWithOdoo() {
    if (window.odoo && window.odoo.define) {
        try {
            window.aamarpayProcessPayment = function(processingValues) {
                return AamarpayPayment.processAamarpayPayment(processingValues);
            };

            console.log('aamarPay payment integration registered with Odoo');
        } catch (error) {
            console.log('Could not register with Odoo payment system:', error);
        }
    }
}

// Make AamarpayPayment available globally
window.AamarpayPayment = AamarpayPayment;

// Initialize when DOM is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function() {
        initializeAamarpayPaymentForm();
        integrateAamarpayWithOdoo();
    });
} else {
    initializeAamarpayPaymentForm();
    integrateAamarpayWithOdoo();
}

console.log('aamarPay Payment JavaScript loaded successfully');
