# Odoo Companion (Chrome / Edge extension)

A browser extension that connects **directly** to your own Odoo instance — no
middleman server — to surface desktop notifications and give you a full
dashboard view of your Odoo data, without having to keep Odoo open in a tab.

**Supports Odoo 18 and Odoo 19** (Community & Enterprise) — the RPC layer
auto-detects the server version (`common.version`) and adjusts the JSON-RPC
`Content-Type` header accordingly, since Odoo 19 introduced a second JSON
dispatcher (`Json2Dispatcher`) alongside the original one this extension
relies on.

It started as a simple Inbox/Discuss notifier; it has since grown into a
companion app covering most of Odoo's core modules.

## Features

### 🔔 Desktop notifications (background-polled)
Click any notification (or its "Open in Odoo" button) to jump straight to the
source record in Odoo. Each category below can be individually muted in
Settings.
- **Inbox** — mentions, assignments, follower updates on any model
  (`mail.message` with `needaction = true`)
- **Discuss** — direct messages, group channels, system channels; **reply
  directly from the notification** (popup or dashboard) — it posts back into
  the real Odoo conversation, no need to open Odoo
- **No-check-in-yet reminder** if you forget to clock in
- **Employee check-in/check-out alerts** (admin-facing)
- **Stale CRM lead reminder** (no movement in 7+ days)
- **Meeting-starting-soon** alert
- **Helpdesk ticket SLA breach** warning
- **Server online/offline status** — checked every 10 minutes; notifies on
  the transition (server goes down, or comes back up)
- **Task timer "still running" reminder** — every 15 minutes while the timer
  is active, so you don't forget to stop it when you switch tasks or go idle
- Snooze, dismiss, or reply — straight from the notification popup

### 📊 Full dashboard (own tab, opened from the popup)
One section per module, each with searchable/filterable tables, charts with
hover tooltips, and "Open in Odoo" links on every record:
- **Attendance** — today's check-ins for everyone, monthly view per employee,
  working-hours schedules with headcount, late-arrival status (if the
  ZK Attendance suite is installed), biometric device locations (map links)
- **Time Off** — by type, by employee, total days taken in the current
  filter, with a one-click "Request Time Off" button
- **Activities** — your to-dos across every record, filterable by employee
- **Sales, CRM, Project, Purchase** — orders, leads, tasks, filterable by
  salesperson/project/year/month
- **Point of Sale** — orders, sessions, top products, top customers, payment
  methods
- **Inventory** — open transfers by status and by responsible person
- **Accounting** — invoices, overdue tracking, payment status
- **Expenses & Recruitment** — approvals and pipeline at a glance
- **Helpdesk** — tickets, teams, SLA status, filterable
- **Timesheet** — entries searchable by employee/project/task/description,
  **group by Project / Task / Employee / Day** with subtotals, a running
  total for the current filter, project allocation vs. actual hours spent,
  and a worked-hours-vs-timesheet-hours comparison per employee
- **Notifications** — your full alert history, grouped by source, with
  search and reply-in-place

### ⏱️ Built-in task timer
Pick a task (searchable by task name or project), hit Start, and it tracks
time live from the popup. It auto-saves progress to the Odoo timesheet every
poll cycle, so an unexpected browser close only costs a minute of unsaved
work, never the whole session. Add a description when you stop, or leave it
blank.

### 🟢 Server status indicator
A colored dot in the popup and dashboard header shows whether your Odoo
server is currently reachable, refreshed every 10 minutes (or on demand via
"Refresh").

## How to use it

1. Chrome/Edge → `chrome://extensions` (or `edge://extensions`).
2. Enable "Developer mode".
3. "Load unpacked" → select this folder.
4. Click the extension icon → **Settings** → enter your Odoo base URL, click
   "Detect" to auto-find your database (or enter it manually), then your
   username and password/API key.
5. Click "Test login" to confirm — this also shows which modules your account
   has access to — then "Save".
