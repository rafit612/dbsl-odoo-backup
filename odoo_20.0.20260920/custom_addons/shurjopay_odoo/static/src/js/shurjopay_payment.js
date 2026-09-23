/** @odoo-module **/

console.log('shurjoPay Payment JavaScript loading...');

// Define shurjoPay payment functionality
const ShurjopayPayment = {

    /**
     * Handle the redirection to shurjoPay payment gateway.
     */
    redirectToShurjopay: function (shurjopayURL) {
        if (shurjopayURL) {
            this.showLoadingSpinner("Redirecting to shurjoPay...");

            // Small delay to show the loading message
            setTimeout(() => {
                window.location.href = shurjopayURL;
            }, 1500);
        } else {
            this.displayError("Payment processing failed", "shurjoPay payment URL not provided. Please try again.");
        }
    },

    /**
     * Process the shurjoPay payment response.
     */
    processShurjopayPayment: function (processingValues) {
        if (processingValues && processingValues.api_url) {
            console.log('shurjoPay Payment Processing:', {
                has_api_url: !!processingValues.api_url
            });

            this.redirectToShurjopay(processingValues.api_url);
        } else {
            this.displayError("Payment Error", "Unable to initialize shurjoPay payment. Please try again.");
        }
    },

    /**
     * Show a loading spinner with custom message.
     */
    showLoadingSpinner: function (message) {
        const existingOverlay = document.querySelector('.shurjopay-loading-overlay');
        if (existingOverlay) {
            existingOverlay.remove();
        }

        const overlay = document.createElement('div');
        overlay.className = 'shurjopay-loading-overlay';
        overlay.innerHTML = `
            <div class="shurjopay-loading-content">
                <div class="shurjopay-spinner"></div>
                <p class="shurjopay-loading-text">${message}</p>
            </div>
        `;

        document.body.appendChild(overlay);
    },

    /**
     * Hide the loading spinner.
     */
    hideLoadingSpinner: function () {
        const overlay = document.querySelector('.shurjopay-loading-overlay');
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
 * Enhance the payment form for shurjoPay specific features
 */
function initializeShurjopayPaymentForm() {
    const shurjopayRadio = document.querySelector('input[value="shurjopay"]');
    if (shurjopayRadio) {
        const shurjopayContainer = shurjopayRadio.closest('.o_payment_option') ||
                              shurjopayRadio.closest('.payment_option_card') ||
                              shurjopayRadio.closest('.form-check');
        if (shurjopayContainer) {
            shurjopayContainer.classList.add('shurjopay-payment-option');
        }

        shurjopayRadio.addEventListener('change', function() {
            if (this.checked) {
                console.log('shurjoPay payment method selected');
            }
        });
    }

    const paymentForm = document.querySelector('#payment_form, .o_payment_form, form[action*="payment"]');
    if (paymentForm) {
        paymentForm.addEventListener('submit', function(e) {
            const selectedProvider = document.querySelector('input[name="provider_id"]:checked') ||
                                   document.querySelector('input[name="provider"]:checked') ||
                                   document.querySelector('input[value="shurjopay"]:checked');

            if (selectedProvider && (selectedProvider.value === 'shurjopay' ||
                selectedProvider.getAttribute('data-provider') === 'shurjopay')) {

                console.log('Processing shurjoPay payment submission...');
                ShurjopayPayment.showLoadingSpinner("Processing payment...");
                return true;
            }
        });
    }
}

/**
 * Integration with Odoo's payment processing
 */
function integrateShurjopayWithOdoo() {
    if (window.odoo && window.odoo.define) {
        try {
            window.shurjopayProcessPayment = function(processingValues) {
                return ShurjopayPayment.processShurjopayPayment(processingValues);
            };

            console.log('shurjoPay payment integration registered with Odoo');
        } catch (error) {
            console.log('Could not register with Odoo payment system:', error);
        }
    }
}

// Make ShurjopayPayment available globally
window.ShurjopayPayment = ShurjopayPayment;

// Initialize when DOM is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function() {
        initializeShurjopayPaymentForm();
        integrateShurjopayWithOdoo();
    });
} else {
    initializeShurjopayPaymentForm();
    integrateShurjopayWithOdoo();
}

console.log('shurjoPay Payment JavaScript loaded successfully');