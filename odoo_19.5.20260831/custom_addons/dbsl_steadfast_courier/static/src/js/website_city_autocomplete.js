/**
 * Bangladesh checkout enhancements - DISABLED
 * All city autocomplete and email optional features have been removed
 */
(function() {
    'use strict';

    // Wait for DOM to be ready
    document.addEventListener('DOMContentLoaded', function() {
        initBangladeshCheckoutRestore();
    });

    // Also initialize after page load for dynamic content
    window.addEventListener('load', function() {
        initBangladeshCheckoutRestore();
    });

    function initBangladeshCheckoutRestore() {
        console.log('Restoring standard checkout functionality...');

        // Restore email field to be mandatory
        var emailInput = document.querySelector('input[name="email"]');
        if (emailInput) {
            emailInput.setAttribute('required', 'required');
            emailInput.setAttribute('placeholder', 'Email');
            console.log('Email field restored to mandatory');
        }

        // Update email label back to required
        var emailLabel = document.querySelector('label[for="o_email"]');
        if (emailLabel) {
            emailLabel.textContent = 'Email';
            console.log('Email label restored');
        }

        // Remove any city autocomplete classes that might exist
        var cityInput = document.querySelector('input[name="city"]');
        if (cityInput) {
            cityInput.classList.remove('bangladesh-city-autocomplete');
            cityInput.removeAttribute('data-division-field');
            cityInput.setAttribute('placeholder', 'City');
            console.log('City input restored to standard functionality');
        }

        console.log('Standard checkout functionality restored successfully!');
    }
})();