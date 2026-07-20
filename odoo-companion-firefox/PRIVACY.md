# Odoo Companion — Privacy Policy

Odoo Companion is a browser extension that connects to an Odoo instance you
specify and shows desktop notifications and a dashboard view across Odoo's
core modules (Inbox, Discuss, Attendance, Time Off, CRM, Sales, Project,
Point of Sale, Inventory, Accounting, Expenses, Recruitment).

## What data this extension handles

- **Odoo connection details** (instance URL, database name, username,
  password or API key): entered by you in the extension's Settings page,
  stored locally in your browser via `chrome.storage.local`, and used only
  to authenticate the extension against your own Odoo instance at the URL
  you provide.
- **Odoo record data**: messages, attendance records, leads, sales orders,
  invoices, and similar data are fetched from your Odoo instance to build
  notifications and populate the dashboard. This data is processed only in
  your browser and is not stored beyond what's needed to avoid duplicate
  notifications and to render the dashboard.

## What this extension does NOT do

- It does not send any data to the developer or any third-party server. All
  network requests go directly from your browser to the Odoo URL you
  configure, using Odoo's own JSON-RPC API.
- It does not use analytics, tracking, or advertising of any kind.
- It does not sell or share your data with anyone.
- It does not bypass Odoo's access control — every request authenticates as
  you, so you only ever see what your own Odoo user is already permitted to
  see in Odoo itself.

## Where data is stored

All settings and tracking state are stored locally in your browser profile
(`chrome.storage.local`) and are removed if you uninstall the extension or
clear its storage. Nothing is synced to a remote service operated by the
developer.

## Contact

Developer: Rafiur Rahman Rafit — [rafiurrahmanrafit.com](https://rafiurrahmanrafit.com)

Company: DotBD Solutions Limited — [www.dotbdsolutions.com](https://www.dotbdsolutions.com)
