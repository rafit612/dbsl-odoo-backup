/** @odoo-module **/

/**
 * Portal tracking functionality for customers
 * Provides public tracking interface for consignments
 */

(function() {
    'use strict';

    // Initialize tracking functionality when DOM is loaded
    document.addEventListener('DOMContentLoaded', function() {
        initializePortalTracking();
    });

    function initializePortalTracking() {
        const trackingForm = document.getElementById('tracking-form');
        const trackingInput = document.getElementById('tracking-input');
        const trackingButton = document.getElementById('tracking-button');
        const trackingResults = document.getElementById('tracking-results');

        if (trackingForm) {
            trackingForm.addEventListener('submit', handleTrackingSubmit);
        }

        // Auto-refresh tracking data every 30 seconds if viewing a specific tracking
        const trackingCode = getTrackingCodeFromURL();
        if (trackingCode) {
            setInterval(() => {
                refreshTrackingData(trackingCode);
            }, 30000);
        }
    }

    function handleTrackingSubmit(event) {
        event.preventDefault();
        const trackingInput = document.getElementById('tracking-input');
        const trackingCode = trackingInput.value.trim();

        if (!trackingCode) {
            showNotification('Please enter a tracking code', 'warning');
            return;
        }

        // Redirect to tracking page
        window.location.href = `/track/${trackingCode}`;
    }

    function refreshTrackingData(trackingCode) {
        // Make AJAX call to get updated tracking data
        fetch(`/track/api/${trackingCode}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({})
        })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                updateTrackingDisplay(data.data);
            }
        })
        .catch(error => {
            console.error('Error refreshing tracking data:', error);
        });
    }

    function updateTrackingDisplay(trackingData) {
        // Update status badge
        const statusBadge = document.querySelector('.tracking-status');
        if (statusBadge && trackingData.status) {
            statusBadge.textContent = formatStatus(trackingData.status);
            statusBadge.className = `badge ${getStatusClass(trackingData.status)}`;
        }

        // Update last sync time
        const lastSync = document.querySelector('.last-sync-time');
        if (lastSync && trackingData.last_updated) {
            const syncDate = new Date(trackingData.last_updated);
            lastSync.textContent = syncDate.toLocaleString();
        }

        // Update delivery status
        const deliveryStatus = document.querySelector('.delivery-status');
        if (deliveryStatus && trackingData.status) {
            deliveryStatus.textContent = formatDeliveryStatus(trackingData.status);
        }
    }

    function getTrackingCodeFromURL() {
        const pathParts = window.location.pathname.split('/');
        const trackIndex = pathParts.indexOf('track');
        return trackIndex !== -1 && pathParts[trackIndex + 1] ? pathParts[trackIndex + 1] : null;
    }

    function formatStatus(status) {
        const statusMap = {
            'draft': 'Draft',
            'sent': 'Sent',
            'in_transit': 'In Transit',
            'delivered': 'Delivered',
            'cancelled': 'Cancelled',
            'pending': 'Pending',
            'in_review': 'In Review',
            'hold': 'On Hold'
        };
        return statusMap[status] || status.replace('_', ' ').toUpperCase();
    }

    function formatDeliveryStatus(status) {
        const statusMap = {
            'pending': 'Pending Pickup',
            'delivered_approval_pending': 'Delivered (Approval Pending)',
            'partial_delivered_approval_pending': 'Partially Delivered (Approval Pending)',
            'cancelled_approval_pending': 'Cancelled (Approval Pending)',
            'unknown_approval_pending': 'Unknown (Approval Pending)',
            'delivered': 'Delivered Successfully',
            'partial_delivered': 'Partially Delivered',
            'cancelled': 'Cancelled',
            'hold': 'On Hold',
            'in_review': 'Under Review',
            'unknown': 'Status Unknown'
        };
        return statusMap[status] || status.replace('_', ' ').toUpperCase();
    }

    function getStatusClass(status) {
        const statusClasses = {
            'delivered': 'badge-success',
            'partial_delivered': 'badge-warning',
            'pending': 'badge-info',
            'cancelled': 'badge-danger',
            'in_review': 'badge-secondary',
            'hold': 'badge-warning',
            'unknown': 'badge-secondary',
            'draft': 'badge-light',
            'sent': 'badge-primary',
            'in_transit': 'badge-info'
        };
        return statusClasses[status] || 'badge-secondary';
    }

    function showNotification(message, type = 'info') {
        // Create notification element
        const notification = document.createElement('div');
        notification.className = `alert alert-${type} alert-dismissible fade show tracking-notification`;
        notification.innerHTML = `
            ${message}
            <button type="button" class="close" data-dismiss="alert" aria-label="Close">
                <span aria-hidden="true">&times;</span>
            </button>
        `;

        // Add to page
        const container = document.querySelector('.tracking-container') || document.body;
        container.insertBefore(notification, container.firstChild);

        // Auto-remove after 5 seconds
        setTimeout(() => {
            if (notification.parentNode) {
                notification.parentNode.removeChild(notification);
            }
        }, 5000);
    }

    // Export functions for external use
    window.SteadfastPortalTracking = {
        refreshTrackingData: refreshTrackingData,
        formatStatus: formatStatus,
        formatDeliveryStatus: formatDeliveryStatus,
        showNotification: showNotification
    };

})();