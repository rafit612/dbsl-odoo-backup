/** @odoo-module **/

import { BusPlugin } from "@bus/services/bus_plugin";
import { Component, proxy, usePlugin, onWillStart, onMounted, onWillUnmount } from "@odoo/owl";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";


/**
 * Real-time controller for Facebook Messenger integration
 * This component handles automatic updates and notifications for messenger channels
 */
export class MessengerRealtime extends Component {
    setup() {
        this.state = proxy({
            lastCheckTime: new Date().toISOString(),
            channels: {},
            unreadChannels: [],
            processedChannels: new Set(),
            activeChannels: new Map(),
        });

        try {
            // Get required services safely
            this.bus = usePlugin(BusPlugin);
            this.notification = usePlugin(NotificationPlugin);

            try { this.rpc = useService("rpc"); } catch (e) { this.rpc = null; }
            try { this.orm = useService("orm"); } catch (e) { this.orm = null; }
            try { this.action = usePlugin(ActionPlugin); } catch (e) { this.action = null; }
            try { this.discussService = useService("discuss"); } catch (e) { this.discussService = null; }

            if (this.bus) {
                onWillStart(async () => {
                    if (this.orm) {
                        await this._registerChannels();
                    }
                });

                onMounted(() => {
                    this._subscribeToNotifications();

                    if (this.rpc) {
                        this._checkUnreadChannels();
                        this.channelCheckInterval = setInterval(() => {
                            this._checkUnreadChannels();
                        }, 3000);
                    }

                    this.refreshInterval = setInterval(() => {
                        this._refreshActiveChannels();
                    }, 2000);
                });

                onWillUnmount(() => {
                    if (this.channelCheckInterval) {
                        clearInterval(this.channelCheckInterval);
                    }
                    if (this.refreshInterval) {
                        clearInterval(this.refreshInterval);
                    }
                });
            }
        } catch (error) {
            console.error("Error setting up MessengerRealtime component:", error);
        }
    }

    /**
     * Subscribe to all relevant bus notifications using Odoo 18 format
     */
    _subscribeToNotifications() {
        if (!this.bus) return;

        try {
            // Subscribe to different notification types
            this.bus.subscribe("res.partner", "mail.message/received", (payload) => {
                console.log("Received mail.message/received:", payload);
                this._handleMessageNotification(payload);
            });

            this.bus.subscribe("res.partner", "discuss.channel", (payload) => {
                console.log("Received discuss.channel notification:", payload);
                this._handleChannelNotification(payload);
            });

            this.bus.subscribe("res.partner", "refresh", (payload) => {
                console.log("Received refresh notification:", payload);
                this._handleRefreshNotification(payload);
            });

            this.bus.subscribe("discuss.channel", "mail.record/insert", (payload) => {
                console.log("Received channel mail.record/insert:", payload);
                this._handleMessageNotification(payload);
            });

            this.bus.subscribe("discuss.channel", "refresh", (payload) => {
                console.log("Received channel refresh:", payload);
                this._handleRefreshNotification(payload);
            });

            // Handle general notifications
            this.bus.addEventListener('notification', (event) => {
                const { detail } = event;
                this._handleGeneralNotification(detail);
            });

            console.log("Successfully subscribed to bus notifications");
        } catch (error) {
            console.error("Error subscribing to notifications:", error);
        }
    }

    /**
     * Handle general notifications
     */
    _handleGeneralNotification(detail) {
        if (!detail || !detail.type) return;

        console.log("General notification:", detail);

        // Extract channel information from various notification types
        let channelId = null;
        if (detail.payload) {
            channelId = detail.payload.channel_id || detail.payload.res_id || detail.payload.id;
        }

        if (channelId && this.state.channels[channelId]) {
            this.state.activeChannels.set(channelId, Date.now());
            this._refreshChannel(channelId);
        }
    }

