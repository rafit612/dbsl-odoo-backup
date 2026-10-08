/** @odoo-module **/

// Simple script that doesn't rely on any Odoo services
(function() {
    console.log("Messenger simple script loaded");

    let openedChannels = new Set();

    function checkUnreadChannels() {
        fetch('/messenger/channels/get_unread_simple', {
            method: 'GET',
            headers: {
                'Content-Type': 'application/json',
                'X-Requested-With': 'XMLHttpRequest',
            },
            credentials: 'same-origin'
        })
        .then(response => response.json())
        .then(unreadChannels => {
            if (unreadChannels && unreadChannels.length > 0) {
                for (const channelId of unreadChannels) {
                    if (!openedChannels.has(channelId)) {
                        openChannel(channelId);
                        openedChannels.add(channelId);
                    }
                }
            }
        })
        .catch(error => {
            console.error("Error checking unread channels:", error);
        });
    }

    function openChannel(channelId) {
        console.log(`Opening channel ${channelId}`);

        // Method 1: Try to find and click the Discuss menu
        const discussLink = document.querySelector('a[data-menu-xmlid="mail.menu_root_discuss"]');
        if (discussLink) {
            discussLink.click();

            // Wait for page load, then open specific channel
            setTimeout(() => {
                // Navigate to the specific channel
                window.location.hash = `#action=mail.action_discuss&active_id=${channelId}`;

                // Also try posting a message to the parent window if we're in an iframe
                if (window.parent && window.parent !== window) {
                    window.parent.postMessage({
                        type: 'odoo_open_channel',
                        channelId: channelId
                    }, '*');
                }
            }, 1500);
        } else {
            // Method 2: Direct navigation
            const baseUrl = window.location.origin;
            window.location.href = `${baseUrl}/odoo?action=mail.action_discuss&active_id=${channelId}`;
        }
    }

    // Start checking after page load
    window.addEventListener('load', function() {
        console.log("Page loaded, starting messenger monitoring");

        // Initial check after 2 seconds
        setTimeout(checkUnreadChannels, 2000);

        // Then check every 3 seconds
        setInterval(checkUnreadChannels, 3000);
    });

    // Also start immediately if page is already loaded
    if (document.readyState === 'complete') {
        setTimeout(() => {
            console.log("Page already loaded, starting messenger monitoring");
            setTimeout(checkUnreadChannels, 2000);
            setInterval(checkUnreadChannels, 3000);
        }, 1000);
    }
})();