6. Open the popup and click "Refresh", or wait for the next poll (default
   every 1 minute). Click "Open dashboard" for the full module view.
7. In Settings, mute any notification category you don't want.

## How it authenticates

Uses Odoo's stateless external API (`/jsonrpc` → `common.authenticate` +
`object.execute_kw`) — the same mechanism Odoo's own XML-RPC/JSON-RPC
integrations use. No session cookie is ever stored or sent.

This matters in one concrete way: **you can use an Odoo API key instead of
your real password.** Generate one at *Settings → My Profile → Account
Security → "New API Key"* and paste it into the password field in this
extension's Settings. An API key is independently revocable without changing
your login password, and it also lets 2FA-enabled accounts use this
extension (a real password can't, since Odoo's interactive login path
rejects API keys, and the cookie-based login path Odoo would otherwise use
can't get past a 2FA challenge non-interactively).

## Security

- **No middleman server, ever.** Every request goes straight from your
  browser to the Odoo URL you configure. Nothing is proxied through, logged
  by, or visible to the developer or any third party.
- **Your real Odoo permissions apply, exactly.** Every read/write uses
  `object.execute_kw` authenticated as *your* actual Odoo user — the same
  access path the Odoo web client itself uses. There is no `sudo()`, no
  hardcoded admin override, anywhere in this codebase. If your Odoo account
  can't see a record in Odoo's own UI (per `ir.model.access` and `ir.rule`),
  it will not show up here either.
- **Client-side denylist as a safety net.** A small number of third-party
  Odoo add-ons ship models with read access granted to regular employees but
  no matching record rule restricting it to "their own data only" — a gap in
  that add-on, not in Odoo core. This extension keeps an explicit denylist of
  such known-risky models and refuses to query them at all, regardless of
  what any individual feature might otherwise ask for.
- **Local storage only.** Your Odoo URL, database, username and
  password/API key are stored only in `chrome.storage.local` inside your
  browser. They are **not encrypted at rest** — treat this like any password
  saved in a browser extension, and avoid using it on a shared/public
  machine. Using an API key (see above) significantly lowers the stakes if
  that storage is ever read by something it shouldn't be.
- **No remote code.** Every chart is hand-rolled SVG with no third-party
  charting library, and no script is ever loaded from a CDN — everything
  ships inside the extension package, as required by Manifest V3.
- **XSS-hardened rendering.** Every piece of text that originates from Odoo
  data (employee names, record titles, message bodies, etc.) is HTML-escaped
  before being inserted into the page. The few places that intentionally
  render small trusted HTML snippets (e.g. a colored status badge) are
  explicitly marked in the code and never carry raw Odoo data through.
- See [`PRIVACY.md`](PRIVACY.md) for the full privacy policy.

## Notes / limitations

- Several module tabs (Helpdesk, Approvals, Point of Sale, ZK Attendance
  features, etc.) depend on modules that may not be installed on every Odoo
  instance — those tabs/stats just show "no access" rather than erroring if
  the module isn't there.
- Chrome may throttle alarms below 1 minute for published/policy-installed
  extensions; for personal/dev use, lower `pollMinutes` in Settings for
  faster checks. The server-status check and the task-timer reminder run on
  their own fixed 10/15-minute schedules, independent of `pollMinutes`.
- `host_permissions` is `<all_urls>` so it can talk to whatever Odoo URL you
  configure. Narrow it to your specific domain in `manifest.json` if you
  prefer a tighter footprint.
- Script tags are cache-busted with a `?v=` query string tied to the
  manifest version — bump both together when editing any `.js` file, or
  browsers can keep serving a stale cached copy after a reload.

## Developer

Rafiur Rahman Rafit — [rafiurrahmanrafit.com](https://rafiurrahmanrafit.com)

DotBD Solutions Limited — [www.dotbdsolutions.com](https://www.dotbdsolutions.com)