    /**
     * Handle message-specific notifications
     */
    _handleMessageNotification(payload) {
        try {
            let channelId = payload.res_id || payload.channel_id;

            if (channelId && this.state.channels[channelId]) {
                console.log("Processing message notification for channel:", channelId);

                // Mark as active and refresh
                this.state.activeChannels.set(channelId, Date.now());
                this._refreshChannel(channelId);

                // Show notification if enabled
                if (this.notification && !this.state.processedChannels.has(channelId)) {
                    this.notification.add("New message received", {
                        type: "info",
                    });
                }
            }
        } catch (error) {
            console.error("Error handling message notification:", error);
        }
    }

    /**
     * Handle channel-specific notifications
     */
    _handleChannelNotification(payload) {
        try {
            let channelId = payload.id || payload.channel_id;

            if (channelId && this.state.channels[channelId]) {
                console.log("Processing channel notification for:", channelId);

                // Mark as active and refresh
                this.state.activeChannels.set(channelId, Date.now());
                this._refreshChannel(channelId);

                // Handle specific notification types
                if (payload.type === 'message/insert') {
                    // Force refresh of the message list
                    this._forceMessageListRefresh(channelId);
                }
            }
        } catch (error) {
            console.error("Error handling channel notification:", error);
        }
    }

    /**
     * Handle refresh notifications
     */
    _handleRefreshNotification(payload) {
        try {
            let channelId = payload.channel_id || payload.id;

            if (channelId && this.state.channels[channelId]) {
                console.log("Processing refresh notification for:", channelId);

                // Mark as active and refresh immediately
                this.state.activeChannels.set(channelId, Date.now());
                this._refreshChannel(channelId);

                // Force UI refresh
                this._triggerUIRefresh(channelId);

                // Open channel if not processed and has force_open
                if (payload.force_refresh && !this.state.processedChannels.has(channelId)) {
                    this._openChannelDirectly(channelId);
                    this.state.processedChannels.add(channelId);
                }
            }
        } catch (error) {
            console.error("Error handling refresh notification:", error);
        }
    }

    /**
     * Register channels for notifications
     */
    async _registerChannels() {
        if (!this.orm) return;

        try {
            const senders = await this.orm.searchRead(
                'messenger.sender',
                [['discuss_channel_id', '!=', false]],
                ['id', 'name', 'full_name', 'discuss_channel_id', 'new_count']
            );

            senders.forEach(sender => {
                if (sender.discuss_channel_id) {
                    this.state.channels[sender.discuss_channel_id[0]] = {
                        id: sender.discuss_channel_id[0],
                        name: sender.discuss_channel_id[1],
                        sender_id: sender.id,
                        unread: sender.new_count > 0,
                    };
                }
            });

            console.log("Registered messenger channels:", this.state.channels);
        } catch (error) {
            console.error("Failed to register channels:", error);
        }
    }

    /**
     * Check for unread channels
     */
    async _checkUnreadChannels() {
        if (!this.rpc) return;

        try {
            const unreadChannels = await this.rpc("/messenger/channels/get_unread", {});

            if (unreadChannels && unreadChannels.length > 0) {
                for (const channelId of unreadChannels) {
                    if (!this.state.processedChannels.has(channelId)) {
                        console.log("New unread channel detected:", channelId);

                        this.state.activeChannels.set(channelId, Date.now());
                        await this._refreshChannel(channelId);
                        this._openChannelDirectly(channelId);
                        this.state.processedChannels.add(channelId);
                    }
                }
            }
        } catch (error) {
            console.error("Failed to check unread channels:", error);
        }
    }

    /**
     * Refresh active channels
     */
    async _refreshActiveChannels() {
        if (!this.orm) return;

        const now = Date.now();
        const maxAge = 30000;

        for (const [channelId, timestamp] of this.state.activeChannels.entries()) {
            if (now - timestamp > maxAge) {
                this.state.activeChannels.delete(channelId);
            }
        }

        for (const channelId of this.state.activeChannels.keys()) {
            await this._refreshChannel(channelId);
        }
    }

