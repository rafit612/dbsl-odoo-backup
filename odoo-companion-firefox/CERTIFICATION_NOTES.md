PURPOSE
This extension connects to a user's own self-hosted or Odoo.com-hosted Odoo instance (an open-source business management platform, odoo.com) and shows desktop notifications for new Inbox messages and Discuss chats/channels. Clicking a notification opens that item in the user's Odoo instance.

HOW TO TEST
1. Click the extension icon, then "Settings" (or right-click the icon > Options).
2. Enter an Odoo instance URL, database name, username and password. A free trial database can be created at https://www.odoo.com/trial (no purchase required) to obtain test credentials if needed.
3. Click "Test login" — it calls the Odoo instance's own standard login endpoint (/web/session/authenticate) and reports success/failure.
4. After saving, click "Check now" in the popup, or send a message/mention to the logged-in test user from another Odoo user/account. Within the configured poll interval (default 1 minute) a desktop notification should appear.
5. Click the notification — it opens the corresponding record or Discuss conversation in a new tab on the configured Odoo URL.

NETWORK BEHAVIOR
All network requests go directly from the user's browser to the Odoo URL entered in Settings, using Odoo's standard JSON-RPC endpoints (/web/session/authenticate, /web/dataset/call_kw). No data is sent to any server operated by the developer; there is no telemetry, analytics, or third-party endpoint of any kind.

PERMISSIONS
- notifications: to display the desktop alerts described above.
- storage: to save the user's Odoo connection settings and which messages have already been notified about (chrome.storage.local only, never synced or transmitted elsewhere).
- alarms: to periodically wake the background service worker and poll the configured Odoo instance, since MV3 service workers don't run continuously.
- host permissions (http://*/*, https://*/*): required because Odoo is self-hosted — each user's instance lives at a different, user-chosen domain not known until they configure it in Settings.

No remote code is loaded or evaluated; all logic ships inside the package (background.js, options.js, popup.js).
