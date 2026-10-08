/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { DiscussChannel } from "@mail/components/discuss/discuss";

// Patch the DiscussChannel component to handle undefined notifications gracefully
patch(DiscussChannel.prototype, "messenger_discuss_patch", {

    _handleNotificationNewMessage(data) {
        try {
            // Add defensive checks to prevent undefined access
            if (!data || typeof data !== 'object') {
                console.warn("Invalid notification data:", data);
                return;
            }

            // Check if data has the expected structure
            if (data.length === undefined && !Array.isArray(data)) {
                // If it's not an array, wrap it in an array
                data = [data];
            }

            // Call the original method with validated data
            return this._super(data);
        } catch (error) {
            console.error("Error in _handleNotificationNewMessage:", error);
            // Don't re-throw the error to prevent breaking the UI
        }
    }
});