    /**
     * Refresh a specific channel
     */
    async _refreshChannel(channelId) {
        if (!this.orm) return;

        try {
            console.log(`Refreshing channel ${channelId}`);

            // Multiple refresh strategies for better compatibility
            await this.orm.call('discuss.channel', 'channel_fetched', [channelId]);

            // Try to refresh message list
            try {
                await this.orm.searchRead(
                    'mail.message',
                    [['res_id', '=', channelId], ['model', '=', 'discuss.channel']],
                    ['id', 'body', 'create_date'],
                    { limit: 1, order: 'id desc' }
                );
            } catch (e) {
                console.warn("Could not refresh message list:", e);
            }

            this._triggerUIRefresh(channelId);
            console.log(`Successfully refreshed channel ${channelId}`);
        } catch (error) {
            console.warn(`Failed to refresh channel ${channelId}:`, error);
        }
    }

    /**
     * Force refresh of message list for a channel
     */
    async _forceMessageListRefresh(channelId) {
        try {
            // Trigger a complete re-render of the channel
            const event = new CustomEvent('messenger-force-refresh', {
                detail: { channelId: channelId, type: 'messages' }
            });
            document.dispatchEvent(event);
        } catch (error) {
            console.error("Error forcing message list refresh:", error);
        }
    }

    /**
     * Trigger UI refresh
     */
    _triggerUIRefresh(channelId = null) {
        try {
            const event = new CustomEvent('messenger-refresh', {
                detail: { channelId: channelId, timestamp: Date.now() }
            });
            document.dispatchEvent(event);

            // Find discuss elements and force refresh
            const selectors = [
                '.o_mail_Discuss',
                '.o_Discuss',
                '[data-o-discuss="true"]',
                '.o_mail_Thread',
                '.o_mail_thread'
            ];

            for (const selector of selectors) {
                const elements = document.querySelectorAll(selector);
                for (const element of elements) {
                    if (element.__owl__component) {
                        const component = element.__owl__component;
                        try {
                            if (component.render) {
                                component.render();
                            } else if (component.state && component.state._t !== undefined) {
                                component.state._t++;
                            }
                        } catch (e) {
                            console.warn("Could not refresh component:", e);
                        }
                    }
                }
            }
        } catch (error) {
            console.error("Error triggering UI refresh:", error);
        }
    }

    /**
     * Open a discuss channel directly
     */
    async _openChannelDirectly(channelId) {
        try {
            console.log(`Opening channel ${channelId} directly in Discuss`);

            this.state.activeChannels.set(channelId, Date.now());
            await this._refreshChannel(channelId);

            if (this.action) {
                this.action.doAction({
                    type: 'ir.actions.client',
                    tag: 'mail.discuss',
                    params: {
                        active_id: channelId,
                        active_model: 'discuss.channel',
                        default_active_id: channelId
                    }
                }, {
                    clearBreadcrumbs: false,
                });
            }

            if (this.discussService) {
                try {
                    await this.discussService.openChat({
                        id: channelId,
                        model: "discuss.channel"
                    });
                } catch (e) {
                    console.warn("Could not use discussService:", e);
                }
            }

            this.state.processedChannels.add(channelId);
        } catch (error) {
            console.error(`Failed to open channel ${channelId}:`, error);
        }
    }
}

MessengerRealtime.template = "messenger.Realtime";

registry.category("main_components").add("messenger_realtime", {
    Component: MessengerRealtime,
    props: {},
});

// Global event handlers
document.addEventListener('messenger-refresh', function(event) {
    console.log('Handling global messenger refresh:', event.detail);

    // Force refresh of all discuss elements
    const discussElements = document.querySelectorAll('.o_mail_Discuss, .o_Discuss, [data-o-discuss="true"]');
    for (const element of discussElements) {
        if (element.__owl__ && element.__owl__.component) {
            const component = element.__owl__.component;
            try {
                if (component.render) {
                    component.render();
                } else if (component.state && component.state._t !== undefined) {
                    component.state._t++;
                }
            } catch (e) {
                console.warn("Could not refresh component:", e);
            }
        }
    }
});

// Handle force refresh events
document.addEventListener('messenger-force-refresh', function(event) {
    console.log('Handling force refresh:', event.detail);

    // Trigger a complete page reload as last resort
    if (event.detail.type === 'messages') {
        setTimeout(() => {
            const currentUrl = window.location.href;
            if (currentUrl.includes('discuss')) {
                window.location.reload();
            }
        }, 1000);
    }
});